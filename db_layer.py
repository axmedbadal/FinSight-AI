"""
Database Abstraction Layer — async support for TimescaleDB/PostgreSQL with SQLite fallback.

Implements v5.1 Section 4 requirement: migrate from SQLite to TimescaleDB/PostgreSQL
with connection pooling and async drivers (asyncpg).

Architecture:
- DatabaseBackend ABC defines the uniform contract
- SQLiteBackend (fallback for dev/testing)
- TimescaleDBBackend (production, uses asyncpg + connection pool)
- DatabaseManager routes queries and manages connections
- Schema migration utilities for both backends
- Hypertable creation for TimescaleDB time-series tables

The system defaults to SQLite for backward compatibility. To use TimescaleDB:
1. Set DB_BACKEND=timescaledb in the environment, .env, or config
2. Set DATABASE_URL=postgresql://user:pass@host:port/dbname (environment or .env)
3. The manager will auto-create hypertables and migrate schema

Usage:
    db = DatabaseManager(backend="sqlite", db_path="data/monitoring.db")
    # or
    db = DatabaseManager(backend="timescaledb", database_url="postgresql://...")
    await db.connect()
    await db.execute("INSERT INTO metrics (...) VALUES (...)", params)
    rows = await db.fetch("SELECT * FROM metrics LIMIT 10")
    await db.disconnect()
"""

import asyncio
import logging
import os
import re
import sqlite3
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

try:
    import asyncpg
    _HAS_ASYNCPG = True
except ImportError:
    asyncpg = None
    _HAS_ASYNCPG = False

try:
    from dotenv import dotenv_values
except ImportError:  # python-dotenv is optional; real environment variables always work
    dotenv_values = None


# Tables that should be TimescaleDB hypertables (time-series data)
HYPERTABLES = [
    "metrics",
    "alerts",
    "system_health",
    "risk_metrics",
    "model_performance",
    "signal_performance",
    "paper_equity_history",
    "data_gap_log",
    "social_sentiment",
    "onchain_metrics",
    "provider_health",
]


@dataclass
class DatabaseConfig:
    """Database configuration."""
    backend: str = "sqlite"  # "sqlite" or "timescaledb"
    db_path: str = "data/monitoring.db"
    database_url: str = ""  # postgresql://user:pass@host:port/dbname
    pool_min_size: int = 5
    pool_max_size: int = 20
    pool_timeout: int = 30
    command_timeout: int = 60


class DatabaseBackend(ABC):
    """Abstract base class for database backends."""

    @abstractmethod
    async def connect(self) -> None: ...

    @abstractmethod
    async def disconnect(self) -> None: ...

    @abstractmethod
    async def execute(self, sql: str, params: tuple | None = None) -> None: ...

    @abstractmethod
    async def fetch(self, sql: str, params: tuple | None = None) -> list[dict[str, Any]]: ...

    @abstractmethod
    async def fetchone(self, sql: str, params: tuple | None = None) -> dict[str, Any] | None: ...

    @abstractmethod
    async def executemany(self, sql: str, params_list: list[tuple]) -> None: ...

    @abstractmethod
    def is_connected(self) -> bool: ...


