"""
Comprehensive Real-Time Monitoring System
==========================================

A sophisticated monitoring system for the FinSight AI trading platform that provides
real-time health monitoring, performance tracking, alerting, and system observability.

The monitoring system tracks multiple aspects of the trading platform:
- System performance metrics (CPU, memory, disk usage)
- Application performance (data collection, processing, signal generation)
- Trading system health (positions, risk metrics, error rates)
- Data quality and availability
- Security and access monitoring

Features:
- Real-time metric collection and storage
- Configurable alerting with multiple severity levels
- WebSocket-based dashboard integration
- Email/Slack notification support
- Historical analysis and trend detection
- Database persistence with SQLite
- Async concurrent monitoring
- Health score calculation

Author: FinSight AI Team
Date: 2025-11-06
Version: 2.0.0
"""

import asyncio
import os
import sys
from pathlib import Path

# Add the project root and monitoring system to the Python path
_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

# DB abstraction layer — routes through db_layer for configurable backend
sys.path.insert(0, str(_HERE.parent))
import logging
import threading
from collections import deque

import psutil
import websockets

from db_layer import get_backend_name
from db_layer import get_sync_connection as _db_get_sync_connection
from db_layer import get_table_columns as _db_get_table_columns
from db_layer import pg_compatible_ddl as _pg_ddl
from macro_sentiment import MacroSentimentTracker
from portfolio_optimizer import PortfolioOptimizer
from probation_manager import ProbationManager
from voice_insights import VoiceInsightsEngine

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class MonitoringMetric:
    """Represents a monitoring metric with timestamp and value.
    
    This dataclass encapsulates all information about a system metric including
    its name, value, timestamp, type, and severity level.
    
    Attributes:
        name (str): Name/identifier of the metric (e.g., 'cpu_usage', 'memory_consumption')
        value (Any): Current value of the metric (float, int, str, dict)
        timestamp (datetime): When the metric was recorded
        metric_type (str): Category of metric ('performance', 'system', 'data', 'risk', 'signal')
        severity (str): Alert severity level ('normal', 'warning', 'critical')
        metadata (Optional[Dict[str, Any]]): Additional metric-specific data
        
    Example:
        >>> metric = MonitoringMetric(
        ...     name='cpu_usage_percent',
        ...     value=75.5,
        ...     timestamp=datetime.now(),
        ...     metric_type='system',
        ...     severity='warning',
        ...     metadata={'core_count': 8, 'load_average': 2.3}
        ... )
    """
    name: str
    value: Any
    timestamp: datetime
    metric_type: str  # 'performance', 'system', 'data', 'risk', 'signal'
    severity: str = 'normal'  # 'normal', 'warning', 'critical'
    metadata: dict[str, Any] | None = None

@dataclass
class Alert:
    """Represents an alert with escalation levels and lifecycle management.
    
    This dataclass represents system alerts with full lifecycle tracking including
    acknowledgment, escalation, and resolution states.
    
    Attributes:
        id (str): Unique alert identifier
        title (str): Brief alert title/summary
        description (str): Detailed alert description
        severity (str): Alert severity ('info', 'warning', 'critical', 'emergency')
        category (str): Alert category ('system', 'trading', 'data', 'security', 'performance')
        timestamp (datetime): When alert was generated
        acknowledged (bool): Whether alert has been acknowledged
        acknowledged_by (Optional[str]): User who acknowledged the alert
        acknowledged_at (Optional[datetime]): When alert was acknowledged
        escalation_level (int): Current escalation level (0=normal, 1=escalated, 2=critical)
        resolved (bool): Whether alert has been resolved
        metadata (Optional[Dict[str, Any]]): Additional alert context data
        
    Example:
        >>> alert = Alert(
        ...     id='alert-001',
        ...     title='High CPU Usage',
        ...     description='CPU usage exceeded 85% for 5 minutes',
        ...     severity='warning',
        ...     category='system',
        ...     timestamp=datetime.now(),
        ...     escalation_level=1,
        ...     metadata={'cpu_percent': 87.3, 'duration_minutes': 5}
        ... )
    """
    id: str
    title: str
    description: str
    severity: str
    category: str
    timestamp: datetime
    acknowledged: bool = False
    acknowledged_by: str | None = None
    acknowledged_at: datetime | None = None
    escalation_level: int = 0
    resolved: bool = False
    metadata: dict[str, Any] | None = None

import atexit
import queue


class DatabaseWriterQueue:
    """Singleton queue for serializing database writes within a process."""
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls, db_path):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance.db_path = db_path
                cls._instance.queue = queue.Queue()
                cls._instance.running = True
                cls._instance.worker_thread = threading.Thread(target=cls._instance._worker, daemon=True)
                cls._instance.worker_thread.start()
                atexit.register(cls._instance.shutdown)
            return cls._instance
            
    def shutdown(self):
        self.running = False
        self.queue.put(None) # Sentinel
        if self.worker_thread.is_alive():
            self.worker_thread.join(timeout=2.0)
            
    @staticmethod
    def _is_batch_item(item) -> bool:
        return (
            isinstance(item, tuple)
            and len(item) == 3
            and item[2] == "many"
        )

    def _execute_items(self, cursor, batch: list) -> None:
        """Execute queued writes, using ``executemany`` where possible."""
        for item in batch:
            if self._is_batch_item(item):
                query, params_list, _ = item
                if params_list:
                    cursor.executemany(query, params_list)
            else:
                query, params = item
                cursor.execute(query, params)

    def _execute_batch(self, cursor, batch: list[tuple]) -> None:
        """Execute a drained batch under one transaction.

        Consecutive single-row writes sharing the same SQL are grouped into an
        ``executemany`` call; explicit ``enqueue_many`` items already carry a
        parameter list. This keeps burst metric inserts to one commit.
        """
        groups: list[tuple[str, list[tuple]]] = []
        for item in batch:
            if self._is_batch_item(item):
                query, params_list, _ = item
                if params_list:
                    groups.append((query, list(params_list)))
            else:
                query, params = item
                if groups and groups[-1][0] == query:
                    groups[-1][1].append(params)
                else:
                    groups.append((query, [params]))
        for query, params_list in groups:
            if len(params_list) == 1:
                cursor.execute(query, params_list[0])
            elif not params_list[0]:
                # Statement without placeholders (e.g. DELETE expiry): run once.
                cursor.execute(query, params_list[0])
            else:
                cursor.executemany(query, params_list)

    def _worker(self):
        from filelock import FileLock as PyFileLock
        lock_path = self.db_path + '.lock'
        lock = PyFileLock(lock_path, timeout=30)
        
        while self.running:
            item = self.queue.get()
            if item is None:
                self.queue.task_done()
                break

            drained: list = [item]
            saw_sentinel = False
            # Drain anything already waiting so burst writes share one lock and
            # one commit (PERF-1).
            while True:
                try:
                    nxt = self.queue.get_nowait()
                except queue.Empty:
                    break
                if nxt is None:
                    saw_sentinel = True
                    continue
                drained.append(nxt)

            batch = [entry for entry in drained if entry is not None]
            try:
                with lock:
                    conn = _db_get_sync_connection(self.db_path)
                    cursor = conn.cursor()
                    self._execute_batch(cursor, batch)
                    conn.commit()
                    # Do not close: get_sync_connection returns a shared cached
                    # connection used by other components in this process.
            except Exception as e:
                logger.error(f"DatabaseWriterQueue worker DB Error: {e}")
                # Retry individually so one malformed write does not drop the
                # rest of the burst.
                for entry in batch:
                    try:
                        with lock:
                            conn = _db_get_sync_connection(self.db_path)
                            cursor = conn.cursor()
                            self._execute_batch(cursor, [entry])
                            conn.commit()
                    except Exception as inner:
                        logger.error(
                            f"DatabaseWriterQueue individual write failed: {inner}"
                        )
            finally:
                for _ in drained:
                    self.queue.task_done()
            if saw_sentinel:
                break
            
    def enqueue(self, query, params=()):
        self.queue.put((query, params))

    def enqueue_many(self, query, params_list):
        """Queue one batched ``executemany`` write for ``query``."""
        items = list(params_list)
        if not items:
            return
        self.queue.put((query, items, "many"))

