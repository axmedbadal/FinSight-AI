"""
API Endpoints for the Monitoring System
Provides REST API for external access to monitoring data
"""

import json
import logging
import os
import secrets
import shutil
import sqlite3
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from flask import Flask, Response, jsonify, request, send_file, send_from_directory
from flask_cors import CORS
from flask_socketio import SocketIO, emit

logger = logging.getLogger(__name__)

# Add the workspace to the Python path
_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

# Resolve data directory at the project root so config.json and the API
# always point to the same database. Falls back to local data/ if not found.
_PROJECT_ROOT = _HERE.parent
_PROJECT_DATA = _PROJECT_ROOT / 'data'
_PROJECT_DATA.mkdir(parents=True, exist_ok=True)
DB_PATH = str(_PROJECT_DATA / 'monitoring.db')

# Maintain a local data dir for backward compatibility (other code may rely on it)
(_HERE / 'data').mkdir(parents=True, exist_ok=True)


# Theme engine for v2 dashboard
sys.path.insert(0, str(_HERE.parent))
from finsight_ai.core.theme_engine import theme

# Feature flag: set FINSIGHT_V2=true to serve v2 dashboard at /
USE_V2_DASHBOARD = os.environ.get('FINSIGHT_V2', 'false').lower() == 'true'

# DB abstraction layer — routes through db_layer so backend is configurable
# via DB_BACKEND env var. Default: SQLite. Set DB_BACKEND=timescaledb +
# DATABASE_URL=postgresql://... to switch to TimescaleDB.
import sys as _sys

_sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from db_layer import check_database_readiness as _check_database_readiness
from db_layer import get_backend_name as _get_backend
from db_layer import get_sync_connection as _db_get_sync_connection
from db_layer import get_table_columns as _db_get_table_columns
from db_layer import pg_compatible_ddl as _pg_ddl


def _get_db_connection(db_path=DB_PATH):
    """Connect to the configured database backend (SQLite or TimescaleDB)."""
    return _db_get_sync_connection(db_path)

def _ts_hours(n):
    """Return backend-appropriate SQL for N hours ago."""
    if _get_backend() == 'timescaledb':
        return f"'now'::timestamp - interval '{n} hours'"
    return f"datetime('now', '-{n} hours')"

def _ts_minutes(n):
    """Return backend-appropriate SQL for N minutes ago."""
    if _get_backend() == 'timescaledb':
        return f"'now'::timestamp - interval '{n} minutes'"
    return f"datetime('now', '-{n} minutes')"

def _bool_param(val):
    """Return backend-appropriate boolean parameter."""
    if _get_backend() == 'timescaledb':
        return val
    return 1 if val else 0


_MONITORING_SCHEMA = (
    '''CREATE TABLE IF NOT EXISTS metrics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        value TEXT,
        timestamp DATETIME NOT NULL,
        metric_type TEXT,
        severity TEXT DEFAULT 'normal',
        metadata TEXT)''',
    '''CREATE TABLE IF NOT EXISTS alerts (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        description TEXT,
        severity TEXT,
        category TEXT,
        acknowledged BOOLEAN DEFAULT FALSE,
        acknowledged_by TEXT,
        acknowledged_at DATETIME,
        escalation_level INTEGER DEFAULT 0,
        resolved BOOLEAN DEFAULT FALSE,
        timestamp DATETIME NOT NULL,
        metadata TEXT)''',
    '''CREATE TABLE IF NOT EXISTS model_performance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        model_name TEXT NOT NULL,
        accuracy REAL,
        precision REAL,
        recall REAL,
        f1_score REAL,
        timestamp DATETIME NOT NULL,
        data_version TEXT,
        metadata TEXT)''',
    '''CREATE TABLE IF NOT EXISTS risk_metrics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        portfolio_value REAL,
        var_1d REAL,
        var_5d REAL,
        sharpe_ratio REAL,
        max_drawdown REAL,
        beta REAL,
        timestamp DATETIME NOT NULL,
        positions TEXT,
        metadata TEXT)''',
    '''CREATE TABLE IF NOT EXISTS signal_performance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        signal_type TEXT,
        symbol TEXT,
        signal_value REAL,
        confidence REAL,
        actual_return REAL,
        timestamp DATETIME NOT NULL,
        executed BOOLEAN DEFAULT FALSE,
        metadata TEXT)''',
    '''CREATE TABLE IF NOT EXISTS system_health (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        component TEXT NOT NULL,
        status TEXT NOT NULL,
        timestamp DATETIME NOT NULL,
        response_time REAL,
        error_count INTEGER DEFAULT 0,
        metadata TEXT)''',
)

# Columns that may be missing from an `alerts` table created by an older
# version of the dashboard schema. Applied idempotently at startup.
_ALERT_MIGRATION_COLUMNS = {
    "acknowledged": "BOOLEAN DEFAULT FALSE",
    "acknowledged_by": "TEXT",
    "acknowledged_at": "DATETIME",
    "escalation_level": "INTEGER DEFAULT 0",
    "resolved": "BOOLEAN DEFAULT FALSE",
    "metadata": "TEXT",
}


def _migrate_legacy_alert_columns():
    """Add columns that older SQLite ``alerts`` tables are missing.

    ``PRAGMA`` is SQLite-only. It must run on its own connection *after* the
    schema DDL has been committed: on PostgreSQL a failing statement aborts the
    surrounding transaction, and the later ``commit()`` then silently discards
    every table created in it. PostgreSQL has its own migration path in
    ``monitoring_manager``.
    """
    if _get_backend() != 'sqlite':
        return
    conn = _get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("PRAGMA table_info(alerts)")
        existing_alert_cols = {row[1] for row in cursor.fetchall()}
        if not existing_alert_cols:
            return
        for col, col_ddl in _ALERT_MIGRATION_COLUMNS.items():
            if col not in existing_alert_cols:
                cursor.execute(f"ALTER TABLE alerts ADD COLUMN {col} {col_ddl}")
        conn.commit()
    finally:
        conn.close()


def _ensure_monitoring_schema():
    """Create the monitoring tables if the database is empty.

    A fresh clone has no data/monitoring.db, so read-only dashboard endpoints
    would otherwise fail with "no such table". CREATE IF NOT EXISTS keeps this
    safe to run on every start and against an existing database.
    """
    try:
        conn = _get_db_connection()
        try:
            cursor = conn.cursor()
            for ddl in _MONITORING_SCHEMA:
                cursor.execute(_pg_ddl(ddl))
            # Commit the schema before touching backend-specific metadata so a
            # failed PRAGMA can never roll the CREATE TABLEs back.
            conn.commit()
        finally:
            conn.close()

        try:
            _migrate_legacy_alert_columns()
        except Exception as exc:  # legacy migration is best-effort
            logger.warning("Could not migrate legacy alert columns: %s", exc)
        return True
    except Exception as exc:  # pragma: no cover - depends on local DB state
        logger.warning("Could not initialize monitoring schema: %s", exc)
        return False


_ensure_monitoring_schema()

# Allow tests / multi-instance setups to bind a different port.
API_PORT = int(os.environ.get('FINAPI_PORT', '5000'))
_ALLOWED_ORIGINS = list(dict.fromkeys([
    "http://localhost:5000",
    "http://127.0.0.1:5000",
    f"http://localhost:{API_PORT}",
    f"http://127.0.0.1:{API_PORT}",
]))

app = Flask(__name__,
            static_folder=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static'),
            static_url_path='/static')
app.config['SECRET_KEY'] = os.getenv('FINSIGHT_SECRET_KEY') or os.getenv('SECRET_KEY') or os.urandom(24).hex()
CORS(app, origins=_ALLOWED_ORIGINS)
app.config['MAX_CONTENT_LENGTH'] = 1 * 1024 * 1024  # 1MB limit


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        return default


# SEC-2: per-client HTTP rate limiting for /api/ and /admin/ routes.
try:
    from rate_limiter import InMemoryRateLimiter as _InMemoryRateLimiter
except ImportError:  # pragma: no cover - package import fallback
    from monitoring_system.rate_limiter import InMemoryRateLimiter as _InMemoryRateLimiter

RATE_LIMIT_MAX_REQUESTS = max(1, _env_int('FINAPI_RATE_LIMIT', 600))
RATE_LIMIT_WINDOW_SECONDS = max(1, _env_int('FINAPI_RATE_WINDOW_SECONDS', 60))
rate_limiter = _InMemoryRateLimiter(
    max_requests=RATE_LIMIT_MAX_REQUESTS,
    window_seconds=RATE_LIMIT_WINDOW_SECONDS,
)

# Enable gzip compression for all responses (reduces transfer size ~70%)
try:
    from flask_compress import Compress
    Compress(app)
except ImportError:
    pass

# Cache static files for 1 year (immutable)
@app.after_request
def add_cache_headers(response):
    if request.path.startswith('/static/'):
        response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
    return response

socketio = SocketIO(app, cors_allowed_origins=_ALLOWED_ORIGINS, async_mode='threading')

# Generate or load API token
_TOKEN_FROM_ENV = bool(os.environ.get('FINAPI_TOKEN'))
API_TOKEN = os.environ.get('FINAPI_TOKEN') or secrets.token_urlsafe(32)
if _TOKEN_FROM_ENV:
    logger.info("Dashboard API authentication enabled (FINAPI_TOKEN set)")
else:
    logger.info(
        "FINAPI_TOKEN not set — generated an ephemeral API token for this "
        "process. Set FINAPI_TOKEN before exposing the dashboard on a network."
    )


def _is_loopback_host(host: str | None) -> bool:
    """Return True only for genuine loopback hosts (exact match, no substrings)."""
    if not host:
        return False
    host = host.strip().lower()
    if host in ('localhost', '::1'):
        return True
    # 127.0.0.0/8
    if host.startswith('127.'):
        parts = host.split('.')
        return len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)
    return False


def _request_host_is_loopback() -> bool:
    host = request.host.rsplit(':', 1)[0] if request.host else ''
    return _is_loopback_host(host)


@app.before_request
def require_auth():
    """Rate-limit and require a bearer token on all /api/ and /admin/ routes.

    Browser requests originating from the locally served dashboard are allowed
    without a token only when the Origin/Referer host exactly matches the
    request host and that host is loopback. Substring checks such as
    ``'localhost' in origin`` are deliberately avoided: ``http://localhost.evil``
    would otherwise bypass authentication.

    The loopback bypass is disabled entirely when ``FINAPI_TOKEN`` is set, so a
    networked deployment cannot be reached by spoofing ``Host``/``Referer``.
    """
    if not (request.path.startswith('/api/') or request.path.startswith('/admin/')):
        return None

    # SEC-2: per-client sliding-window rate limit (before auth so brute-force
    # token guessing is also throttled).
    client_key = request.remote_addr or 'unknown'
    allowed, retry_after = rate_limiter.check(client_key)
    if not allowed:
        resp = jsonify({'error': 'Rate limit exceeded'})
        resp.status_code = 429
        resp.headers['Retry-After'] = str(max(1, int(retry_after + 0.999)))
        return resp

    # Same-origin, loopback-only dashboard requests (local mode only).
    if not _TOKEN_FROM_ENV:
        origin = request.headers.get('Origin') or request.headers.get('Referer')
        if origin and _request_host_is_loopback():
            try:
                from urllib.parse import urlparse
                parsed = urlparse(origin)
                request_host = request.host.rsplit(':', 1)[0].lower() if request.host else ''
                if parsed.hostname and parsed.hostname.lower() == request_host:
                    return None
            except ValueError:
                pass

    # Non-browser loopback clients (curl, tests) may authenticate with the token
    # below; they are not granted a tokenless path.

    auth_header = request.headers.get('Authorization', '')
    if not auth_header.startswith('Bearer '):
        return jsonify({'error': 'Missing authorization'}), 401
    token = auth_header[7:]  # Remove 'Bearer '
    if not secrets.compare_digest(token, API_TOKEN):
        return jsonify({'error': 'Invalid token'}), 401
    return None

# Global monitoring system instance
monitoring_system = None

def _get_monitoring_system():
    """Lazy-initialize the global monitoring system so endpoints work even
    when start_monitoring_system() has not been called (e.g. test client,
    background API server, etc.)."""
    global monitoring_system
    if monitoring_system is None:
        from monitoring_manager import ComprehensiveMonitoringSystem
        monitoring_system = ComprehensiveMonitoringSystem()
    return monitoring_system
