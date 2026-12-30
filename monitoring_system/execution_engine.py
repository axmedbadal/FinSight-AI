import json
import logging
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from queue import Queue

from filelock import FileLock as PyFileLock

logger = logging.getLogger(__name__)

# DB abstraction layer — routes through db_layer for configurable backend
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db_layer import get_sync_connection as _db_get_sync_connection
from db_layer import pg_compatible_ddl as _pg_ddl

# Resolve DB path to project root so all components share one database
_HERE = Path(__file__).resolve().parent
_DEFAULT_DB = str(_HERE.parent / 'data' / 'monitoring.db')

# Module-level queue for trade events — monitoring_api.py polls this to push
# real-time trade_executed events to the dashboard.
trade_event_queue: Queue = Queue()

class PaperTradingEngine:
    def __init__(self, db_path=None, portfolio_value: float = 100000.0):
        self.db_path = db_path or _DEFAULT_DB
        self.portfolio_value = float(portfolio_value) if portfolio_value else 100000.0
        self.on_trade_callback = None
        self._ensure_schema()

    def _ensure_schema(self):
        """Create tables and add missing columns for older databases."""
        try:
            os.makedirs(os.path.dirname(self.db_path) or '.', exist_ok=True)
        except Exception as e:
            logger.debug(f"Could not create db directory: {e}")
        conn = self._get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(_pg_ddl('''
                CREATE TABLE IF NOT EXISTS paper_positions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    position_type TEXT NOT NULL,
                    entry_price REAL NOT NULL,
                    quantity REAL NOT NULL,
                    current_price REAL,
                    opened_at TEXT,
                    status TEXT DEFAULT 'OPEN',
                    unrealized_pnl REAL DEFAULT 0.0
                )
            '''))
            cursor.execute(_pg_ddl('''
                CREATE TABLE IF NOT EXISTS paper_trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    trade_type TEXT NOT NULL,
                    price REAL NOT NULL,
                    quantity REAL NOT NULL,
                    realized_pnl REAL DEFAULT 0.0,
                    timestamp TEXT,
                    position_id INTEGER,
                    slippage_applied REAL DEFAULT 0.0
                )
            '''))
            cursor.execute(_pg_ddl('''
                CREATE TABLE IF NOT EXISTS paper_equity_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    total_equity REAL NOT NULL,
                    cash REAL NOT NULL,
                    timestamp TEXT
                )
            '''))
            cursor.execute(_pg_ddl('''
                CREATE TABLE IF NOT EXISTS trade_performance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    position_id INTEGER,
                    win_loss INTEGER,
                    pnl_percent REAL,
                    confidence_at_entry REAL,
                    signal_strength REAL,
                    timestamp TEXT
                )
            '''))

            # Idempotent column migrations for older databases
            def _ensure_column(table, col, decl):
                from db_layer import get_backend_name
                if get_backend_name() == "timescaledb":
                    try:
                        cur2 = conn.cursor()
                        cur2.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {decl}")
                        return
                    except Exception:
                        pass
                try:
                    cur2 = conn.cursor()
                    cur2.execute(f"SELECT * FROM pragma_table_info('{table}')")
                    cols = {row[1] for row in cur2.fetchall()}
                except Exception:
                    if get_backend_name() == "timescaledb":
                        return
                    try:
                        cur2 = conn.cursor()
                        cur2.execute(f"PRAGMA table_info({table})")
                        cols = {row[1] for row in cur2.fetchall()}
                    except Exception:
                        return
                if col not in cols:
                    try:
                        cur2.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
                        logger.info(f"Added column {col} to {table}")
                    except Exception as e:
                        logger.debug(f"ALTER TABLE {table} ADD COLUMN {col} failed: {e}")

            _ensure_column('paper_positions', 'confidence', 'REAL DEFAULT 0.0')
            _ensure_column('paper_positions', 'signal_strength', 'REAL DEFAULT 0.0')
            _ensure_column('paper_positions', 'peak_price', 'REAL DEFAULT NULL')
            _ensure_column('paper_trades', 'slippage_applied', 'REAL DEFAULT 0.0')
            _ensure_column('trade_performance', 'confidence_at_entry', 'REAL DEFAULT 0.0')
            _ensure_column('trade_performance', 'signal_strength', 'REAL DEFAULT 0.0')

            # PostgreSQL migrations: align column names with what the engine expects
            try:
                from db_layer import get_backend_name as _gbn
                if _gbn() == "timescaledb":
                    cur2 = conn.cursor()
                    # paper_positions: add position_type if only `side` exists
                    cur2.execute("SELECT column_name FROM information_schema.columns WHERE table_name='paper_positions' AND column_name='position_type'")
                    if not cur2.fetchone():
                        cur2.execute("ALTER TABLE paper_positions ADD COLUMN position_type VARCHAR")
                        logger.info("Added position_type column to paper_positions (PostgreSQL)")
                    # paper_trades: add trade_type if only `type` exists
                    cur2.execute("SELECT column_name FROM information_schema.columns WHERE table_name='paper_trades' AND column_name='trade_type'")
                    if not cur2.fetchone():
                        cur2.execute("ALTER TABLE paper_trades ADD COLUMN trade_type VARCHAR")
                        logger.info("Added trade_type column to paper_trades (PostgreSQL)")
                    # trade_performance: add win_loss if only `win` exists
                    cur2.execute("SELECT column_name FROM information_schema.columns WHERE table_name='trade_performance' AND column_name='win_loss'")
                    if not cur2.fetchone():
                        cur2.execute("ALTER TABLE trade_performance ADD COLUMN win_loss INTEGER")
                        logger.info("Added win_loss column to trade_performance (PostgreSQL)")
                    # trade_performance: add pnl_percent if only `pnl` exists
                    cur2.execute("SELECT column_name FROM information_schema.columns WHERE table_name='trade_performance' AND column_name='pnl_percent'")
                    if not cur2.fetchone():
                        cur2.execute("ALTER TABLE trade_performance ADD COLUMN pnl_percent REAL")
                        logger.info("Added pnl_percent column to trade_performance (PostgreSQL)")
                    # paper_trades: add position_id
                    cur2.execute("SELECT column_name FROM information_schema.columns WHERE table_name='paper_trades' AND column_name='position_id'")
                    if not cur2.fetchone():
                        cur2.execute("ALTER TABLE paper_trades ADD COLUMN position_id INTEGER")
                        logger.info("Added position_id column to paper_trades (PostgreSQL)")
                    # trade_performance: add position_id
                    cur2.execute("SELECT column_name FROM information_schema.columns WHERE table_name='trade_performance' AND column_name='position_id'")
                    if not cur2.fetchone():
                        cur2.execute("ALTER TABLE trade_performance ADD COLUMN position_id INTEGER")
                        logger.info("Added position_id column to trade_performance (PostgreSQL)")
            except Exception as e:
                logger.debug("PostgreSQL schema migrations skipped: %s", e)

            # Migrate equity -> total_equity for PostgreSQL (migration script created wrong column name)
            try:
                from db_layer import get_backend_name
                if get_backend_name() == "timescaledb":
                    cur2 = conn.cursor()
                    cur2.execute("SELECT column_name FROM information_schema.columns WHERE table_name='paper_equity_history' AND column_name='equity'")
                    if cur2.fetchone():
                        cur2.execute("ALTER TABLE paper_equity_history RENAME COLUMN equity TO total_equity")
                        logger.info("Migrated paper_equity_history: equity -> total_equity")
            except Exception as e:
                logger.debug("equity->total_equity migration skipped: %s", e)

            conn.commit()
        except Exception as e:
            logger.error(f"Schema migration error: {e}")
        finally:
            conn.close()

    def _get_db_connection(self):
        """Connect to configured DB backend (SQLite or TimescaleDB via db_layer)."""
        return _db_get_sync_connection(self.db_path)

    def get_available_cash(self):
        """Calculate available cash = total equity - sum of open position notionals"""
        conn = self._get_db_connection()
        try:
            return self._available_cash_from_cursor(conn.cursor())
        finally:
            conn.close()

    def _available_cash_from_cursor(self, cursor):
        """Compute available cash using an existing cursor/connection.

        Used inside ``execute_signal`` so we do not open (and then close) a
        second connection that may be the same cached connection the caller is
        still using — closing it mid-transaction used to break the insert.
        """
        cursor.execute("SELECT SUM(entry_price * quantity) FROM paper_positions WHERE status = 'OPEN'")
        open_notional = cursor.fetchone()[0] or 0.0
        # Get total equity from last equity snapshot or use portfolio_value
        cursor.execute("SELECT total_equity FROM paper_equity_history ORDER BY id DESC LIMIT 1")
        row = cursor.fetchone()
        total_equity = row[0] if row else self.portfolio_value
        return total_equity - open_notional

    def execute_signal(self, symbol, signal_type, price, quantity=0.1, slippage_pct=0.0005, commission_pct=0.001, confidence=0.0, signal_strength=0.0, quantity_unit='fraction'):
        """Simulate order execution based on a signal with slippage and commission.

        Args:
            quantity_unit: 'fraction' (0.0-1.0 of portfolio value) or 'units' (shares/contracts).
                Default 'fraction' preserves legacy behavior where <=1.0 was treated as a fraction.
        """
        if price is None or price <= 0:
            logger.error(f"Invalid price {price} for {symbol}. Cannot execute.")
            return False

        if quantity is None or quantity <= 0:
            logger.error(f"Invalid quantity {quantity} for {symbol}. Cannot execute.")
            return False

        # Coerce enum/string inputs to plain floats. Callers pass e.g. a
        # SignalStrength enum, which psycopg cannot adapt on PG backends
        # ("can't adapt type 'SignalStrength'") and SQLite would store as a
        # repr blob. Defensive at the boundary so DB writes always receive
        # floats.
        def _as_float(v, default=0.0):
            if v is None:
                return default
            if isinstance(v, bool):
                return float(v)
            if isinstance(v, (int, float)):
                return float(v)
            # Enum / str / anything with .value
            v = getattr(v, 'value', v)
            try:
                return float(v)
            except (TypeError, ValueError):
                return default

        confidence = _as_float(confidence)
        signal_strength = _as_float(signal_strength)

        # Normalize quantity: convert fraction-of-portfolio to absolute units if requested.
        quantity_unit = (quantity_unit or 'fraction').lower()
        if quantity_unit == 'fraction':
            if quantity > 1.0:
                logger.warning(
                    f"quantity={quantity} > 1.0 with unit='fraction'; treating as units instead"
                )
            else:
                cash_per_unit = max(price, 1e-9)
                quantity = (quantity * max(self.portfolio_value, 0.0)) / cash_per_unit

        lock_path = self.db_path + '.lock'
        lock = PyFileLock(lock_path, timeout=30)

        with lock:
            try:
                conn = self._get_db_connection()
                cursor = conn.cursor()
            except Exception as exc:
                # Persistence is mandatory for the paper ledger: if the
                # configured backend is unavailable, fail closed with a
                # sanitized log and propagate so callers report an execution
                # ERROR instead of recording a trade or silently continuing.
                logger.error(
                    "Persistence unavailable; rejecting %s signal for %s (%s)",
                    signal_type,
                    symbol,
                    type(exc).__name__,
                )
                raise

            try:
                # Check if we already have an open position for this symbol
                cursor.execute("SELECT id, position_type, entry_price, quantity, confidence, signal_strength FROM paper_positions WHERE symbol = ? AND status = 'OPEN'", (symbol,))
                existing = cursor.fetchone()

                # Load adaptive slippage parameters from config
                config_path = Path(__file__).resolve().parent.parent / 'config.json'
                base_bps = 5.0
                impact_factor = 10.0
                if config_path.exists():
                    try:
                        with open(config_path, 'r') as f:
                            cfg = json.load(f)
                            base_bps = cfg.get('base_bps', 5.0)
                            impact_factor = cfg.get('impact_factor_bps_per_percent', 10.0)
                    except Exception as e:
                        logger.debug(f"Could not load slippage config: {e}")

                # Calculate adaptive slippage. Treat the order size as a percent of typical daily volume.
                # With normalized units (e.g. 100 shares of a $150 stock = $15000 notional), we approximate
                # the percent of "typical" notional at $100k notional per unit. This keeps slippage realistic
                # regardless of which unit convention the caller used.
                approx_notional = quantity * price
                order_size_percent = (approx_notional / max(self.portfolio_value, 1.0)) * 100.0
                adaptive_slippage_bps = base_bps + (order_size_percent * impact_factor)
                adaptive_slippage_pct = adaptive_slippage_bps / 10000.0

                # Reject trades with excessive slippage
                MAX_SLIPPAGE_PCT = 0.01  # 1% maximum
                if adaptive_slippage_pct > MAX_SLIPPAGE_PCT:
                    logger.warning(f"Slippage {adaptive_slippage_pct:.4%} exceeds {MAX_SLIPPAGE_PCT:.2%} max. Rejecting {signal_type} on {symbol}")
                    conn.commit()
                    return False

                if existing:
                    pos_id, pos_type, entry_price, pos_qty, confidence_at_entry, signal_strength_at_entry = existing
                    if confidence_at_entry is None:
                        confidence_at_entry = 0.0
                    if signal_strength_at_entry is None:
                        signal_strength_at_entry = 0.0

                    # Load stop-loss / take-profit bounds so an opposite-signal
                    # close can never fill worse than the risk limits would allow.
                    stop_loss_pct = 0.02
                    take_profit_pct = 0.03
                    try:
                        sl_cfg = Path(__file__).resolve().parent.parent / 'config.json'
                        if sl_cfg.exists():
                            with open(sl_cfg, 'r') as f:
                                _cfg = json.load(f)
                            stop_loss_pct = _cfg.get('stop_loss', 0.02)
                            take_profit_pct = _cfg.get('take_profit', 0.03)
                    except Exception:
                        pass

                    # If signal opposes current position, close the position
                    if pos_type != signal_type:
                        # Minimum-hold guard: refuse to flip a position that was
                        # just opened (whipsaw protection). Only stop-loss /
                        # take-profit exits bypass this guard via update_unrealized_pnl.
                        try:
                            from datetime import datetime as _dt
                            from datetime import timedelta as _td
                            # Reuse the transaction cursor: opening a second
                            # connection would return the same cached object and
                            # closing it would break this transaction.
                            cursor.execute("SELECT opened_at FROM paper_positions WHERE id = ?", (pos_id,))
                            _row = cursor.fetchone()
                            if _row and _row[0]:
                                opened_dt = _row[0]
                                if isinstance(opened_dt, str):
                                    opened_dt = _dt.fromisoformat(opened_dt)
                                min_hold_s = 300  # 5 minutes
                                if _dt.now() - opened_dt < _td(seconds=min_hold_s):
                                    logger.info(
                                        f"Position {pos_id} ({symbol}) held <{min_hold_s}s; "
                                        f"ignoring opposite {signal_type} signal (whipsaw guard)"
                                    )
                                    return False
                        except Exception as _e:
                            logger.debug(f"Min-hold guard skipped: {_e}")

                        # Apply slippage on exit: BUY exit decreases price, SELL exit increases price
                        closed_price = price * (1 - adaptive_slippage_pct) if pos_type == 'BUY' else price * (1 + adaptive_slippage_pct)

                        # Clamp the fill to stop-loss/take-profit so a flip-flop
                        # cannot realize a loss beyond the configured stop.
                        if pos_type == 'BUY':
                            stop_fill = entry_price * (1 - stop_loss_pct)
                            tp_fill = entry_price * (1 + take_profit_pct)
                            if closed_price < stop_fill:
                                closed_price = stop_fill
                            elif closed_price > tp_fill:
                                closed_price = tp_fill
                        else:  # SELL (short)
                            stop_fill = entry_price * (1 + stop_loss_pct)
                            tp_fill = entry_price * (1 - take_profit_pct)
                            if closed_price > stop_fill:
                                closed_price = stop_fill
                            elif closed_price < tp_fill:
                                closed_price = tp_fill

                        realized_pnl = (closed_price - entry_price) * pos_qty if pos_type == 'BUY' else (entry_price - closed_price) * pos_qty
                        # Deduct exit commission from realized PnL
                        exit_commission = closed_price * pos_qty * commission_pct
                        realized_pnl -= exit_commission
                        entry_notional = entry_price * pos_qty
                        pnl_percent = (realized_pnl / entry_notional) if entry_notional else 0.0
                        
                        # Close position
                        cursor.execute("""
                            UPDATE paper_positions 
                            SET status = 'CLOSED', current_price = ?, unrealized_pnl = ?
                            WHERE id = ?
                        """, (closed_price, realized_pnl, pos_id))
                        
                        # Record the closing trade. The opening trade row already
                        # carries -entry_commission, so persisting the net
                        # realized PnL here makes SUM(realized_pnl) the true net
                        # result across both legs.
                        cursor.execute("""
                            INSERT INTO paper_trades (symbol, trade_type, price, quantity, realized_pnl, timestamp, position_id, slippage_applied)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """, (symbol, signal_type, closed_price, pos_qty, realized_pnl, datetime.now().isoformat(), pos_id, adaptive_slippage_pct))
                        
                        # Insert record into trade_performance
                        cursor.execute("""
                            INSERT INTO trade_performance (position_id, win_loss, pnl_percent, confidence_at_entry, signal_strength, timestamp)
                            VALUES (?, ?, ?, ?, ?, ?)
                        """, (pos_id, int(realized_pnl > 0), pnl_percent, confidence_at_entry, signal_strength_at_entry, datetime.now().isoformat()))
                        
                        conn.commit()
                        logger.info(f"Closed {pos_type} position on {symbol} at {closed_price}. PnL: {realized_pnl} ({pnl_percent:.2%})")
                        _trade_info = {
                            'symbol': symbol, 'trade_type': 'SELL' if signal_type == 'BUY' else 'BUY',
                            'price': closed_price, 'quantity': pos_qty,
                            'realized_pnl': realized_pnl, 'timestamp': datetime.now().isoformat()
                        }
                        trade_event_queue.put(_trade_info)
                        if self.on_trade_callback:
                            try:
                                self.on_trade_callback(_trade_info)
                            except Exception:
                                pass
                    else:
                        # Same direction signal, ignoring to avoid scaling in paper trading for now
                        logger.info(f"Signal {signal_type} ignored for {symbol}. Already in position.")
                        return False
                else:
                    # BUY: slippage increases price, SELL: slippage decreases price
                    executed_price = price * (1 + adaptive_slippage_pct) if signal_type == 'BUY' else price * (1 - adaptive_slippage_pct)
                    commission = executed_price * quantity * commission_pct

                    # Check available cash before opening
                    available_cash = self._available_cash_from_cursor(cursor)
                    position_cost = executed_price * quantity + commission
                    if position_cost > available_cash:
                        logger.warning(f"Insufficient cash: need ${position_cost:.2f}, have ${available_cash:.2f}. Rejecting {signal_type} on {symbol}")
                        conn.commit()
                        return False
                    
                    # Open a new position
                    cursor.execute("""
                        INSERT INTO paper_positions (symbol, position_type, entry_price, quantity, current_price, opened_at, confidence, signal_strength, peak_price)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (symbol, signal_type, executed_price, quantity, executed_price, datetime.now().isoformat(), confidence, signal_strength, executed_price))
                    pos_id = cursor.lastrowid
                    
                    # Record the opening trade with telemetry
                    cursor.execute("""
                        INSERT INTO paper_trades (symbol, trade_type, price, quantity, realized_pnl, timestamp, position_id, slippage_applied)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (symbol, signal_type, executed_price, quantity, -commission, datetime.now().isoformat(), pos_id, adaptive_slippage_pct))
                    
                    conn.commit()
                    logger.info(f"Opened {signal_type} position on {symbol} at {executed_price} (Slip: {adaptive_slippage_pct:.4f}, Comm: {commission:.2f})")
                    _trade_info = {
                        'symbol': symbol, 'trade_type': signal_type,
                        'price': executed_price, 'quantity': quantity,
                        'realized_pnl': -commission, 'timestamp': datetime.now().isoformat()
                    }
                    trade_event_queue.put(_trade_info)
                    if self.on_trade_callback:
                        try:
                            self.on_trade_callback(_trade_info)
                        except Exception:
                            pass

                return True

            except Exception as e:
                logger.error(f"Failed to execute signal: {e}")
                conn.rollback()
                return False
            finally:
                conn.close()

    def get_active_positions(self):
        """Get all active paper positions"""
        conn = self._get_db_connection()
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM paper_positions WHERE status = 'OPEN' ORDER BY opened_at DESC")
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]

    def get_trade_history(self, limit=50):
        """Get recent paper trades"""
        conn = self._get_db_connection()
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM paper_trades ORDER BY timestamp DESC LIMIT ?", (limit,))
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]

    def update_unrealized_pnl(self, symbol, current_price):
        """Update the unrealized PnL of open positions based on new market price"""
        lock_path = self.db_path + '.lock'
        lock = PyFileLock(lock_path, timeout=30)
        
        with lock:
            conn = self._get_db_connection()
            cursor = conn.cursor()
            
            try:
                # Load exit parameters from config
                config_path = Path(__file__).resolve().parent.parent / 'config.json'
                stop_loss_pct = 0.02
                take_profit_pct = 0.03
                base_bps = 5.0
                impact_factor = 10.0
                trail_activation_pct = 0.004
                trail_distance_pct = 0.007
                max_hold_minutes = 120
                commission_pct = 0.001
                if config_path.exists():
                    try:
                        with open(config_path, 'r') as f:
                            cfg = json.load(f)
                            stop_loss_pct = cfg.get('stop_loss', 0.02)
                            take_profit_pct = cfg.get('take_profit', 0.03)
                            base_bps = cfg.get('base_bps', 5.0)
                            impact_factor = cfg.get('impact_factor_bps_per_percent', 10.0)
                            trail_activation_pct = cfg.get('trail_activation_pct', 0.004)
                            trail_distance_pct = cfg.get('trail_distance_pct', 0.007)
                            max_hold_minutes = cfg.get('max_hold_minutes', 120)
                            commission_pct = cfg.get('commission_pct', 0.001)
                    except Exception as e:
                        logger.debug(f"Could not load stop-loss config: {e}")

                cursor.execute("SELECT id, position_type, entry_price, quantity, confidence, signal_strength, peak_price, opened_at FROM paper_positions WHERE symbol = ? AND status = 'OPEN'", (symbol,))
                open_positions = cursor.fetchall()
                
                for pos in open_positions:
                    pos_id, pos_type, entry_price, quantity, confidence_at_entry, signal_strength_at_entry, peak_price, opened_at = pos
                    if confidence_at_entry is None:
                        confidence_at_entry = 0.0
                    if signal_strength_at_entry is None:
                        signal_strength_at_entry = 0.0

                    # Track the best price seen since entry (used by the trailing stop).
                    if peak_price is None:
                        peak_price = entry_price
                    if pos_type == 'BUY':
                        peak_price = max(peak_price, current_price)
                    else:
                        peak_price = min(peak_price, current_price)

                    unrealized = (current_price - entry_price) * quantity if pos_type == 'BUY' else (entry_price - current_price) * quantity
                    
                    # Check for stop-loss or take-profit breach, trailing stop,
                    # and max-holding-period expiry.
                    trigger_close = False
                    trigger_reason = None
                    
                    if pos_type == 'BUY':
                        if current_price <= entry_price * (1 - stop_loss_pct):
                            trigger_close = True
                            trigger_reason = 'STOP_LOSS'
                        elif current_price >= entry_price * (1 + take_profit_pct):
                            trigger_close = True
                            trigger_reason = 'TAKE_PROFIT'
                        elif peak_price >= entry_price * (1 + trail_activation_pct) and current_price <= peak_price * (1 - trail_distance_pct):
                            trigger_close = True
                            trigger_reason = 'TRAILING_STOP'
                    elif pos_type == 'SELL':
                        if current_price >= entry_price * (1 + stop_loss_pct):
                            trigger_close = True
                            trigger_reason = 'STOP_LOSS'
                        elif current_price <= entry_price * (1 - take_profit_pct):
                            trigger_close = True
                            trigger_reason = 'TAKE_PROFIT'
                        elif peak_price <= entry_price * (1 - trail_activation_pct) and current_price >= peak_price * (1 + trail_distance_pct):
                            trigger_close = True
                            trigger_reason = 'TRAILING_STOP'

                    # Max-hold expiry: force-close positions held beyond the
                    # configured window so stale trades never ride indefinitely.
                    if not trigger_close and max_hold_minutes > 0:
                        try:
                            if isinstance(opened_at, str):
                                from datetime import datetime as _dt
                                opened_dt = _dt.fromisoformat(opened_at)
                            else:
                                opened_dt = opened_at
                            if opened_dt is not None:
                                held_minutes = (datetime.now() - opened_dt).total_seconds() / 60.0
                                if held_minutes >= max_hold_minutes:
                                    trigger_close = True
                                    trigger_reason = 'MAX_HOLD'
                        except Exception as _e:
                            logger.debug(f"Max-hold check skipped for pos {pos_id}: {_e}")

                    if trigger_close:
                        approx_notional = quantity * current_price
                        order_size_percent = (approx_notional / max(self.portfolio_value, 1.0)) * 100.0
                        exit_slippage_pct = (base_bps + (order_size_percent * impact_factor)) / 10000.0
                        
                        closed_price = current_price * (1 - exit_slippage_pct) if pos_type == 'BUY' else current_price * (1 + exit_slippage_pct)

                        # A trailing stop / max-hold fill must never be worse
                        # than the exit level that triggered it. Applying the
                        # real slippage on top of an already-at-the-level price
                        # would over-state the cost of the exit.
                        if trigger_reason in ('TRAILING_STOP', 'MAX_HOLD'):
                            if pos_type == 'BUY':
                                exit_level = peak_price * (1 - trail_distance_pct) if trigger_reason == 'TRAILING_STOP' else current_price
                                closed_price = max(closed_price, exit_level)
                            else:
                                exit_level = peak_price * (1 + trail_distance_pct) if trigger_reason == 'TRAILING_STOP' else current_price
                                closed_price = min(closed_price, exit_level)

                        realized_pnl = (closed_price - entry_price) * quantity if pos_type == 'BUY' else (entry_price - closed_price) * quantity
                        # Deduct exit commission from realized PnL
                        exit_commission = closed_price * quantity * commission_pct
                        realized_pnl -= exit_commission
                        entry_notional = entry_price * quantity
                        # Net-realized return on entry notional, matching the
                        # opposite-signal close path. The opening leg's entry
                        # commission is recorded separately in paper_trades.
                        pnl_percent = (realized_pnl / entry_notional) if entry_notional else 0.0
                        
                        cursor.execute("""
                            UPDATE paper_positions 
                            SET status = 'CLOSED', current_price = ?, unrealized_pnl = ?
                            WHERE id = ?
                        """, (closed_price, realized_pnl, pos_id))
                        
                        # Record the closing trade with the net realized PnL
                        # (price move minus exit commission); the opening row
                        # already carries -entry_commission, so
                        # SUM(realized_pnl) is the true net result.
                        cursor.execute("""
                            INSERT INTO paper_trades (symbol, trade_type, price, quantity, realized_pnl, timestamp, position_id, slippage_applied)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """, (symbol, 'SELL' if pos_type == 'BUY' else 'BUY', closed_price, quantity, realized_pnl, datetime.now().isoformat(), pos_id, exit_slippage_pct))
                        
                        # Insert record into trade_performance
                        cursor.execute("""
                            INSERT INTO trade_performance (position_id, win_loss, pnl_percent, confidence_at_entry, signal_strength, timestamp)
                            VALUES (?, ?, ?, ?, ?, ?)
                        """, (pos_id, int(realized_pnl > 0), pnl_percent, confidence_at_entry, signal_strength_at_entry, datetime.now().isoformat()))
                        
                        logger.info(f"Position {pos_id} ({pos_type} on {symbol}) closed via {trigger_reason} at {closed_price}. PnL: {realized_pnl:.2f} ({pnl_percent:.2%})")
                        _trade_info = {
                            'symbol': symbol, 'trade_type': 'SELL' if pos_type == 'BUY' else 'BUY',
                            'price': closed_price, 'quantity': quantity,
                            'realized_pnl': realized_pnl, 'timestamp': datetime.now().isoformat()
                        }
                        trade_event_queue.put(_trade_info)
                        if self.on_trade_callback:
                            try:
                                self.on_trade_callback(_trade_info)
                            except Exception:
                                pass
                    else:
                        cursor.execute("UPDATE paper_positions SET current_price = ?, unrealized_pnl = ?, peak_price = ? WHERE id = ?", 
                                       (current_price, unrealized, peak_price, pos_id))
                
                conn.commit()
            except Exception as e:
                logger.error(f"Error updating PnL for {symbol}: {e}")
                conn.rollback()
            finally:
                conn.close()


    def _calculate_equity(self, cursor) -> tuple[float, float]:
        """Return ``(total_equity, cash)`` from the durable paper ledger.

        Read-only helper shared by ``get_equity`` and
        ``record_equity_snapshot`` so the risk gate and the dashboard can never
        disagree about equity.
        """
        total_realized = 0.0
        try:
            cursor.execute("SELECT SUM(realized_pnl) FROM paper_trades")
            total_realized = cursor.fetchone()[0] or 0.0
        except Exception:
            conn_obj = getattr(cursor, "connection", None)
            if conn_obj is not None:
                try:
                    conn_obj.rollback()
                except Exception:
                    pass
            try:
                cursor.execute("SELECT SUM(pnl) FROM paper_trades")
                total_realized = cursor.fetchone()[0] or 0.0
            except Exception:
                total_realized = 0.0

        cursor.execute("SELECT SUM(unrealized_pnl) FROM paper_positions WHERE status = 'OPEN'")
        total_unrealized = cursor.fetchone()[0] or 0.0

        cursor.execute("SELECT SUM(entry_price * quantity) FROM paper_positions WHERE status = 'OPEN'")
        open_notional = cursor.fetchone()[0] or 0.0

        initial_capital = self.portfolio_value if hasattr(self, 'portfolio_value') else 100000.0
        total_equity = initial_capital + total_realized + total_unrealized
        # Cash excludes capital tied up in open positions.
        cash = initial_capital + total_realized - open_notional
        return float(total_equity), float(cash)

    def get_equity(self) -> float | None:
        """Read current paper equity without writing an equity snapshot."""
        conn = self._get_db_connection()
        try:
            total_equity, _ = self._calculate_equity(conn.cursor())
            return total_equity
        except Exception as e:
            logger.error(f"Error calculating equity: {e}")
            return None
        finally:
            conn.close()


    def record_equity_snapshot(self):
        """Calculate total equity and store it for performance tracking"""
        conn = self._get_db_connection()
        cursor = conn.cursor()
        
        try:
            total_equity, cash = self._calculate_equity(cursor)

            cursor.execute("""
                INSERT INTO paper_equity_history (total_equity, cash, timestamp)
                VALUES (?, ?, ?)
            """, (total_equity, cash, datetime.now().isoformat()))
            
            conn.commit()
            return total_equity
        except Exception as e:
            logger.error(f"Error recording equity snapshot: {e}")
            try:
                conn.rollback()
            except Exception:
                pass
            return None
        finally:
            conn.close()

    def get_portfolio_stats(self):
        """Calculate advanced portfolio metrics"""
        conn = self._get_db_connection()
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        try:
            cursor.execute("SELECT COUNT(*) FROM paper_positions WHERE status='OPEN'")
            open_positions = cursor.fetchone()[0]

            cursor.execute("""
                SELECT total_equity, timestamp FROM (
                    SELECT total_equity, timestamp FROM paper_equity_history
                    ORDER BY timestamp DESC LIMIT 2000
                ) sub ORDER BY timestamp ASC
            """)
            equity_rows = cursor.fetchall()
            
            if not equity_rows:
                return {
                    'total_return': 0,
                    'sharpe_ratio': 0,
                    'max_drawdown': 0,
                    'equity_curve': [],
                    'open_positions': open_positions
                }
            
            equity_curve = [row['total_equity'] for row in equity_rows]
            
            # Simple Total Return
            initial_equity = self.portfolio_value
            current_equity = equity_curve[-1]
            total_return = (current_equity / initial_equity) - 1
            
            # Simple Max Drawdown
            import numpy as np
            peak = np.maximum.accumulate(equity_curve)
            drawdowns = (peak - equity_curve) / peak
            max_drawdown = np.max(drawdowns)
            
            # Simple Sharpe Ratio (approximate)
            returns = np.diff(equity_curve) / equity_curve[:-1]
            sharpe = (np.mean(returns) / np.std(returns) * np.sqrt(252)) if len(returns) > 1 and np.std(returns) > 0 else 0
            
            return {
                'total_return': total_return,
                'sharpe_ratio': float(sharpe),
                'max_drawdown': float(max_drawdown),
                'current_equity': current_equity,
                'open_positions': open_positions,
                'equity_curve': [
                    {'time': row['timestamp'], 'value': row['total_equity']} 
                    for row in equity_rows
                ]
            }
        except Exception as e:
            logger.error(f"Error calculating portfolio stats: {e}")
            return {}
        finally:
            conn.close()

    def get_performance_summary(self):
        """Closed-trade performance summary for the monitor's health snapshot.

        Win rate comes from trade_performance (one row per closed position
        with a win_loss flag) — NOT paper_trades, where entry legs also carry
        realized_pnl = -commission and would corrupt the count.
        """
        closed, wins = 0, 0
        conn = self._get_db_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT COUNT(1), COALESCE(SUM(win_loss), 0) FROM trade_performance")
            row = cursor.fetchone()
            if row:
                closed, wins = int(row[0]), int(row[1])
        except Exception as e:
            logger.debug(f"trade_performance read failed: {e}")
        finally:
            conn.close()
        try:
            stats = self.get_portfolio_stats() or {}
        except Exception:
            stats = {}
        return {
            'total_trades': closed,
            'win_rate': (wins / closed) if closed else 0.0,
            'total_return': float(stats.get('total_return', 0.0)),
            'sharpe_ratio': float(stats.get('sharpe_ratio', 0.0)),
            'max_drawdown': float(stats.get('max_drawdown', 0.0)),
            'open_positions': int(stats.get('open_positions', 0)),
        }