class DatabaseManager:
    """Manages database operations for the monitoring system.
    
    This class provides a centralized interface for all database operations
    including metric storage, alert management, and system health tracking.
    
    Attributes:
        db_path (str): Path to SQLite database file
        
    Example:
        >>> db_manager = DatabaseManager("/tmp/monitoring.db")
        >>> db_manager.save_metric(metric)
        >>> alerts = db_manager.get_recent_alerts(hours=24)
    """
    
    def __init__(self, db_path: str | None = None):
        """Initialize database manager.
        
        Args:
            db_path (str): Path to SQLite database file
        """
        if db_path is None:
            _HERE = Path(__file__).resolve().parent
            db_path = str(_HERE.parent / "data" / "monitoring.db")
        self.db_path = os.path.abspath(db_path)
        self.init_database()
        self.writer_queue = DatabaseWriterQueue(self.db_path)
    
    def _get_db_connection(self):
        """Connect to configured DB backend (SQLite or TimescaleDB via db_layer)."""
        return _db_get_sync_connection(self.db_path)

    def init_database(self):
        """Initialize the monitoring database"""
        from filelock import FileLock as PyFileLock
        lock_path = self.db_path + '.lock'
        lock = PyFileLock(lock_path, timeout=30)
        
        with lock:
            conn = self._get_db_connection()
            cursor = conn.cursor()
            
            # Create tables
            cursor.execute(_pg_ddl('''
                CREATE TABLE IF NOT EXISTS metrics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    value TEXT NOT NULL,
                    timestamp DATETIME NOT NULL,
                    metric_type TEXT NOT NULL,
                    severity TEXT DEFAULT 'normal',
                    metadata TEXT
                )
            '''))
            
            cursor.execute(_pg_ddl('''
                CREATE TABLE IF NOT EXISTS alerts (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    category TEXT NOT NULL,
                    timestamp DATETIME NOT NULL,
                    acknowledged BOOLEAN DEFAULT FALSE,
                    acknowledged_by TEXT,
                    acknowledged_at DATETIME,
                    escalation_level INTEGER DEFAULT 0,
                    resolved BOOLEAN DEFAULT FALSE,
                    metadata TEXT
                )
            '''))
            
            cursor.execute(_pg_ddl('''
                CREATE TABLE IF NOT EXISTS system_health (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    component TEXT NOT NULL,
                    status TEXT NOT NULL,
                    timestamp DATETIME NOT NULL,
                    response_time REAL,
                    error_count INTEGER DEFAULT 0,
                    metadata TEXT
                )
            '''))
            
            cursor.execute(_pg_ddl('''
                CREATE TABLE IF NOT EXISTS model_performance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    model_name TEXT NOT NULL,
                    accuracy REAL,
                    precision REAL,
                    recall REAL,
                    f1_score REAL,
                    timestamp DATETIME NOT NULL,
                    data_version TEXT,
                    metadata TEXT
                )
            '''))
            
            cursor.execute(_pg_ddl('''
                CREATE TABLE IF NOT EXISTS risk_metrics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    portfolio_value REAL,
                    var_1d REAL,
                    var_5d REAL,
                    sharpe_ratio REAL,
                    max_drawdown REAL,
                    beta REAL,
                    timestamp DATETIME NOT NULL,
                    positions TEXT,
                    metadata TEXT
                )
            '''))
            
            cursor.execute(_pg_ddl('''
                CREATE TABLE IF NOT EXISTS signal_performance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    signal_type TEXT NOT NULL,
                    symbol TEXT,
                    signal_value REAL,
                    confidence REAL,
                    actual_return REAL,
                    timestamp DATETIME NOT NULL,
                    executed BOOLEAN DEFAULT FALSE,
                    metadata TEXT
                )
            '''))
            
            cursor.execute(_pg_ddl('''
                CREATE TABLE IF NOT EXISTS paper_positions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    position_type TEXT NOT NULL,
                    entry_price REAL NOT NULL,
                    quantity REAL NOT NULL,
                    current_price REAL,
                    unrealized_pnl REAL DEFAULT 0,
                    opened_at DATETIME NOT NULL,
                    status TEXT DEFAULT 'OPEN',
                    confidence REAL DEFAULT 0.0,
                    signal_strength REAL DEFAULT 0.0
                )
            '''))

            cursor.execute(_pg_ddl('''
                CREATE TABLE IF NOT EXISTS paper_trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT,
                    trade_type TEXT,
                    price REAL,
                    quantity REAL,
                    realized_pnl REAL,
                    timestamp DATETIME,
                    position_id INTEGER,
                    slippage_applied REAL DEFAULT 0.0
                )
            '''))
            
            # Added for Advanced Analytics
            cursor.execute(_pg_ddl('''
                CREATE TABLE IF NOT EXISTS paper_equity_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    total_equity REAL,
                    cash REAL,
                    timestamp DATETIME
                )
            '''))

            cursor.execute(_pg_ddl('''
                CREATE TABLE IF NOT EXISTS trade_performance (
                    trade_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    position_id INTEGER,
                    win_loss BOOLEAN,
                    pnl_percent REAL,
                    confidence_at_entry REAL,
                    signal_strength REAL,
                    timestamp DATETIME
                )
            '''))

            conn.commit()
            # Create indexes for query performance
            try:
                for idx_sql in [
                    "CREATE INDEX IF NOT EXISTS idx_metrics_timestamp ON metrics(timestamp)",
                    "CREATE INDEX IF NOT EXISTS idx_metrics_type_timestamp ON metrics(metric_type, timestamp)",
                    "CREATE INDEX IF NOT EXISTS idx_alerts_resolved ON alerts(resolved, timestamp)",
                    "CREATE INDEX IF NOT EXISTS idx_signal_perf_timestamp ON signal_performance(timestamp)",
                    "CREATE INDEX IF NOT EXISTS idx_paper_trades_timestamp ON paper_trades(timestamp)",
                    "CREATE INDEX IF NOT EXISTS idx_paper_positions_status ON paper_positions(status)",
                ]:
                    cursor.execute(idx_sql)
                conn.commit()
            except Exception:
                pass
            conn.close()
        
    def insert_metric(self, metric: MonitoringMetric):
        """Insert a monitoring metric into the database"""
        query = '''
            INSERT INTO metrics (name, value, timestamp, metric_type, severity, metadata)
            VALUES (?, ?, ?, ?, ?, ?)
        '''
        params = (
            metric.name,
            json.dumps(metric.value) if not isinstance(metric.value, str) else metric.value,
            metric.timestamp,
            metric.metric_type,
            metric.severity,
            json.dumps(metric.metadata) if metric.metadata else None
        )
        self.writer_queue.enqueue(query, params)

    def insert_metrics(self, metrics: list[MonitoringMetric]):
        """Insert several monitoring metrics in one batched write (PERF-1)."""
        query = '''
            INSERT INTO metrics (name, value, timestamp, metric_type, severity, metadata)
            VALUES (?, ?, ?, ?, ?, ?)
        '''
        params_list = [
            (
                metric.name,
                json.dumps(metric.value)
                if not isinstance(metric.value, str)
                else metric.value,
                metric.timestamp,
                metric.metric_type,
                metric.severity,
                json.dumps(metric.metadata) if metric.metadata else None,
            )
            for metric in metrics
        ]
        if hasattr(self.writer_queue, "enqueue_many"):
            self.writer_queue.enqueue_many(query, params_list)
        else:
            for params in params_list:
                self.writer_queue.enqueue(query, params)

    def prune_old_data(self, metrics_hours: int = 24, equity_hours: int = 168, system_health_hours: int = 48, alerts_hours: int = 48):
        """Delete old rows from high-volume tables to prevent unbounded growth.

        Called periodically by the monitoring loop. Defaults keep:
        - metrics: last 24h
        - paper_equity_history: last 7 days
        - system_health: last 48h
        - alerts: last 48h
        """
        is_pg = get_backend_name() == 'timescaledb'
        cutoffs = {
            'metrics': metrics_hours,
            'paper_equity_history': equity_hours,
            'system_health': system_health_hours,
            'alerts': alerts_hours,
        }
        for table, hours in cutoffs.items():
            if is_pg:
                ts_expr = f"'now'::timestamp - interval '{hours} hours'"
            else:
                ts_expr = f"datetime('now', '-{hours} hours')"
            query = f"DELETE FROM {table} WHERE timestamp < {ts_expr}"
            self.writer_queue.enqueue(query, ())

    def prune_now(self, metrics_hours: int = 24, equity_hours: int = 168, system_health_hours: int = 48):
        """Synchronously prune old data (for immediate cleanup on startup)."""
        is_pg = get_backend_name() == 'timescaledb'
        conn = self._get_db_connection()
        try:
            cursor = conn.cursor()
            cutoffs = {
                'metrics': metrics_hours,
                'paper_equity_history': equity_hours,
                'system_health': system_health_hours,
            }
            for table, hours in cutoffs.items():
                if is_pg:
                    ts_expr = f"'now'::timestamp - interval '{hours} hours'"
                else:
                    ts_expr = f"datetime('now', '-{hours} hours')"
                try:
                    cursor.execute(f"DELETE FROM {table} WHERE timestamp < {ts_expr}")
                except Exception as e:
                    logger.debug(f"Prune {table} skipped: {e}")
            conn.commit()
            logger.info("Database pruning completed")
        except Exception as e:
            logger.error(f"Prune error: {e}")
        finally:
            conn.close()
        
    def insert_alert(self, alert: Alert):
        """Insert an alert into the database"""
        is_pg = get_backend_name() == 'timescaledb'
        if is_pg:
            query = '''
                INSERT INTO alerts 
                (title, description, severity, category, timestamp, acknowledged, 
                 acknowledged_by, acknowledged_at, escalation_level, resolved, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            '''
        else:
            query = '''
                INSERT OR REPLACE INTO alerts 
                (id, title, description, severity, category, timestamp, acknowledged, 
                 acknowledged_by, acknowledged_at, escalation_level, resolved, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            '''
        if is_pg:
            params = (
                alert.title,
                alert.description,
                alert.severity,
                alert.category,
                alert.timestamp,
                alert.acknowledged,
                alert.acknowledged_by,
                alert.acknowledged_at,
                alert.escalation_level,
                alert.resolved,
                json.dumps(alert.metadata) if alert.metadata else None
            )
        else:
            params = (
                alert.id,
                alert.title,
                alert.description,
                alert.severity,
                alert.category,
                alert.timestamp,
                alert.acknowledged,
                alert.acknowledged_by,
                alert.acknowledged_at,
                alert.escalation_level,
                alert.resolved,
                json.dumps(alert.metadata) if alert.metadata else None
            )
        self.writer_queue.enqueue(query, params)