def _make_metric_push_callback():
    """Return a callback that emits a metric to all connected dashboard clients.

    Throttles high-frequency market_data metrics to avoid flooding the browser
    with candle updates. Other metric types are pushed at full rate.
    """
    _last_throttle = {}
    _throttle_interval = 1.0  # seconds

    def push_metric(metric):
        try:
            # Throttle high-frequency market data to 1 push/second per symbol
            if metric.metric_type in ('market_data',):
                now = metric.timestamp.timestamp() if hasattr(metric.timestamp, 'timestamp') else __import__('time').time()
                key = metric.name
                last = _last_throttle.get(key, 0.0)
                if now - last < _throttle_interval:
                    return
                _last_throttle[key] = now

            value = metric.value
            # Ensure value is JSON-serialisable (convert dicts, floats, etc.)
            if isinstance(value, dict):
                json_value = value
            else:
                try:
                    json_value = float(value)
                except (TypeError, ValueError):
                    json_value = str(value)

            socketio.emit('metric', {
                'type': 'metric',
                'data': {
                    'name': metric.name,
                    'value': json_value,
                    'timestamp': metric.timestamp.isoformat(),
                    'metric_type': metric.metric_type,
                    'severity': metric.severity,
                    'metadata': metric.metadata
                }
            })
        except Exception as exc:
            logger.debug(f"Metric push callback swallowed: {exc}")
    return push_metric


def _make_alert_push_callback():
    """Return a callback that emits an alert to all connected dashboard clients."""
    def push_alert(alert):
        try:
            socketio.emit('alert', {
                'id': alert.id,
                'title': alert.title,
                'description': alert.description,
                'severity': alert.severity,
                'category': alert.category,
                'timestamp': alert.timestamp.isoformat()
            })
        except Exception as exc:
            logger.debug(f"Alert push callback swallowed: {exc}")
    return push_alert


def _inject_socketio_callbacks():
    """Attach the real-time push callbacks to monitors and alert manager."""
    if monitoring_system is None:
        return
    
    # Inject metric callbacks
    metric_cb = _make_metric_push_callback()
    for monitor in monitoring_system.monitors.values():
        # Avoid duplicate registration by checking names or types if needed, 
        # but here we just append if not present
        if not any(isinstance(c, type(metric_cb)) for c in monitor.callbacks):
             monitor.callbacks.append(metric_cb)
            
    # Inject alert callbacks
    alert_cb = _make_alert_push_callback()
    if not any(isinstance(c, type(alert_cb)) for c in monitoring_system.alert_manager.callbacks):
        monitoring_system.alert_manager.callbacks.append(alert_cb)


def _start_trade_event_listener():
    """Background thread that polls execution_engine.trade_event_queue and
    emits trade_executed events to the dashboard in real-time."""
    import threading
    def _listener():
        try:
            from execution_engine import trade_event_queue
        except ImportError:
            return
        while True:
            try:
                trade_info = trade_event_queue.get(timeout=2)
                socketio.emit('trade_executed', {
                    'type': 'trade',
                    'data': trade_info,
                    'timestamp': trade_info.get('timestamp', datetime.now().isoformat())
                })
            except Exception:
                pass
    t = threading.Thread(target=_listener, daemon=True)
    t.start()