class SQLiteBackend(DatabaseBackend):
    """SQLite backend with async wrapper (fallback for dev/testing).

    Uses a thread executor to make synchronous sqlite3 calls async-compatible.
    Maintains backward compatibility with existing code.
    """

    def __init__(self, db_path: str = "data/monitoring.db"):
        self._db_path = db_path
        self._conn: sqlite3.Connection | None = None
        self._connected = False
        self._lock = asyncio.Lock()

    async def connect(self) -> None:
        def _connect():
            conn = sqlite3.connect(self._db_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=5000")
            return conn

        self._conn = await asyncio.get_event_loop().run_in_executor(None, _connect)
        self._connected = True
        logger.info("SQLiteBackend connected to %s", self._db_path)

    async def disconnect(self) -> None:
        if self._conn:
            await asyncio.get_event_loop().run_in_executor(None, self._conn.close)
            self._conn = None
        self._connected = False

    async def execute(self, sql: str, params: tuple | None = None) -> None:
        if not self._conn:
            raise RuntimeError("Database not connected")
        async with self._lock:
            await asyncio.get_event_loop().run_in_executor(
                None, lambda: self._conn.execute(sql, params or ()).fetchall()
            )
            await asyncio.get_event_loop().run_in_executor(None, self._conn.commit)

    async def fetch(self, sql: str, params: tuple | None = None) -> list[dict[str, Any]]:
        if not self._conn:
            raise RuntimeError("Database not connected")
        async with self._lock:
            def _fetch():
                cursor = self._conn.execute(sql, params or ())
                return [dict(row) for row in cursor.fetchall()]
            return await asyncio.get_event_loop().run_in_executor(None, _fetch)

    async def fetchone(self, sql: str, params: tuple | None = None) -> dict[str, Any] | None:
        if not self._conn:
            raise RuntimeError("Database not connected")
        async with self._lock:
            def _fetchone():
                cursor = self._conn.execute(sql, params or ())
                row = cursor.fetchone()
                return dict(row) if row else None
            return await asyncio.get_event_loop().run_in_executor(None, _fetchone)

    async def executemany(self, sql: str, params_list: list[tuple]) -> None:
        if not self._conn:
            raise RuntimeError("Database not connected")
        async with self._lock:
            await asyncio.get_event_loop().run_in_executor(
                None, lambda: self._conn.executemany(sql, params_list)
            )
            await asyncio.get_event_loop().run_in_executor(None, self._conn.commit)

    def is_connected(self) -> bool:
        return self._connected


class TimescaleDBBackend(DatabaseBackend):
    """TimescaleDB/PostgreSQL backend with asyncpg connection pooling.

    Production backend. Uses asyncpg for async I/O and connection pooling.
    Automatically creates hypertables for time-series tables.
    """

    def __init__(self, database_url: str, pool_min_size: int = 5,
                 pool_max_size: int = 20, pool_timeout: int = 30,
                 command_timeout: int = 60):
        self._database_url = database_url
        self._pool_min = pool_min_size
        self._pool_max = pool_max_size
        self._pool_timeout = pool_timeout
        self._command_timeout = command_timeout
        self._pool: asyncpg.Pool | None = None
        self._connected = False

    async def connect(self) -> None:
        if not _HAS_ASYNCPG:
            raise RuntimeError(
                "asyncpg not installed — install with: pip install asyncpg. "
                "Or use SQLite backend as fallback."
            )

        self._pool = await asyncpg.create_pool(
            dsn=self._database_url,
            min_size=self._pool_min,
            max_size=self._pool_max,
            command_timeout=self._command_timeout,
        )
        self._connected = True
        logger.info("TimescaleDBBackend connected with pool (min=%d, max=%d)",
                     self._pool_min, self._pool_max)

        # Create hypertables
        await self._create_hypertables()

    async def _create_hypertables(self) -> None:
        """Convert time-series tables to TimescaleDB hypertables."""
        for table in HYPERTABLES:
            try:
                # Check if table exists
                exists = await self.fetchone(
                    "SELECT to_regclass($1) as regclass", (f"public.{table}",)
                )
                if exists and exists.get("regclass"):
                    # Try to create hypertable (ignore if already a hypertable)
                    await self.execute(
                        f"SELECT create_hypertable('{table}', 'timestamp', if_not_exists => TRUE)"
                    )
                    logger.info("Created/verified hypertable: %s", table)
            except Exception as e:
                logger.debug("Hypertable creation for %s: %s", table, e)

    async def disconnect(self) -> None:
        if self._pool:
            await self._pool.close()
            self._pool = None
        self._connected = False

    async def execute(self, sql: str, params: tuple | None = None) -> None:
        if not self._pool:
            raise RuntimeError("Database not connected")
        async with self._pool.acquire() as conn:
            await conn.execute(sql, *params) if params else await conn.execute(sql)

    async def fetch(self, sql: str, params: tuple | None = None) -> list[dict[str, Any]]:
        if not self._pool:
            raise RuntimeError("Database not connected")
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(sql, *params) if params else await conn.fetch(sql)
            return [dict(row) for row in rows]

    async def fetchone(self, sql: str, params: tuple | None = None) -> dict[str, Any] | None:
        if not self._pool:
            raise RuntimeError("Database not connected")
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(sql, *params) if params else await conn.fetchrow(sql)
            return dict(row) if row else None

    async def executemany(self, sql: str, params_list: list[tuple]) -> None:
        if not self._pool:
            raise RuntimeError("Database not connected")
        async with self._pool.acquire() as conn:
            await conn.executemany(sql, params_list)

    def is_connected(self) -> bool:
        return self._connected


class DatabaseManager:
    """Database manager with backend abstraction.

    Automatically selects backend based on config or environment variables.
    Provides a uniform async API regardless of backend.

    Environment variables (or the git-ignored .env):
        DB_BACKEND: "sqlite" or "timescaledb"
        DATABASE_URL: PostgreSQL connection string
    """

    def __init__(self, config: DatabaseConfig | None = None):
        explicit_config = config is not None
        self._config = config or DatabaseConfig()

        # Explicitly-passed config is authoritative. Only fall back to
        # environment + config.json when no config was supplied.
        if not explicit_config:
            # Override from the environment or .env first, then config.json
            backend = _env_setting("DB_BACKEND") or self._config.backend
            db_url = _env_setting("DATABASE_URL") or self._config.database_url

            # Also check config.json for database section
            try:
                import json as _json
                config_path = Path("config.json")
                if config_path.exists():
                    raw = _json.loads(config_path.read_text())
                    db_cfg = raw.get("database", {})
                    if not backend or backend == "sqlite":
                        backend = db_cfg.get("backend", backend)
                    if not db_url:
                        db_url = db_cfg.get("database_url", db_url)
            except Exception:
                pass

            self._config.backend = backend
            if db_url:
                self._config.database_url = db_url

        backend = self._config.backend
        db_url = self._config.database_url

        if backend == "timescaledb" or db_url:
            if not db_url:
                # config.json ships with backend="timescaledb" so operators can
                # enable it by setting DATABASE_URL later. Without a URL there
                # is nothing to connect to: fall back to SQLite instead of
                # failing on the first query.
                logger.warning(
                    "TimescaleDB backend requested but DATABASE_URL is empty — "
                    "falling back to SQLite"
                )
                backend = "sqlite"
                self._config.backend = "sqlite"
            elif not _HAS_ASYNCPG:
                logger.warning(
                    "TimescaleDB backend requested but asyncpg not installed — "
                    "falling back to SQLite. Install with: pip install asyncpg"
                )
                backend = "sqlite"
                self._config.backend = "sqlite"
            else:
                self._config.backend = "timescaledb"
                self._config.database_url = db_url or self._config.database_url

        if backend == "timescaledb":
            self._backend: DatabaseBackend = TimescaleDBBackend(
                database_url=self._config.database_url,
                pool_min_size=self._config.pool_min_size,
                pool_max_size=self._config.pool_max_size,
            )
            logger.info("DatabaseManager: using TimescaleDB backend")
        else:
            self._backend = SQLiteBackend(db_path=self._config.db_path)
            logger.info("DatabaseManager: using SQLite backend at %s", self._config.db_path)

    async def connect(self) -> None:
        await self._backend.connect()

    async def disconnect(self) -> None:
        await self._backend.disconnect()

    async def execute(self, sql: str, params: tuple | None = None) -> None:
        await self._backend.execute(sql, params)

    async def fetch(self, sql: str, params: tuple | None = None) -> list[dict[str, Any]]:
        return await self._backend.fetch(sql, params)

    async def fetchone(self, sql: str, params: tuple | None = None) -> dict[str, Any] | None:
        return await self._backend.fetchone(sql, params)

    async def executemany(self, sql: str, params_list: list[tuple]) -> None:
        await self._backend.executemany(sql, params_list)

    def is_connected(self) -> bool:
        return self._backend.is_connected()

    @property
    def backend_name(self) -> str:
        return self._config.backend

    def get_status(self) -> dict[str, Any]:
        return {
            "backend": self._config.backend,
            "connected": self.is_connected(),
            "db_path": self._config.db_path if self._config.backend == "sqlite" else None,
            "pool_min_size": self._config.pool_min_size if self._config.backend == "timescaledb" else None,
            "pool_max_size": self._config.pool_max_size if self._config.backend == "timescaledb" else None,
            "asyncpg_available": _HAS_ASYNCPG,
        }


def get_database_manager(config: dict | None = None) -> DatabaseManager:
    """Factory function to create a DatabaseManager from config dict."""
    db_config = DatabaseConfig(
        backend=config.get("backend", "sqlite") if config else "sqlite",
        db_path=config.get("db_path", "data/monitoring.db") if config else "data/monitoring.db",
        database_url=config.get("database_url", "") if config else "",
        pool_min_size=config.get("pool_min_size", 5) if config else 5,
        pool_max_size=config.get("pool_max_size", 20) if config else 20,
    )
    return DatabaseManager(db_config)


# ──────────────────────────────────────────────
# Sync connection helper — drop-in replacement for sqlite3.connect()
# ──────────────────────────────────────────────

import os as _os
import sqlite3 as _sqlite3


def _env_setting(key: str) -> str:
    """Environment variable, else the same key from the git-ignored .env file."""
    value = _os.environ.get(key, "")
    if value or dotenv_values is None:
        return value
    dotenv_path = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), ".env")
    return dotenv_values(dotenv_path).get(key) or ""