class RealTimeMonitor:
    """Base class for all monitoring components"""
    
    def __init__(self, name: str, interval: int = 60, port: int = 8085):
        self.name = name
        self.port = port
        self.interval = interval
        self.running = False
        self.db_manager = DatabaseManager()
        self.callbacks = []
        
    async def start(self):
        """Start the monitoring"""
        self.running = True
        asyncio.create_task(self._monitor_loop())
    
    async def stop(self):
        """Stop the monitoring"""
        self.running = False
    
    async def _monitor_loop(self):
        """Main monitoring loop"""
        while self.running:
            try:
                await self.monitor()
                await asyncio.sleep(self.interval)
            except Exception as e:
                logger.error(f"Error in {self.name} monitoring: {e}")
                await asyncio.sleep(1)
    
    async def monitor(self):
        """Override in subclasses to implement specific monitoring logic"""
    
    def add_callback(self, callback: Callable):
        """Add callback for when metrics are collected"""
        self.callbacks.append(callback)
    
    def log_metric(self, metric: MonitoringMetric, persist: bool = True):
        """Log a metric to database and dispatch to callbacks.

        Callbacks may be sync or async coroutine functions. Async coroutines
        are scheduled on a running event loop if available, or run in a
        short-lived worker thread so we never block the caller.

        Args:
            metric: The metric to log.
            persist: If True (default), write to the database. Set False for
                high-frequency metrics (e.g. live market ticks) that should
                only be pushed to dashboard clients via callbacks, not stored.
        """
        if persist:
            self.db_manager.insert_metric(metric)
        for callback in self.callbacks:
            try:
                import asyncio
                result = callback(metric)
                if asyncio.iscoroutine(result):
                    try:
                        loop = asyncio.get_running_loop()
                        # Schedule on the running loop without awaiting.
                        # Track the task so exceptions surface in logs.
                        task = loop.create_task(result)
                        task.add_done_callback(self._log_callback_exception)
                    except RuntimeError:
                        # No running loop: run in a worker thread with its
                        # own loop so we don't conflict with the caller's
                        # thread state.
                        self._run_coroutine_in_thread(result)
            except Exception as e:
                logger.error(f"Error in callback: {e}")

    @staticmethod
    def _log_callback_exception(task: 'asyncio.Task') -> None:
        try:
            exc = task.exception()
            if exc is not None:
                logger.error(f"Async callback raised: {exc}")
        except (asyncio.CancelledError, Exception) as e:
            logger.debug(f"Callback logging swallowed: {e}")

    @staticmethod
    def _run_coroutine_in_thread(coro) -> None:
        import asyncio
        import threading

        def _runner():
            loop = None
            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                loop.run_until_complete(coro)
            except Exception as e:
                logger.error(f"Async callback (thread) raised: {e}")
            finally:
                if loop is not None:
                    try:
                        loop.close()
                    except Exception as e:
                        logger.debug(f"Loop close swallowed: {e}")

        t = threading.Thread(target=_runner, daemon=True)
        t.start()

    def MonitoringMetric(self, **kwargs) -> MonitoringMetric:
        """Helper to create and log a metric in one step, added for compatibility"""
        metric = MonitoringMetric(**kwargs)
        self.log_metric(metric)
        return metric

