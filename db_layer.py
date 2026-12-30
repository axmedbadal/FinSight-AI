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
from urllib.parse import quote, urlencode, urlsplit, urlunsplit

logger = logging.getLogger(__name__)


class DatabaseUnavailableError(RuntimeError):
    """Raised when a required database cannot be reached or is misconfigured.

    Error messages intentionally contain no DSN, username, password, host or
    driver exception text so they are safe to log and to surface indirectly
    through readiness endpoints.
    """


class DatabaseConfigurationError(ValueError):
    """Raised when database configuration is malformed or incomplete."""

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
    require_database: bool = False
    allow_sqlite_fallback: bool = False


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

        env_backend = _env_setting("DB_BACKEND").strip().lower()
        env_url = _env_setting("DATABASE_URL").strip()
        env_require = _env_flag("DB_REQUIRE_DATABASE", default=False)
        env_allow_fallback = _env_flag("DB_ALLOW_SQLITE_FALLBACK", default=False)

        if not explicit_config:
            cfg_backend = ""
            cfg_url = ""
            # config.json is consulted for defaults only. Explicit env values
            # (DB_BACKEND, DATABASE_URL or structured DB_* variables) win.
            try:
                import json as _json
                config_path = Path("config.json")
                if config_path.exists():
                    raw = _json.loads(config_path.read_text())
                    db_cfg = raw.get("database", {})
                    cfg_backend = str(db_cfg.get("backend", "") or "").strip().lower()
                    cfg_url = str(db_cfg.get("database_url", "") or "").strip()
            except Exception:
                pass

            structured_url = ""
            if not env_url:
                try:
                    structured_url = _structured_database_url()
                except DatabaseConfigurationError:
                    raise
            backend = env_backend or cfg_backend or self._config.backend
            if not env_backend and (env_url or structured_url):
                # Supplying a PostgreSQL DSN (DATABASE_URL or structured DB_*
                # variables) is an explicit PostgreSQL selection even when no
                # DB_BACKEND variable was provided.
                backend = "timescaledb"
            db_url = env_url or structured_url or cfg_url
            self._config.backend = (backend or "sqlite").strip().lower()
            self._config.database_url = db_url
            self._config.require_database = env_require
            self._config.allow_sqlite_fallback = env_allow_fallback

        backend = self._config.backend.strip().lower()
        db_url = self._config.database_url.strip()
        self._config.backend = backend

        if backend not in ("sqlite", "timescaledb"):
            raise DatabaseConfigurationError(
                "Unsupported DB_BACKEND; expected 'sqlite' or 'timescaledb'"
            )

        if backend == "sqlite":
            # SQLite is an explicit local/development choice. It never consumes
            # DATABASE_URL even if one is present in the environment.
            self._backend: DatabaseBackend = SQLiteBackend(db_path=self._config.db_path)
            logger.info("DatabaseManager: using SQLite backend at %s", self._config.db_path)
        else:
            if not db_url:
                if self._config.require_database or not self._config.allow_sqlite_fallback:
                    raise DatabaseUnavailableError(
                        "TimescaleDB backend requires DATABASE_URL in this environment"
                    )
                # Explicit local-development escape hatch: only reachable when
                # an operator deliberately selects timescaledb without a URL
                # AND allows fallback (never in production/container mode,
                # which sets DB_REQUIRE_DATABASE=1 / DB_ALLOW_SQLITE_FALLBACK=0).
                logger.warning(
                    "TimescaleDB backend requested but DATABASE_URL is empty — "
                    "using explicitly-allowed local SQLite fallback"
                )
                backend = "sqlite"
                self._config.backend = "sqlite"
                self._backend = SQLiteBackend(db_path=self._config.db_path)
            elif not _HAS_ASYNCPG:
                raise DatabaseUnavailableError(
                    "TimescaleDB backend requested but asyncpg is not installed"
                )
            else:
                validate_database_url(db_url)
                self._config.backend = "timescaledb"
                self._config.database_url = db_url
                self._backend = TimescaleDBBackend(
                    database_url=db_url,
                    pool_min_size=self._config.pool_min_size,
                    pool_max_size=self._config.pool_max_size,
                )
                logger.info("DatabaseManager: using TimescaleDB backend")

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