# Global singleton — determines backend from environment once
"""Sync connection helper — drop-in replacement for sqlite3.connect()
All connections route through this function, making the backend switch
a single config change (DB_BACKEND env var or config.json).
"""

# Read backend config from the environment first, then .env, then config.json
_DB_BACKEND = _env_setting("DB_BACKEND")
_DB_PATH = _os.environ.get("DB_PATH", "data/monitoring.db")
_DATABASE_URL = _env_setting("DATABASE_URL")

# Also check config.json for database section
if not _DB_BACKEND or not _DATABASE_URL:
    try:
        import json as _json
        _cfg_path = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "config.json")
        if _os.path.exists(_cfg_path):
            with open(_cfg_path, encoding="utf-8") as _f:
                _raw = _json.load(_f)
            _db_cfg = _raw.get("database", {})
            if not _DB_BACKEND:
                _DB_BACKEND = _db_cfg.get("backend", "sqlite")
            if not _DATABASE_URL:
                _DATABASE_URL = _db_cfg.get("database_url", "")
    except Exception:
        pass

if not _DB_BACKEND:
    _DB_BACKEND = "sqlite"

# Module-level sync connection cache and fallback flag
_sync_conn: _sqlite3.Connection | None = None  # legacy single-slot cache (kept for tests)
_sync_conn_map: dict[str, _sqlite3.Connection] = {}  # per-path connection cache
_pg_fellback: bool = False