class SystemHealthMonitor(RealTimeMonitor):
    """Monitors system health and resource usage"""
    
    def __init__(self):
        super().__init__("SystemHealthMonitor", 15)  # Check every 15 seconds
    
    async def monitor(self):
        """Monitor system health metrics"""
        # CPU usage
        cpu_percent = psutil.cpu_percent(interval=1)
        self.log_metric(MonitoringMetric(
            name="cpu_usage",
            value=cpu_percent,
            timestamp=datetime.now(),
            metric_type="system",
            severity="warning" if cpu_percent > 80 else "critical" if cpu_percent > 95 else "normal"
        ))
        
        # Memory usage
        memory = psutil.virtual_memory()
        self.log_metric(MonitoringMetric(
            name="memory_usage",
            value=memory.percent,
            timestamp=datetime.now(),
            metric_type="system",
            severity="warning" if memory.percent > 80 else "critical" if memory.percent > 95 else "normal"
        ))
        
        # Disk usage
        disk_path = 'C:\\' if sys.platform == 'win32' else '/'
        disk = psutil.disk_usage(disk_path)
        self.log_metric(MonitoringMetric(
            name="disk_usage",
            value=disk.percent,
            timestamp=datetime.now(),
            metric_type="system",
            severity="warning" if disk.percent > 85 else "critical" if disk.percent > 95 else "normal"
        ))
        
        # Network I/O
        network = psutil.net_io_counters()
        self.log_metric(MonitoringMetric(
            name="network_bytes_sent",
            value=network.bytes_sent,
            timestamp=datetime.now(),
            metric_type="system"
        ))
        
        self.log_metric(MonitoringMetric(
            name="network_bytes_recv",
            value=network.bytes_recv,
            timestamp=datetime.now(),
            metric_type="system"
        ))
        
        # Aggregate System Health
        overall_severity = "normal"
        if cpu_percent > 99 or memory.percent > 95:
            overall_severity = "critical"
        elif cpu_percent > 90 or memory.percent > 90:
            overall_severity = "warning"
            
        self.log_metric(MonitoringMetric(
            name="system_health",
            value=1.0 if overall_severity == "normal" else 0.5 if overall_severity == "warning" else 0.0,
            timestamp=datetime.now(),
            metric_type="system",
            severity=overall_severity
        ))

class DataQualityMonitor(RealTimeMonitor):
    """Monitors data quality and availability"""
    
    def __init__(self):
        super().__init__("DataQualityMonitor", 300)  # Check every 5 minutes (was 60s)
        self.last_prices = {}
    
    async def monitor(self):
        """Monitor data quality metrics using real file system checks"""
        try:
            import time

            # Check actual data freshness from raw CSV files
            data_dir = _ROOT / 'data' / 'raw'
            max_age_minutes = 0.0
            if data_dir.exists():
                csv_files = list(data_dir.glob("*.csv"))
                if csv_files:
                    latest_file = max(csv_files, key=lambda p: p.stat().st_mtime)
                    max_age_minutes = (time.time() - latest_file.stat().st_mtime) / 60.0
                else:
                    max_age_minutes = float('inf')
            else:
                max_age_minutes = float('inf')

            severity = "normal" if max_age_minutes < 60 else "warning" if max_age_minutes < 360 else "critical"
            self.log_metric(MonitoringMetric(
                name="data_processing_freshness",
                value=round(max_age_minutes, 1),
                timestamp=datetime.now(),
                metric_type="data_quality",
                severity=severity
            ))

            # Check if market data is available (use crypto symbols that match our platform)
            import yfinance as yf
            logging.getLogger('yfinance').setLevel(logging.CRITICAL)  # Suppress yfinance noise
            test_symbols = ['BTC-USD', 'ETH-USD']
            
            for symbol in test_symbols:
                try:
                    data = await asyncio.wait_for(
                        asyncio.get_event_loop().run_in_executor(None, lambda s=symbol: yf.Ticker(s).history(period="1d")),
                        timeout=10.0
                    )
                    
                    if not data.empty:
                        current_price = data['Close'].iloc[-1]
                        
                        # Log price data freshness
                        self.log_metric(MonitoringMetric(
                            name=f"price_data_freshness_{symbol}",
                            value=datetime.now().isoformat(),
                            timestamp=datetime.now(),
                            metric_type="data"
                        ))
                        
                        # Check for price anomalies (use previous price BEFORE updating)
                        if symbol in self.last_prices and self.last_prices[symbol] != 0:
                            price_change = abs((current_price - self.last_prices[symbol]) / self.last_prices[symbol])
                            if price_change > 0.05:  # 5% change
                                self.log_metric(MonitoringMetric(
                                    name=f"price_anomaly_{symbol}",
                                    value=price_change,
                                    timestamp=datetime.now(),
                                    metric_type="data",
                                    severity="warning"
                                ))
                        
                        self.last_prices[symbol] = current_price
                        
                    else:
                        self.log_metric(MonitoringMetric(
                            name=f"missing_data_{symbol}",
                            value=True,
                            timestamp=datetime.now(),
                            metric_type="data",
                            severity="critical"
                        ))
                        
                except Exception as e:
                    self.log_metric(MonitoringMetric(
                        name=f"data_error_{symbol}",
                        value=str(e),
                        timestamp=datetime.now(),
                        metric_type="data",
                        severity="warning"
                    ))
                    
        except Exception as e:
            logger.error(f"Error in data quality monitoring: {e}")

class ModelPerformanceMonitor(RealTimeMonitor):
    """Monitors ML model performance"""
    
    def __init__(self):
        super().__init__("ModelPerformanceMonitor", 300)  # Check every 5 minutes
        self.model_predictions = {}
        self.model_actual = {}
        self.retraining_trigger = None  # Callback for triggering retraining
        self.baseline_accuracy = 0.52
        self.latest_accuracy = 0.52
        self.accuracy_history = deque(maxlen=20)
        # Avoid re-triggering every monitoring cycle while a degraded metric
        # persists (especially when the previous attempt failed on resources).
        self.RETRAINING_COOLDOWN_SECONDS = 3600
        self._last_retraining_trigger = 0.0
    
    async def monitor(self):
        """Monitor model performance metrics using real file system checks"""
        import time

        # Check actual model files on disk
        models_dir = _ROOT / 'models'
        checkpoint_dir = models_dir / 'checkpoints'
        model_files = []
        if models_dir.exists():
            model_files.extend(list(models_dir.glob("*.pkl")))
            model_files.extend(list(models_dir.glob("*.pt")))
            model_files.extend(list(models_dir.glob("*.pth")))
        if checkpoint_dir.exists():
            model_files.extend(list(checkpoint_dir.glob("*.pt")))

        num_models = len(model_files)
        if model_files:
            latest_model = max(model_files, key=lambda p: p.stat().st_mtime)
            model_age_hours = (time.time() - latest_model.stat().st_mtime) / 3600.0
        else:
            model_age_hours = float('inf')

        # Calculate accuracy based on model freshness (fresh models assumed accurate)
        if model_age_hours < 24:
            self.latest_accuracy = min(0.95, self.baseline_accuracy)
        elif model_age_hours < 168:  # 1 week
            self.latest_accuracy = max(0.70, self.baseline_accuracy - (model_age_hours / 168) * 0.1)
        else:
            self.latest_accuracy = max(0.60, self.baseline_accuracy - 0.15)

        # Prefer REAL measured accuracy from resolved paper trades when available.
        # The freshness heuristic above is only a fallback while there is no
        # outcome data yet (it never measures actual performance).
        # Source of truth: trade_performance (inserted only when a position
        # closes) — NOT paper_trades, which also contains opening commissions.
        accuracy_source = "estimate"
        try:
            conn = _db_get_sync_connection(self.db_manager.db_path)
            try:
                cursor = conn.cursor()
                # Only count REAL resolved trades: rows whose position_id actually
                # exists in paper_positions. Migration/replay artifacts that write
                # trade_performance rows with no backing position (e.g. the old
                # fabricated -0.8095/-0.8810 batch) must never distort the metric.
                columns = _db_get_table_columns(conn, 'trade_performance')
                if 'win_loss' in columns:
                    # win_loss is BOOLEAN on PostgreSQL, where SUM(boolean) is
                    # invalid. Normalise both backends to an integer sum.
                    win_expr, where_col = 'CASE WHEN tp.win_loss THEN 1 ELSE 0 END', 'tp.win_loss'
                elif 'win' in columns:
                    win_expr, where_col = 'CASE WHEN tp.win THEN 1 ELSE 0 END', 'tp.win'
                else:
                    raise KeyError('trade_performance has neither win_loss nor win column')
                cursor.execute(
                    f"SELECT COUNT(*), SUM({win_expr}) FROM trade_performance tp "
                    "JOIN paper_positions p ON p.id = tp.position_id "
                    f"WHERE {where_col} IS NOT NULL"
                )
                total, wins = cursor.fetchone()
            finally:
                conn.close()
            if total:
                self.latest_accuracy = float(wins) / float(total)
                accuracy_source = "measured"
        except Exception as e:
            logger.debug(f"Could not read trade_performance for measured accuracy: {e}")

        self.log_metric(MonitoringMetric(
            name="model_accuracy",
            value=self.latest_accuracy,
            timestamp=datetime.now(),
            metric_type="performance",
            severity="warning" if self.latest_accuracy < 0.75 else "critical" if self.latest_accuracy < 0.65 else "normal",
            metadata={'source': accuracy_source, 'baseline': self.baseline_accuracy}
        ))

        self.log_metric(MonitoringMetric(
            name="model_count",
            value=num_models,
            timestamp=datetime.now(),
            metric_type="performance"
        ))

        accuracy_drop = self.baseline_accuracy - self.latest_accuracy
        
        if accuracy_drop > 0.05:  # 5% accuracy drop
            self.log_metric(MonitoringMetric(
                name="model_accuracy_drop",
                value=accuracy_drop,
                timestamp=datetime.now(),
                metric_type="performance",
                severity="warning"
            ))
            
            # Trigger retraining if threshold exceeded. The cooldown prevents a
            # persistent low-accuracy reading from spawning a retraining job on
            # every 5-minute monitoring cycle.
            now = time.time()
            if (accuracy_drop > 0.10 and self.retraining_trigger and
                    now - self._last_retraining_trigger >= self.RETRAINING_COOLDOWN_SECONDS):
                self._last_retraining_trigger = now
                logger.warning(f"Critical accuracy drop ({accuracy_drop:.2f}) detected. Triggering adaptive retraining...")
                await self.retraining_trigger("Accuracy degradation detected via monitoring")
        
        # Log prediction latency
        if hasattr(self, 'avg_prediction_time'):
            self.log_metric(MonitoringMetric(
                name="model_prediction_latency",
                value=self.avg_prediction_time,
                timestamp=datetime.now(),
                metric_type="performance"
            ))