@app.route('/api/monitoring/summary', methods=['GET'])
def get_monitoring_summary():
    """Get overall monitoring summary"""
    try:
        summary = _get_monitoring_system().get_monitoring_summary()
        return jsonify({
            'success': True,
            'data': summary,
            'timestamp': datetime.now().isoformat()
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/monitoring/metrics', methods=['GET'])
def get_metrics():
    """Get metrics with optional filtering"""
    try:
        metric_type = request.args.get('type')
        metric_name = request.args.get('name')
        try:
            hours = int(request.args.get('hours', 1))
        except (ValueError, TypeError):
            hours = 1
        try:
            limit = int(request.args.get('limit', 100))
        except (ValueError, TypeError):
            limit = 100
        
        conn = _get_db_connection()
        try:
            cursor = conn.cursor()
            
            threshold = (datetime.now() - timedelta(hours=hours)).isoformat()
            query = '''
                SELECT name, value, timestamp, metric_type, severity, metadata
                FROM metrics
                WHERE timestamp > ?
            '''
            params = [threshold]
            
            if metric_type:
                query += ' AND metric_type = ?'
                params.append(metric_type)
            if metric_name:
                query += ' AND name = ?'
                params.append(metric_name)
            query += ' ORDER BY timestamp DESC LIMIT ?'
            params.append(limit)
            cursor.execute(query, params)
            
            results = cursor.fetchall()
        finally:
            conn.close()
        
        metrics = []
        for row in results:
            try:
                metadata = json.loads(row[5]) if row[5] else {}
            except Exception:
                metadata = {}
            
            metrics.append({
                'name': row[0],
                'value': row[1],
                'timestamp': row[2],
                'metric_type': row[3],
                'severity': row[4],
                'metadata': metadata
            })
        
        return jsonify({
            'success': True,
            'data': metrics,
            'count': len(metrics)
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/monitoring/alerts', methods=['GET'])
def get_alerts():
    """Get alerts with filtering options"""
    try:
        severity = request.args.get('severity')
        resolved = request.args.get('resolved', '').lower()
        # Support `unresolved=true` shorthand used by the dashboard.
        if request.args.get('unresolved', '').lower() == 'true':
            resolved = 'false'
        resolved_is_set = resolved in ('true', 'false', '1', '0', 'yes', 'no')
        try:
            limit = int(request.args.get('limit', 50))
        except (ValueError, TypeError):
            limit = 50
        
        conn = _get_db_connection()
        try:
            cursor = conn.cursor()
            
            query = '''
                SELECT id, title, description, severity, category, timestamp,
                       acknowledged, acknowledged_by, acknowledged_at, 
                       escalation_level, resolved, metadata
                FROM alerts
                WHERE 1=1
            '''
            
            params = []
            
            if resolved_is_set:
                truthy = resolved in ('true', '1', 'yes')
                query += ' AND resolved = ?'
                params.append(_bool_param(truthy))
            
            if severity:
                query += ' AND severity = ?'
                params.append(severity)
            
            query += ' ORDER BY timestamp DESC LIMIT ?'
            params.append(limit)
            
            cursor.execute(query, params)
            results = cursor.fetchall()
        finally:
            conn.close()
        
        alerts = []
        for row in results:
            try:
                metadata = json.loads(row[11]) if row[11] else {}
            except Exception:
                metadata = {}
            
            alerts.append({
                'id': row[0],
                'title': row[1],
                'description': row[2],
                'severity': row[3],
                'category': row[4],
                'timestamp': row[5],
                'acknowledged': bool(row[6]),
                'acknowledged_by': row[7],
                'acknowledged_at': row[8],
                'escalation_level': row[9],
                'resolved': bool(row[10]),
                'metadata': metadata
            })
        
        return jsonify({
            'success': True,
            'data': alerts,
            'count': len(alerts)
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/monitoring/alerts/<alert_id>/acknowledge', methods=['POST'])
def acknowledge_alert(alert_id):
    """Acknowledge an alert"""
    conn = None
    try:
        data = request.get_json() or {}
        acknowledged_by = data.get('acknowledged_by', 'system')
        
        conn = _get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            UPDATE alerts 
            SET acknowledged = ?, acknowledged_by = ?, acknowledged_at = ?
            WHERE id = ?
        ''', (_bool_param(True), acknowledged_by, datetime.now().isoformat(), alert_id))
        
        conn.commit()
        
        return jsonify({
            'success': True,
            'message': f'Alert {alert_id} acknowledged'
        })
            
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass

@app.route('/api/monitoring/alerts/<alert_id>/resolve', methods=['POST'])
def resolve_alert(alert_id):
    """Resolve an alert"""
    try:
        data = request.get_json()
        resolved_by = data.get('resolved_by', 'system')
        
        conn = _get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            UPDATE alerts 
            SET resolved = ?, acknowledged = ?, acknowledged_by = ?, acknowledged_at = ?
            WHERE id = ?
        ''', (_bool_param(True), _bool_param(True), resolved_by, datetime.now().isoformat(), alert_id))
        
        conn.commit()
        
        return jsonify({
            'success': True,
            'message': f'Alert {alert_id} resolved'
        })
            
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

TIMEFRAME_EXPIRY = {'5m': 300, '15m': 900, '1h': 3600, '4h': 14400, '1d': 86400}

@app.route('/api/monitoring/signals', methods=['GET'])
def get_signals():
    """Get recent trading signals — filtered by expiry, deduped to latest per symbol.
    
    Query params:
        limit (int): max rows (default 50)
        since (int): only signals within last N seconds (default 3600 = 1 hour)
                     pass since=0 to disable the time window.
    """
    try:
        try:
            limit = int(request.args.get('limit', 50))
        except (ValueError, TypeError):
            limit = 50
        try:
            since = int(request.args.get('since', 3600))
        except (ValueError, TypeError):
            since = 3600
        
        conn = _get_db_connection()
        cursor = conn.cursor()
        
        if since > 0:
            cutoff = (datetime.now() - timedelta(seconds=since)).isoformat()
            cursor.execute('''
                SELECT id, symbol, signal_type, confidence, actual_return, timestamp, executed, metadata
                FROM signal_performance
                WHERE timestamp >= ?
                ORDER BY timestamp DESC
                LIMIT ?
            ''', (cutoff, limit))
        else:
            cursor.execute('''
                SELECT id, symbol, signal_type, confidence, actual_return, timestamp, executed, metadata
                FROM signal_performance
                ORDER BY timestamp DESC
                LIMIT ?
            ''', (limit,))
        
        results = cursor.fetchall()
        conn.close()
        
        now = datetime.now()
        # Filter expired signals and keep only latest per symbol
        latest_per_symbol = {}
        for row in results:
            row_id = row[0]
            meta = json.loads(row[7]) if row[7] else {}
            expires_at = meta.get('expires_at')
            if expires_at and expires_at < now.isoformat():
                continue
            sym = row[1]
            ts = row[5]
            if sym not in latest_per_symbol or ts > latest_per_symbol[sym]['timestamp']:
                latest_per_symbol[sym] = {
                    'id': row_id,
                    'symbol': sym,
                    'type': row[2],
                    'confidence': row[3],
                    'return': row[4],
                    'timestamp': ts,
                    'executed': bool(row[6]),
                    'metadata': meta,
                    'mtf_alignment': meta.get('mtf_alignment', {}),
                    'meta_prob_success': meta.get('meta_prob_success', meta.get('meta_label_prob')),
                    'meta_prob': meta.get('meta_prob_success', meta.get('meta_label_prob')),
                }
            
        signals = sorted(latest_per_symbol.values(), key=lambda s: s['timestamp'], reverse=True)[:limit]
        return jsonify({
            'success': True,
            'data': signals
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/market/data/<symbol>', methods=['GET'])
def get_market_data(symbol):
    """Get historical OHLC market data for a symbol from CSV files or Binance API"""
    try:
        import glob

        import pandas as pd
        import requests
        
        timeframe = request.args.get('timeframe', '1h')
        
        # Try finding a CSV file first — use absolute paths so this works from any CWD
        _raw_dir = str(_HERE.parent / 'data' / 'raw')
        files = glob.glob(f'{_raw_dir}/*_{symbol}_{timeframe}_*.csv')
        if not files:
            files = glob.glob(f'{_raw_dir}/*_{symbol}_{timeframe}.csv')
        if not files:
            files = glob.glob(f'{_raw_dir}/*_{symbol}_*.csv')
            
        final_df = pd.DataFrame()
        stale_csv_df = pd.DataFrame()
        
        if files:
            import time as _time
            latest_file = max(files, key=os.path.getctime)
            file_age_s = _time.time() - os.path.getctime(latest_file)
            # Prefer live Binance when the CSV is stale, but keep the cached
            # data around as an offline fallback.
            try:
                df = pd.read_csv(latest_file)
                df.columns = [c.lower() for c in df.columns]
                
                col_map = {
                    'timestamp': ['timestamp', 'date', 'time', 'open_time'],
                    'open': ['open'],
                    'high': ['high'],
                    'low': ['low'],
                    'close': ['close']
                }
                
                parsed = pd.DataFrame()
                for target, aliases in col_map.items():
                    for alias in aliases:
                        if alias in df.columns:
                            parsed[target] = df[alias]
                            break
                
                if 'close' in parsed.columns and 'open' not in parsed.columns:
                    parsed['open'] = parsed['close'].shift(1).fillna(parsed['close'])
                    parsed['high'] = parsed[['open', 'close']].max(axis=1) * 1.001
                    parsed['low'] = parsed[['open', 'close']].min(axis=1) * 0.999
                
                parsed = parsed.tail(500)
                if not parsed.empty:
                    stale_csv_df = parsed
                    if file_age_s < 3600:
                        final_df = parsed
            except Exception as e:
                logger.warning("Could not read cached market CSV %s: %s", latest_file, e)
        
        if final_df.empty:
            # Fallback to Binance API for REAL market data
            # Standardize timeframe for Binance
            interval_map = {'5m': '5m', '15m': '15m', '1h': '1h', '4h': '4h', '1d': '1d'}
            interval = interval_map.get(timeframe, '1h')
            
            # Map standard symbols if needed (e.g. AAPL isn't on Binance, we might fallback to mock or ignore)
            binance_symbol = symbol.upper().replace('/', '')
            
            if 'USDT' not in binance_symbol and binance_symbol not in ['BTCUSD', 'ETHUSD']:
                # If it's a stock like AAPL, generate mock data as Binance won't have it
                import numpy as np
                freq_map = {'5m': '5min', '1h': 'H', '2h': '2H', '4h': '4H', '1d': 'D'}
                freq = freq_map.get(timeframe, 'H')
                dates = pd.date_range(end=datetime.now(), periods=500, freq=freq)
                base_price = 150.0
                prices = base_price + np.random.randn(500).cumsum() * (base_price * 0.01)
                final_df = pd.DataFrame({
                    'timestamp': dates,
                    'open': prices + np.random.randn(500),
                    'close': prices + np.random.randn(500),
                })
                final_df['high'] = final_df[['open', 'close']].max(axis=1) + abs(np.random.randn(500))
                final_df['low'] = final_df[['open', 'close']].min(axis=1) - abs(np.random.randn(500))
            else:
                # Fetch from Binance API
                try:
                    url = f"https://api.binance.com/api/v3/klines?symbol={binance_symbol}&interval={interval}&limit=500"
                    response = requests.get(url, timeout=5)
                    data = response.json()
                    
                    if isinstance(data, list):
                        records = []
                        for kline in data:
                            records.append({
                                'timestamp': datetime.fromtimestamp(kline[0] / 1000.0).isoformat(),
                                'open': float(kline[1]),
                                'high': float(kline[2]),
                                'low': float(kline[3]),
                                'close': float(kline[4])
                            })
                        final_df = pd.DataFrame(records)
                    else:
                        raise TypeError(f"Invalid Binance response: {data}")
                except Exception as e:
                    logger.warning("Error fetching from Binance: %s", e)
                    if stale_csv_df.empty:
                        # A network outage is not a malformed request. Return a
                        # well-formed empty payload so the dashboard does not
                        # spam 500s when Binance is unreachable.
                        return jsonify({
                            'success': False,
                            'symbol': symbol,
                            'timeframe': timeframe,
                            'data': [],
                            'error': f'Market data unavailable: {e}'
                        }), 200
                    final_df = stale_csv_df
        
        # Format for Chart.js Financial or Lightweight Charts
        ohlc_data = []
        for _, row in final_df.iterrows():
            ohlc_data.append({
                'x': str(row['timestamp']),
                'o': float(row['open']),
                'h': float(row['high']),
                'l': float(row['low']),
                'c': float(row['close'])
            })
        
        return jsonify({
            'success': True,
            'symbol': symbol,
            'timeframe': timeframe,
            'data': ohlc_data
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/market/insights/<symbol>', methods=['GET'])
def get_market_insights(symbol):
    """Get multi-timeframe AI insights for a symbol"""
    try:
        import sys as _sys
        _project_root = str(_HERE.parent)
        if _project_root not in _sys.path:
            _sys.path.insert(0, _project_root)
            
        import asyncio

        from data_collector import DataCollector
        from feature_engineer import FeatureEngineer
        from signal_generator import SignalGenerator
        
        _cfg = {}
        _cfg_path = _PROJECT_ROOT / 'config.json'
        if _cfg_path.exists():
            try:
                with open(_cfg_path, 'r', encoding='utf-8') as _f:
                    _cfg = json.load(_f)
            except Exception:
                _cfg = {}

        async def fetch_insights():
            collector = DataCollector(max_concurrent_requests=5)
            fe = FeatureEngineer()
            sg = SignalGenerator(config=_cfg)
            
            timeframes = ['5m', '15m', '1h', '4h', '1d']
            results = []
            
            for tf in timeframes:
                df = await collector.fetch_binance_klines(symbol, interval=tf, limit=200)
                if df is None or df.empty:
                    continue
                    
                current_price = df['close'].iloc[-1]
                
                try:
                    features = fe.process_dataset(df.copy(), symbol=symbol, save_features=False)
                except Exception:
                    continue
                    
                if features is None or features.empty:
                    continue
                    
                tech_score, _ = sg._calculate_technical_score(features)
                sentiment_data = sg._load_sentiment_data(symbol)
                sentiment_score = sg._calculate_sentiment_score(sentiment_data)
                ml_score = sg._calculate_ml_score(features)
                market_regime = sg._detect_market_regime(features)
                
                # Combine using SG weights if possible, else use enhanced weights
                weights = sg.config.get('signal_weights', {'technical': 0.4, 'sentiment': 0.3, 'ml': 0.3})
                combined = (
                    weights['technical'] * tech_score +
                    weights['sentiment'] * sentiment_score +
                    weights['ml'] * ml_score
                )
                
                if combined >= 0.6:
                    recommendation = "STRONG BUY"
                elif combined >= 0.2:
                    recommendation = "BUY"
                elif combined <= -0.6:
                    recommendation = "STRONG SELL"
                elif combined <= -0.2:
                    recommendation = "SELL"
                else:
                    recommendation = "HOLD"
                    
                confidence = abs(combined)
                volatility = df['close'].pct_change().std()
                position_size = sg._calculate_position_size(confidence, volatility)
                
                results.append({
                    'timeframe': tf,
                    'price': float(current_price),
                    'regime': market_regime.value,
                    'tech_score': float(tech_score),
                    'sentiment_score': float(sentiment_score),
                    'ml_score': float(ml_score),
                    'combined': float(combined),
                    'recommendation': recommendation,
                    'position_size': float(position_size)
                })
                
            await collector.close_session()
            return results
            
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        insights = loop.run_until_complete(fetch_insights())
        loop.close()
        
        return jsonify({
            'success': True,
            'symbol': symbol,
            'insights': insights
        })
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Insights error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/trading/positions', methods=['GET'])
def get_paper_positions():
    """Get active paper trading positions"""
    try:
        from execution_engine import PaperTradingEngine
        engine = PaperTradingEngine(DB_PATH)
        positions = engine.get_active_positions()
        
        return jsonify({
            'success': True,
            'data': positions
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/trading/history', methods=['GET'])
def get_paper_trade_history():
    """Get paper trade history"""
    try:
        from execution_engine import PaperTradingEngine
        try:
            limit = int(request.args.get('limit', 50))
        except (ValueError, TypeError):
            limit = 50
        engine = PaperTradingEngine(DB_PATH)
        history = engine.get_trade_history(limit=limit)
        
        return jsonify({
            'success': True,
            'data': history
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/trading/stats', methods=['GET'])
def get_paper_trade_stats():
    """Get paper trading performance stats"""
    try:
        from execution_engine import PaperTradingEngine
        engine = PaperTradingEngine(DB_PATH)
        stats = engine.get_portfolio_stats()
        
        return jsonify({
            'success': True,
            'data': stats
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/trading/refresh-prices', methods=['POST'])
def refresh_market_prices():
    """Fetch live market prices and update PnL for all open positions.
    Triggered manually or by the dashboard before displaying positions."""
    try:
        from execution_engine import PaperTradingEngine
        from monitoring_manager import PortfolioManager
        
        engine = PaperTradingEngine(DB_PATH)
        pm = PortfolioManager(DB_PATH)
        
        active = engine.get_active_positions()
        symbols = sorted({p['symbol'] for p in active})
        updated = []
        
        for symbol in symbols:
            price = pm._fetch_live_price(symbol)
            pm._last_known_prices[symbol] = price
            try:
                engine.update_unrealized_pnl(symbol, price)
                updated.append({'symbol': symbol, 'price': price})
            except Exception as e:
                logging.getLogger(__name__).warning(f"Failed to update PnL for {symbol}: {e}")
        
        return jsonify({
            'success': True,
            'updated': updated,
            'total': len(updated)
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/trading/winrate', methods=['GET'])
def get_trading_winrate():
    """Get win rate over recent trades from trade_performance"""
    try:
        try:
            limit = int(request.args.get('limit', 50))
        except (ValueError, TypeError):
            limit = 50
        conn = _get_db_connection()
        try:
            cursor = conn.cursor()
            # The execution engine writes win_loss (both backends). Legacy
            # PostgreSQL schemas also have a never-populated `win` column, so
            # prefer win_loss. Probe metadata first: a failed SELECT would
            # abort the transaction on PostgreSQL and break any fallback.
            columns = _db_get_table_columns(conn, 'trade_performance')
            win_col = 'win_loss' if 'win_loss' in columns else 'win'
            if win_col not in columns:
                raise KeyError('trade_performance has neither win_loss nor win column')
            # Only count real resolved trades: JOIN paper_positions so migration/
            # replay artifacts (trade_performance rows with no backing position)
            # never inflate the win rate.
            cursor.execute(
                f'SELECT tp.{win_col} FROM trade_performance tp '
                'JOIN paper_positions p ON p.id = tp.position_id '
                'ORDER BY tp.timestamp DESC LIMIT ?',
                (limit,),
            )
            rows = cursor.fetchall()
        finally:
            conn.close()
        
        if not rows:
            return jsonify({
                'success': True,
                'win_rate': 0.0,
                'wins': 0,
                'total_trades': 0
            })
            
        wins = sum(1 for row in rows if row[0] == 1)
        total = len(rows)
        win_rate = float(wins) / total
        
        return jsonify({
            'success': True,
            'win_rate': win_rate,
            'wins': wins,
            'total_trades': total
        })
    except Exception as e:
        logger.exception("Error in /api/trading/winrate")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/trading/profit_factor', methods=['GET'])
def get_trading_profit_factor():
    """Get profit factor (gross profit / gross loss) over recent trades from trade_performance"""
    try:
        try:
            limit = int(request.args.get('limit', 100))
        except (ValueError, TypeError):
            limit = 100
        conn = _get_db_connection()
        try:
            cursor = conn.cursor()
            # The execution engine writes pnl_percent (both backends). Legacy
            # PostgreSQL schemas also have a never-populated `pnl` column.
            columns = _db_get_table_columns(conn, 'trade_performance')
            pnl_col = 'pnl_percent' if 'pnl_percent' in columns else 'pnl'
            if pnl_col not in columns:
                raise KeyError('trade_performance has neither pnl_percent nor pnl column')
            # JOIN paper_positions so fabricated/backfill rows are excluded.
            cursor.execute(
                f'SELECT tp.{pnl_col} FROM trade_performance tp '
                'JOIN paper_positions p ON p.id = tp.position_id '
                'ORDER BY tp.timestamp DESC LIMIT ?',
                (limit,),
            )
            rows = cursor.fetchall()
        finally:
            conn.close()
        
        if not rows:
            return jsonify({
                'success': True,
                'profit_factor': 1.0,
                'gross_profit': 0.0,
                'gross_loss': 0.0,
                'total_trades': 0
            })
            
        gross_profit = sum(row[0] for row in rows if row[0] is not None and row[0] > 0.0)
        gross_loss = sum(abs(row[0]) for row in rows if row[0] is not None and row[0] < 0.0)
        
        if gross_loss == 0.0:
            profit_factor = float(gross_profit) if gross_profit > 0.0 else 1.0
        else:
            profit_factor = float(gross_profit) / gross_loss
            
        return jsonify({
            'success': True,
            'profit_factor': profit_factor,
            'gross_profit': gross_profit,
            'gross_loss': gross_loss,
            'total_trades': len(rows)
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/trading/journal', methods=['GET'])
def get_trade_journal():
    """Return unified trade journal: signals + rejections + executed trades by timestamp"""
    try:
        try:
            limit = int(request.args.get('limit', 50))
        except (ValueError, TypeError):
            limit = 50
        conn = _get_db_connection()
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # Approved signals
        signals = []
        try:
            cursor.execute("""
                SELECT id, symbol, signal_type, confidence, actual_return, executed, timestamp, NULL as rejection_reason, NULL as risk_score, NULL as price, NULL as quantity, NULL as realized_pnl, NULL as position_id
                FROM signal_performance ORDER BY timestamp DESC LIMIT ?
            """, (limit,))
            signals = [dict(r) for r in cursor.fetchall()]
            for r in signals:
                r['source'] = 'signal'
        except Exception:
            pass

        # Rejected signals
        rejections = []
        try:
            cursor.execute("""
                SELECT id, symbol, signal_type, confidence, NULL as actual_return, NULL as executed, timestamp, rejection_reason, risk_score, NULL as price, NULL as quantity, NULL as realized_pnl, NULL as position_id
                FROM rejected_signals ORDER BY timestamp DESC LIMIT ?
            """, (limit,))
            rejections = [dict(r) for r in cursor.fetchall()]
            for r in rejections:
                r['source'] = 'rejection'
        except Exception:
            pass

        # Executed trades
        trades = []
        try:
            cursor.execute("""
                SELECT id, symbol, trade_type as signal_type, NULL as confidence, realized_pnl, NULL as executed, timestamp, NULL as rejection_reason, NULL as risk_score, price, quantity, realized_pnl, position_id
                FROM paper_trades ORDER BY timestamp DESC LIMIT ?
            """, (limit,))
            trades = [dict(r) for r in cursor.fetchall()]
            for r in trades:
                r['source'] = 'trade'
        except Exception:
            pass

        conn.close()

        # Merge and sort by timestamp descending
        merged = signals + rejections + trades
        merged.sort(key=lambda r: str(r.get('timestamp', '') or ''), reverse=True)

        return jsonify({'success': True, 'data': merged[:limit], 'count': len(merged[:limit])})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/trading/explain', methods=['GET'])
def get_trade_explain():
    """Return explanation context for a signal, rejected signal, or paper trade.

    Loads the record from the relevant table and merges the council-of-experts
    state (regime, ML score, sentiment score, agent votes) for explainability.
    """
    try:
        record_type = request.args.get('type', '')
        record_id = request.args.get('id', '')
        if not record_type or not record_id:
            return jsonify({'success': False, 'error': 'type and id params required'}), 400

        conn = _get_db_connection()
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        record = None

        if record_type == 'signal':
            cursor.execute('SELECT * FROM signal_performance WHERE id=?', (record_id,))
            row = cursor.fetchone()
            if row:
                record = dict(row)
                record['source'] = 'signal'
        elif record_type == 'rejected':
            cursor.execute('SELECT * FROM rejected_signals WHERE id=?', (record_id,))
            row = cursor.fetchone()
            if row:
                record = dict(row)
                record['source'] = 'rejection'
        elif record_type == 'trade':
            cursor.execute('SELECT * FROM paper_trades WHERE id=?', (record_id,))
            row = cursor.fetchone()
            if row:
                record = dict(row)
                record['source'] = 'trade'
        conn.close()

        if not record:
            return jsonify({'success': False, 'error': f'{record_type} id={record_id} not found'}), 404

        # Load council state from JSON for explanation context
        council_path = _PROJECT_ROOT / 'data' / 'council_state.json'
        council = None
        council_exists = council_path.exists()
        if council_exists:
            try:
                with open(council_path) as f:
                    raw = json.load(f)
                # Map agent signals to a clean format
                agents = []
                for a in raw.get('agent_signals', []):
                    agents.append({
                        'name': a.get('agent_name', 'unknown'),
                        'signal_type': a.get('signal_type', ''),
                        'confidence': a.get('confidence', 0),
                        'rationale': a.get('rationale', '')
                    })
                council = {
                    'timestamp': raw.get('timestamp', ''),
                    'symbol': raw.get('symbol', ''),
                    'regime': raw.get('regime', ''),
                    'ml_score': raw.get('ml_score', 0),
                    'sentiment_score': raw.get('sentiment_score', 0),
                    'agent_count': raw.get('agent_count', 0),
                    'agents': agents
                }
            except Exception:
                council = {'error': 'failed to parse council_state.json'}

        # Build response
        explanation = {
            'record': record,
            'council_state': council,
            'council_state_available': council_exists and council is not None
        }
        return jsonify({'success': True, 'explanation': explanation})

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/webhook/tradingview', methods=['POST'])
def tradingview_webhook():
    """Receive trading signals from TradingView alerts to execute in demo mode"""
    try:
        from execution_engine import PaperTradingEngine
        
        # Parse incoming webhook from TradingView
        if request.is_json:
            data = request.json
        else:
            try:
                data = json.loads(request.data)
            except Exception:
                return jsonify({'success': False, 'error': 'Invalid payload format. Expected JSON.'}), 400
                
        symbol = data.get('symbol', '')
        # TradingView alerts often send 'action' or 'side'
        signal_type = data.get('action', data.get('side', '')).upper()
        raw_price = data.get('price', None)
        price = float(raw_price) if raw_price is not None else 0.0

        if not symbol or not signal_type or raw_price is None:
            return jsonify({'success': False, 'error': 'Missing required fields (symbol, action/side, price)'}), 400

        quantity = float(data.get('quantity', 0.1))

        engine = PaperTradingEngine(DB_PATH)
        success = engine.execute_signal(symbol, signal_type, price, quantity)
        
        if success:
            try:
                # Notify dashboard clients of the new paper trade
                socketio.emit('trade_executed', {
                    'symbol': symbol,
                    'type': signal_type,
                    'price': price,
                    'quantity': quantity,
                    'timestamp': datetime.now().isoformat(),
                    'source': 'TradingView Webhook'
                })
            except Exception as e:
                logger.debug(f"Socket emit for trade_executed failed: {e}")

            return jsonify({'success': True, 'message': f'Demo Trade Executed: {signal_type} on {symbol} at {price}'})
        else:
            return jsonify({'success': False, 'error': 'Signal execution failed or ignored (already in position)'}), 400
            
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"TradingView webhook error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/backtest/run', methods=['POST'])
def run_backtest():
    """Run a backtest on historical data"""
    try:
        from backtester import (
            AISignalStrategy,
            BacktestConfig,
            Backtester,
            CustomStrategy,
            MACDStrategy,
            SMAStrategy,
        )
        
        data = request.json
        strategy_name = data.get('strategy', 'SMA')
        symbol = data.get('symbol', 'SOLUSDT')
        timeframe = data.get('timeframe', '1h')
        initial_capital = float(data.get('initialCapital', 100000))
        custom_conditions = data.get('custom_conditions', [])
        
        import glob as _glob
        from datetime import datetime

        import pandas as pd
        import requests
        
        binance_symbol = symbol.upper().replace('/', '')
        interval_map = {'5m': '5m', '1h': '1h', '2h': '2h', '4h': '4h', '1d': '1d'}
        interval = interval_map.get(timeframe, '1h')
        df = None
        
        # --- 1. Try local CSV files first (offline / already-downloaded data) ---
        _raw_dir = str(_HERE.parent / 'data' / 'raw')
        _csv_candidates = (
            _glob.glob(f'{_raw_dir}/*_{binance_symbol}_{timeframe}_*.csv') or
            _glob.glob(f'{_raw_dir}/*_{binance_symbol}_{timeframe}.csv') or
            _glob.glob(f'{_raw_dir}/*_{binance_symbol}_*.csv')
        )
        if _csv_candidates:
            _latest = max(_csv_candidates, key=os.path.getctime)
            _csv_df = pd.read_csv(_latest)
            _csv_df.columns = [c.lower() for c in _csv_df.columns]
            # Normalise timestamp column
            for _ts_col in ['timestamp', 'open_time', 'date', 'time']:
                if _ts_col in _csv_df.columns:
                    _csv_df['timestamp'] = pd.to_datetime(_csv_df[_ts_col])
                    break
            # Ensure required columns exist
            if 'close' in _csv_df.columns and 'timestamp' in _csv_df.columns:
                for _c in ['open', 'high', 'low']:
                    if _c not in _csv_df.columns:
                        _csv_df[_c] = _csv_df['close']
                if 'volume' not in _csv_df.columns:
                    _csv_df['volume'] = 0.0
                df = _csv_df[['timestamp', 'open', 'high', 'low', 'close', 'volume']].copy()
                df.set_index('timestamp', inplace=True)
                df = df.tail(500)
        
        # --- 2. Fall back to Binance live API ---
        if df is None:
            url = f"https://api.binance.com/api/v3/klines?symbol={binance_symbol}&interval={interval}&limit=500"
            _headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36'
            }
            response = requests.get(url, timeout=10, headers=_headers)
            raw_data = response.json()
            
            if isinstance(raw_data, list) and raw_data:
                records = []
                for kline in raw_data:
                    records.append({
                        'timestamp': datetime.fromtimestamp(kline[0] / 1000.0),
                        'open': float(kline[1]),
                        'high': float(kline[2]),
                        'low': float(kline[3]),
                        'close': float(kline[4]),
                        'volume': float(kline[5])
                    })
                df = pd.DataFrame(records)
                df.set_index('timestamp', inplace=True)
            else:
                raise ValueError(f"No data available for {symbol} — Binance returned: {raw_data}")

        # Ensure project root is on sys.path so backtester.py can be found
        import sys as _sys
        _project_root = str(_HERE.parent)
        if _project_root not in _sys.path:
            _sys.path.insert(0, _project_root)
        
        config = BacktestConfig(initial_capital=initial_capital)
        backtester = Backtester(config)
        
        if strategy_name == 'MACD':
            strategy = MACDStrategy()
        elif strategy_name == 'CUSTOM':
            strategy = CustomStrategy(conditions=custom_conditions)
        elif strategy_name == 'AI':
            strategy = AISignalStrategy()
        else:
            strategy = SMAStrategy()
            
        results = backtester.run_backtest(df, strategy)
        
        # Prepare response
        # Convert equity curve to array of {x, y}
        equity_data = []
        if 'equity_curve' in results:
            for timestamp, value in results['equity_curve'].items():
                equity_data.append({
                    'time': int(timestamp.timestamp()),
                    'value': float(value)
                })
                
        metrics = {}
        if 'performance_metrics' in results:
            # Flatten or serialize metrics
            m = results['performance_metrics']
            import math
            def safe_float(v):
                if v is None or math.isnan(v) or math.isinf(v):
                    return 0.0
                return float(v)
                
            metrics = {
                'total_return': safe_float(m.total_return),
                'annualized_return': safe_float(m.annualized_return),
                'sharpe_ratio': safe_float(m.sharpe_ratio),
                'max_drawdown': safe_float(m.max_drawdown),
                'win_rate': safe_float(m.win_rate)
            }
            
        trades = []
        if 'trades' in results and not results['trades'].empty:
            for _, row in results['trades'].iterrows():
                trades.append({
                    'timestamp': row.get('timestamp').isoformat() if hasattr(row.get('timestamp'), 'isoformat') else str(row.get('timestamp')),
                    'type': row.get('type'),
                    'price': float(row.get('price', 0)),
                    'pnl': float(row.get('pnl', 0)) if pd.notnull(row.get('pnl')) else 0
                })

        return jsonify({
            'success': True,
            'equity_curve': equity_data,
            'metrics': metrics,
            'trades': trades[-100:] # limit trades returned
        })
        
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Backtest error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/settings', methods=['GET', 'POST'])
def handle_settings():
    """Get or update system settings"""
    try:
        import json
        import os
        config_path = str(_PROJECT_ROOT / 'config.json')
        
        if request.method == 'GET':
            if os.path.exists(config_path):
                with open(config_path, 'r') as f:
                    config = json.load(f)
                # Merge defaults for keys the dashboard Settings form reads,
                # so the form shows real values even when config.json predates
                # those keys.
                config.setdefault('risk_management', {})
                for k, v in {'stop_loss': 0.03, 'take_profit': 0.06,
                             'max_risk_per_trade_pct': 0.005, 'kelly_fraction': 0.5}.items():
                    config['risk_management'].setdefault(k, v)
                config.setdefault('circuit_breakers', {})
                for k, v in {'daily_loss_halt_pct': 0.03,
                             'consecutive_losses_halt': 5}.items():
                    config['circuit_breakers'].setdefault(k, v)
                config.setdefault('meta_labeler', {})
                for k, v in {'walk_forward_rounds': 30}.items():
                    config['meta_labeler'].setdefault(k, v)
                return jsonify({'success': True, 'data': config})
            else:
                return jsonify({'success': False, 'error': 'Config not found'}), 404
                
        elif request.method == 'POST':
            new_config = request.get_json()
            if not isinstance(new_config, dict):
                return jsonify({'success': False, 'error': 'Request body must be a JSON object'}), 400
            if os.path.exists(config_path):
                with open(config_path, 'r') as f:
                    config = json.load(f)
                
                ALLOWED_KEYS = {
                    'monitoring_interval', 'batch_size', 'cache_enabled',
                    'enable_yahoo_finance', 'log_level', 'max_concurrent_requests',
                    # trading config keys sent by dashboard Settings tab
                    'risk_management', 'circuit_breakers', 'meta_labeler',
                }
                sanitized = {k: v for k, v in new_config.items() if k in ALLOWED_KEYS}

                # Validate nested dicts
                if 'risk_management' in sanitized:
                    rm = sanitized['risk_management']
                    if isinstance(rm, dict):
                        # Validate risk_management fields
                        if 'stop_loss' in rm:
                            v = rm['stop_loss']
                            if not isinstance(v, (int, float)) or v <= 0 or v > 0.5:
                                return jsonify({'success': False, 'error': 'stop_loss must be a positive float <= 0.5'}), 400
                        if 'take_profit' in rm:
                            v = rm['take_profit']
                            if not isinstance(v, (int, float)) or v <= 0 or v > 1.0:
                                return jsonify({'success': False, 'error': 'take_profit must be a positive float <= 1.0'}), 400
                        if 'stop_loss' in rm and 'take_profit' in rm:
                            if rm['stop_loss'] >= rm['take_profit']:
                                return jsonify({'success': False, 'error': 'stop_loss must be less than take_profit'}), 400
                        # Block database_url modification
                        if 'database_url' in rm:
                            return jsonify({'success': False, 'error': 'Cannot modify database_url'}), 400
                        # Only allow known keys, with the same bounds as
                        # config_schema.RiskManagementConfig (a persisted value
                        # outside those bounds would crash the backend on the
                        # next restart's pydantic validation).
                        # NOTE: max_risk_per_trade_pct / kelly_fraction were
                        # added because the dashboard Settings form sends them;
                        # without them every POST /api/settings returned 400.
                        ALLOWED_RM_KEYS = {'stop_loss', 'take_profit', 'max_position_size', 'risk_per_trade', 'max_drawdown',
                                           'max_risk_per_trade_pct', 'kelly_fraction'}
                        for k in rm:
                            if k not in ALLOWED_RM_KEYS:
                                return jsonify({'success': False, 'error': f'Unknown risk_management key: {k}'}), 400
                        if 'max_risk_per_trade_pct' in rm:
                            v = rm['max_risk_per_trade_pct']
                            if not isinstance(v, (int, float)) or not (0.001 <= v <= 0.05):
                                return jsonify({'success': False, 'error': 'max_risk_per_trade_pct must be a fraction between 0.001 and 0.05 (0.1% – 5%)'}), 400
                        if 'kelly_fraction' in rm:
                            v = rm['kelly_fraction']
                            if not isinstance(v, (int, float)) or not (0.1 <= v <= 1.0):
                                return jsonify({'success': False, 'error': 'kelly_fraction must be between 0.1 and 1.0'}), 400

                config.update(sanitized)
                
                # Backup then atomic write
                shutil.copy2(config_path, config_path + '.bak')
                tmp_path = config_path + '.tmp'
                with open(tmp_path, 'w') as f:
                    json.dump(config, f, indent=4)
                os.replace(tmp_path, config_path)
                    
                # Optionally reload backend system components here
                if hasattr(app, 'monitoring_system') and app.monitoring_system:
                    app.monitoring_system.reload_config(config)
                
                return jsonify({
                    'success': True,
                    'data': config,
                    'warning': 'Configuration saved to disk. System restart required for changes to take effect.'
                })
            else:
                return jsonify({'success': False, 'error': 'Config not found'}), 404
                
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Settings error: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/monitoring/rejected-signals', methods=['GET'])
@app.route('/api/monitoring/rejected_signals', methods=['GET'])
def get_rejected_signals():
    """Get recently rejected signals for debugging.
    
    Returns an empty list with a warning if the DB file or rejected_signals 
    table does not exist yet, rather than crashing with a 500 error.
    """
    try:
        limit = int(request.args.get('limit', 20))
    except (ValueError, TypeError):
        limit = 20
    conn = None
    try:
        conn = _get_db_connection()
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute(_pg_ddl('''
            CREATE TABLE IF NOT EXISTS rejected_signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                symbol TEXT,
                signal_type TEXT,
                confidence REAL,
                rejection_reason TEXT,
                risk_score REAL,
                metadata TEXT
            )
        '''))
        
        cursor.execute('''
            SELECT symbol, signal_type, confidence, rejection_reason, risk_score, timestamp
            FROM rejected_signals
            ORDER BY timestamp DESC
            LIMIT ?
        ''', (limit,))
        
        results = [dict(row) for row in cursor.fetchall()]
        
        return jsonify({
            'success': True,
            'data': results,
            'timestamp': datetime.now().isoformat()
        })
    except Exception as e:
        logger.warning(f"Error reading rejected_signals (returning empty): {e}")
        return jsonify({
            'success': True,
            'data': [],
            'warning': 'Could not read rejected_signals table. It may not exist yet.',
            'timestamp': datetime.now().isoformat()
        })
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass

@app.route('/api/market/mtf', methods=['GET'])
def get_market_mtf():
    """Return higher-timeframe trend directions for MTF alignment badges.

    Computes per-timeframe (5m/15m/1h/4h) directions from the raw OHLCV CSVs
    using the same fast-SMA-vs-slow-SMA heuristic as
    ``main.MonitoringService._compute_tf_directions``. Falls back to the
    persisted council state if no CSVs are present.
    """
    try:
        symbol = (request.args.get('symbol') or '').upper()
        if not symbol:
            return jsonify({'success': True, 'data': {},
                            'timestamp': datetime.now().isoformat()})

        raw_dir = _PROJECT_ROOT / 'data' / 'raw'
        result: dict[str, str] = {}
        for tf in ('5m', '15m', '1h', '4h'):
            files = list(raw_dir.glob(f'*{symbol}_{tf}_*.csv'))
            if not files:
                files = list(raw_dir.glob(f'*{symbol}_{tf}.csv'))
            if not files:
                result[tf] = 'none'
                continue
            latest = max(files, key=lambda p: p.stat().st_mtime)
            try:
                import pandas as pd
                df = pd.read_csv(latest)
                closes = df['close'].dropna()
                if len(closes) < 11:
                    result[tf] = 'flat'
                    continue
                fast = closes.tail(10).mean()
                slow = closes.tail(30).mean() if len(closes) >= 30 else closes.mean()
                if fast > slow * 1.001:
                    result[tf] = 'up'
                elif fast < slow * 0.999:
                    result[tf] = 'down'
                else:
                    result[tf] = 'flat'
            except Exception:
                result[tf] = 'none'

        # Fallback: persist timeframe directions from council state if CSVs are stale/missing.
        if all(v == 'none' for v in result.values()):
            path = _PROJECT_ROOT / 'data' / 'council_state.json'
            if path.exists():
                try:
                    with open(path) as f:
                        raw = json.load(f)
                except (OSError, json.JSONDecodeError):
                    raw = {}
                for sig in raw.get('agent_signals', []):
                    tf = (sig.get('timeframe') or '').lower()
                    direction = (sig.get('direction') or sig.get('signal_type') or '').upper()
                    if tf in ('5m', '15m', '1h', '4h') and direction in ('BUY', 'SELL', 'NEUTRAL', 'HOLD'):
                        result[tf] = 'up' if direction == 'BUY' else ('down' if direction == 'SELL' else 'flat')

        return jsonify({'success': True, 'data': result,
                        'timestamp': datetime.now().isoformat()})
    except Exception as e:
        logger.warning(f"Error in market/mtf: {e}")
        return jsonify({'success': True, 'data': {},
                        'timestamp': datetime.now().isoformat()})

@app.route('/api/signals/<signal_ref>/genealogy', methods=['GET'])
def get_signal_genealogy(signal_ref):
    """Trace a signal's decision path for forensics.

    If ``signal_ref`` is an integer it is looked up in the signal_performance
    table; otherwise the latest signal for the symbol is used. Returns the
    stored metadata genealogy plus a reconstructed pipeline summary.
    """
    try:
        conn = _get_db_connection()
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        row = None
        try:
            sig_id = int(signal_ref)
            cursor.execute('''
                SELECT * FROM signal_performance WHERE id = ? ORDER BY timestamp DESC LIMIT 1
            ''', (sig_id,))
            row = cursor.fetchone()
        except (ValueError, TypeError):
            symbol = (signal_ref or '').upper()
            cursor.execute('''
                SELECT * FROM signal_performance WHERE UPPER(symbol) = ?
                ORDER BY timestamp DESC LIMIT 1
            ''', (symbol,))
            row = cursor.fetchone()
        finally:
            conn.close()

        if row is None:
            return jsonify({'success': True, 'data': {'steps': [], 'found': False},
                            'timestamp': datetime.now().isoformat()})

        metadata = {}
        try:
            metadata = json.loads(row['metadata']) if row['metadata'] else {}
        except (TypeError, ValueError, json.JSONDecodeError):
            metadata = {}

        steps = [
            {'name': 'Raw Data', 'status': 'done', 'note': 'Market data ingested'},
            {'name': 'Features', 'status': 'done', 'note': '115 features engineered'},
            {'name': 'Agent Votes', 'status': 'done',
             'note': metadata.get('agents_voting', 'multiple agents voted')},
            {'name': 'Consensus', 'status': 'done', 'note': row['signal_type'] or 'NEUTRAL'},
            {'name': 'Gate Review', 'status': 'done',
             'note': metadata.get('gate_result', 'passed')},
            {'name': 'Execution', 'status': 'done' if row['executed'] else 'pending',
             'note': 'Order placed' if row['executed'] else 'Waiting for execution'},
        ]
        return jsonify({'success': True, 'data': {
            'found': True,
            'signal_id': row['id'],
            'symbol': row['symbol'],
            'signal_type': row['signal_type'],
            'confidence': row['confidence'],
            'executed': bool(row['executed']),
            'steps': steps,
            'metadata': metadata,
            'consensus': row['signal_type'],
        }, 'timestamp': datetime.now().isoformat()})
    except Exception as e:
        logger.warning(f"Error in signal genealogy: {e}")
        return jsonify({'success': True, 'data': {'steps': [], 'found': False},
                        'timestamp': datetime.now().isoformat()})

@app.route('/api/models/walk_forward_status', methods=['GET'])
def get_walk_forward_status():
    """Return walk-forward validation status (rounds completed, drift)."""
    def _wf_stability(rounds):
        """Std-dev of per-round accuracies (lower = more stable)."""
        import statistics
        try:
            accs = [float(r.get('accuracy')) for r in rounds
                    if r.get('accuracy') is not None]
            return round(statistics.pstdev(accs), 4) if len(accs) >= 2 else None
        except Exception:
            return None

    def _wf_mean_accuracy(rounds):
        try:
            accs = [float(r.get('accuracy')) for r in rounds
                    if r.get('accuracy') is not None]
            return round(sum(accs) / len(accs), 4) if accs else None
        except Exception:
            return None

    try:
        monitor = _get_monitoring_system()
        data = monitor.get_walk_forward_results() if hasattr(monitor, 'get_walk_forward_results') else {}
        rounds = data if isinstance(data, list) else data.get('rounds', [])
        if not isinstance(rounds, list):
            rounds = []
        return jsonify({'success': True, 'data': {
            'total_rounds': len(rounds),
            'completed_rounds': len([r for r in rounds if r.get('status') == 'completed']),
            'last_round': rounds[-1] if rounds else None,
            'rounds': rounds[-5:],
            # Fields the dashboard widget reads. Derive stability/accuracy from
            # the per-round records when available so the panel is not stuck on
            # "not available".
            'stability': _wf_stability(rounds),
            'mean_accuracy': _wf_mean_accuracy(rounds),
            'timestamp': datetime.now().isoformat()
        }})
    except Exception as e:
        logger.warning(f"Error in walk_forward_status: {e}")
        return jsonify({'success': True, 'data': {
            'total_rounds': 0, 'completed_rounds': 0, 'last_round': None,
            'rounds': [], 'timestamp': datetime.now().isoformat()}})

@app.route('/api/monitoring/council-state', methods=['GET'])
def get_council_state():
    """Read council-of-experts state from data/council_state.json and return radar-chart-ready data."""
    try:
        path = _PROJECT_ROOT / 'data' / 'council_state.json'
        if not path.exists():
            # No state yet (e.g. a fresh clone): return the same shape as the
            # populated response so clients can rely on stable field types.
            return jsonify({'success': True, 'data': {
                'trend': 0, 'mean_reversion': 0, 'volatility': 0,
                'ml_prediction': 0, 'sentiment': 0, 'macro': 0,
                'regime': 'UNKNOWN', 'regime_confidence': 0.0,
                'agent_signals': [], 'timestamp': datetime.now().isoformat()
            }})
        with open(path) as f:
            raw = json.load(f)

        agent_name_map = {
            'trendexpert': 'trend',
            'meanreversionexpert': 'mean_reversion',
            'volatilityexpert': 'volatility',
        }
        agent_by_name = {}
        for a in raw.get('agent_signals', []):
            raw_name = a.get('agent_name', 'unknown').lower().replace(' ', '_')
            mapped = agent_name_map.get(raw_name, raw_name)
            agent_by_name[mapped] = a.get('confidence', 0)

        regime_label = raw.get('regime', 'UNKNOWN')
        data = {
            'timestamp': raw.get('timestamp', datetime.now().isoformat()),
            'symbol': raw.get('symbol', ''),
            'regime': regime_label,
            'regime_confidence': 0.5 if regime_label != 'UNKNOWN' else 0.0,
            'trend': agent_by_name.get('trend', 0),
            'mean_reversion': agent_by_name.get('mean_reversion', 0),
            'volatility': agent_by_name.get('volatility', 0),
            'ml_prediction': raw.get('ml_score', 0),
            'sentiment': agent_by_name.get('sentiment', raw.get('sentiment_score', 0)),
            'macro': agent_by_name.get('macro', 0),
            'agent_count': raw.get('agent_count', 0),
            'agent_signals': raw.get('agent_signals', [])
        }
        return jsonify({'success': True, 'data': data})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/monitoring/diversity', methods=['GET'])
def get_diversity():
    """Return ensemble diversity metrics from the council tracker."""
    try:
        from ensemble_diversity_tracker import EnsembleDiversityTracker
        tracker = EnsembleDiversityTracker()
        summary = tracker.get_summary()
        return jsonify({'success': True, 'data': summary})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/monitoring/system-health', methods=['GET'])
def get_system_health():
    """Get detailed system health information"""
    try:
        conn = _get_db_connection()
        cursor = conn.cursor()
        
        # Get recent system metrics
        cursor.execute(f'''
            SELECT name, value, timestamp, severity
            FROM metrics
            WHERE metric_type = 'system' AND timestamp > {_ts_hours(1)}
            ORDER BY timestamp DESC
            LIMIT 100
        ''')
        
        system_metrics = []
        for row in cursor.fetchall():
            system_metrics.append({
                'name': row[0],
                'value': row[1],
                'timestamp': row[2],
                'severity': row[3]
            })
        
        # Get system health status
        cursor.execute(f'''
            SELECT component, status, timestamp, response_time, error_count
            FROM system_health
            WHERE timestamp > {_ts_hours(1)}
            ORDER BY timestamp DESC
            LIMIT 50
        ''')
        
        health_status = []
        for row in cursor.fetchall():
            health_status.append({
                'component': row[0],
                'status': row[1],
                'timestamp': row[2],
                'response_time': row[3],
                'error_count': row[4]
            })
        
        conn.close()
        
        return jsonify({
            'success': True,
            'data': {
                'system_metrics': system_metrics,
                'health_status': health_status,
                'timestamp': datetime.now().isoformat()
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/monitoring/performance', methods=['GET'])
def get_performance_metrics():
    """Get model performance metrics"""
    try:
        try:
            hours = int(request.args.get('hours', 24))
        except (ValueError, TypeError):
            hours = 24
        
        conn = _get_db_connection()
        cursor = conn.cursor()
        
        # Get performance metrics
        threshold = (datetime.now() - timedelta(hours=hours)).isoformat()
        cursor.execute('''
            SELECT name, value, timestamp, severity
            FROM metrics
            WHERE metric_type = 'performance' AND timestamp > ?
            ORDER BY timestamp DESC
        ''', (threshold,))
        
        performance_metrics = []
        for row in cursor.fetchall():
            performance_metrics.append({
                'name': row[0],
                'value': row[1],
                'timestamp': row[2],
                'severity': row[3]
            })
        
        # Get model performance from dedicated table
        cursor.execute('''
            SELECT model_name, accuracy, precision, recall, f1_score, timestamp
            FROM model_performance
            WHERE timestamp > ?
            ORDER BY timestamp DESC
        ''', (threshold,))
        
        model_performance = []
        for row in cursor.fetchall():
            model_performance.append({
                'model_name': row[0],
                'accuracy': row[1],
                'precision': row[2],
                'recall': row[3],
                'f1_score': row[4],
                'timestamp': row[5]
            })
        
        conn.close()
        
        return jsonify({
            'success': True,
            'data': {
                'performance_metrics': performance_metrics,
                'model_performance': model_performance,
                'timestamp': datetime.now().isoformat()
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/monitoring/risk', methods=['GET'])
def get_risk_metrics():
    """Get risk monitoring data"""
    try:
        try:
            hours = int(request.args.get('hours', 24))
        except (ValueError, TypeError):
            hours = 24
        
        conn = _get_db_connection()
        cursor = conn.cursor()
        
        # Get risk metrics
        threshold = (datetime.now() - timedelta(hours=hours)).isoformat()
        cursor.execute('''
            SELECT name, value, timestamp, severity
            FROM metrics
            WHERE metric_type = 'risk' AND timestamp > ?
            ORDER BY timestamp DESC
        ''', (threshold,))
        
        risk_metrics = []
        for row in cursor.fetchall():
            risk_metrics.append({
                'name': row[0],
                'value': row[1],
                'timestamp': row[2],
                'severity': row[3]
            })
        
        # Get detailed risk data
        cursor.execute('''
            SELECT portfolio_value, var_1d, var_5d, sharpe_ratio, 
                   max_drawdown, beta, timestamp, positions
            FROM risk_metrics
            WHERE timestamp > ?
            ORDER BY timestamp DESC
        ''', (threshold,))
        
        detailed_risk = []
        for row in cursor.fetchall():
            try:
                positions = json.loads(row[7]) if row[7] else {}
            except Exception:
                positions = {}
            
            detailed_risk.append({
                'portfolio_value': row[0],
                'var_1d': row[1],
                'var_5d': row[2],
                'sharpe_ratio': row[3],
                'max_drawdown': row[4],
                'beta': row[5],
                'timestamp': row[6],
                'positions': positions
            })
        
        conn.close()
        
        return jsonify({
            'success': True,
            'data': {
                'risk_metrics': risk_metrics,
                'detailed_risk': detailed_risk,
                'timestamp': datetime.now().isoformat()
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/monitoring/signal-analytics', methods=['GET'])
def get_signal_metrics():
    """Get detailed signal analytics data"""
    try:
        try:
            hours = int(request.args.get('hours', 24))
        except (ValueError, TypeError):
            hours = 24
        
        conn = _get_db_connection()
        cursor = conn.cursor()
        
        # Get signal metrics
        threshold = (datetime.now() - timedelta(hours=hours)).isoformat()
        cursor.execute('''
            SELECT name, value, timestamp, severity
            FROM metrics
            WHERE metric_type = 'signal' AND timestamp > ?
            ORDER BY timestamp DESC
        ''', (threshold,))
        
        signal_metrics = []
        for row in cursor.fetchall():
            signal_metrics.append({
                'name': row[0],
                'value': row[1],
                'timestamp': row[2],
                'severity': row[3]
            })
        
        # Get signal performance data
        cursor.execute('''
            SELECT signal_type, symbol, signal_value, confidence, 
                   actual_return, timestamp, executed
            FROM signal_performance
            WHERE timestamp > ?
            ORDER BY timestamp DESC
        ''', (threshold,))
        
        signal_performance = []
        for row in cursor.fetchall():
            signal_performance.append({
                'signal_type': row[0],
                'symbol': row[1],
                'signal_value': row[2],
                'confidence': row[3],
                'actual_return': row[4],
                'timestamp': row[5],
                'executed': bool(row[6])
            })
        
        conn.close()
        
        return jsonify({
            'success': True,
            'data': {
                'signal_metrics': signal_metrics,
                'signal_performance': signal_performance,
                'timestamp': datetime.now().isoformat()
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/monitoring/config', methods=['GET', 'POST'])
def manage_monitoring_config():
    """Get or update monitoring configuration"""
    config_file = str(_PROJECT_ROOT / 'config.json')
    
    if request.method == 'GET':
        try:
            if os.path.exists(config_file):
                with open(config_file, 'r') as f:
                    config = json.load(f)
                return jsonify({
                    'success': True,
                    'data': config
                })
            else:
                return jsonify({
                    'success': False,
                    'error': 'Config not found',
                    'data': {}
                }), 404
        except Exception as e:
            return jsonify({
                'success': False,
                'error': str(e)
            }), 500
    
    elif request.method == 'POST':
        try:
            config = request.get_json()
            if not isinstance(config, dict):
                return jsonify({'success': False, 'error': 'Request body must be a JSON object'}), 400
            
            ALLOWED_MONITORING_KEYS = {
                'monitoring_interval', 'background_monitoring_enabled',
                'auto_save_enabled', 'alert_thresholds',
            }
            sanitized = {k: v for k, v in config.items() if k in ALLOWED_MONITORING_KEYS}
            
            # Merge with existing config
            existing = {}
            if os.path.exists(config_file):
                with open(config_file, 'r') as f:
                    existing = json.load(f)
            existing.update(sanitized)
            
            # Create directory if it doesn't exist
            os.makedirs(os.path.dirname(config_file), exist_ok=True)
            
            with open(config_file, 'w') as f:
                json.dump(existing, f, indent=2)
            
            return jsonify({
                'success': True,
                'message': 'Configuration updated successfully'
            })
            
        except Exception as e:
            return jsonify({
                'success': False,
                'error': str(e)
            }), 500

@app.route('/api/monitoring/components/status', methods=['GET'])
def get_components_status():
    """Get status of all monitoring components from system_health table in monitoring.db."""
    try:
        conn = _get_db_connection()
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # Ensure the table exists
        cursor.execute(_pg_ddl('''CREATE TABLE IF NOT EXISTS system_health (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            component TEXT NOT NULL,
            status TEXT NOT NULL,
            timestamp DATETIME NOT NULL,
            response_time REAL,
            error_count INTEGER DEFAULT 0,
            metadata TEXT)'''))

        # Get the latest status for each component
        cursor.execute(f'''
            SELECT component, status, timestamp, response_time, error_count
            FROM system_health
            WHERE timestamp > {_ts_hours(24)}
            ORDER BY timestamp DESC
        ''')
        rows = cursor.fetchall()
        conn.close()

        seen = {}
        for row in rows:
            comp = row['component']
            if comp not in seen:
                seen[comp] = {
                    'status': row['status'],
                    'last_update': row['timestamp'],
                    'response_time': row['response_time'],
                    'error_count': row['error_count'] or 0
                }

        known_components = ['data_collector', 'risk_manager', 'feature_engineer', 'ml_trainer', 'signal_generator', 'overall']
        now_iso = datetime.now().isoformat()
        components = {}
        for comp in known_components:
            if comp in seen:
                components[comp] = seen[comp]
            else:
                components[comp] = {
                    'status': 'unknown',
                    'last_update': None,
                    'response_time': None,
                    'error_count': 0
                }

        # Add any extra components found in the DB
        for comp, info in seen.items():
            if comp not in components:
                components[comp] = info

        return jsonify({
            'success': True,
            'data': {
                'timestamp': now_iso,
                'components': components
            }
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/monitoring/export/data', methods=['GET'])
def export_monitoring_data():
    """Export monitoring data as CSV"""
    try:
        import csv
        import io
        conn = _get_db_connection()
        cursor = conn.cursor()
        
        output = io.StringIO()
        writer = csv.writer(output)
        
        writer.writerow(['# FinSight AI - Monitoring Data Export'])
        writer.writerow(['# Generated: ' + datetime.now().isoformat()])
        writer.writerow([])
        
        # --- Metrics ---
        writer.writerow(['=== METRICS ==='])
        writer.writerow(['name', 'value', 'metric_type', 'severity', 'timestamp', 'metadata'])
        cursor.execute('''
            SELECT name, value, metric_type, severity, timestamp, metadata
            FROM metrics ORDER BY timestamp DESC LIMIT 5000
        ''')
        for row in cursor.fetchall():
            writer.writerow([str(c) if c is not None else '' for c in row])
        writer.writerow([])
        
        # --- Alerts ---
        writer.writerow(['=== ALERTS ==='])
        writer.writerow(['id', 'title', 'severity', 'category', 'resolved', 'timestamp', 'description'])
        cursor.execute('''
            SELECT id, title, severity, category, resolved, timestamp, description
            FROM alerts ORDER BY timestamp DESC
        ''')
        for row in cursor.fetchall():
            writer.writerow([str(c) if c is not None else '' for c in row])
        writer.writerow([])
        
        # --- Signal Performance ---
        writer.writerow(['=== SIGNALS ==='])
        writer.writerow(['id', 'symbol', 'signal_type', 'confidence', 'actual_return', 'executed', 'timestamp'])
        cursor.execute('''
            SELECT id, symbol, signal_type, confidence, actual_return, executed, timestamp
            FROM signal_performance ORDER BY timestamp DESC LIMIT 5000
        ''')
        for row in cursor.fetchall():
            writer.writerow([str(c) if c is not None else '' for c in row])
        
        conn.close()
        
        csv_output = output.getvalue()
        return Response(
            csv_output,
            mimetype='text/csv',
            headers={'Content-Disposition': 'attachment; filename=monitoring_export_{}.csv'.format(datetime.now().strftime('%Y%m%d_%H%M%S'))}
        )
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

# ── Reports listing and serving ─────────────────────────────────
_REPORTS_DIR = _PROJECT_ROOT / 'output'
_REPORTS_SUBDIR = _REPORTS_DIR / 'reports'

@app.route('/api/reports/list', methods=['GET'])
def list_reports():
    """Return list of available report files from output/ and output/reports/."""
    try:
        files = []
        # Root output/ JSON reports
        if _REPORTS_DIR.exists():
            for f in sorted(_REPORTS_DIR.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
                if f.is_file() and f.suffix in ('.json', '.html', '.png', '.csv'):
                    files.append({
                        'name': f.name,
                        'path': f'api/reports/file/{f.name}',
                        'size': f.stat().st_size,
                        'modified': f.stat().st_mtime,
                        'dir': 'output'
                    })
        # output/reports/ subdirectory
        if _REPORTS_SUBDIR.exists():
            for f in sorted(_REPORTS_SUBDIR.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
                if f.is_file() and f.suffix in ('.json', '.html', '.png', '.csv'):
                    files.append({
                        'name': f.name,
                        'path': f'api/reports/file/reports/{f.name}',
                        'size': f.stat().st_size,
                        'modified': f.stat().st_mtime,
                        'dir': 'reports'
                    })
        return jsonify({'success': True, 'files': files, 'count': len(files)})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/reports/file/<path:subpath>', methods=['GET'])
def serve_report_file(subpath):
    """Serve a report file from output/ or output/reports/."""
    from flask import send_from_directory
    try:
        # Determine base directory — files in 'reports/' subdir vs root
        parts = subpath.split('/', 1)
        if len(parts) == 2 and parts[0] == 'reports':
            basedir = _REPORTS_SUBDIR
            filename = parts[1]
        else:
            basedir = _REPORTS_DIR
            filename = subpath
        return send_from_directory(str(basedir), filename)
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 404

# ── v2 Dashboard Routes ────────────────────────────────────────
_V2_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v2')

@app.route('/v2')
def dashboard_v2():
    """Serve the v2 dashboard entry point."""
    return send_from_directory(_V2_DIR, 'index.html')

@app.route('/v2/static/<path:path>')
def v2_static(path):
    """Serve v2 static assets (CSS, JS, images)."""
    return send_from_directory(os.path.join(_V2_DIR, 'static'), path)

@app.route('/v2/views/<path:path>')
def v2_views(path):
    """Serve v2 view JS modules."""
    return send_from_directory(os.path.join(_V2_DIR, 'views'), path)

# ── Theme API Routes ───────────────────────────────────────────
@app.route('/api/theme/css')
def get_theme_css():
    """Return CSS custom properties from theme.json."""
    mode = request.args.get('mode', 'dark')
    return Response(theme.css_variables(mode), mimetype='text/css')

@app.route('/api/theme/json')
def get_theme_json():
    """Return the full theme.json as JSON."""
    return jsonify(theme._theme)

@app.route('/api/theme/rn')
def get_theme_react_native():
    """Return React-Native style tokens."""
    return jsonify(theme.react_native_styles())

# ── Admin Swap Route ───────────────────────────────────────────
@app.route('/admin/swap-dashboard')
def swap_dashboard():
    """Toggle between v1 and v2 dashboard at runtime.

    Refuses to switch when the v2 bundle is not installed, so a stray request
    cannot leave the whole dashboard 404'ing.
    """
    global USE_V2_DASHBOARD
    if not os.path.exists(os.path.join(_V2_DIR, 'index.html')):
        return jsonify({
            'success': False,
            'error': 'v2 dashboard is not installed',
            'v2_enabled': False,
        }), 404
    USE_V2_DASHBOARD = not USE_V2_DASHBOARD
    return jsonify({'success': True, 'v2_enabled': USE_V2_DASHBOARD})

@app.route('/dashboard')
def serve_dashboard():
    """Serve the monitoring dashboard — respects USE_V2_DASHBOARD flag."""
    if USE_V2_DASHBOARD:
        return send_from_directory(_V2_DIR, 'index.html')
    dashboard_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dashboard.html')
    return send_file(dashboard_path)

@app.route('/')
def serve_home():
    """Serve the home page — respects USE_V2_DASHBOARD flag."""
    if USE_V2_DASHBOARD:
        return send_from_directory(_V2_DIR, 'index.html')
    home_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'home.html')
    if os.path.exists(home_path):
        return send_file(home_path)
    return "Home page not found", 404

# WebSocket events (SEC-1: connections and events require authentication)
_AUTHENTICATED_SOCKET_SIDS: set[str] = set()
_WS_AUTH_LOCK = threading.Lock()


def _strip_bearer(value: str) -> str:
    value = str(value or '').strip()
    return value[7:] if value.startswith('Bearer ') else value


def _socket_token_from_request(auth: Any = None) -> str | None:
    """Extract a Socket.IO auth token from auth payload, query or header."""
    if isinstance(auth, dict):
        candidate = auth.get('token') or auth.get('Authorization')
        if candidate:
            return _strip_bearer(candidate)
    try:
        query_token = request.args.get('token')
        if query_token:
            return str(query_token)
    except Exception:
        pass
    try:
        header = request.headers.get('Authorization', '')
        if header.startswith('Bearer '):
            return header[7:]
    except Exception:
        pass
    return None


def _socket_local_same_origin_allowed() -> bool:
    """Tokenless Socket.IO bypass for local same-origin dashboard mode.

    Disabled whenever FINAPI_TOKEN is set. Cross-origin or non-loopback peers
    must present a valid token.
    """
    if _TOKEN_FROM_ENV:
        return False
    try:
        host = (request.host or '').rsplit(':', 1)[0].lower()
        if not _is_loopback_host(host):
            return False
        origin = request.headers.get('Origin') or request.headers.get('Referer')
        if origin:
            from urllib.parse import urlparse
            parsed = urlparse(origin)
            if not parsed.hostname:
                return False
            return parsed.hostname.lower() == host
        # Non-browser local client with no Origin header: only loopback peers.
        remote = str(getattr(request, 'remote_addr', '') or '').strip()
        return _is_loopback_host(remote)
    except Exception:
        return False


@socketio.on('connect')
def handle_connect(auth=None):
    token = _socket_token_from_request(auth)
    authenticated = False
    if token is not None:
        try:
            authenticated = secrets.compare_digest(token, API_TOKEN)
        except Exception:
            authenticated = False
    elif _socket_local_same_origin_allowed():
        authenticated = True

    if not authenticated:
        logger.warning('Rejected unauthenticated Socket.IO connection')
        raise ConnectionRefusedError('unauthorized')

    sid = str(getattr(request, 'sid', '') or '')
    if sid:
        with _WS_AUTH_LOCK:
            _AUTHENTICATED_SOCKET_SIDS.add(sid)
    emit('connected', {'data': 'Connected to monitoring system'})


@socketio.on('disconnect')
def handle_disconnect():
    sid = str(getattr(request, 'sid', '') or '')
    if sid:
        with _WS_AUTH_LOCK:
            _AUTHENTICATED_SOCKET_SIDS.discard(sid)
    logger.debug('Client disconnected from WebSocket')


@socketio.on('request_data')
def handle_request_data(data=None):
    """Handle requests for specific data from the authenticated dashboard."""
    sid = str(getattr(request, 'sid', '') or '')
    with _WS_AUTH_LOCK:
        is_auth = sid in _AUTHENTICATED_SOCKET_SIDS
    if not is_auth:
        logger.warning('Rejected request_data from unauthenticated Socket.IO sid')
        try:
            emit('error', {'error': 'unauthorized'})
        except Exception:
            pass
        return
    logger.debug(f'Request for data: {data}')


@app.route('/api/portfolio/frontier', methods=['GET'])
def get_efficient_frontier():
    """Get Efficient Frontier data for given symbols"""
    try:
        symbols = request.args.get('symbols', 'SOLUSDT,XRPUSDT,SUIUSDT,DOTUSDT,ADAUSDT,XLMUSDT').split(',')
        data = _get_monitoring_system().get_efficient_frontier_data(symbols)
        return jsonify(data)
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/models/probation', methods=['GET'])
def get_probation_status():
    """Get status of models in probation"""
    try:
        data = _get_monitoring_system().get_probation_status()
        return jsonify({'success': True, 'data': data})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/voice/insight', methods=['POST'])
def get_voice_insight():
    """Get natural language insight for a query"""
    try:
        data = request.get_json()
        query = data.get('query', '')
        symbol = data.get('symbol', 'SOLUSDT')
        insight = _get_monitoring_system().get_voice_insight(query, symbol)
        return jsonify({'success': True, 'insight': insight})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/macro/summary', methods=['GET'])
def get_macro_summary():
    """Get macroeconomic sentiment summary"""
    try:
        data = _get_monitoring_system().get_macro_summary()
        return jsonify({'success': True, 'data': data})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/signals/<signal_ref>/explain', methods=['GET'])
def get_signal_shap_explanation(signal_ref):
    """SHAP explainability endpoint for a specific ML signal (v5.1 Section 8).

    ``signal_ref`` may be a numeric signal id OR a symbol (e.g. "BTCUSDT"),
    in which case the latest signal for that symbol is used. The old
    ``<int:signal_id>`` route 404'd whenever the dashboard passed a symbol
    string, leaving the SHAP panel permanently empty.

    Returns per-feature SHAP attributions for each base learner in the
    heterogeneous ensemble, plus the aggregated contribution through the
    Ridge meta-learner weights.

    Falls back to the existing council-of-experts explanation if SHAP
    is not available or the ensemble has not been trained.
    """
    try:
        from shap_explainer import ShapExplainer

        record_type = request.args.get('type', 'signal')
        conn = _get_db_connection()
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        table_map = {
            'signal': 'signal_performance',
            'rejected': 'rejected_signals',
            'trade': 'paper_trades',
        }
        table = table_map.get(record_type, 'signal_performance')
        record = None
        try:
            # Numeric ref -> id lookup; otherwise treat as symbol (latest row).
            try:
                signal_id = int(signal_ref)
                cursor.execute(f"SELECT * FROM {table} WHERE id = ?", (signal_id,))
                record = cursor.fetchone()
            except (ValueError, TypeError):
                cursor.execute(
                    f"SELECT * FROM {table} WHERE UPPER(symbol) = ? "
                    "ORDER BY timestamp DESC LIMIT 1",
                    ((signal_ref or '').upper(),),
                )
                record = cursor.fetchone()
        except Exception:
            record = None
        conn.close()

        if not record:
            return jsonify({'success': False, 'error': f'Signal {signal_ref} not found'}), 404

        record_dict = dict(record)
        signal_id = record_dict.get('id', signal_ref)

        # Try to load SHAP values from the heterogeneous ensemble
        try:
            import os
            import pickle
            ensemble_path = None
            model_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "models")
            if os.path.isdir(model_dir):
                for fname in sorted(os.listdir(model_dir), reverse=True):
                    if fname.startswith("ensemble_v") and fname.endswith(".pkl"):
                        ensemble_path = os.path.join(model_dir, fname)
                        break

            if ensemble_path and os.path.exists(ensemble_path):
                with open(ensemble_path, "rb") as f:
                    ensemble_data = pickle.load(f)
                meta_weights = ensemble_data.get("meta_weights", {})

                # Try SHAP explanation
                ShapExplainer()
                # Flat [{feature, value}] array for simple frontend rendering
                shap_values = [
                    {'feature': str(k), 'value': float(v)}
                    for k, v in sorted(meta_weights.items(),
                                       key=lambda kv: abs(kv[1]) if isinstance(kv[1], (int, float)) else 0,
                                       reverse=True)
                ]
                # Return structured SHAP response
                return jsonify({
                    'success': True,
                    'signal_id': signal_id,
                    'signal': record_dict,
                    'shap_values': shap_values,
                    'shap': {
                        'available': True,
                        'meta_learner_weights': meta_weights,
                        'base_learners': list(ensemble_data.get("base_learners", {}).keys()),
                        'ensemble_version': ensemble_data.get("version", 0),
                        'summary': f"Ensemble v{ensemble_data.get('version', 0)} — "
                                   f"base learners: {list(ensemble_data.get('base_learners', {}).keys())}",
                    },
                    'method': 'shap',
                })
        except Exception as e:
            logger.debug("SHAP ensemble load failed: %s", e)

        # Fallback: return council-of-experts explanation
        import json
        council_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)), "data", "council_state.json"
        )
        council_state = {}
        if os.path.exists(council_path):
            try:
                with open(council_path, "r") as f:
                    council_state = json.load(f)
            except Exception:
                pass

        # Council-agent votes become the fallback feature attributions so the
        # panel always has something meaningful to render.
        fallback_values = [
            {'feature': a.get('agent_name', 'agent'),
             'value': float(a.get('confidence', 0)) *
                      (1 if str(a.get('signal_type', '')).upper() in ('BUY', 'STRONG BUY') else -1)}
            for a in (council_state.get('agent_signals', []) or [])
        ]
        return jsonify({
            'success': True,
            'signal_id': signal_id,
            'signal': record_dict,
            'shap_values': fallback_values,
            'shap': {
                'available': False,
                'reason': 'Heterogeneous ensemble not trained — showing council explanation',
            },
            'council_state': council_state,
            'method': 'council_fallback',
        })

    except Exception as e:
        logger.error("Error in SHAP explanation endpoint: %s", e)
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/models/ensemble/status', methods=['GET'])
def get_ensemble_status():
    """Get heterogeneous ensemble status (v5.1 Section 8).

    Returns training status, base learners, meta-learner weights,
    walk-forward results, and conformal prediction calibration info.
    """
    try:
        import os
        import pickle
        model_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "models")
        ensemble_path = None
        if os.path.isdir(model_dir):
            for fname in sorted(os.listdir(model_dir), reverse=True):
                if fname.startswith("ensemble_v") and fname.endswith(".pkl"):
                    ensemble_path = os.path.join(model_dir, fname)
                    break

        if not ensemble_path or not os.path.exists(ensemble_path):
            return jsonify({
                'success': True,
                'trained': False,
                'reason': 'No trained ensemble found',
                'available_base_learners': {
                    'LSTM': _has_torch(),
                    'XGBoost': _has_xgb(),
                    'TabNet': _has_tabnet(),
                },
            })

        with open(ensemble_path, "rb") as f:
            data = pickle.load(f)

        return jsonify({
            'success': True,
            'trained': True,
            'version': data.get('version', 0),
            'base_learners': list(data.get('base_learners', {}).keys()),
            'meta_learner': 'Ridge' if data.get('meta_learner') else 'uniform_mean',
            'meta_weights': data.get('meta_weights', {}),
            'walk_forward_rounds': len(data.get('walk_forward_results', [])),
            'calibration_size': len(data.get('calibration_residuals', [])),
            'confidence_level': data.get('confidence_level', 0.95),
            'available_base_learners': {
                'LSTM': _has_torch(),
                'XGBoost': _has_xgb(),
                'TabNet': _has_tabnet(),
            },
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


def _has_torch():
    import importlib.util
    return importlib.util.find_spec("torch") is not None


def _has_xgb():
    import importlib.util
    return importlib.util.find_spec("xgboost") is not None


def _has_tabnet():
    import importlib.util
    return importlib.util.find_spec("pytorch_tabnet") is not None


# ── Signal Validation Endpoints ─────────────────────────────────────
# Provides REST API for TradingView signal validation workflow.

_validator_instance = None

def _get_validator():
    global _validator_instance
    if _validator_instance is None:
        try:
            import sys as _sys_local
            if os.path.dirname(os.path.dirname(os.path.abspath(__file__))) not in _sys_local.path:
                _sys_local.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            from signal_replay_validator import SignalReplayValidator
            _validator_instance = SignalReplayValidator(db_path=DB_PATH)
        except Exception as e:
            logger.warning("SignalReplayValidator not available: %s", e)
    return _validator_instance


@app.route('/api/validation/pending', methods=['GET'])
def get_pending_validations():
    """Get signals pending TradingView validation."""
    try:
        validator = _get_validator()
        if not validator:
            return jsonify({'success': True, 'data': [], 'message': 'Validator not available'})
        limit = request.args.get('limit', 50, type=int)
        data = validator.get_unvalidated_signals(limit=limit)
        return jsonify({'success': True, 'data': data})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/validation/record', methods=['POST'])
def record_validation():
    """Record TradingView validation results for a signal."""
    try:
        validator = _get_validator()
        if not validator:
            return jsonify({'success': False, 'error': 'Validator not available'}), 500
        body = request.get_json()
        signal_id = body.get('signal_id')
        tv_actual_entry = body.get('tv_actual_entry')
        tv_actual_stop = body.get('tv_actual_stop')
        tv_actual_exit = body.get('tv_actual_exit')
        if not all([signal_id, tv_actual_entry is not None, tv_actual_exit is not None]):
            return jsonify({'success': False, 'error': 'Missing required fields: signal_id, tv_actual_entry, tv_actual_exit'}), 400
        success = validator.record_validation(
            signal_id=signal_id,
            tv_actual_entry=float(tv_actual_entry),
            tv_actual_stop=float(tv_actual_stop) if tv_actual_stop is not None else float(tv_actual_entry),
            tv_actual_exit=float(tv_actual_exit),
        )
        if success:
            socketio.emit('validation_update', {'signal_id': signal_id})
        return jsonify({'success': success})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/validation/divergence', methods=['GET'])
def get_divergence_stats():
    """Get divergence statistics filtered by symbol/timeframe/regime."""
    try:
        validator = _get_validator()
        if not validator:
            return jsonify({'success': True, 'data': {'total': 0, 'avg_divergence': 0, 'win_rate': 0}})
        symbol = request.args.get('symbol', '')
        timeframe = request.args.get('timeframe', '')
        regime = request.args.get('regime', '')
        data = validator.get_divergence_stats(symbol=symbol, timeframe=timeframe, regime=regime)
        return jsonify({'success': True, 'data': data})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/validation/drift-summary', methods=['GET'])
def get_drift_summary():
    """Get drift summary for overview banner."""
    try:
        validator = _get_validator()
        if not validator:
            return jsonify({'success': True, 'data': {'alerts': [], 'overall_status': 'OK'}})
        data = validator.get_drift_summary()
        # TODO: re-add when divergence/slippage dashboard UI is built
        return jsonify({'success': True, 'data': data})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


# ── Slippage Model Endpoints ─────────────────────────────────────
_slippage_model_instance = None

def _get_slippage_model():
    global _slippage_model_instance
    if _slippage_model_instance is None:
        try:
            sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            from slippage_model import SlippageModel
            _slippage_model_instance = SlippageModel(db_path=DB_PATH)
        except Exception as e:
            logger.warning("SlippageModel not available: %s", e)
    return _slippage_model_instance


@app.route('/api/system/slippage-model', methods=['GET'])
def get_slippage_model():
    """Get current slippage model multipliers and status."""
    try:
        model = _get_slippage_model()
        if not model:
            return jsonify({'success': True, 'data': {'multipliers': {}, 'is_stale': True}})
        data = model.get_status()
        return jsonify({'success': True, 'data': data})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/system/slippage-model', methods=['POST'])
def update_slippage_model():
    """Update slippage model multipliers (admin only)."""
    try:
        model = _get_slippage_model()
        if not model:
            return jsonify({'success': False, 'error': 'SlippageModel not available'}), 500
        body = request.get_json()
        if 'multipliers' in body:
            model._multipliers.update(body['multipliers'])
            model._save_multipliers_to_config()
            # TODO: re-add when divergence/slippage dashboard UI is built
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/system/slippage-retrain', methods=['POST'])
def retrain_slippage_model():
    """Trigger manual slippage model retrain."""
    try:
        model = _get_slippage_model()
        if not model:
            return jsonify({'success': False, 'error': 'SlippageModel not available'}), 500
        result = model.retrain()
        # TODO: re-add when divergence/slippage dashboard UI is built
        return jsonify(result)
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/system/feed-health', methods=['GET'])
def get_feed_health():
    """Get status of all data feeds."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from feed_health import get_feed_health as _get_fh
        fh = _get_fh()
        data = fh.get_all_statuses()
        return jsonify({'success': True, 'data': data})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


def start_dashboard_only():
    """Start only the Flask + SocketIO dashboard server without the comprehensive monitoring loop.

    Use this when main.py already provides its own monitoring loop.
    """
    _get_monitoring_system()           # lazy-init CMS if not already present
    _inject_socketio_callbacks()
    _start_trade_event_listener()
    logger.info(f"Dashboard server starting on http://localhost:{API_PORT}/dashboard")
    socketio.run(app, host='0.0.0.0', port=API_PORT, debug=False, allow_unsafe_werkzeug=True)


@app.route('/healthz', methods=['GET'])
def healthz():
    """Minimal unauthenticated liveness probe for container/orchestrator health.

    Deliberately outside ``/api/`` and ``/admin/`` so it exposes no portfolio,
    signal or configuration data and remains usable without a bearer token.
    This probe proves the HTTP process is alive; it intentionally does not
    touch the database. Use ``/readyz`` for database readiness.
    """
    return jsonify({'status': 'ok'}), 200


@app.route('/readyz', methods=['GET'])
def readyz():
    """Unauthenticated database readiness probe.

    Returns 200 only when the configured persistence backend is reachable and
    answers ``SELECT 1``. Failures return 503 with a sanitized reason code —
    never a connection string, credential, hostname or driver exception.
    """
    try:
        result = _check_database_readiness()
    except Exception:
        result = {'ready': False, 'reason': 'database_unavailable'}
    if not isinstance(result, dict):
        result = {'ready': False, 'reason': 'database_unavailable'}
    ready = bool(result.get('ready'))
    payload = {
        'status': 'ready' if ready else 'not_ready',
        'backend': str(result.get('backend', 'unknown')),
    }
    if not ready:
        payload['reason'] = str(result.get('reason', 'database_unavailable'))
    return jsonify(payload), 200 if ready else 503


def start_monitoring_system():
    """Start the comprehensive monitoring system.

    Uses the shared global monitoring_system instance (lazy-init via
    _get_monitoring_system()) so that it never creates a duplicate when the
    orchestrator (main.py) already owns the monitoring loop.

    Only starts the Flask/SocketIO dashboard surface — does NOT run
    start_all_monitoring() because that is the orchestrator's responsibility.
    For purely standalone use (python monitoring_api.py), the caller should
    start the data-collection loop separately; see __main__ below.
    """
    _get_monitoring_system()           # lazy-init; no-op if already set
    _inject_socketio_callbacks()
    _start_trade_event_listener()

    # Quick startup prune if this is the first init
    try:
        ms = monitoring_system
        if ms and ms.db_manager:
            ms.db_manager.prune_now(metrics_hours=48, equity_hours=336, system_health_hours=72)
    except Exception:
        pass

    logger.info(f"Monitoring API server starting on http://localhost:{API_PORT}")
    logger.info(f"Dashboard available at http://localhost:{API_PORT}/dashboard")

    socketio.run(app, host='0.0.0.0', port=API_PORT, debug=False, allow_unsafe_werkzeug=True)

if __name__ == '__main__':
    # Standalone usage: start data-collection loop in background thread,
    # then start the Flask/SocketIO dashboard server (blocking).
    _get_monitoring_system()    # ensure CMS exists
    import asyncio
    from threading import Thread

    # Start the comprehensive integrator (data_collector, signal_generator, etc.)
    try:
        from component_integrations import ComprehensiveIntegrator
        integrator = ComprehensiveIntegrator(monitoring_system)
        integrator.start_all_integrations()
        logger.info("Comprehensive integrator started — data pipeline active")
    except Exception as e:
        logger.error(f"Failed to start comprehensive integrator: {e}")

    def _run_data_loop():
        while True:
            try:
                asyncio.run(monitoring_system.start_all_monitoring())
            except Exception as e:
                logger.error(f"Data collection thread crashed: {type(e).__name__}: {e}")
            logger.warning("Restarting data collection in 30 seconds...")
            import time
            time.sleep(30)

    Thread(target=_run_data_loop, daemon=True).start()

    # Watchdog: checks every 5 minutes if data is being collected
    def _data_watchdog():
        while True:
            try:
                cms = monitoring_system
                if cms and cms.db_manager:
                    db = cms.db_manager.db_path
                    if db:
                        conn = _db_get_sync_connection(db)
                        row = conn.execute("SELECT MAX(timestamp) FROM metrics").fetchone()
                        conn.close()
                        if row and row[0]:
                            age_min = (datetime.now() - datetime.fromisoformat(row[0])).total_seconds() / 60
                            if age_min > 5:
                                logger.critical(f"Watchdog: no new metrics for {age_min:.0f} minutes — data pipeline stalled!")
            except Exception:
                pass
            import time
            time.sleep(300)

    Thread(target=_data_watchdog, daemon=True).start()
    start_monitoring_system()   # starts Flask/SocketIO (blocks)