class _Psycopg2Row:
    """Wraps a psycopg2 row (tuple or dict) to support both numeric and name-based access."""

    def __init__(self, row, col_names=None):
        self._row = row
        self._col_names = col_names

    def __getitem__(self, key):
        if isinstance(key, str) and self._col_names:
            idx = self._col_names.index(key)
            return self._row[idx]
        if isinstance(key, int):
            return self._row[key]
        raise IndexError(key)

    def __iter__(self):
        if self._col_names:
            return iter(self._col_names)
        return iter(self._row)

    def keys(self):
        return self._col_names or []

    def __len__(self):
        return len(self._row)


def _pg_ddl_if_needed(sql: str) -> str:
    """Route CREATE/ALTER/DROP statements through pg_compatible_ddl.

    Only statements that start with a DDL keyword are converted — running the
    blind string replaces on DML would corrupt string literals containing
    'DATETIME' etc.
    """
    head = sql.lstrip()[:6].upper()
    if head in ("CREATE", "ALTER ", "DROP T", "DROP I", "DROP V"):
        return pg_compatible_ddl(sql)
    return sql


class _Psycopg2CursorWrapper:
    """Wraps a psycopg2 cursor to convert ? -> %s placeholders and support row_factory."""

    def __init__(self, cur, row_factory=None):
        self._cur = cur
        self._row_factory = row_factory
        self._col_names = None

    def execute(self, sql, params=None):
        sql = _Psycopg2Wrapper._convert_sql(sql)
        sql = _pg_compatible_dml(sql)
        # SQLite-dialect DDL (e.g. INTEGER PRIMARY KEY AUTOINCREMENT) used to
        # reach PostgreSQL verbatim -> 'syntax error at or near "AUTOINCREMENT"'
        # on every CREATE TABLE IF NOT EXISTS that wasn't pre-converted.
        sql = _pg_ddl_if_needed(sql)
        if params is None:
            self._cur.execute(sql)
        elif isinstance(params, (list, tuple)):
            self._cur.execute(sql, params)
        else:
            self._cur.execute(sql, (params,))
        self._col_names = [desc[0] for desc in self._cur.description] if self._cur.description else None
        return self

    def fetchone(self):
        row = self._cur.fetchone()
        if row is None:
            return None
        if self._row_factory is not None:
            return _Psycopg2Row(row, self._col_names)
        return row

    def fetchall(self):
        rows = self._cur.fetchall()
        if self._row_factory is not None and self._col_names:
            return [_Psycopg2Row(r, self._col_names) for r in rows]
        return rows

    def executemany(self, sql, params_list):
        sql = _Psycopg2Wrapper._convert_sql(sql)
        sql = _pg_compatible_dml(sql)
        for params in params_list:
            if params is None:
                self._cur.execute(sql)
            else:
                self._cur.execute(sql, params)
        return self

    def __iter__(self):
        return _Psycopg2CursorIter(self._cur, self._row_factory, self._col_names)

    @property
    def lastrowid(self):
        try:
            return self._cur.lastrowid
        except Exception:
            return 0

    @property
    def description(self):
        return self._cur.description