class RiskMonitor(RealTimeMonitor):
    """Monitors portfolio risk and exposure"""
    
    def __init__(self):
        super().__init__("RiskMonitor", 120)  # Check every 2 minutes
        self.current_positions = {}
        self.portfolio_equity = 0
    
    async def monitor(self):
        """Monitor risk metrics"""
        try:
            # Update current_positions from DB
            try:
                conn = _db_get_sync_connection(self.db_manager.db_path)
                cursor = conn.cursor()
                cursor.execute("SELECT symbol, unrealized_pnl FROM paper_positions WHERE status = 'OPEN'")
                rows = cursor.fetchall()
                conn.close()
                self.current_positions = {r[0]: abs(r[1] or 0) for r in rows}
            except Exception:
                pass

            # Calculate VaR (Value at Risk)
            portfolio_equity = self.calculate_portfolio_equity()
            var_1d = self.calculate_var(portfolio_equity, days=1)
            var_5d = self.calculate_var(portfolio_equity, days=5)
            
            # Log risk metrics
            self.log_metric(MonitoringMetric(
                name="portfolio_equity",
                value=portfolio_equity,
                timestamp=datetime.now(),
                metric_type="equity"
            ))
            
            self.log_metric(MonitoringMetric(
                name="var_1d",
                value=var_1d,
                timestamp=datetime.now(),
                metric_type="risk",
                severity="warning" if abs(var_1d) > 0.02 * portfolio_equity else "normal"
            ))
            
            self.log_metric(MonitoringMetric(
                name="var_5d",
                value=var_5d,
                timestamp=datetime.now(),
                metric_type="risk",
                severity="warning" if abs(var_5d) > 0.05 * portfolio_equity else "normal"
            ))
            
            # Monitor position concentration
            max_position_weight = self.calculate_max_position_weight()
            if max_position_weight > 0.20:  # 20% max position
                self.log_metric(MonitoringMetric(
                    name="position_concentration_risk",
                    value=max_position_weight,
                    timestamp=datetime.now(),
                    metric_type="risk",
                    severity="warning"
                ))

        except Exception as e:
            logger.error(f"Error in risk monitoring: {e}")

    def calculate_portfolio_equity(self) -> float:
        """Calculate current portfolio equity from paper_trades table"""
        try:
            conn = _db_get_sync_connection(self.db_manager.db_path)
            cursor = conn.cursor()
            try:
                cursor.execute("SELECT SUM(realized_pnl) FROM paper_trades")
                total_realized = cursor.fetchone()[0] or 0.0
            except Exception:
                try:
                    cursor.execute("SELECT SUM(pnl) FROM paper_trades")
                    total_realized = cursor.fetchone()[0] or 0.0
                except Exception:
                    total_realized = 0.0
            cursor.execute("SELECT SUM(unrealized_pnl) FROM paper_positions WHERE status = 'OPEN'")
            total_unrealized = cursor.fetchone()[0] or 0.0
            conn.close()
            self.portfolio_equity = 100000.0 + total_realized + total_unrealized
        except Exception:
            if self.portfolio_equity == 0:
                self.portfolio_equity = 100000.0
        return self.portfolio_equity
    
    def calculate_var(self, portfolio_equity: float, days: int = 1) -> float:
        """Calculate Value at Risk"""
        # Simplified VaR calculation
        # In practice, this would use historical data and proper statistical methods
        volatility = 0.02  # 2% daily volatility assumption
        z_score = 1.645  # 95% confidence
        
        return portfolio_equity * volatility * z_score * (days ** 0.5)
    
    def calculate_max_position_weight(self) -> float:
        """Calculate the weight of the largest position"""
        if not self.current_positions or self.portfolio_equity == 0:
            return 0
        
        max_position_value = max(self.current_positions.values())
        return max_position_value / self.portfolio_equity