def _env_flag(key: str, *, default: bool) -> bool:
    raw = _env_setting(key).strip().lower()
    if not raw:
        return default
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return default


def build_database_url(
    *,
    username: str,
    password: str,
    host: str,
    database: str,
    port: int = 5432,
    sslmode: str | None = None,
) -> str:
    """Build a PostgreSQL DSN with percent-encoded credentials.

    Reserved characters in usernames/passwords (``@ : / # % ?`` and non-ASCII
    characters) are encoded so they cannot alter the URL structure or leak into
    driver parsing. Prefer this structured builder over string interpolation.
    """
    if not isinstance(username, str) or not username:
        raise DatabaseConfigurationError("Database username is required")
    if not isinstance(host, str) or not host:
        raise DatabaseConfigurationError("Database host is required")
    if not isinstance(database, str) or not database:
        raise DatabaseConfigurationError("Database name is required")
    if isinstance(port, bool) or not isinstance(port, int) or not (1 <= port <= 65535):
        raise DatabaseConfigurationError("Database port must be an integer between 1 and 65535")
    if password is None:
        password = ""
    if not isinstance(password, str):
        raise DatabaseConfigurationError("Database password must be a string")

    encoded_user = quote(username, safe="")
    encoded_password = quote(password, safe="")
    host_text = host.strip()
    if ":" in host_text and not host_text.startswith("["):
        host_text = f"[{host_text}]"
    netloc = f"{encoded_user}:{encoded_password}@{host_text}:{port}"
    query = urlencode({"sslmode": sslmode}) if sslmode else ""
    return urlunsplit(("postgresql", netloc, "/" + quote(database, safe=""), query, ""))


def validate_database_url(url: str) -> str:
    """Validate a PostgreSQL URL without ever echoing credentials."""
    if not isinstance(url, str) or not url.strip():
        raise DatabaseConfigurationError("DATABASE_URL is empty")
    candidate = url.strip()
    try:
        parsed = urlsplit(candidate)
        port = parsed.port
    except ValueError:
        raise DatabaseConfigurationError("DATABASE_URL is malformed") from None
    if parsed.scheme.lower() not in ("postgres", "postgresql"):
        raise DatabaseConfigurationError("DATABASE_URL must use postgresql:// or postgres://")
    if any(ch.isspace() for ch in candidate):
        raise DatabaseConfigurationError("DATABASE_URL must not contain whitespace")
    if parsed.netloc.count("@") > 1:
        raise DatabaseConfigurationError(
            "DATABASE_URL credentials must percent-encode reserved characters"
        )
    if not parsed.hostname:
        raise DatabaseConfigurationError("DATABASE_URL is missing a hostname")
    if port is not None and not (1 <= port <= 65535):
        raise DatabaseConfigurationError("DATABASE_URL has an invalid port")
    if not parsed.path or parsed.path == "/":
        raise DatabaseConfigurationError("DATABASE_URL is missing a database name")
    return candidate


def redact_database_url(url: str) -> str:
    """Return a log-safe database URL with credentials removed."""
    try:
        parsed = urlsplit(url)
    except ValueError:
        return "<invalid-database-url>"
    host = parsed.hostname or ""
    port = f":{parsed.port}" if parsed.port else ""
    path = parsed.path or ""
    return f"{parsed.scheme}://***@{host}{port}{path}" if host else "<invalid-database-url>"