class _Psycopg2CursorIter:
    def __init__(self, cur, row_factory, col_names):
        self._cur = cur
        self._row_factory = row_factory
        self._col_names = col_names

    def __next__(self):
        row = self._cur.fetchone()
        if row is None:
            raise StopIteration
        if self._row_factory is not None and self._col_names:
            return _Psycopg2Row(row, self._col_names)
        return row


class _Psycopg2Wrapper:
    """Wraps a psycopg2 connection to provide the sqlite3.Connection API.

    This allows existing code that calls conn.execute(sql) or uses 'with conn:'
    to work transparently with both backends.
    """

    def __init__(self, pg_conn):
        self._pg = pg_conn
        self.row_factory = None

    @staticmethod
    def _convert_sql(sql: str) -> str:
        """Convert SQLite-style ? placeholders to psycopg2 %s placeholders.

        Only replaces ? OUTSIDE single-quoted string literals — a '?' inside a
        quoted string (e.g. a JSON rationale containing '?') used to be
        corrupted into '%s', producing malformed SQL / wrong data.

        psycopg2 interpolates the ENTIRE query with Python %-formatting, so
        every other '%' (e.g. LIKE '%pattern%') must be escaped to '%%' or
        execute raises 'IndexError: tuple index out of range'. Placeholders in
        this codebase are always written as '?', so all pre-existing '%' are
        treated as literals.
        """
        if '?' not in sql and '%' not in sql:
            return sql
        out = []
        in_str = False
        i = 0
        n = len(sql)
        while i < n:
            ch = sql[i]
            if ch == "'":
                # Handle escaped quote ('') inside a string literal
                if in_str and i + 1 < n and sql[i + 1] == "'":
                    out.append("''")
                    i += 2
                    continue
                in_str = not in_str
                out.append(ch)
            elif ch == '?' and not in_str:
                out.append('%s')
            elif ch == '%':
                out.append('%%')
            else:
                out.append(ch)
            i += 1
        return ''.join(out)

    def _make_cursor(self):
        return _Psycopg2CursorWrapper(self._pg.cursor(), self.row_factory)

    def execute(self, sql, params=None):
        cur = self._make_cursor()
        return cur.execute(sql, params)

    def executemany(self, sql, params_list):
        cur = self._pg.cursor()
        sql = self._convert_sql(sql)
        sql = _pg_compatible_dml(sql)
        for params in params_list:
            if params is None:
                cur.execute(sql)
            else:
                cur.execute(sql, params)
        return cur

    def cursor(self):
        return self._make_cursor()

    def commit(self):
        return self._pg.commit()

    def close(self):
        return self._pg.close()

    def rollback(self):
        return self._pg.rollback()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is None:
            try:
                self.commit()
            except Exception:
                pass
        else:
            try:
                self.rollback()
            except Exception:
                pass
        self.close()
        return False