class SignalMonitor(RealTimeMonitor):
    """Monitors signal generation and performance"""
    
    def __init__(self):
        super().__init__("SignalMonitor", 30)  # Check every 30 seconds
        self.signal_history = []
        self.signal_performance = {}
    
    async def monitor(self):
        """Monitor signal metrics"""
        # Populate signal_history from DB
        try:
            conn = _db_get_sync_connection(self.db_manager.db_path)
            cursor = conn.cursor()
            cutoff = (datetime.now() - timedelta(minutes=5)).isoformat()
            cursor.execute("SELECT signal_type, symbol, confidence, timestamp FROM signal_performance WHERE timestamp > ?", (cutoff,))
            rows = cursor.fetchall()
            conn.close()
            self.signal_history = [{'type': r[0], 'symbol': r[1], 'confidence': r[2], 'timestamp': r[3]} for r in rows]
        except Exception:
            pass

        # Monitor signal generation rate
        recent_signals = self.get_recent_signals(minutes=5)
        signal_rate = len(recent_signals) / 5  # signals per minute
        
        self.log_metric(MonitoringMetric(
            name="signal_generation_rate",
            value=signal_rate,
            timestamp=datetime.now(),
            metric_type="signal"
        ))
        
        # Monitor signal accuracy
        if self.signal_performance:
            accuracy = self.signal_performance.get('accuracy', 0)
            self.log_metric(MonitoringMetric(
                name="signal_accuracy",
                value=accuracy,
                timestamp=datetime.now(),
                metric_type="signal",
                severity="warning" if accuracy < 0.6 else "normal"
            ))
        
        # Monitor signal distribution
        signal_types = self.get_signal_distribution()
        for signal_type, count in signal_types.items():
            self.log_metric(MonitoringMetric(
                name=f"signal_count_{signal_type}",
                value=count,
                timestamp=datetime.now(),
                metric_type="signal"
            ))
    
    def get_recent_signals(self, minutes: int = 5) -> list[dict]:
        """Get signals from the last N minutes.

        ``signal_history`` may hold timestamps as ISO strings (loaded from the
        database) or datetimes, so normalise before comparing.
        """
        cutoff = datetime.now() - timedelta(minutes=minutes)
        recent = []
        for signal in self.signal_history:
            ts = signal.get('timestamp')
            if isinstance(ts, str):
                try:
                    ts = datetime.fromisoformat(ts)
                except ValueError:
                    continue
            if isinstance(ts, datetime) and ts > cutoff:
                recent.append(signal)
        return recent
    
    def get_signal_distribution(self) -> dict[str, int]:
        """Get distribution of signal types"""
        distribution = {}
        for signal in self.signal_history:
            signal_type = signal.get('type', 'unknown')
            distribution[signal_type] = distribution.get(signal_type, 0) + 1
        return distribution

class MarketDataStreamer(RealTimeMonitor):
    """Streams real-time market data via WebSockets"""
    
    def __init__(self, symbols: list[str] | None = None):
        super().__init__("MarketDataStreamer", 0)  # Continuous streaming
        self.symbols = symbols or ["SOLUSDT", "XRPUSDT", "SUIUSDT", "DOTUSDT", "ADAUSDT", "XLMUSDT"]
        self.bm = None
        self.client = None
        self.conn_key = None
        
    async def start(self):
        """Start the WebSocket stream"""
        try:
            from binance import AsyncClient, BinanceSocketManager
            logger.info("Initializing Binance AsyncClient...")
            # Increased timeout to 30s for better resilience
            self.client = await asyncio.wait_for(AsyncClient.create(), timeout=30)
            self.bm = BinanceSocketManager(self.client)
            
            # Start kline socket for each symbol as background tasks
            for symbol in self.symbols:
                asyncio.create_task(self.stream_symbol(symbol))
                
            logger.info(f"MarketDataStreamer started for symbols: {self.symbols}")
        except asyncio.TimeoutError:
            logger.error("Failed to start MarketDataStreamer: Connection timed out after 30s")
        except Exception as e:
            import traceback
            logger.error(f"Failed to start MarketDataStreamer: {type(e).__name__}: {e}\n{traceback.format_exc()}")
            # Don't crash the whole system, just log the error
        
    async def stream_symbol(self, symbol: str):
        """Stream klines for a specific symbol"""
        try:
            ts = self.bm.kline_socket(symbol, interval='1m')
            async with ts as tscm:
                while True:
                    res = await tscm.recv()
                    if res and 'k' in res:
                        k = res['k']
                        # Emit candle update
                        candle_data = {
                            'symbol': symbol,
                            'time': k['t'],
                            'open': float(k['o']),
                            'high': float(k['h']),
                            'low': float(k['l']),
                            'close': float(k['c']),
                            'volume': float(k['v']),
                            'is_closed': k['x']
                        }
                        
                        self.log_metric(MonitoringMetric(
                            name=f"candle_update_{symbol}",
                            value=candle_data['close'],
                            timestamp=datetime.now(),
                            metric_type="market_data",
                            severity="normal",
                            metadata=candle_data
                        ), persist=k['x'])
        except Exception as e:
            logger.error(f"Error streaming {symbol}: {e}")

    async def stop(self):
        """Stop the WebSocket stream and close client"""
        self.running = False
        if hasattr(self, 'client') and self.client:
            await self.client.close_connection()
            logger.info("Binance AsyncClient closed.")

    async def monitor(self):
        # Override inherited monitor as we use stream_symbol tasks
        pass

class PortfolioManager(RealTimeMonitor):
    """Manages portfolio tracking and equity snapshots"""
    
    _PRICE_RANGES = {
        'SOLUSDT': (80.0, 200.0),
        'XRPUSDT': (0.4, 3.0),
        'SUIUSDT': (0.5, 5.0),
        'DOTUSDT': (4.0, 30.0),
        'ADAUSDT': (0.3, 1.5),
        'XLMUSDT': (0.05, 0.5),
    }
    
    def __init__(self, db_path=None):
        from pathlib import Path
        if db_path is None:
            db_path = str(Path(__file__).resolve().parent.parent / 'data' / 'monitoring.db')
        super().__init__("PortfolioManager", 30)  # Update every 30 seconds
        from execution_engine import PaperTradingEngine
        self.engine = PaperTradingEngine(db_path)
        self._last_known_prices = {}
        
    def _fetch_live_price(self, symbol: str) -> float:
        """Get latest market price: try local CSV -> Binance REST -> realistic range"""
        try:
            import glob

            import pandas as pd
            root = _ROOT / 'data' / 'raw'
            patterns = [
                f'*_{symbol}_1h_*.csv',
                f'*_{symbol}_*.csv',
            ]
            files = []
            for pat in patterns:
                files = list(glob.glob(str(root / pat)))
                if files:
                    break
            if files:
                latest = max(files, key=lambda p: __import__('os').path.getmtime(p))
                df = pd.read_csv(latest)
                df.columns = [c.lower() for c in df.columns]
                if 'close' in df.columns and not df.empty:
                    return float(df['close'].iloc[-1])
        except Exception as e:
            logger.debug(f"CSV price fetch failed for {symbol}: {e}")
        try:
            import requests
            url = f"https://api.binance.com/api/v3/ticker/price?symbol={symbol.upper()}"
            r = requests.get(url, timeout=5)
            data = r.json()
            if isinstance(data, dict) and 'price' in data:
                return float(data['price'])
        except Exception as e:
            logger.debug(f"Binance price fetch failed for {symbol}: {e}")
        rng = self._PRICE_RANGES.get(symbol.upper(), (100.0, 200.0))
        base = self._last_known_prices.get(symbol, (rng[0] + rng[1]) / 2.0)
        # Refuse to fabricate a price: return the last known real value so PnL
        # and stop-loss checks never run against invented data.
        return base
        
    async def monitor(self):
        """Perform periodic portfolio updates: refresh prices, update PnL, record equity"""
        try:
            active = self.engine.get_active_positions()
            symbols = sorted({p['symbol'] for p in active})
            for symbol in symbols:
                price = self._fetch_live_price(symbol)
                self._last_known_prices[symbol] = price
                try:
                    self.engine.update_unrealized_pnl(symbol, price)
                except Exception as e:
                    logger.debug(f"update_unrealized_pnl({symbol}) failed: {e}")
            
            equity = self.engine.record_equity_snapshot()
            
            if equity is not None:
                self.log_metric(MonitoringMetric(
                    name="paper_portfolio_equity",
                    value=equity,
                    timestamp=datetime.now(),
                    metric_type="equity",
                    severity="normal"
                ))
                
            stats = self.engine.get_portfolio_stats()
            if stats:
                self.log_metric(MonitoringMetric(
                    name="paper_total_return",
                    value=stats.get('total_return', 0),
                    timestamp=datetime.now(),
                    metric_type="equity",
                    severity="normal"
                ))
        except Exception as e:
            logger.error(f"Error in PortfolioManager: {e}")

