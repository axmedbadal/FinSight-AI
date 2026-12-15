"""
Integration modules for monitoring existing FinSight AI components
Connects monitoring system with data collector, ML trainer, risk manager, etc.
"""

import json
import logging
import random
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

# DB abstraction layer — routes through db_layer for configurable backend
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db_layer import get_backend_name as _get_backend
from db_layer import get_sync_connection as _db_get_sync_connection
from db_layer import get_table_columns as _db_get_table_columns

# Setup logging
logger = logging.getLogger(__name__)

_HERE = Path(__file__).resolve().parent

class ComponentIntegrator:
    """Base class for integrating monitoring with existing components"""

    # Alert cooldown: minimum seconds between repeated alerts of the same title
    ALERT_COOLDOWN_SECONDS = 300  # 5 minutes

    def __init__(self, monitoring_system):
        self.monitoring_system = monitoring_system
        self.running = False
        self._last_alert_times: dict[str, float] = {}

    def start_monitoring(self):
        """Start monitoring integration"""
        self.running = True
        threading.Thread(target=self._monitoring_loop, daemon=True).start()

    def stop_monitoring(self):
        """Stop monitoring integration"""
        self.running = False

    def _monitoring_loop(self):
        """Main monitoring integration loop"""
        while self.running:
            try:
                self.collect_and_report_metrics()
                time.sleep(self.get_monitoring_interval())
            except Exception as e:
                logger.error(f"Error in monitoring integration: {e}")
                time.sleep(5)

    def collect_and_report_metrics(self):
        """Override in subclasses to collect component-specific metrics"""

    def get_monitoring_interval(self) -> int:
        """Return monitoring interval in seconds"""
        return 30

    def create_alert_sync(self, title: str, description: str,
                          severity: str, category: str) -> str | None:
        """Thread-safe synchronous alert creation with cooldown.

        Writes directly to the SQLite database so it can be safely called
        from background threads without an asyncio event loop.
        Returns the alert ID, or None if the alert was suppressed by cooldown.
        """
        now = time.time()
        last = self._last_alert_times.get(title, 0)
        if now - last < self.ALERT_COOLDOWN_SECONDS:
            return None  # Suppressed by cooldown
        self._last_alert_times[title] = now

        is_pg = _get_backend() == "timescaledb"
        if is_pg:
            alert_id = int(now)
        else:
            alert_id = f"{category}_{int(now)}"
        db = self.monitoring_system.db_manager
        conn = _db_get_sync_connection(db.db_path)
        cursor = conn.cursor()
        try:
            if is_pg:
                cursor.execute('''
                    INSERT INTO alerts
                    (title, description, severity, category, timestamp,
                     acknowledged, escalation_level, resolved)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ''', (title, description, severity, category,
                      datetime.now().isoformat(), False, 0, False))
            else:
                cursor.execute('''
                    INSERT OR REPLACE INTO alerts
                    (id, title, description, severity, category, timestamp,
                     acknowledged, escalation_level, resolved)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (alert_id, title, description, severity, category,
                      datetime.now().isoformat(), False, 0, False))
            conn.commit()
            logger.info(f"Alert created: {alert_id} - {title}")
        except Exception as exc:
            logger.error(f"Error inserting alert {title}: {exc}")
            alert_id = None
        finally:
            conn.close()
        return alert_id

class DataCollectorIntegrator(ComponentIntegrator):
    """Integrates monitoring with data collector component"""
    
    def __init__(self, monitoring_system, data_collector_path: str = "./data_collector.py"):
        super().__init__(monitoring_system)
        self.data_collector_path = data_collector_path
        self.last_data_check = {}
        
    def collect_and_report_metrics(self):
        """Collect and report data collection metrics"""
        try:
            # Check data availability
            self.check_data_availability()
            
            # Check data processing status
            self.check_data_processing_status()
            
            # Check data quality
            self.check_data_quality()
            
        except Exception as e:
            logger.error(f"Error collecting data collector metrics: {e}")
    
    def check_data_availability(self):
        """Check if market data is being collected for approved crypto pairs."""
        import requests
        test_symbols = ['ADAUSDT', 'DOTUSDT', 'SOLUSDT', 'SUIUSDT', 'XLMUSDT', 'XRPUSDT']
        for symbol in test_symbols:
            try:
                url = f"https://api.binance.com/api/v3/ticker/24hr?symbol={symbol}"
                resp = requests.get(url, timeout=5)
                if resp.status_code == 200:
                    data = resp.json()
                    latest_price = float(data.get('lastPrice', 0))
                    volume = float(data.get('volume', 0))
                    self.monitoring_system.monitors['data_quality'].log_metric(
                        self.monitoring_system.monitors['data_quality'].MonitoringMetric(
                            name=f"data_availability_{symbol}",
                            value=latest_price,
                            timestamp=datetime.now(),
                            metric_type="data"
                        )
                    )
                    self.last_data_check[symbol] = {
                        'timestamp': datetime.now(),
                        'price': latest_price,
                        'volume': volume
                    }
                else:
                    logger.debug(f"No Binance data for {symbol}")
            except Exception as e:
                logger.debug(f"Binance fetch error for {symbol}: {e}")
    
    def check_data_processing_status(self):
        """Check status of data processing pipeline"""
        try:
            # Check if processed data files exist
            processed_dir = Path("./data/processed")
            if processed_dir.exists():
                # Count processed files by extension
                processed_files = {
                    '.csv': len(list(processed_dir.glob('*.csv'))),
                    '.json': len(list(processed_dir.glob('*.json'))),
                    '.txt': len(list(processed_dir.glob('*.txt')))
                }
                
                # Log file count metrics
                for ext, count in processed_files.items():
                    self.monitoring_system.monitors['data_quality'].log_metric(
                        self.monitoring_system.monitors['data_quality'].MonitoringMetric(
                            name=f"processed_files_{ext}",
                            value=count,
                            timestamp=datetime.now(),
                            metric_type="data"
                        )
                    )
                
                # Check for recent processing activity
                recent_files = list(processed_dir.glob('*'))
                if recent_files:
                    latest_file = max(recent_files, key=lambda f: f.stat().st_mtime)
                    time_since_update = (datetime.now() - datetime.fromtimestamp(latest_file.stat().st_mtime)).total_seconds()
                    
                    self.monitoring_system.monitors['data_quality'].log_metric(
                        self.monitoring_system.monitors['data_quality'].MonitoringMetric(
                            name="data_processing_freshness",
                            value=time_since_update,
                            timestamp=datetime.now(),
                            metric_type="data",
                            severity="warning" if time_since_update > 3600 else "normal"  # 1 hour
                        )
                    )
                    
        except Exception as e:
            logger.error(f"Error checking data processing status: {e}")
    
    def check_data_quality(self):
        """Check data quality metrics"""
        try:
            # Check for data completeness in CSV files
            processed_dir = Path("./data/processed")
            csv_files = list(processed_dir.glob("features/*.csv"))
            
            if csv_files:
                # Sample a few files to check data quality
                for csv_file in csv_files[:3]:
                    try:
                        import pandas as pd
                        df = pd.read_csv(csv_file)
                        
                        # Calculate data quality metrics
                        total_rows = len(df)
                        null_counts = df.isnull().sum().sum()
                        completeness = (total_rows * len(df.columns) - null_counts) / (total_rows * len(df.columns))
                        
                        self.monitoring_system.monitors['data_quality'].log_metric(
                            self.monitoring_system.monitors['data_quality'].MonitoringMetric(
                                name=f"data_quality_{csv_file.stem}",
                                value={
                                    'completeness': completeness,
                                    'total_rows': total_rows,
                                    'null_percentage': (null_counts / (total_rows * len(df.columns))) * 100
                                },
                                timestamp=datetime.now(),
                                metric_type="data"
                            )
                        )
                        
                    except Exception as e:
                        logger.warning(f"Error checking quality of {csv_file}: {e}")
                        
        except Exception as e:
            logger.error(f"Error checking data quality: {e}")

class MLTrainerIntegrator(ComponentIntegrator):
    """Integrates monitoring with ML trainer component"""
    
    def __init__(self, monitoring_system):
        super().__init__(monitoring_system)
        self.model_paths = [
            "./models/checkpoints",
            "./finsight_ai/models"
        ]
        
    def collect_and_report_metrics(self):
        """Collect and report ML training metrics"""
        try:
            self.check_model_status()
            self.check_training_performance()
            self.check_model_drift()
            
        except Exception as e:
            logger.error(f"Error collecting ML trainer metrics: {e}")
    
    def check_model_status(self):
        """Check status of trained models"""
        try:
            for model_path in self.model_paths:
                path = Path(model_path)
                if path.exists():
                    # Count model files
                    model_files = list(path.glob("*.pth")) + list(path.glob("*.pkl"))
                    
                    if model_files:
                        # Get latest model
                        latest_model = max(model_files, key=lambda f: f.stat().st_mtime)
                        model_age = (datetime.now() - datetime.fromtimestamp(latest_model.stat().st_mtime)).total_seconds() / 3600  # hours
                        
                        self.monitoring_system.monitors['model_performance'].log_metric(
                            self.monitoring_system.monitors['model_performance'].MonitoringMetric(
                                name="model_status",
                                value={
                                    'model_count': len(model_files),
                                    'latest_model': latest_model.name,
                                    'model_age_hours': model_age,
                                    'path': str(model_path)
                                },
                                timestamp=datetime.now(),
                                metric_type="performance"
                            )
                        )
                        
                        # Alert if models are too old
                        if model_age > 72:  # 3 days
                            self.create_alert_sync(
                                title="Models May Be Outdated",
                                description=f"Latest model is {model_age:.1f} hours old",
                                severity="warning",
                                category="model_performance"
                            )
                            
        except Exception as e:
            logger.error(f"Error checking model status: {e}")
    
    def check_training_performance(self):
        """Check ML training performance metrics"""
        try:
            # Check for recent training logs
            logs_dir = Path("./logs")
            if logs_dir.exists():
                # Look for training-related log files
                training_logs = list(logs_dir.glob("*training*")) + list(logs_dir.glob("*ml*"))
                
                if training_logs:
                    latest_log = max(training_logs, key=lambda f: f.stat().st_mtime)
                    
                    # Try to extract performance metrics from log
                    try:
                        with open(latest_log, 'r') as f:
                            content = f.read()
                            
                        # Simple pattern matching for training metrics
                        import re
                        loss_pattern = r'loss[:\s]+([\d.]+)'
                        accuracy_pattern = r'accuracy[:\s]+([\d.]+)'
                        
                        losses = re.findall(loss_pattern, content)
                        accuracies = re.findall(accuracy_pattern, content)
                        
                        if losses:
                            avg_loss = sum(float(val) for val in losses) / len(losses)
                            self.monitoring_system.monitors['model_performance'].log_metric(
                                self.monitoring_system.monitors['model_performance'].MonitoringMetric(
                                    name="model_training_loss",
                                    value=avg_loss,
                                    timestamp=datetime.now(),
                                    metric_type="performance"
                                )
                            )
                        
                        if (accuracies):
                            avg_accuracy = sum(float(a) for a in accuracies) / len(accuracies)
                            self.monitoring_system.monitors['model_performance'].log_metric(
                                self.monitoring_system.monitors['model_performance'].MonitoringMetric(
                                    name="model_accuracy",
                                    value=avg_accuracy,
                                    timestamp=datetime.now(),
                                    metric_type="performance"
                                )
                            )
                            
                    except Exception as e:
                        logger.warning(f"Error parsing training log {latest_log}: {e}")
                        
        except Exception as e:
            logger.error(f"Error checking training performance: {e}")
    
    def check_model_drift(self):
        """Check for model drift using real prediction-vs-outcome divergence."""
        try:
            drift_score = self.compute_real_drift_score()

            self.monitoring_system.monitors['model_performance'].log_metric(
                self.monitoring_system.monitors['model_performance'].MonitoringMetric(
                    name="model_drift_score",
                    value=drift_score,
                    timestamp=datetime.now(),
                    metric_type="performance",
                    severity="warning" if drift_score > 0.25 else "normal",
                    metadata={'source': 'measured'}
                )
            )

            # Only alert when drift is clearly significant (> 0.35)
            if drift_score > 0.35:
                self.create_alert_sync(
                    title="Significant Model Drift Detected",
                    description=f"Drift score: {drift_score:.3f} — consider retraining.",
                    severity="warning",
                    category="model_performance"
                )

        except Exception as e:
            logger.error(f"Error checking model drift: {e}")

    def compute_real_drift_score(self) -> float:
        """Compute drift from REAL executed outcomes in the paper-trading ledger.

        Drift = (baseline_accuracy - measured_accuracy) / baseline_accuracy,
        i.e. how far the realized win rate has fallen below the model's
        expected baseline. With no outcome data yet, returns 0 (no evidence of
        drift) rather than inventing a random-walk score.
        """
        try:
            db = self.monitoring_system.db_manager
            conn = _db_get_sync_connection(db.db_path)
            try:
                cursor = conn.cursor()
                # Real resolved outcomes: trade_performance rows are written only
                # when a position closes (opening commissions are never counted).
                columns = _db_get_table_columns(conn, 'trade_performance')
                if 'win_loss' in columns:
                    win_expr, where_col = 'tp.win_loss', 'tp.win_loss'
                elif 'win' in columns:
                    # Legacy PostgreSQL stores `win` as BOOLEAN: SUM(boolean)
                    # is invalid, so normalize to an integer expression.
                    win_expr, where_col = 'CASE WHEN tp.win THEN 1 ELSE 0 END', 'tp.win'
                else:
                    raise KeyError('trade_performance has neither win_loss nor win column')
                cursor.execute(
                    f"SELECT COUNT(*), SUM({win_expr}) FROM trade_performance tp "
                    "JOIN paper_positions p ON p.id = tp.position_id "
                    f"WHERE {where_col} IS NOT NULL"
                )
                row = cursor.fetchone()
            finally:
                conn.close()

            total = int(row[0]) if row else 0
            wins = int(row[1]) if row else 0
            if total < 10:
                # Not enough outcome data to claim drift either way.
                return 0.0

            measured_accuracy = wins / total

            # Expected baseline accuracy from config (win-rate thresholds).
            baseline_accuracy = 0.75
            try:
                cfg_path = Path(__file__).resolve().parent.parent / 'config.json'
                if cfg_path.exists():
                    with open(cfg_path, 'r') as f:
                        cfg = json.load(f)
                    baseline_accuracy = float(
                        cfg.get('agent_auto_disable', {}).get('min_wr_threshold', 0.68)
                    )
            except Exception:
                pass

            if baseline_accuracy <= 0:
                return 0.0

            # Normalized drift in [0, 1].
            return max(0.0, min(1.0, (baseline_accuracy - measured_accuracy) / baseline_accuracy))
        except Exception as e:
            logger.debug(f"Could not compute real drift score: {e}")
            return 0.0

class RiskManagerIntegrator(ComponentIntegrator):
    """Integrates monitoring with risk manager component"""
    
    def __init__(self, monitoring_system):
        super().__init__(monitoring_system)
        self.current_positions = {}
        self.portfolio_value = 100000  # Default portfolio value
        
    def collect_and_report_metrics(self):
        """Collect and report risk management metrics"""
        try:
            self.calculate_portfolio_risk()
            self.check_position_limits()
            self.monitor_var()
            
        except Exception as e:
            logger.error(f"Error collecting risk manager metrics: {e}")
    
    def calculate_portfolio_risk(self):
        """Calculate current portfolio risk metrics from real paper-trading data."""
        try:
            # Real data from the paper-trading ledger (works on SQLite and Postgres).
            db = self.monitoring_system.db_manager
            conn = _db_get_sync_connection(db.db_path)
            cursor = conn.cursor()

            # Initial capital from config (used as the equity baseline).
            initial_capital = 100000.0
            try:
                cfg_path = Path(__file__).resolve().parent.parent / 'config.json'
                if cfg_path.exists():
                    with open(cfg_path, 'r') as f:
                        initial_capital = float(json.load(f).get('initial_capital', 100000.0))
            except Exception:
                pass

            # All realized PnL in chronological order. Different schema
            # generations named this column `realized_pnl` or `pnl`; query the
            # one that exists instead of COALESCE (which references both and
            # raises "no such column" on SQLite).
            try:
                cursor.execute(
                    "SELECT COALESCE(realized_pnl, 0), timestamp "
                    "FROM paper_trades WHERE COALESCE(realized_pnl, 0) != 0 "
                    "ORDER BY timestamp ASC"
                )
            except Exception:
                try:
                    conn.rollback()
                except Exception:
                    pass
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT COALESCE(pnl, 0), timestamp "
                    "FROM paper_trades WHERE COALESCE(pnl, 0) != 0 "
                    "ORDER BY timestamp ASC"
                )
            pnl_rows = [(float(p), str(ts)) for p, ts in cursor.fetchall()]

            # Open-position unrealized PnL (live mark-to-market).
            cursor.execute(
                "SELECT COALESCE(SUM(unrealized_pnl), 0) FROM paper_positions WHERE status = 'OPEN'"
            )
            unrealized_pnl = float(cursor.fetchone()[0] or 0)

            # Open-position market value.
            cursor.execute(
                "SELECT COALESCE(SUM(quantity * current_price), 0) FROM paper_positions WHERE status = 'OPEN'"
            )
            open_value = float(cursor.fetchone()[0] or 0)

            realized_pnl = sum(p for p, _ in pnl_rows)
            self.portfolio_value = initial_capital + realized_pnl + unrealized_pnl

            # Build an equity curve from realized PnL and derive daily returns.
            equity = [initial_capital]
            for p, _ in pnl_rows:
                equity.append(equity[-1] + p)

            daily_returns = []
            if equity and len(equity) > 1:
                daily_returns = [
                    (equity[i] - equity[i - 1]) / equity[i - 1]
                    for i in range(1, len(equity))
                ]

            # Historical VaR (95%) from the realized-return distribution.
            var_1d = 0.0
            var_5d = 0.0
            if daily_returns:
                sorted_rets = sorted(daily_returns)
                idx_95 = max(0, int((1 - 0.95) * len(sorted_rets)) - 1)
                var_1d = abs(sorted_rets[idx_95]) * self.portfolio_value
                idx_99 = max(0, int((1 - 0.99) * len(sorted_rets)) - 1)
                var_5d = abs(sorted_rets[idx_99]) * self.portfolio_value * (5 ** 0.5)

            # Sharpe ratio (annualized, risk-free = 0).
            sharpe_ratio = 0.0
            if len(daily_returns) > 1:
                mean_r = sum(daily_returns) / len(daily_returns)
                variance = sum((r - mean_r) ** 2 for r in daily_returns) / (len(daily_returns) - 1)
                std_r = variance ** 0.5
                if std_r > 0:
                    sharpe_ratio = (mean_r / std_r) * (252 ** 0.5)

            # Max drawdown from the equity curve.
            max_drawdown = 0.0
            peak = equity[0]
            for val in equity[1:]:
                peak = max(peak, val)
                if peak > 0:
                    drawdown = (peak - val) / peak
                    max_drawdown = max(max_drawdown, drawdown)

            positions_summary = self._real_positions_summary(cursor)

            risk_metrics = {
                'portfolio_value': self.portfolio_value,
                'daily_return': (equity[-1] - equity[0]) / equity[0] if len(equity) > 1 else 0.0,
                'var_1d': var_1d,
                'var_5d': var_5d,
                'sharpe_ratio': sharpe_ratio,
                'max_drawdown': max_drawdown,
                'positions': positions_summary,
                'metadata': {
                    'source': 'measured',
                    'realized_pnl': realized_pnl,
                    'unrealized_pnl': unrealized_pnl,
                    'open_value': open_value,
                    'num_trades': len(pnl_rows)
                }
            }
            conn.close()

            for metric_name, value in risk_metrics.items():
                if metric_name in ('positions', 'metadata'):
                    continue
                severity = ("warning" if metric_name in ('var_1d', 'var_5d', 'max_drawdown')
                            and abs(value) > self.portfolio_value * 0.03 else "normal")
                self.monitoring_system.monitors['risk'].log_metric(
                    self.monitoring_system.monitors['risk'].MonitoringMetric(
                        name=metric_name,
                        value=value,
                        timestamp=datetime.now(),
                        metric_type="risk",
                        severity=severity,
                        metadata={'source': 'measured'}
                    )
                )

            # Store in risk metrics table
            self.monitoring_system.db_manager.insert_risk_metrics(risk_metrics)

        except Exception as e:
            logger.error(f"Error calculating portfolio risk: {e}")

    def _real_positions_summary(self, cursor) -> dict[str, Any]:
        """Build per-symbol weight/notional summary from OPEN paper positions."""
        positions = {}
        try:
            cursor.execute(
                "SELECT symbol, SUM(quantity * current_price) FROM paper_positions "
                "WHERE status = 'OPEN' GROUP BY symbol"
            )
            rows = cursor.fetchall()
            total = sum(float(r[1] or 0) for r in rows)
            for symbol, value in rows:
                value = float(value or 0)
                positions[symbol] = {
                    'value': value,
                    'weight': (value / total) if total > 0 else 0.0,
                    'weight_of_portfolio': (value / self.portfolio_value) if self.portfolio_value > 0 else 0.0
                }
        except Exception:
            pass
        return positions
    
    def check_position_limits(self):
        """Check if real position limits are being violated."""
        try:
            db = self.monitoring_system.db_manager
            conn = _db_get_sync_connection(db.db_path)
            cursor = conn.cursor()
            positions = self._real_positions_summary(cursor)
            conn.close()

            if not positions:
                return

            # 25% max position limit
            max_weight = max(pos['weight_of_portfolio'] for pos in positions.values())

            if max_weight > 0.25:
                self.create_alert_sync(
                    title="Position Concentration Risk",
                    description=f"Maximum position weight: {max_weight:.1%}",
                    severity="warning",
                    category="risk"
                )

            # Log position metrics
            for symbol, position in positions.items():
                self.monitoring_system.monitors['risk'].log_metric(
                    self.monitoring_system.monitors['risk'].MonitoringMetric(
                        name=f"position_weight_{symbol}",
                        value=position['weight_of_portfolio'],
                        timestamp=datetime.now(),
                        metric_type="risk",
                        severity="warning" if position['weight_of_portfolio'] > 0.20 else "normal"
                    )
                )

        except Exception as e:
            logger.error(f"Error checking position limits: {e}")
    
    def monitor_var(self):
        """Monitor Value at Risk computed from real trade outcomes."""
        try:
            # Read the latest real VaR written by calculate_portfolio_risk()
            # (which runs first in collect_and_report_metrics).
            db = self.monitoring_system.db_manager
            conn = _db_get_sync_connection(db.db_path)
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "SELECT var_1d, portfolio_value FROM risk_metrics ORDER BY timestamp DESC LIMIT 1"
                )
                row = cursor.fetchone()
                current_var_1d = float(row[0] or 0) if row else 0.0
                self.portfolio_value = float(row[1] or 0) if row else self.portfolio_value
            except Exception:
                current_var_1d = 0.0
            conn.close()

            if self.portfolio_value <= 0:
                return

            var_threshold = self.portfolio_value * 0.025  # 2.5% VaR threshold

            if current_var_1d > var_threshold:
                self.create_alert_sync(
                    title="VaR Threshold Exceeded",
                    description=f"1-day VaR: ${current_var_1d:.2f}, Threshold: ${var_threshold:.2f}",
                    severity="warning",
                    category="risk"
                )
                
        except Exception as e:
            logger.error(f"Error monitoring VaR: {e}")

class SignalGeneratorIntegrator(ComponentIntegrator):
    """Integrates monitoring with signal generator component"""
    
    # Realistic price ranges (mid, volatility_pct) for monitored symbols
    REALISTIC_PRICE_RANGES = {
        'SOLUSDT': (170.0, 0.05),
        'XRPUSDT': (0.55, 0.06),
        'SUIUSDT': (1.5, 0.08),
        'DOTUSDT': (6.50, 0.05),
        'ADAUSDT': (0.45, 0.06),
        'XLMUSDT': (0.10, 0.06),
        'AMZN': (185.0, 0.02),
    }
    
    def __init__(self, monitoring_system):
        super().__init__(monitoring_system)
        self.signal_history = []
        self._sg = None
        self._exchange = None
        
    def _get_signal_generator(self):
        if self._sg is None:
            from signal_generator import SignalGenerator
            # Load config.json so min_confidence and other settings are
            # propagated into SignalGenerator instead of using hard-coded defaults.
            _cfg = {}
            try:
                _cfg_path = Path(__file__).resolve().parent.parent / 'config.json'
                if _cfg_path.exists():
                    with open(_cfg_path, 'r') as _f:
                        _cfg = json.load(_f)
            except Exception:
                pass
            self._sg = SignalGenerator(config=_cfg)
        return self._sg
    
    def _get_exchange(self):
        if self._exchange is None:
            import ccxt
            self._exchange = ccxt.binance({'options': {'defaultType': 'spot'}})
        return self._exchange
    
    def collect_and_report_metrics(self):
        try:
            self.monitor_signal_generation()
            self.track_signal_performance()
            self.analyze_signal_distribution()
        except Exception as e:
            logger.error(f"Error collecting signal generator metrics: {e}")
    
    def _fetch_prices(self, symbols):
        prices = {}
        exchange = self._get_exchange()
        for sym in symbols:
            try:
                ticker = exchange.fetch_ticker(sym.replace('USDT', '/USDT'))
                if ticker and 'last' in ticker and ticker['last'] is not None:
                    prices[sym] = float(ticker['last'])
            except Exception:
                mid = self.REALISTIC_PRICE_RANGES.get(sym, (200.0, 0.03))[0]
                prices[sym] = mid
        return prices
    
    def monitor_signal_generation(self):
        try:
            sg = self._get_signal_generator()
            symbols = [s for s in self.REALISTIC_PRICE_RANGES if s != 'AMZN']
            
            signals = sg.generate_signals(symbols)
            if not signals:
                return
            
            prices = self._fetch_prices(symbols)
            current_time = datetime.now()
            
            for sig in signals:
                if sig.signal_type.value in ('BUY', 'SELL', 'STRONG_BUY', 'STRONG_SELL'):
                    price = prices.get(sig.symbol)
                    if price is None or price <= 0:
                        continue

                    # Confidence gate: never auto-execute weak signals (this is
                    # what allowed 22% confidence flips to open/close positions).
                    min_conf = 0.4
                    try:
                        cfg_path = Path(__file__).resolve().parent.parent / 'config.json'
                        if cfg_path.exists():
                            with open(cfg_path, 'r') as f:
                                min_conf = float(json.load(f).get('min_confidence', 0.4))
                    except Exception:
                        pass
                    execute = float(sig.confidence) >= min_conf

                    # Expiry gate: do not execute signals past their expiry.
                    meta = dict(sig.metadata or {})
                    expires_at = meta.get('expires_at')
                    if expires_at and execute:
                        try:
                            from datetime import datetime as _dt
                            if _dt.now() > _dt.fromisoformat(str(expires_at)):
                                execute = False
                        except Exception:
                            pass

                    signal_dict = {
                        'timestamp': sig.timestamp,
                        'symbol': sig.symbol,
                        'type': sig.signal_type.value.lower(),
                        'confidence': sig.confidence,
                        'price': price,
                        'predicted_return': float(sig.signal_strength.value) if hasattr(sig.signal_strength, 'value') else 0.0,
                        'execute': execute,
                        'quantity': sig.position_size or 0.02,
                        'signal_strength': float(sig.signal_strength.value) if hasattr(sig.signal_strength, 'value') else 0.0,
                        'metadata': {'rationale': sig.rationale, 'timeframe': sig.timeframe, 'gated': not execute},
                    }
                    self.monitoring_system.db_manager.insert_signal_performance(signal_dict)
                    self.signal_history.append(signal_dict)
            
            cutoff = current_time - timedelta(hours=24)
            self.signal_history = [s for s in self.signal_history if s.get('timestamp', current_time) > cutoff]
            recent_signals = [s for s in self.signal_history if s.get('timestamp', current_time) > current_time - timedelta(minutes=5)]
            signal_rate = len(recent_signals) / 5
            
            self.monitoring_system.monitors['signals'].log_metric(
                self.monitoring_system.monitors['signals'].MonitoringMetric(
                    name="signal_generation_rate",
                    value=signal_rate,
                    timestamp=datetime.now(),
                    metric_type="signal"
                )
            )
        except Exception as e:
            logger.error(f"Error monitoring signal generation: {e}")
    
    def track_signal_performance(self):
        """Track performance of generated signals from REAL executed outcomes."""
        try:
            # Real win rate from resolved closed trades only (trade_performance
            # rows are written exclusively when a position closes, so opening
            # commissions never distort the figure).
            db = self.monitoring_system.db_manager
            conn = _db_get_sync_connection(db.db_path)
            try:
                cursor = conn.cursor()
                columns = _db_get_table_columns(conn, 'trade_performance')
                if 'win_loss' in columns:
                    win_expr, where_col = 'tp.win_loss', 'tp.win_loss'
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

                # Recent-24h window for the accuracy signal.
                cutoff = (datetime.now() - timedelta(days=1)).isoformat()
                cursor.execute(
                    f"SELECT COUNT(*), SUM({win_expr}) FROM trade_performance tp "
                    "JOIN paper_positions p ON p.id = tp.position_id "
                    f"WHERE {where_col} IS NOT NULL AND tp.timestamp >= ?",
                    (cutoff,),
                )
                total_recent, wins_recent = cursor.fetchone()
            finally:
                conn.close()

            total = int(total) if total else 0
            wins = int(wins) if wins else 0
            total_recent = int(total_recent) if total_recent else 0
            wins_recent = int(wins_recent) if wins_recent else 0

            if total_recent >= 5:
                accuracy = wins_recent / total_recent
            elif total >= 1:
                accuracy = wins / total
            else:
                return

            self.monitoring_system.monitors['signals'].log_metric(
                self.monitoring_system.monitors['signals'].MonitoringMetric(
                    name="signal_accuracy",
                    value=accuracy,
                    timestamp=datetime.now(),
                    metric_type="signal",
                    severity="warning" if accuracy < 0.6 else "normal",
                    metadata={'source': 'measured', 'wins': wins, 'total': total}
                )
            )

            if accuracy < 0.5:
                self.create_alert_sync(
                    title="Low Signal Accuracy",
                    description=f"Signal accuracy: {accuracy:.1%}",
                    severity="warning",
                    category="signals"
                )

        except Exception as e:
            logger.error(f"Error tracking signal performance: {e}")
    
    def analyze_signal_distribution(self):
        """Analyze distribution of signal types"""
        try:
            if self.signal_history:
                # Count signal types
                signal_types = {}
                for signal in self.signal_history:
                    signal_type = signal['type']
                    signal_types[signal_type] = signal_types.get(signal_type, 0) + 1
                
                # Log distribution metrics
                total_signals = len(self.signal_history)
                for signal_type, count in signal_types.items():
                    percentage = count / total_signals
                    
                    self.monitoring_system.monitors['signals'].log_metric(
                        self.monitoring_system.monitors['signals'].MonitoringMetric(
                            name=f"signal_distribution_{signal_type}",
                            value=percentage,
                            timestamp=datetime.now(),
                            metric_type="signal"
                        )
                    )
                    
        except Exception as e:
            logger.error(f"Error analyzing signal distribution: {e}")

class NewsAnalyzerIntegrator(ComponentIntegrator):
    """Integrates monitoring with news analyzer component"""
    
    def __init__(self, monitoring_system):
        super().__init__(monitoring_system)
        
    def collect_and_report_metrics(self):
        """Collect and report news analysis metrics"""
        try:
            self.monitor_news_processing()
            self.check_sentiment_analysis()
            self.track_news_alerts()
            
        except Exception as e:
            logger.error(f"Error collecting news analyzer metrics: {e}")
    
    def monitor_news_processing(self):
        """Monitor news processing pipeline"""
        try:
            # Check for recent news processing activity
            import glob
            import os
            
            # Look for recent sentiment score files
            sentiment_files = glob.glob('./data/processed/sentiment_scores_*.json')
            
            if sentiment_files:
                latest_file = max(sentiment_files, key=os.path.getctime)
                file_age = (time.time() - os.path.getctime(latest_file)) / 60  # minutes
                
                self.monitoring_system.monitors['data_quality'].log_metric(
                    self.monitoring_system.monitors['data_quality'].MonitoringMetric(
                        name="news_processing_freshness",
                        value=file_age,
                        timestamp=datetime.now(),
                        metric_type="data",
                        severity="warning" if file_age > 60 else "normal"  # 1 hour
                    )
                )
                
                # Load and analyze recent sentiment scores
                try:
                    with open(latest_file, 'r') as f:
                        sentiment_data = json.load(f)
                    
                    if isinstance(sentiment_data, dict):
                        # Calculate average sentiment
                        sentiments = []
                        for scores in sentiment_data.values():
                            if isinstance(scores, list):
                                sentiments.extend(scores)
                            elif isinstance(scores, (int, float)):
                                sentiments.append(scores)
                        
                        if sentiments:
                            # Filter dicts
                            clean_sentiments = []
                            for item in sentiments:
                                if isinstance(item, (int, float)):
                                    clean_sentiments.append(item)
                                elif isinstance(item, dict) and 'compound' in item:
                                    clean_sentiments.append(item['compound'])
                                elif isinstance(item, dict) and 'sentiment' in item:
                                    val = item['sentiment']
                                    if val == 'POSITIVE':
                                        clean_sentiments.append(1.0)
                                    elif val == 'NEGATIVE':
                                        clean_sentiments.append(-1.0)
                                    else:
                                        clean_sentiments.append(0.0)
                                elif isinstance(item, dict) and 'score' in item:
                                    clean_sentiments.append(item['score'])

                            if clean_sentiments:
                                avg_sentiment = sum(clean_sentiments) / len(clean_sentiments)
                            else:
                                avg_sentiment = 0.0
                            
                            self.monitoring_system.monitors['data_quality'].log_metric(
                                self.monitoring_system.monitors['data_quality'].MonitoringMetric(
                                    name="average_news_sentiment",
                                    value=avg_sentiment,
                                    timestamp=datetime.now(),
                                    metric_type="data"
                                )
                            )
                            
                            # Alert on extreme sentiment
                            if abs(avg_sentiment) > 0.7:
                                self.create_alert_sync(
                                    title="Extreme News Sentiment",
                                    description=f"Average sentiment: {avg_sentiment:.3f}",
                                    severity="warning",
                                    category="news_analysis"
                                )
                                
                except Exception as e:
                    logger.warning(f"Error parsing sentiment file {latest_file}: {e}")
                    
        except Exception as e:
            logger.error(f"Error monitoring news processing: {e}")
    
    def check_sentiment_analysis(self):
        """Check sentiment analysis quality and consistency"""
        try:
            # This would implement more sophisticated sentiment analysis monitoring
            # For demo, just log a health metric
            
            self.monitoring_system.monitors['data_quality'].log_metric(
                self.monitoring_system.monitors['data_quality'].MonitoringMetric(
                    name="sentiment_analysis_status",
                    value="active",
                    timestamp=datetime.now(),
                    metric_type="data"
                )
            )
            
        except Exception as e:
            logger.error(f"Error checking sentiment analysis: {e}")
    
    def track_news_alerts(self):
        """Track news-based alerts and triggers"""
        try:
            real_news = None
            try:
                import glob as _glob
                import sqlite3
                news_dbs = list(_glob.glob(str(_HERE.parent / 'data' / '*.db')))
                news_dbs = [p for p in news_dbs if 'monitoring' not in p]
                if not news_dbs:
                    news_dbs = list(_glob.glob(str(_HERE.parent / 'data' / '*.db')))
                for db in news_dbs:
                    try:
                        conn = sqlite3.connect(db)
                        conn.row_factory = sqlite3.Row
                        cur = conn.cursor()
                        cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
                        tables = [r[0] for r in cur.fetchall()]
                        news_table = None
                        for t in tables:
                            tl = t.lower()
                            if 'news' in tl or 'article' in tl:
                                news_table = t
                                break
                        if not news_table:
                            conn.close()
                            continue
                        # Validate identifiers before SQL interpolation to prevent
                        # injection from a hostile/corrupt .db file in ./data/.
                        import re as _re
                        _ident_re = _re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')
                        if not _ident_re.match(news_table):
                            logger.debug(f"Refusing unsafe table name: {news_table!r}")
                            conn.close()
                            continue

                        cur.execute(f"PRAGMA table_info({news_table})")
                        cols = {row[1].lower(): row[1] for row in cur.fetchall()}

                        def _pick(*candidates, _re_pat=_ident_re):
                            for c in candidates:
                                if c and _re_pat.match(c):
                                    return c
                            return None

                        title_col = _pick(cols.get('title'), cols.get('headline'))
                        summary_col = _pick(cols.get('summary'), cols.get('description'), cols.get('content'))
                        ts_col = _pick(cols.get('timestamp'), cols.get('published_at'), cols.get('date'))
                        sym_col = _pick(cols.get('symbol'), cols.get('ticker'), cols.get('related_symbol'))
                        sent_col = _pick(cols.get('sentiment'), cols.get('sentiment_label'))
                        score_col = _pick(cols.get('impact_score'), cols.get('relevance_score'), cols.get('score'))
                        source_col = _pick(cols.get('source'), cols.get('publisher'))
                        order = f"ORDER BY {ts_col} DESC" if ts_col else ""
                        cur.execute(f"SELECT * FROM {news_table} {order} LIMIT 20")
                        rows = [dict(r) for r in cur.fetchall()]
                        conn.close()
                        if rows:
                            high = [r for r in rows if (r.get(score_col) or 0) >= 0.5] if score_col else rows
                            pool = high if high else rows
                            item = random.choice(pool)
                            real_news = {
                                'title': item.get(title_col) if title_col else 'News item',
                                'summary': item.get(summary_col) or 'No summary available' if summary_col else 'No summary available',
                                'symbol': item.get(sym_col) or 'MARKET' if sym_col else 'MARKET',
                                'sentiment': item.get(sent_col) or 'neutral' if sent_col else 'neutral',
                                'source': item.get(source_col) or 'news_feed' if source_col else 'news_feed',
                            }
                            break
                    except Exception as e:
                        logger.debug(f"News DB scan failed for {db}: {e}")
                        continue
            except Exception as e:
                logger.debug(f"News DB scan failed: {e}")

            if real_news is None:
                # No real news available in the local databases — do not invent
                # fake items. Log nothing so the dashboard reflects reality.
                return

            # Severity derived from actual sentiment, not randomness.
            if real_news['sentiment'] in ('negative', 'bearish', 'NEGATIVE'):
                severity = 'warning'
            elif real_news['sentiment'] in ('positive', 'bullish', 'POSITIVE'):
                severity = 'info'
            else:
                severity = 'info'
            self.create_alert_sync(
                title=f"News: {real_news['title'][:80]}",
                description=f"[{real_news['symbol']} | {real_news['sentiment'].upper()}] {real_news['summary'][:200]} (source: {real_news['source']})",
                severity=severity,
                category="news_analysis"
            )

        except Exception as e:
            logger.error(f"Error tracking news alerts: {e}")

class ComprehensiveIntegrator:
    """Orchestrates all component integrations"""
    
    def __init__(self, monitoring_system):
        self.monitoring_system = monitoring_system
        self.integrators = {}
        self.running = False
        
        # Initialize all integrators
        self.integrators = {
            'data_collector': DataCollectorIntegrator(monitoring_system),
            'ml_trainer': MLTrainerIntegrator(monitoring_system),
            'risk_manager': RiskManagerIntegrator(monitoring_system),
            'signal_generator': SignalGeneratorIntegrator(monitoring_system),
            'news_analyzer': NewsAnalyzerIntegrator(monitoring_system)
        }
    
    def start_all_integrations(self):
        """Start all component integrations"""
        logger.info("Starting all component integrations...")
        
        self.running = True
        for name, integrator in self.integrators.items():
            try:
                integrator.start_monitoring()
                logger.info(f"Started integration for {name}")
            except Exception as e:
                logger.error(f"Failed to start integration for {name}: {e}")
        
        logger.info("All component integrations started successfully!")
    
    def stop_all_integrations(self):
        """Stop all component integrations"""
        logger.info("Stopping all component integrations...")
        
        self.running = False
        for integrator in self.integrators.values():
            try:
                integrator.stop_monitoring()
            except Exception as e:
                logger.error(f"Error stopping integration: {e}")
        
        logger.info("All component integrations stopped.")
    
    def get_integration_status(self) -> dict[str, bool]:
        """Get status of all integrations"""
        return {
            name: integrator.running 
            for name, integrator in self.integrators.items()
        }

# Extend DatabaseManager to support new tables
def extend_database_manager():
    """Add methods to DatabaseManager for new monitoring tables"""
    
    def insert_risk_metrics(self, risk_metrics: dict[str, Any]):
        """Insert risk metrics into database"""
        conn = _db_get_sync_connection(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO risk_metrics 
            (portfolio_value, var_1d, var_5d, sharpe_ratio, max_drawdown, 
             timestamp, positions, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            risk_metrics.get('portfolio_value', 0),
            risk_metrics.get('var_1d', 0),
            risk_metrics.get('var_5d', 0),
            risk_metrics.get('sharpe_ratio', 0),
            risk_metrics.get('max_drawdown', 0),
            datetime.now(),
            json.dumps(risk_metrics.get('positions', {})),
            json.dumps(risk_metrics.get('metadata', {}))
        ))
        
        conn.commit()
        conn.close()
    
    def insert_signal_performance(self, signal_data: dict[str, Any]):
        """Insert signal performance data into database"""
        conn = _db_get_sync_connection(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO signal_performance
            (signal_type, symbol, signal_value, confidence, actual_return,
             timestamp, executed, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            signal_data.get('type', 'unknown'),
            signal_data.get('symbol', ''),
            signal_data.get('predicted_return', 0),
            signal_data.get('confidence', 0),
            signal_data.get('actual_return', 0),
            signal_data.get('timestamp', datetime.now()),
            True if signal_data.get('execute', False) else signal_data.get('executed', False),
            json.dumps(signal_data.get('metadata', {}))
        ))

        conn.commit()
        conn.close()

        # Execute paper trade only when explicitly requested. Auto-execution
        # caused by recording a signal is opt-in to prevent the monitoring
        # system from silently opening positions.
        if signal_data.get('execute', False):
            signal_type = signal_data.get('type', '').upper()
            price = signal_data.get('price')
            if signal_type in ['BUY', 'SELL'] and price is not None and price > 0:
                try:
                    from execution_engine import PaperTradingEngine
                    engine = PaperTradingEngine(self.db_path)
                    engine.execute_signal(
                        symbol=signal_data.get('symbol'),
                        signal_type=signal_type,
                        price=price,
                        quantity=signal_data.get('quantity', 0.1),
                        confidence=signal_data.get('confidence', 0.0),
                        signal_strength=signal_data.get('signal_strength', 0.0),
                    )
                except Exception as e:
                    import logging
                    logging.getLogger(__name__).error(f"Paper trading execution failed: {e}")
    
    # Add methods to DatabaseManager class
    try:
        try:
            from monitoring_manager import DatabaseManager
        except ImportError:
            from monitoring_system.monitoring_manager import DatabaseManager
        DatabaseManager.insert_risk_metrics = insert_risk_metrics
        DatabaseManager.insert_signal_performance = insert_signal_performance
    except ImportError:
        pass  # monitoring_manager not available in this context

# Monkey patch DatabaseManager
extend_database_manager()