def is_postgres_connection(conn: Any) -> bool:
    """Return True when *conn* is a wrapped psycopg2 connection.

    Detection is based on the connection object rather than the global backend
    setting so schema probes work correctly in tests and after a PostgreSQL
    fallback to SQLite.
    """
    return hasattr(conn, "_pg")


def get_table_columns(conn: Any, table_name: str) -> set[str]:
    """Return the column names of *table_name* without failing the transaction.

    Schema probing is deliberately done with catalog/pragma metadata instead of
    ``SELECT``-ing a possibly missing column. A failed SELECT aborts the entire
    transaction on PostgreSQL, which makes any "try column A, fall back to B"
    retry on the same connection fail with ``current transaction is aborted``.
    """
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", table_name):
        raise ValueError(f"Invalid table name: {table_name!r}")

    cursor = conn.cursor()
    if is_postgres_connection(conn):
        cursor.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND table_name = ?",
            (table_name,),
        )
        return {row[0] for row in cursor.fetchall()}

    cursor.execute(f"PRAGMA table_info({table_name})")
    return {row[1] for row in cursor.fetchall()}


def get_sync_connection(db_path: str = "") -> _sqlite3.Connection:
    """Sync DB connection — drop-in replacement for sqlite3.connect().

    When DB_BACKEND=sqlite (default): returns a sqlite3.Connection with WAL mode.
    When DB_BACKEND=timescaledb: returns a psycopg2 connection (wrapped for
    sqlite3 API compatibility) if available, otherwise falls back to sqlite3.

    This function exists so existing sync code can be migrated with a one-line
    change: replace `sqlite3.connect(path)` with `get_sync_connection(path)`.

    All connections route through this function, making the backend switch
    a single config change (DB_BACKEND env var or config.json).

    NOTE: the SQLite connection cache is keyed per database path. The old
    single-slot cache returned ONE cached connection for ANY requested path,
    silently merging different databases (e.g. data/monitoring.db and a
    CWD-relative copy) and causing `with get_sync_connection(...)` blocks to
    close the shared connection out from under other users.
    """
    global _pg_fellback

    path = db_path or _DB_PATH
    path_key = os.path.abspath(path) if path else ''

    # If we already fell back to SQLite, reuse the cached SQLite connection
    if _pg_fellback:
        cached = _sync_conn_map.get(path_key)
        if cached is not None:
            try:
                cached.execute("SELECT 1")
                return cached
            except Exception:
                _sync_conn_map.pop(path_key, None)
        conn = _sqlite3.connect(path, timeout=30.0, check_same_thread=False)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=5000")
        except Exception:
            pass
        _sync_conn_map[path_key] = conn
        return conn

    if _DB_BACKEND == "timescaledb" and _DATABASE_URL:
        try:
            import psycopg2
            pg_conn = psycopg2.connect(_DATABASE_URL)
            return _Psycopg2Wrapper(pg_conn)
        except ImportError:
            logger.warning(
                "TimescaleDB backend requested but psycopg2 not installed — "
                "falling back to SQLite. Install with: pip install psycopg2-binary"
            )
            _pg_fellback = True
        except Exception as e:
            logger.warning("TimescaleDB connection failed, falling back to SQLite: %s", e)
            _pg_fellback = True

    # SQLite fallback (default)
    cached = _sync_conn_map.get(path_key)
    if cached is not None:
        try:
            cached.execute("SELECT 1")
            return cached
        except Exception:
            _sync_conn_map.pop(path_key, None)
    conn = _sqlite3.connect(path, timeout=30.0)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA busy_timeout=5000")
    except Exception:
        pass
    _sync_conn_map[path_key] = conn
    return conn