def _structured_database_url() -> str:
    """Build a URL from structured DB_* variables when configured.

    Supported variables: DB_HOST (required to activate), DB_PORT (default
    5432), DB_USER, DB_PASSWORD, DB_NAME and optional DB_SSLMODE. Passwords are
    percent-encoded by ``build_database_url``.
    """
    host = _env_setting("DB_HOST").strip()
    if not host:
        return ""
    username = _env_setting("DB_USER").strip()
    password = _env_setting("DB_PASSWORD")
    database = _env_setting("DB_NAME").strip()
    port_raw = _env_setting("DB_PORT").strip() or "5432"
    sslmode = _env_setting("DB_SSLMODE").strip() or None
    if not username or not password or not database:
        raise DatabaseConfigurationError(
            "Structured database configuration requires DB_HOST, DB_USER, "
            "DB_PASSWORD and DB_NAME"
        )
    try:
        port = int(port_raw)
    except ValueError:
        raise DatabaseConfigurationError("DB_PORT must be an integer") from None
    return build_database_url(
        username=username,
        password=password,
        host=host,
        database=database,
        port=port,
        sslmode=sslmode,
    )


# Global sync-layer settings — determined from environment/.env/config.json once.
# Sync connection helper — drop-in replacement for sqlite3.connect(); all
# connections route through this function so backend selection is explicit.
_ENV_DB_BACKEND = _env_setting("DB_BACKEND").strip().lower()
_DB_BACKEND = _ENV_DB_BACKEND
_DB_PATH = _os.environ.get("DB_PATH", "data/monitoring.db")
_DATABASE_URL = _env_setting("DATABASE_URL").strip()
_DB_REQUIRE_DATABASE = _env_flag("DB_REQUIRE_DATABASE", default=False)
_DB_ALLOW_SQLITE_FALLBACK = _env_flag("DB_ALLOW_SQLITE_FALLBACK", default=False)
_DATABASE_CONFIG_ERROR: str = ""

_STRUCTURED_URL = ""
if not _DATABASE_URL:
    try:
        _STRUCTURED_URL = _structured_database_url().strip()
    except DatabaseConfigurationError as _exc:
        # Do not crash imports; readiness/connection attempts fail closed and
        # report only a sanitized reason.
        _DATABASE_CONFIG_ERROR = str(_exc)
if (_STRUCTURED_URL or _DATABASE_URL) and not _ENV_DB_BACKEND:
    # Supplying a PostgreSQL DSN (either DATABASE_URL or structured DB_* vars)
    # is an explicit database selection even when DB_BACKEND is unset. This
    # preserves the documented DATABASE_URL-only workflow now that config.json
    # explicitly defaults to local SQLite.
    _DB_BACKEND = "timescaledb"
if not _DATABASE_URL:
    _DATABASE_URL = _STRUCTURED_URL

# Also check config.json for database section.
if not _DB_BACKEND or not _DATABASE_URL:
    try:
        import json as _json
        _cfg_path = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "config.json")
        if _os.path.exists(_cfg_path):
            with open(_cfg_path, encoding="utf-8") as _f:
                _raw = _json.load(_f)
            _db_cfg = _raw.get("database", {})
            if not _DB_BACKEND:
                _DB_BACKEND = str(_db_cfg.get("backend", "sqlite") or "sqlite").strip().lower()
            if not _DATABASE_URL:
                _DATABASE_URL = str(_db_cfg.get("database_url", "") or "").strip()
    except Exception:
        pass

if not _DB_BACKEND:
    _DB_BACKEND = "sqlite"