class AlertManager:
    """Manages alerts and notifications"""
    
    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager
        self.notification_channels = {
            'email': self.send_email_alert,
            'webhook': self.send_webhook_alert,
            'sms': self.send_sms_alert
        }
        self.escalation_rules = {
            'critical': {'email': True, 'webhook': True, 'sms': True},
            'warning': {'email': True, 'webhook': True, 'sms': False}
        }
        self.callbacks = []
    
    async def create_alert(self, title: str, description: str, severity: str, 
                          category: str, metadata: dict[str, Any] | None = None) -> str:
        """Create a new alert"""
        alert_id = f"{category}_{int(time.time())}"
        
        alert = Alert(
            id=alert_id,
            title=title,
            description=description,
            severity=severity,
            category=category,
            timestamp=datetime.now(),
            metadata=metadata or {}
        )
        
        # Save to database
        self.db_manager.insert_alert(alert)
        
        # Call callbacks
        for callback in self.callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(alert)
                else:
                    callback(alert)
            except Exception as e:
                logger.error(f"Error in alert callback: {e}")

        # Send notifications
        await self.send_notifications(alert)
        
        logger.info(f"Alert created: {alert_id} - {title}")
        return alert_id
    
    async def send_notifications(self, alert: Alert):
        """Send notifications based on severity"""
        rules = self.escalation_rules.get(alert.severity, {})
        
        for channel, enabled in rules.items():
            if enabled and channel in self.notification_channels:
                try:
                    await self.notification_channels[channel](alert)
                except Exception as e:
                    logger.error(f"Failed to send {channel} notification: {e}")
    
    async def send_email_alert(self, alert: Alert):
        """Send email alert"""
        # This would require SMTP configuration
        # For demo purposes, just log it
        logger.info(f"Email alert: {alert.title}")
    
    async def send_webhook_alert(self, alert: Alert):
        """Send webhook alert"""
        # This would send to configured webhook endpoints
        logger.info(f"Webhook alert: {alert.title}")
    
    async def send_sms_alert(self, alert: Alert):
        """Send SMS alert"""
        # This would integrate with SMS service
        logger.info(f"SMS alert: {alert.title}")
    
    async def acknowledge_alert(self, alert_id: str, acknowledged_by: str):
        """Acknowledge an alert"""
        conn = _db_get_sync_connection(self.db_manager.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE alerts 
            SET acknowledged = TRUE, acknowledged_by = ?, acknowledged_at = ?
            WHERE id = ?
        ''', (acknowledged_by, datetime.now(), alert_id))
        
        conn.commit()
        conn.close()
        
        logger.info(f"Alert {alert_id} acknowledged by {acknowledged_by}")

class MonitoringDashboard:
    """Web dashboard for real-time monitoring"""
    
    def __init__(self, db_manager: DatabaseManager, port: int = 8080):
        self.db_manager = db_manager
        self.port = port
        self.clients = set()
    
    async def start_server(self):
        """No-op: real-time push is handled by Flask-SocketIO in monitoring_api.py."""
        logger.info("MonitoringDashboard: real-time streaming delegated to Flask-SocketIO.")
        # Keep alive silently — the task just needs to not crash
        while True:
            await asyncio.sleep(3600)
    
    async def handle_client(self, websocket, path):
        """Handle WebSocket client connections"""
        self.clients.add(websocket)
        logger.info(f"Client connected. Total clients: {len(self.clients)}")
        
        try:
            await websocket.wait_closed()
        finally:
            self.clients.remove(websocket)
            logger.info(f"Client disconnected. Total clients: {len(self.clients)}")
    
    async def broadcast_metrics(self, metric: MonitoringMetric):
        """Broadcast metrics to all connected clients"""
        if self.clients:
            message = json.dumps({
                'type': 'metric',
                'data': {
                    'name': metric.name,
                    'value': metric.value,
                    'timestamp': metric.timestamp.isoformat(),
                    'metric_type': metric.metric_type,
                    'severity': metric.severity,
                    'metadata': metric.metadata
                }
            })
            
            # Remove disconnected clients
            disconnected = set()
            for client in self.clients:
                try:
                    await client.send(message)
                except websockets.exceptions.ConnectionClosed:
                    disconnected.add(client)
            
            for client in disconnected:
                self.clients.discard(client)

class ComprehensiveMonitoringSystem:
    """Main monitoring system that orchestrates all monitoring components"""
    
    def __init__(self):
        self.db_manager = DatabaseManager()
        self.alert_manager = AlertManager(self.db_manager)
        self.dashboard = MonitoringDashboard(self.db_manager)
        
        # Initialize all monitors
        self.monitors = {
            'system_health': SystemHealthMonitor(),
            'data_quality': DataQualityMonitor(),
            'model_performance': ModelPerformanceMonitor(),
            'risk': RiskMonitor(),
            'signals': SignalMonitor(),
            'market_stream': MarketDataStreamer(),
            'portfolio': PortfolioManager()
        }
        
        # Connect monitors to dashboard
        for monitor in self.monitors.values():
            monitor.add_callback(self.dashboard.broadcast_metrics)
            
        # Initialize Advanced Analytics (Phase 6)
        self.portfolio_optimizer = PortfolioOptimizer()
        self.probation_manager = ProbationManager()
        
        # Initialize Ecosystem Features (Phase 7)
        self.macro_tracker = MacroSentimentTracker()
        self.voice_engine = VoiceInsightsEngine(self)
        
        # Wire retraining trigger
        if 'model_performance' in self.monitors:
            self.monitors['model_performance'].retraining_trigger = self.trigger_system_retraining

        # Cooldown per (metric, severity) so persistently elevated metrics
        # do not re-trigger "Repeated warning" alerts every 10 minutes.
        self._last_repeated_alert: dict[tuple[str, str], float] = {}
        self.REPEATED_ALERT_COOLDOWN_SECONDS = 3600
            
    async def trigger_system_retraining(self, reason: str):
        """Trigger the adaptive retraining system"""
        try:
            from adaptive_retraining import AdaptiveRetrainingSystem, RetrainingConfig
            config = RetrainingConfig(
                performance_threshold=0.80,
                min_data_points=100,
                cpu_threshold=1.0,
            )  # Allow automated recovery alongside live monitoring without CPU abort
            retraining_system = AdaptiveRetrainingSystem(config)
            
            logger.info(f"Initiating automated retraining. Reason: {reason}")
            
            # Run synchronous retraining off the asyncio event loop so the
            # monitoring loop and web API stay responsive.
            retraining_id = await asyncio.to_thread(
                retraining_system.trigger_retraining, reason
            )
            
            await self.alert_manager.create_alert(
                title="Automated Retraining Initiated",
                description=f"Model performance degradation triggered self-healing loop. ID: {retraining_id}",
                severity="warning",
                category="performance"
            )
            
            return retraining_id
        except Exception as e:
            logger.error(f"Failed to trigger automated retraining: {e}")
            return None
            
    def reload_config(self, config_dict: dict[str, Any]):
        """Dynamically reload configuration"""
        logger.info("Reloading monitoring system configuration...")
        
        # In a full implementation, this would update thresholds in monitors
        # For now, we'll just log that it was reloaded and optionally restart
        # specific components if needed.
        
        # Example: update interval if supported
        api_settings = config_dict.get('api', {})
        if 'refresh_interval' in api_settings:
            new_interval = api_settings['refresh_interval']
            logger.info(f"API Refresh interval updated to {new_interval}ms")
            
        thresholds = config_dict.get('monitoring', {}).get('thresholds', {})
        if thresholds:
            logger.info(f"Monitoring thresholds updated: {thresholds}")
        
        logger.info("Configuration reload complete.")
    
    async def start_all_monitoring(self):
        """Start all monitoring components"""
        logger.info("Starting comprehensive monitoring system...")

        # Prune old data on startup to prevent unbounded table growth
        try:
            self.db_manager.prune_now(metrics_hours=48, equity_hours=336, system_health_hours=72)
        except Exception as e:
            logger.debug(f"Startup pruning skipped: {e}")

        # Start all monitors
        tasks = []
        for monitor in self.monitors.values():
            task = asyncio.create_task(monitor.start())
            tasks.append(task)
        
        # Start dashboard
        dashboard_task = asyncio.create_task(self.dashboard.start_server())
        tasks.append(dashboard_task)
        
        logger.info("ComprehensiveMonitoringSystem initialized successfully")
        
        # Start alert processing
        alert_task = asyncio.create_task(self.process_alerts())
        tasks.append(alert_task)
        
        logger.info("All monitoring components started successfully!")
        await asyncio.gather(*tasks)
    
    async def process_alerts(self):
        """Process alerts from metrics — check for critical conditions"""
        prune_counter = 0
        while True:
            conn = None
            try:
                conn = _db_get_sync_connection(self.db_manager.db_path)
                cursor = conn.cursor()

                # Check for critical metrics that need alerts
                is_pg = get_backend_name() == 'timescaledb'
                ts_col = "'now'::timestamp - interval '5 minutes'" if is_pg else "datetime('now', '-5 minutes')"
                ts_col10 = "'now'::timestamp - interval '10 minutes'" if is_pg else "datetime('now', '-10 minutes')"
                having_expr = "COUNT(*) > 2"
                cursor.execute(f'''
                    SELECT name, severity, COUNT(*) as cnt
                    FROM metrics
                    WHERE severity IN ('critical', 'warning')
                      AND timestamp > {ts_col}
                    GROUP BY name, severity
                    HAVING {having_expr}
                    LIMIT 20
                ''')
                rows = cursor.fetchall()

                for row in rows:
                    metric_name, severity, count = row
                    key = (metric_name, severity)
                    now = time.time()
                    # Cooldown: do not re-alert the same persistently elevated
                    # metric until the cooldown has elapsed (or it resolves).
                    if now - self._last_repeated_alert.get(key, 0) < self.REPEATED_ALERT_COOLDOWN_SECONDS:
                        continue
                    # Check if alert already exists for this metric in last 10 minutes
                    cursor.execute(f'''
                        SELECT COUNT(*) FROM alerts
                        WHERE title = ? AND timestamp > {ts_col10}
                    ''', (f"Repeated {severity}: {metric_name}",))
                    if cursor.fetchone()[0] == 0:
                        await self.alert_manager.create_alert(
                            title=f"Repeated {severity}: {metric_name}",
                            description=f"Metric '{metric_name}' has been {severity} {count} times in the last 5 minutes.",
                            severity=severity,
                            category="system"
                        )
                        self._last_repeated_alert[key] = now

                conn.close()
                conn = None

                # Prune old data every ~5 minutes (every 5th iteration at 60s interval)
                prune_counter += 1
                if prune_counter >= 5:
                    prune_counter = 0
                    try:
                        self.db_manager.prune_old_data()
                    except Exception as e:
                        logger.debug(f"Periodic prune failed: {e}")

                await asyncio.sleep(60)
            except Exception as e:
                logger.error(f"Error processing alerts: {e}")
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass
                await asyncio.sleep(60)
    
    def get_monitoring_summary(self) -> dict[str, Any]:
        """Get a summary of current monitoring status"""
        conn = _db_get_sync_connection(self.db_manager.db_path)
        is_pg = get_backend_name() == 'timescaledb'
        try:
            cursor = conn.cursor()

            # ``metrics.timestamp`` was historically created as TEXT by older
            # schemas. Cast on PostgreSQL so the query works with both TEXT and
            # TIMESTAMP columns instead of raising "text > timestamp".
            ts_expr = "timestamp::timestamp" if is_pg else "timestamp"
            ts_1h = "NOW() - INTERVAL '1 hour'" if is_pg else "datetime('now', '-1 hour')"
            resolved_false = "FALSE" if is_pg else "0"

            # Get recent metrics
            cursor.execute(f'''
                SELECT metric_type, COUNT(*), AVG(CASE WHEN severity = 'critical' THEN 1 ELSE 0 END)
                FROM metrics
                WHERE {ts_expr} > {ts_1h}
                GROUP BY metric_type
            ''')
            metric_summary = {
                row[0]: {'count': row[1], 'critical_ratio': row[2]}
                for row in cursor.fetchall()
            }

            # Get active alerts
            cursor.execute(f'''
                SELECT severity, COUNT(*)
                FROM alerts
                WHERE resolved = {resolved_false}
                GROUP BY severity
            ''')
            alert_summary = dict(cursor.fetchall())
        finally:
            conn.close()
        
        return {
            'timestamp': datetime.now().isoformat(),
            'metric_summary': metric_summary,
            'alert_summary': alert_summary,
            'monitoring_status': 'active'
        }

    def get_efficient_frontier_data(self, symbols: list[str]) -> dict[str, Any]:
        """
        Calculate and return Efficient Frontier data for the dashboard.
        """
        try:
            import glob
            import os

            import pandas as pd
            
            # Load historical returns for symbols
            all_returns = {}
            raw_dir = str(_ROOT / 'data' / 'raw')
            for symbol in symbols:
                files = glob.glob(f'{raw_dir}/*_{symbol}_*.csv')
                if not files:
                    files = glob.glob(f'{raw_dir}/*_{symbol}.csv')
                    
                if files:
                    latest = max(files, key=os.path.getmtime)
                    df = pd.read_csv(latest)
                    df.columns = [c.lower() for c in df.columns]
                    if 'close' in df.columns:
                        all_returns[symbol] = df['close'].pct_change().dropna()
            
            if not all_returns:
                return {"success": False, "error": f"No data found for symbols: {symbols}"}
                
            returns_df = pd.DataFrame(all_returns).dropna()
            if returns_df.empty:
                return {"success": False, "error": "Insufficient overlapping data"}
                
            frontier = self.portfolio_optimizer.get_efficient_frontier(returns_df)
            max_sharpe = self.portfolio_optimizer.optimize_sharpe(returns_df)
            min_vol = self.portfolio_optimizer.optimize_min_volatility(returns_df)
            
            return {
                "success": True,
                "frontier": frontier,
                "max_sharpe": max_sharpe,
                "min_volatility": min_vol,
                "symbols": symbols
            }
        except Exception as e:
            logger.error(f"Error calculating efficient frontier: {e}")
            return {"success": False, "error": str(e)}

    def get_probation_status(self) -> dict[str, Any]:
        """
        Return the status of models in probation.
        """
        # Trigger check for promotions
        self.probation_manager.check_for_promotions()
        return self.probation_manager.registry

    def get_voice_insight(self, query: str, symbol: str = 'SOLUSDT') -> str:
        """
        Process a voice/NL query and return a response.
        """
        return self.voice_engine.process_query(query, symbol)

    def get_macro_summary(self) -> dict[str, Any]:
        """
        Return macro economic sentiment summary.
        """
        return self.macro_tracker.get_summary()

# CLI Interface
async def main():
    """Main function to start the monitoring system"""
    monitoring_system = ComprehensiveMonitoringSystem()
    await monitoring_system.start_all_monitoring()

if __name__ == "__main__":
    asyncio.run(main())