def pg_compatible_ddl(sql: str) -> str:
    """Convert SQLite DDL to PostgreSQL-compatible DDL.

    Should be called on any CREATE TABLE/INDEX statement before execution
    when the backend is PostgreSQL. Falls through unchanged for SQLite.
    """
    backend = get_backend_name()
    if backend != "timescaledb":
        return sql
    sql = sql.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
    sql = sql.replace("trade_id INTEGER PRIMARY KEY AUTOINCREMENT", "trade_id SERIAL PRIMARY KEY")
    sql = sql.replace("DATETIME", "TIMESTAMP")
    return sql


_INSERT_OR_REPLACE_RE = re.compile(
    r"INSERT\s+OR\s+REPLACE\s+INTO\s+(\w+)\s*\(([^)]+)\)\s*VALUES\s*\(([^)]+)\)",
    re.IGNORECASE,
)

_KNOWN_PKS = {
    "alerts": "id",
    "articles": "article_id",
    "state_records": "state_id",
}


def _pg_compatible_dml(sql: str) -> str:
    """Convert SQLite-specific DML to PostgreSQL-compatible syntax.

    Replaces datetime('now', '...') with NOW() ± INTERVAL '...' syntax and
    INSERT OR REPLACE with ON CONFLICT DO UPDATE SET for known tables.
    Called transparently from _Psycopg2CursorWrapper.execute() so individual
    queries don't need modification.
    """
    backend = get_backend_name()
    if backend != "timescaledb":
        return sql

    # datetime('now', '-X hours') -> NOW() - INTERVAL 'X hours'
    sql = re.sub(
        r"""datetime\('now',\s*'(-?\d+)\s*hours?'\)""",
        r"NOW() - INTERVAL '\1 hours'",
        sql,
    )
    # datetime('now', '-X seconds') -> NOW() - INTERVAL 'X seconds'
    sql = re.sub(
        r"""datetime\('now',\s*'(-?\d+)\s*seconds?'\)""",
        r"NOW() - INTERVAL '\1 seconds'",
        sql,
    )
    # INSERT OR REPLACE INTO table (col, ...) VALUES (...) for known tables
    for match in _INSERT_OR_REPLACE_RE.finditer(sql):
        table = match.group(1).lower()
        cols = [c.strip() for c in match.group(2).split(",")]
        if table in _KNOWN_PKS:
            pk = _KNOWN_PKS[table]
            update_set = ", ".join(f"{c}=EXCLUDED.{c}" for c in cols if c != pk)
            replacement = (
                f"INSERT INTO {match.group(1)} ({match.group(2)}) VALUES ({match.group(3)})"
                f" ON CONFLICT ({pk}) DO UPDATE SET {update_set}"
            )
            sql = sql.replace(match.group(0), replacement)
    return sql


def get_db_path() -> str:
    """Return the configured database path (for compatibility with existing code)."""
    return _DB_PATH if _DB_BACKEND == "sqlite" else _DATABASE_URL


def get_backend_name() -> str:
    """Return the effective backend name (reflecting fallbacks)."""
    if _pg_fellback:
        return "sqlite"
    # A timescaledb backend without a connection URL cannot be used; the
    # sync helper falls back to SQLite, so report what is actually in use.
    if _DB_BACKEND == "timescaledb" and not _DATABASE_URL:
        return "sqlite"
    return _DB_BACKEND