# Module-level sync connection cache and legacy fallback flag.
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

    Backend selection is explicit and predictable:
      * ``sqlite`` — local/development backend.
      * ``timescaledb`` — required PostgreSQL connection. Connection failure
        raises ``DatabaseUnavailableError`` with a sanitized message; it never
        silently switches to SQLite unless the operator explicitly configured
        ``DB_ALLOW_SQLITE_FALLBACK=1`` for local development.
    """
    global _pg_fellback

    path = db_path or _DB_PATH
    path_key = os.path.abspath(path) if path else ''

    def _sqlite_connection(*, check_same_thread: bool = True) -> _sqlite3.Connection:
        cached = _sync_conn_map.get(path_key)
        if cached is not None:
            try:
                cached.execute("SELECT 1")
                return cached
            except Exception:
                _sync_conn_map.pop(path_key, None)
        conn = _sqlite3.connect(path, timeout=30.0, check_same_thread=check_same_thread)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=5000")
        except Exception:
            pass
        _sync_conn_map[path_key] = conn
        return conn

    backend = _DB_BACKEND or "sqlite"
    if backend == "sqlite":
        return _sqlite_connection()

    if backend != "timescaledb":
        raise DatabaseUnavailableError("Unsupported database backend configuration")

    # Explicit dev/test opt-in only. The default is fail-closed.
    allow_fallback = bool(_DB_ALLOW_SQLITE_FALLBACK) and not bool(_DB_REQUIRE_DATABASE)

    if _pg_fellback:
        if allow_fallback:
            return _sqlite_connection()
        _pg_fellback = False

    if _DATABASE_CONFIG_ERROR:
        if allow_fallback:
            logger.warning("Invalid structured database configuration; using explicitly-allowed local SQLite fallback")
            _pg_fellback = True
            return _sqlite_connection(check_same_thread=False)
        raise DatabaseUnavailableError("Database configuration is invalid")

    if not _DATABASE_URL:
        if allow_fallback:
            logger.warning("TimescaleDB requested without DATABASE_URL; using explicitly-allowed local SQLite fallback")
            _pg_fellback = True
            return _sqlite_connection(check_same_thread=False)
        raise DatabaseUnavailableError("Required database is not configured")

    try:
        import psycopg2
    except ImportError:
        if allow_fallback:
            logger.warning("PostgreSQL driver unavailable; using explicitly-allowed local SQLite fallback")
            _pg_fellback = True
            return _sqlite_connection(check_same_thread=False)
        raise DatabaseUnavailableError("Database driver is unavailable") from None

    try:
        validate_database_url(_DATABASE_URL)
        pg_conn = psycopg2.connect(_DATABASE_URL, connect_timeout=5)
        # A successful connection clears any previous explicit dev fallback
        # so recovery is visible to readiness checks.
        _pg_fellback = False
        return _Psycopg2Wrapper(pg_conn)
    except DatabaseConfigurationError:
        if allow_fallback:
            logger.warning("Malformed database URL; using explicitly-allowed local SQLite fallback")
            _pg_fellback = True
            return _sqlite_connection(check_same_thread=False)
        raise
    except Exception:
        # Never log the raw driver exception: it may include host/user details.
        if allow_fallback:
            logger.warning("PostgreSQL connection failed; using explicitly-allowed local SQLite fallback")
            _pg_fellback = True
            return _sqlite_connection(check_same_thread=False)
        raise DatabaseUnavailableError("Database is unavailable") from None


def check_database_readiness() -> dict[str, Any]:
    """Probe the configured database without exposing connection details.

    Returns a small, sanitized readiness payload suitable for ``/readyz``.
    """
    configured_backend = _DB_BACKEND or "sqlite"
    effective_backend = get_backend_name()
    try:
        conn = get_sync_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
        finally:
            # SQLite connections are cached/shared across the process; leave
            # them open. PostgreSQL connections are per-call and must close.
            if is_postgres_connection(conn):
                conn.close()
        return {
            "ready": True,
            "backend": effective_backend,
            "configured_backend": configured_backend,
        }
    except DatabaseConfigurationError:
        return {
            "ready": False,
            "backend": effective_backend,
            "configured_backend": configured_backend,
            "reason": "database_configuration_invalid",
        }
    except DatabaseUnavailableError:
        return {
            "ready": False,
            "backend": effective_backend,
            "configured_backend": configured_backend,
            "reason": "database_unavailable",
        }
    except Exception:
        return {
            "ready": False,
            "backend": effective_backend,
            "configured_backend": configured_backend,
            "reason": "database_unavailable",
        }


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
    """Return the effective backend name (reflecting explicit dev fallback)."""
    if _pg_fellback:
        return "sqlite"
    backend = _DB_BACKEND or "sqlite"
    if backend == "timescaledb" and not _DATABASE_URL:
        # Only report sqlite when the operator explicitly allowed local
        # fallback. In required/container mode timescaledb stays the expected
        # backend so readiness reports unavailable instead of misrepresenting.
        if _DB_ALLOW_SQLITE_FALLBACK and not _DB_REQUIRE_DATABASE:
            return "sqlite"
    return backend
