"""Fail-closed SQLite -> PostgreSQL / TimescaleDB migration engine.

The migration is deliberately split into four verifiable phases:

1. Inspect the SQLite source (read-only) and build a table/column/key plan.
2. Inspect the destination and reject incompatible existing schemas before any
   data is written.
3. Apply additive schema changes (and, in TimescaleDB mode, create genuine
   hypertables) and copy rows in committed batches with a migration ledger so a
   retry is idempotent instead of duplicating rows.
4. Verify every source table record-by-record (or by canonical multiset for
   tables without a source primary key), including counts, missing rows,
   changed rows, duplicate IDs, and ledger consistency.

The module intentionally contains no CLI side effects at import time.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import logging
import math
import os
import re
import sqlite3
import sys
import urllib.parse
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg2
import psycopg2.extras

logger = logging.getLogger("finsight.migration")

# ---------------------------------------------------------------------------
# Exit codes (stable, documented in DATABASE_MIGRATION_VERIFICATION_REPORT.md)
# ---------------------------------------------------------------------------
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_CLI = 2
EXIT_CONFIG = 3
EXIT_SOURCE = 4
EXIT_CONNECTION = 5
EXIT_SCHEMA = 6
EXIT_TIMESCALE = 7
EXIT_DATA = 8
EXIT_BATCH = 9
EXIT_VERIFY = 10
EXIT_INTERRUPTED = 130

LEDGER_TABLE = "_finsight_migration_ledger"
LEDGER_COLUMNS = ("table_name", "row_key", "row_hash", "source_db", "migrated_at")


class MigrationError(Exception):
    """Base error with a stable process exit code and optional partial state."""

    exit_code = EXIT_ERROR

    def __init__(self, message: str, *, partial: dict[str, Any] | None = None):
        super().__init__(message)
        self.partial = partial or {}


class ConfigError(MigrationError):
    exit_code = EXIT_CONFIG


class SourceError(MigrationError):
    exit_code = EXIT_SOURCE


class ConnectionFailure(MigrationError):
    exit_code = EXIT_CONNECTION


class SchemaError(MigrationError):
    exit_code = EXIT_SCHEMA


class TimescaleError(MigrationError):
    exit_code = EXIT_TIMESCALE


class DataError(MigrationError):
    exit_code = EXIT_DATA


class BatchFailure(MigrationError):
    exit_code = EXIT_BATCH


class VerificationError(MigrationError):
    exit_code = EXIT_VERIFY


class MigrationInterrupted(MigrationError):
    exit_code = EXIT_INTERRUPTED


# ---------------------------------------------------------------------------
# Canonical application schemas.  These mirror what the application actually
# writes (monitoring_manager.py / monitoring_api.py / execution_engine.py), not
# the old broken migration script definitions.
# ---------------------------------------------------------------------------
# (column name, kind, not_null, default, primary_key)
CanonicalSpec = tuple[str, str, bool, str | None, bool]

CANONICAL_TABLES: dict[str, list[CanonicalSpec]] = {
    "metrics": [
        ("id", "serial", True, None, True),
        ("name", "text", True, None, False),
        ("value", "text", False, None, False),
        ("timestamp", "timestamptz", True, None, False),
        ("metric_type", "text", False, None, False),
        ("severity", "text", False, "'normal'", False),
        ("metadata", "text", False, None, False),
    ],
    "alerts": [
        # TEXT primary key is required by the application.  The default keeps
        # the PostgreSQL alert writer working when it omits `id`.
        ("id", "text", True, "(md5(random()::text || clock_timestamp()::text))", True),
        ("title", "text", True, None, False),
        ("description", "text", False, None, False),
        ("severity", "text", False, None, False),
        ("category", "text", False, None, False),
        ("acknowledged", "boolean", False, "FALSE", False),
        ("acknowledged_by", "text", False, None, False),
        ("acknowledged_at", "timestamptz", False, None, False),
        ("escalation_level", "integer", False, "0", False),
        ("resolved", "boolean", False, "FALSE", False),
        ("resolved_by", "text", False, None, False),
        ("resolved_at", "timestamptz", False, None, False),
        ("timestamp", "timestamptz", True, None, False),
        ("metadata", "text", False, None, False),
    ],
    "system_health": [
        ("id", "serial", True, None, True),
        ("component", "text", True, None, False),
        ("status", "text", False, None, False),
        ("timestamp", "timestamptz", True, None, False),
        ("response_time", "double", False, None, False),
        ("error_count", "integer", False, "0", False),
        ("metadata", "text", False, None, False),
    ],
    "risk_metrics": [
        ("id", "serial", True, None, True),
        ("timestamp", "timestamptz", True, None, False),
        ("portfolio_value", "double", False, None, False),
        ("var_1d", "double", False, None, False),
        ("var_5d", "double", False, None, False),
        ("sharpe_ratio", "double", False, None, False),
        ("max_drawdown", "double", False, None, False),
        ("beta", "double", False, None, False),
        ("positions", "text", False, None, False),
        ("metadata", "text", False, None, False),
    ],
    "signal_performance": [
        ("id", "serial", True, None, True),
        ("signal_type", "text", False, None, False),
        ("symbol", "text", False, None, False),
        ("signal_value", "double", False, None, False),
        ("confidence", "double", False, None, False),
        ("actual_return", "double", False, None, False),
        ("timestamp", "timestamptz", True, None, False),
        ("executed", "boolean", False, "FALSE", False),
        ("metadata", "text", False, None, False),
    ],
    "model_performance": [
        ("id", "serial", True, None, True),
        ("model_name", "text", False, None, False),
        ("timestamp", "timestamptz", True, None, False),
        ("accuracy", "double", False, None, False),
        ("precision", "double", False, None, False),
        ("recall", "double", False, None, False),
        ("f1_score", "double", False, None, False),
        ("data_version", "text", False, None, False),
        ("metadata", "text", False, None, False),
    ],
    "paper_positions": [
        ("id", "serial", True, None, True),
        ("symbol", "text", True, None, False),
        ("position_type", "text", False, None, False),
        ("entry_price", "double", False, None, False),
        ("quantity", "double", False, None, False),
        ("current_price", "double", False, None, False),
        ("unrealized_pnl", "double", False, "0", False),
        ("status", "text", False, "'OPEN'", False),
        ("opened_at", "timestamptz", False, None, False),
        ("closed_at", "timestamptz", False, None, False),
        ("confidence", "double", False, "0.0", False),
        ("signal_strength", "double", False, "0.0", False),
        ("peak_price", "double", False, None, False),
        ("metadata", "text", False, None, False),
    ],
    "paper_trades": [
        ("id", "serial", True, None, True),
        ("symbol", "text", False, None, False),
        ("trade_type", "text", False, None, False),
        ("price", "double", False, None, False),
        ("quantity", "double", False, None, False),
        ("realized_pnl", "double", False, None, False),
        ("timestamp", "timestamptz", False, None, False),
        ("position_id", "bigint", False, None, False),
        ("slippage_applied", "double", False, "0.0", False),
        ("metadata", "text", False, None, False),
    ],
    "paper_equity_history": [
        ("id", "serial", True, None, True),
        ("timestamp", "timestamptz", False, None, False),
        ("total_equity", "double", False, None, False),
        ("cash", "double", False, None, False),
        ("positions_value", "double", False, None, False),
    ],
    "trade_performance": [
        ("id", "serial", True, None, True),
        ("symbol", "text", False, None, False),
        ("timestamp", "timestamptz", False, None, False),
        # The execution engine writes integer 0/1 and the API SUM()s it.
        ("win_loss", "integer", False, None, False),
        ("pnl_percent", "double", False, None, False),
        ("position_id", "bigint", False, None, False),
        ("confidence_at_entry", "double", False, None, False),
        ("signal_strength", "double", False, None, False),
        ("metadata", "text", False, None, False),
    ],
    "rejected_signals": [
        ("id", "serial", True, None, True),
        ("timestamp", "timestamptz", False, None, False),
        ("symbol", "text", False, None, False),
        ("signal_type", "text", False, None, False),
        ("confidence", "double", False, None, False),
        ("rejection_reason", "text", False, None, False),
        ("risk_score", "double", False, None, False),
        ("metadata", "text", False, None, False),
    ],
}

# Legacy SQLite names mapped to the application's current PostgreSQL names.
COLUMN_ALIASES: dict[str, dict[str, str]] = {
    "paper_equity_history": {"equity": "total_equity"},
    "paper_trades": {"type": "trade_type", "pnl": "realized_pnl"},
    "trade_performance": {"win": "win_loss", "pnl": "pnl_percent"},
    "paper_positions": {"side": "position_type"},
}

# Tables that must become genuine TimescaleDB hypertables when present.
# alerts is intentionally excluded: it has mutable ack/resolve state and a TEXT
# primary key that application code upserts by id (TimescaleDB requires every
# unique index on a hypertable to include the partition column).  Paper/trade
# tables are also regular tables because they are mutable, joined by primary key
# and/or carry foreign keys.
MANDATORY_HYPERTABLES: tuple[str, ...] = (
    "metrics",
    "system_health",
    "risk_metrics",
    "signal_performance",
    "model_performance",
    "paper_equity_history",
)

HYPERTABLE_EXCLUSION_REASONS: dict[str, str] = {
    "alerts": "mutable alert state and TEXT id primary key/upsert semantics",
    "paper_positions": "mutable positions updated by primary key",
    "paper_trades": "trade ledger joined by primary key/position_id",
    "trade_performance": "trade outcome table joined by position_id",
    "rejected_signals": "not in the application's TimescaleDB hypertable allowlist",
}

KIND_TO_PG: dict[str, tuple[str, str]] = {
    "serial": ("SERIAL", "serial"),
    "text": ("TEXT", "text"),
    "boolean": ("BOOLEAN", "boolean"),
    "integer": ("INTEGER", "integer"),
    "bigint": ("BIGINT", "integer"),
    "double": ("DOUBLE PRECISION", "double"),
    "timestamptz": ("TIMESTAMPTZ", "timestamptz"),
    "timestamp": ("TIMESTAMP", "timestamp"),
    "bytea": ("BYTEA", "bytea"),
    "jsonb": ("JSONB", "jsonb"),
}


# ---------------------------------------------------------------------------
# Small utilities
# ---------------------------------------------------------------------------
_IDENT_RE = re.compile(r"^[^\x00]+$")


def qident(name: str) -> str:
    """Quote an SQL identifier safely (works for PostgreSQL and SQLite)."""
    if not isinstance(name, str) or not name or not _IDENT_RE.match(name):
        raise ValueError(f"Invalid SQL identifier: {name!r}")
    return '"' + name.replace('"', '""') + '"'


def qtable(name: str) -> str:
    return qident(name)


def redact_url(url: str) -> str:
    """Return a URL safe for logs (password replaced with ***)."""
    if not url:
        return "(not set)"
    try:
        parsed = urllib.parse.urlsplit(url)
        if parsed.password is None:
            return url
        user = parsed.username or ""
        host = parsed.hostname or ""
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        netloc = f"{user}:***@{host}"
        if parsed.port:
            netloc += f":{parsed.port}"
        return urllib.parse.urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment))
    except Exception:
        return "(redacted database url)"


def _url_secrets(url: str) -> list[str]:
    secrets: list[str] = []
    if not url:
        return secrets
    secrets.append(url)
    try:
        parsed = urllib.parse.urlsplit(url)
        if parsed.password:
            secrets.append(parsed.password)
            secrets.append(urllib.parse.unquote(parsed.password))
    except Exception:
        pass
    return [s for s in secrets if s]


def redact_message(message: str, url: str) -> str:
    text = str(message)
    for secret in sorted(_url_secrets(url), key=len, reverse=True):
        if secret:
            text = text.replace(secret, "***")
    text = re.sub(r"(postgres(?:ql)?://[^:/@\s]+):[^@\s]+@", r"\1:***@", text)
    text = re.sub(r"(?i)(password\s*=\s*)([^\s;]+)", r"\1***", text)
    return text


def positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive integer") from exc
    if number < 1:
        raise argparse.ArgumentTypeError("must be >= 1")
    return number


# ---------------------------------------------------------------------------
# Source introspection
# ---------------------------------------------------------------------------
@dataclass
class SourceColumn:
    name: str
    declared_type: str
    not_null: bool
    default: str | None
    pk_order: int


@dataclass
class SourceIndex:
    name: str
    unique: bool
    columns: list[str]
    partial: bool = False
    origin: str = "c"


@dataclass
class SourceForeignKey:
    fk_id: int
    columns: list[str]
    ref_table: str
    ref_columns: list[str]
    on_update: str = "NO ACTION"
    on_delete: str = "NO ACTION"


@dataclass
class SourceTable:
    name: str
    columns: list[SourceColumn]
    pk_columns: list[str]
    indexes: list[SourceIndex]
    foreign_keys: list[SourceForeignKey]
    row_count: int
    has_rowid: bool
    rowid_expr: str | None
    ddl: str

    @property
    def column_names(self) -> list[str]:
        return [c.name for c in self.columns]

    def column(self, name: str) -> SourceColumn | None:
        for col in self.columns:
            if col.name == name:
                return col
        return None


@dataclass
class SourceDatabase:
    path: str
    tables: dict[str, SourceTable]
    ignored_internal_tables: list[str]

    @property
    def total_rows(self) -> int:
        return sum(t.row_count for t in self.tables.values())


def _sqlite_ro_uri(path: str) -> str:
    return Path(os.path.abspath(path)).as_uri() + "?mode=ro"


def _open_sqlite(path: str) -> sqlite3.Connection:
    try:
        conn = sqlite3.connect(_sqlite_ro_uri(path), uri=True, timeout=30.0)
        conn.execute("PRAGMA query_only = ON")
        return conn
    except sqlite3.Error as exc:
        raise SourceError(f"Cannot open SQLite source read-only at {path!r}: {exc}") from exc


def _sqlite_pragma(conn: sqlite3.Connection, pragma: str, name: str) -> list[tuple]:
    return conn.execute(f"PRAGMA {pragma}({qident(name)})").fetchall()


def introspect_sqlite(path: str) -> SourceDatabase:
    if not path or not os.path.isfile(path):
        raise SourceError(f"SQLite source database not found: {path}")
    conn = _open_sqlite(path)
    try:
        rows = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type = 'table' ORDER BY name"
        ).fetchall()
        ignored = [name for name, _ in rows if name.startswith("sqlite_")]
        tables: dict[str, SourceTable] = {}
        for name, ddl in rows:
            if name.startswith("sqlite_"):
                continue
            ddl_text = ddl or ""
            pragma_cols = _sqlite_pragma(conn, "table_info", name)
            columns = [
                SourceColumn(
                    name=row[1],
                    declared_type=(row[2] or "").strip(),
                    not_null=bool(row[3]),
                    default=row[4],
                    pk_order=int(row[5] or 0),
                )
                for row in pragma_cols
            ]
            if not columns:
                raise SourceError(f"Source table {name!r} has no readable columns")
            pk_columns = [c.name for c in sorted((c for c in columns if c.pk_order > 0), key=lambda c: c.pk_order)]
            has_rowid = "WITHOUT ROWID" not in ddl_text.upper()
            rowid_expr = None
            if has_rowid:
                for candidate in ("_rowid_", "rowid", "oid"):
                    if candidate not in {c.name for c in columns}:
                        rowid_expr = candidate
                        break
            indexes: list[SourceIndex] = []
            for idx in _sqlite_pragma(conn, "index_list", name):
                # seq, name, unique, origin, partial
                idx_name, unique, origin, partial = idx[1], bool(idx[2]), idx[3], bool(idx[4])
                if origin == "pk":
                    continue
                idx_cols_rows = _sqlite_pragma(conn, "index_info", idx_name)
                idx_cols = [r[2] for r in idx_cols_rows if r[2] is not None]
                if not idx_cols or len(idx_cols) != len(idx_cols_rows):
                    logger.warning("Ignoring expression index %s on %s", idx_name, name)
                    continue
                indexes.append(SourceIndex(idx_name, unique, idx_cols, partial, origin))
            grouped_fks: dict[int, list[tuple]] = {}
            for fk in _sqlite_pragma(conn, "foreign_key_list", name):
                # id, seq, table, from, to, on_update, on_delete, match
                grouped_fks.setdefault(int(fk[0]), []).append(fk)
            fks: list[SourceForeignKey] = []
            for fk_id in sorted(grouped_fks):
                parts = sorted(grouped_fks[fk_id], key=lambda r: int(r[1]))
                ref_table = parts[0][2]
                ref_cols = [p[4] for p in parts if p[4] is not None]
                fks.append(
                    SourceForeignKey(
                        fk_id=fk_id,
                        columns=[p[3] for p in parts],
                        ref_table=ref_table,
                        ref_columns=ref_cols,
                        on_update=(parts[0][5] or "NO ACTION").upper(),
                        on_delete=(parts[0][6] or "NO ACTION").upper(),
                    )
                )
            # Fail closed early on duplicate explicit `id` values in tables that
            # do not declare id as a primary key.
            if "id" in {c.name for c in columns} and "id" not in pk_columns:
                dup = conn.execute(
                    f"SELECT {qident('id')}, COUNT(*) FROM {qtable(name)} "
                    f"WHERE {qident('id')} IS NOT NULL GROUP BY {qident('id')} "
                    "HAVING COUNT(*) > 1 LIMIT 5"
                ).fetchall()
                if dup:
                    sample = ", ".join(repr(r[0]) for r in dup[:3])
                    raise DataError(
                        f"Duplicate id values in source table {name!r} (sample: {sample}); "
                        "refusing to migrate ambiguous identifiers"
                    )
            try:
                count = int(conn.execute(f"SELECT COUNT(*) FROM {qtable(name)}").fetchone()[0])
            except sqlite3.Error as exc:
                raise SourceError(f"Cannot count rows in source table {name!r}: {exc}") from exc
            tables[name] = SourceTable(
                name=name,
                columns=columns,
                pk_columns=pk_columns,
                indexes=indexes,
                foreign_keys=fks,
                row_count=count,
                has_rowid=has_rowid,
                rowid_expr=rowid_expr,
                ddl=ddl_text,
            )
        return SourceDatabase(path=os.path.abspath(path), tables=tables, ignored_internal_tables=ignored)
    except sqlite3.Error as exc:
        raise SourceError(f"Failed to read SQLite source schema at {path!r}: {exc}") from exc
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Type translation and value conversion
# ---------------------------------------------------------------------------
def default_io_kind(category: str) -> str:
    """Map a planned/actual column category to its row IO adapter kind."""
    if category == "serial":
        return "integer"
    if category == "boolean":
        return "bool"
    return category


def translate_sqlite_type(declared_type: str) -> tuple[str, str]:
    """Map a SQLite declared type to (PostgreSQL type, canonical category).

    SQLite is dynamically typed, so the declared type only guides the target
    affinity.  JSON/JSONB metadata is stored as TEXT because the application
    calls json.loads() on the raw psycopg2 value; existing JSON/JSONB
    destination columns are still supported by the planner.
    """
    raw = (declared_type or "").strip().upper()
    base = re.split(r"[\s(]", raw, maxsplit=1)[0].strip() if raw else ""
    if not raw:
        return "TEXT", "text"
    if "BOOL" in raw:
        return "BOOLEAN", "boolean"
    if "JSON" in raw:
        return "TEXT", "text"
    if "INTERVAL" in raw:
        return "TEXT", "text"
    if "BIGINT" in raw or ("INT" in raw and "8" in raw):
        return "BIGINT", "integer"
    if "INT" in raw:
        return "BIGINT", "integer"
    if any(token in raw for token in ("CHAR", "CLOB", "TEXT", "VARCHAR")):
        return "TEXT", "text"
    if any(token in raw for token in ("REAL", "FLOA", "DOUB")):
        return "DOUBLE PRECISION", "double"
    if any(token in raw for token in ("NUM", "DEC")):
        return "DOUBLE PRECISION", "double"
    if "TIMESTAMP" in raw or "DATETIME" in raw or base == "DATE" or "DATE" in raw:
        return "TIMESTAMPTZ", "timestamptz"
    if "BLOB" in raw or "BINARY" in raw or "BYTEA" in raw:
        return "BYTEA", "bytea"
    return "TEXT", "text"


def translate_sqlite_default(default: str | None, target_kind: str) -> str | None:
    if default is None:
        return None
    value = str(default).strip()
    if not value or value.upper() == "NULL":
        return None
    upper = value.upper()
    if target_kind in ("boolean", "bool"):
        normalized = upper.strip("'\"")
        if normalized in ("TRUE", "1"):
            return "TRUE"
        if normalized in ("FALSE", "0"):
            return "FALSE"
        return None
    if upper in ("TRUE", "FALSE"):
        return upper if target_kind == "boolean" else ("1" if upper == "TRUE" else "0")
    if upper in ("CURRENT_TIMESTAMP", "CURRENT_DATE", "CURRENT_TIME", "NOW()"):
        return "CURRENT_TIMESTAMP" if target_kind in ("timestamptz", "timestamp") else None
    # Simple quoted string literal (SQLite uses '' escapes like PostgreSQL).
    if len(value) >= 2 and value[0] == "'" and value[-1] == "'":
        return value.replace("\\'", "''")
    if re.fullmatch(r"[+-]?\d+(\.\d+)?([eE][+-]?\d+)?", value):
        return value
    # Parenthesized SQLite expressions/functions (e.g. datetime('now')) are
    # not portable.  Inserts always specify explicit source values, so omitting
    # the default is safe for the migration itself.
    return None


def parse_bool(value: Any, context: str = "") -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if value in (0, 1):
            return bool(value)
        raise DataError(f"Cannot convert numeric value {value!r} to boolean{context}")
    if isinstance(value, bytes):
        value = value.decode("utf-8")
    if isinstance(value, str):
        norm = value.strip().lower()
        if norm in ("1", "true", "t", "yes", "y", "on"):
            return True
        if norm in ("0", "false", "f", "no", "n", "off"):
            return False
    raise DataError(f"Cannot convert value {value!r} to boolean{context}")


def parse_timestamp(value: Any, context: str = "") -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        except (OverflowError, OSError, ValueError) as exc:
            raise DataError(f"Cannot convert numeric timestamp {value!r}{context}") from exc
    if isinstance(value, bytes):
        try:
            value = value.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DataError(f"Cannot decode binary timestamp{context}") from exc
    if isinstance(value, str):
        text = value.strip()
        if not text:
            raise DataError(f"Empty string is not a valid timestamp{context}")
        candidate = text
        if candidate.endswith(("Z", "z")):
            candidate = candidate[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(candidate)
        except ValueError:
            for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
                try:
                    dt = datetime.strptime(candidate, fmt)
                    break
                except ValueError:
                    continue
            else:
                raise DataError(f"Cannot parse timestamp value {value!r}{context}")
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    raise DataError(f"Cannot convert value {value!r} to timestamp{context}")


def canonical_timestamp_string(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")


_INTERVAL_TOKEN_RE = re.compile(
    r"([+-]?\d+(?:\.\d+)?)\s*(years?|yrs?|y|mons?|months?|weeks?|w|days?|d|"
    r"hours?|hrs?|h|mins?|minutes?|m|secs?|seconds?|s|milliseconds?|ms)\b",
    re.IGNORECASE,
)
_INTERVAL_CLOCK_RE = re.compile(r"([+-]?)(\d+):(\d{2}):(\d{2})(?:\.(\d+))?")


def parse_interval_microseconds(value: Any, context: str = "") -> int:
    """Normalize a PostgreSQL interval or textual interval to microseconds.

    psycopg2 returns PostgreSQL intervals as ``datetime.timedelta`` with months
    normalized to 30 days and years to 365 days.  Parsing text the same way
    lets us compare a source TEXT interval column with an existing destination
    INTERVAL column without altering the destination schema.
    """
    if isinstance(value, timedelta):
        return (
            value.days * 86_400_000_000
            + value.seconds * 1_000_000
            + value.microseconds
        )
    if isinstance(value, (bytes, bytearray, memoryview)):
        try:
            value = bytes(value).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DataError(f"Binary value is not a valid interval{context}") from exc
    if not isinstance(value, str):
        raise DataError(f"Cannot convert {type(value).__name__} {value!r} to interval{context}")
    text = value.strip()
    if not text:
        raise DataError(f"Empty string is not a valid interval{context}")
    original = text
    negative = False
    if text.lower().endswith("ago"):
        negative = True
        text = text[:-3].strip()
    if text.startswith("@"):
        text = text[1:].strip()
    if text.startswith(("+", "-")):
        if text[0] == "-":
            negative = not negative
        text = text[1:].strip()

    # ISO-8601 duration (e.g. P1DT2H30M).
    iso = re.fullmatch(
        r"P(?:(?P<years>\d+(?:\.\d+)?)Y)?(?:(?P<months>\d+(?:\.\d+)?)M)?"
        r"(?:(?P<weeks>\d+(?:\.\d+)?)W)?(?:(?P<days>\d+(?:\.\d+)?)D)?"
        r"(?:T(?:(?P<hours>\d+(?:\.\d+)?)H)?(?:(?P<minutes>\d+(?:\.\d+)?)M)?"
        r"(?:(?P<seconds>\d+(?:\.\d+)?)S)?)?",
        text,
        re.IGNORECASE,
    )
    if iso and any(iso.groupdict().values()):
        unit_micros = {
            "years": Decimal(365 * 86_400_000_000),
            "months": Decimal(30 * 86_400_000_000),
            "weeks": Decimal(7 * 86_400_000_000),
            "days": Decimal(86_400_000_000),
            "hours": Decimal(3_600_000_000),
            "minutes": Decimal(60_000_000),
            "seconds": Decimal(1_000_000),
        }
        total = Decimal(0)
        for key, unit in unit_micros.items():
            part = iso.group(key)
            if part:
                total += Decimal(part) * unit
        micros = int(total)
        return -micros if negative else micros

    total = Decimal(0)
    clock_match = _INTERVAL_CLOCK_RE.search(text)
    if clock_match:
        sign, hours, minutes, seconds, fraction = clock_match.groups()
        part = Decimal(hours) * 3_600 + Decimal(minutes) * 60 + Decimal(seconds)
        if fraction:
            part += Decimal("0." + fraction)
        micros = int((part * 1_000_000).to_integral_value())
        total += -micros if sign == "-" else micros
        text = (text[: clock_match.start()] + " " + text[clock_match.end() :]).strip()
    consumed = False
    unit_seconds = {
        "y": Decimal(365 * 86400),
        "year": Decimal(365 * 86400),
        "years": Decimal(365 * 86400),
        "yr": Decimal(365 * 86400),
        "yrs": Decimal(365 * 86400),
        "mon": Decimal(30 * 86400),
        "mons": Decimal(30 * 86400),
        "month": Decimal(30 * 86400),
        "months": Decimal(30 * 86400),
        "w": Decimal(7 * 86400),
        "week": Decimal(7 * 86400),
        "weeks": Decimal(7 * 86400),
        "d": Decimal(86400),
        "day": Decimal(86400),
        "days": Decimal(86400),
        "h": Decimal(3600),
        "hr": Decimal(3600),
        "hrs": Decimal(3600),
        "hour": Decimal(3600),
        "hours": Decimal(3600),
        "m": Decimal(60),
        "min": Decimal(60),
        "mins": Decimal(60),
        "minute": Decimal(60),
        "minutes": Decimal(60),
        "s": Decimal(1),
        "sec": Decimal(1),
        "secs": Decimal(1),
        "second": Decimal(1),
        "seconds": Decimal(1),
        "ms": Decimal("0.001"),
        "msec": Decimal("0.001"),
        "msecs": Decimal("0.001"),
        "millisecond": Decimal("0.001"),
        "milliseconds": Decimal("0.001"),
    }

    def _replace(match: re.Match) -> str:
        nonlocal total, consumed
        consumed = True
        number = Decimal(match.group(1))
        unit = match.group(2).lower()
        total += number * unit_seconds[unit] * Decimal(1_000_000)
        return " "

    remainder = _INTERVAL_TOKEN_RE.sub(_replace, text)
    if remainder.strip() or not (consumed or clock_match):
        raise DataError(f"Cannot parse interval value {original!r}{context}")
    micros = int(total.to_integral_value())
    return -micros if negative else micros


def _canonical_json_value(value: Any, context: str = "") -> str:
    if isinstance(value, (bytes, bytearray, memoryview)):
        value = bytes(value).decode("utf-8")
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise DataError(f"Invalid JSON value{context}: {exc}") from exc
    if isinstance(value, Decimal):
        value = float(value)
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise DataError(f"Value is not JSON serializable{context}: {exc}") from exc


def transform_value(io_kind: str, value: Any, context: str = "") -> Any:
    """Convert a SQLite value into a Python value suitable for the target column."""
    if value is None:
        return None
    if io_kind == "text":
        if isinstance(value, (bytes, bytearray, memoryview)):
            try:
                return bytes(value).decode("utf-8")
            except UnicodeDecodeError as exc:
                raise DataError(f"Binary value cannot be stored as TEXT{context}") from exc
        if isinstance(value, bool):
            return "true" if value else "false"
        return str(value)
    if io_kind == "json":
        if isinstance(value, (bytes, bytearray, memoryview)):
            value = bytes(value).decode("utf-8")
        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError as exc:
                raise DataError(f"Invalid JSON value{context}: {exc}") from exc
        if isinstance(value, Decimal):
            return float(value)
        return value
    if io_kind in ("bool", "bool_int"):
        parsed = parse_bool(value, context)
        if io_kind == "bool_int":
            return None if parsed is None else (1 if parsed else 0)
        return parsed
    if io_kind == "bool_from_int":
        # Destination column is BOOLEAN while the application/source models
        # this column as integer 0/1 (or vice versa).  Store a real boolean.
        return parse_bool(value, context)
    if io_kind == "interval":
        parse_interval_microseconds(value, context)
        if isinstance(value, (bytes, bytearray, memoryview)):
            value = bytes(value).decode("utf-8")
        return str(value).strip()
    if io_kind == "integer":
        if isinstance(value, bool):
            return 1 if value else 0
        if isinstance(value, int):
            return value
        if isinstance(value, float):
            if value.is_integer():
                return int(value)
            raise DataError(f"Non-integral value {value!r} for integer column{context}")
        if isinstance(value, str):
            try:
                return int(value.strip())
            except ValueError as exc:
                raise DataError(f"Cannot convert {value!r} to integer{context}") from exc
        raise DataError(f"Cannot convert {type(value).__name__} to integer{context}")
    if io_kind in ("double", "numeric"):
        if isinstance(value, bool):
            return 1.0 if value else 0.0
        if isinstance(value, (int, float, Decimal)):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value.strip())
            except ValueError as exc:
                raise DataError(f"Cannot convert {value!r} to number{context}") from exc
        raise DataError(f"Cannot convert {type(value).__name__} to number{context}")
    if io_kind in ("timestamptz", "timestamp"):
        dt = parse_timestamp(value, context)
        if dt is None:
            return None
        if io_kind == "timestamp":
            # Destination TIMESTAMP WITHOUT TIME ZONE: store UTC wall time
            # deterministically (session timezone is pinned to UTC).
            return dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt.astimezone(timezone.utc)
    if io_kind == "bytea":
        if isinstance(value, bytes):
            return value
        if isinstance(value, (bytearray, memoryview)):
            return bytes(value)
        if isinstance(value, str):
            return value.encode("utf-8")
        raise DataError(f"Cannot convert {type(value).__name__} to BYTEA{context}")
    raise DataError(f"Unknown IO kind {io_kind!r}{context}")


def adapt_param(io_kind: str, value: Any) -> Any:
    if value is None:
        return None
    if io_kind == "json":
        return psycopg2.extras.Json(value)
    if io_kind == "bytea":
        return psycopg2.Binary(value)
    return value


def canonical_value(io_kind: str, value: Any, context: str = "") -> Any:
    """Return a deterministic, JSON-serializable value for hashing/comparison."""
    if value is None:
        return None
    if io_kind == "text":
        if isinstance(value, (bytes, bytearray, memoryview)):
            return bytes(value).decode("utf-8")
        return str(value)
    if io_kind == "json":
        return _canonical_json_value(value, context)
    if io_kind == "bool":
        return parse_bool(value, context)
    if io_kind == "bool_int":
        return 1 if parse_bool(value, context) else 0
    if io_kind == "bool_from_int":
        return parse_bool(value, context)
    if io_kind == "interval":
        return parse_interval_microseconds(value, context)
    if io_kind == "integer":
        if isinstance(value, bool):
            return int(value)
        if isinstance(value, Decimal):
            return int(value)
        return int(value)
    if io_kind in ("double", "numeric"):
        number = float(value)
        if math.isnan(number):
            return "NaN"
        if math.isinf(number):
            return "Infinity" if number > 0 else "-Infinity"
        if number == 0.0:
            return 0.0
        return number
    if io_kind in ("timestamp", "timestamptz"):
        return canonical_timestamp_string(parse_timestamp(value, context))
    if io_kind == "bytea":
        if isinstance(value, str):
            raw = value.encode("utf-8")
        else:
            raw = bytes(value)
        return "hex:" + base64.b64encode(raw).decode("ascii")
    raise DataError(f"Unknown IO kind {io_kind!r}{context}")


def hash_canonical(values: list[Any]) -> str:
    payload = json.dumps(values, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Plan data structures
# ---------------------------------------------------------------------------
@dataclass
class TargetColumn:
    name: str
    desired_pg_type: str
    desired_kind: str
    category: str
    not_null: bool
    default: str | None
    primary_key: bool = False
    serial: bool = False
    canonical: bool = False
    source_column: str | None = None
    existing: bool = False
    existing_type: str | None = None
    exists_type_full: str | None = None
    existing_nullable: bool | None = None
    existing_default: str | None = None
    io_kind: str | None = None
    needs_add: bool = False
    adapted_from_existing: bool = False

    def resolved_io_kind(self) -> str:
        return self.io_kind or self.category


@dataclass
class PlannedIndex:
    name: str
    columns: list[str]
    unique: bool
    source: str


@dataclass
class PlannedForeignKey:
    name: str
    columns: list[str]
    ref_table: str
    ref_columns: list[str]
    on_update: str
    on_delete: str


@dataclass
class TablePlan:
    name: str
    source_table: SourceTable
    columns: list[TargetColumn]
    source_to_target: dict[str, str]
    pk_columns: list[str]
    source_pk_columns: list[str]
    create_table: bool
    table_exists: bool
    existing_pk_columns: list[str]
    existing_columns: dict[str, dict[str, Any]]
    extra_existing_columns: list[str]
    columns_to_add: list[str]
    indexes: list[PlannedIndex] = field(default_factory=list)
    foreign_keys: list[PlannedForeignKey] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    action: str = "exists"
    destination_before_count: int = 0
    destination_after_count: int = 0
    inserted: int = 0
    already_present: int = 0
    batches: int = 0
    committed_rows: int = 0
    verification: dict[str, Any] = field(default_factory=dict)
    hypertable_required: bool = False
    hypertable_action: str = "none"
    hypertable_reason: str = ""
    existing_hypertable: bool = False
    source_digest: str | None = None
    destination_digest: str | None = None
    event: dict[str, Any] = field(default_factory=dict)

    def columns_by_name(self) -> dict[str, TargetColumn]:
        return {c.name: c for c in self.columns}

    def source_target_columns(self) -> list[TargetColumn]:
        by_name = self.columns_by_name()
        return [by_name[self.source_to_target[c.name]] for c in self.source_table.columns]

    def insert_target_columns(self) -> list[TargetColumn]:
        return self.source_target_columns()

    def pk_target_names(self) -> list[str]:
        return [self.source_to_target[c] for c in self.source_pk_columns if c in self.source_to_target]

    def schema_action_label(self) -> str:
        if self.create_table:
            return "create"
        if self.columns_to_add:
            return "alter(add:" + ",".join(self.columns_to_add) + ")"
        return "exists"


# ---------------------------------------------------------------------------
# Destination inspection and planning
# ---------------------------------------------------------------------------
def pg_category(data_type: str) -> str:
    dt = (data_type or "").lower()
    if dt in ("text", "character varying", "character", "name", "citext"):
        return "text"
    if dt == "boolean":
        return "boolean"
    if dt in ("smallint", "integer", "bigint"):
        return "integer"
    if dt in ("real", "double precision"):
        return "double"
    if dt in ("numeric", "decimal"):
        return "numeric"
    if dt.startswith("timestamp without time zone"):
        return "timestamp"
    if dt.startswith("timestamp with time zone"):
        return "timestamptz"
    if dt == "bytea":
        return "bytea"
    if dt in ("json", "jsonb"):
        return "json"
    if dt == "interval":
        return "interval"
    return dt or "unknown"


def choose_io_kind(desired_category: str, actual_category: str | None) -> str | None:
    """Return the IO adapter kind when desired/actual types are compatible."""
    if actual_category is None:
        return default_io_kind(desired_category)
    if desired_category == "text":
        if actual_category == "text":
            return "text"
        if actual_category == "json":
            return "json"
        if actual_category == "interval":
            return "interval"
        return None
    if desired_category == "boolean":
        if actual_category == "boolean":
            return "bool"
        if actual_category == "integer":
            return "bool_int"
        return None
    if desired_category in ("serial", "integer", "bigint"):
        if actual_category == "integer":
            return "integer"
        if actual_category == "boolean":
            return "bool_from_int"
        return None
    if desired_category == "double":
        if actual_category in ("double", "numeric"):
            return "double"
        return None
    if desired_category == "numeric":
        if actual_category in ("numeric", "double"):
            return "numeric" if actual_category == "numeric" else "double"
        return None
    if desired_category in ("timestamptz", "timestamp"):
        if actual_category == "timestamptz":
            return "timestamptz"
        if actual_category == "timestamp":
            return "timestamp"
        return None
    if desired_category == "bytea":
        return "bytea" if actual_category == "bytea" else None
    if desired_category == "jsonb":
        return "json" if actual_category in ("json", "text") else None
    return None


def _query_extension_info(conn) -> dict[str, Any]:
    cur = conn.cursor()
    cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'timescaledb'")
    row = cur.fetchone()
    installed = bool(row and row[0])
    installed_version = row[0] if installed else None
    available_version = None
    try:
        cur.execute(
            "SELECT default_version, installed_version FROM pg_available_extensions "
            "WHERE name = 'timescaledb'"
        )
        r = cur.fetchone()
        if r:
            available_version = r[0]
            if r[1] and not installed_version:
                installed_version = r[1]
                installed = True
    except psycopg2.Error:
        # Some managed providers restrict pg_available_extensions; treat an
        # absent row as "not available".
        conn.rollback()
    cur.execute("SHOW server_version")
    server_version = cur.fetchone()[0]
    conn.rollback()
    return {
        "installed": installed,
        "installed_version": installed_version,
        "available": available_version is not None,
        "available_version": available_version,
        "server_version": server_version,
    }


def _query_existing_tables(conn, table_names: list[str]) -> dict[str, dict[str, Any]]:
    if not table_names:
        return {}
    cur = conn.cursor()
    cur.execute(
        "SELECT table_name, column_name, data_type, udt_name, is_nullable, column_default, "
        "character_maximum_length FROM information_schema.columns "
        "WHERE table_schema = current_schema() AND table_name = ANY(%s) "
        "ORDER BY table_name, ordinal_position",
        (table_names,),
    )
    tables: dict[str, dict[str, Any]] = {}
    for tname, cname, dtype, udt, nullable, default, maxlen in cur.fetchall():
        entry = tables.setdefault(tname, {"columns": {}, "pk": [], "unique_indexes": []})
        entry["columns"][cname] = {
            "data_type": dtype,
            "udt_name": udt,
            "is_nullable": nullable == "YES",
            "column_default": default,
            "character_maximum_length": maxlen,
        }
    # Primary keys
    cur.execute(
        "SELECT tc.table_name, kcu.column_name, kcu.ordinal_position "
        "FROM information_schema.table_constraints tc "
        "JOIN information_schema.key_column_usage kcu "
        "  ON tc.constraint_name = kcu.constraint_name AND tc.table_schema = kcu.table_schema "
        "WHERE tc.table_schema = current_schema() AND tc.constraint_type = 'PRIMARY KEY' "
        "AND tc.table_name = ANY(%s) ORDER BY tc.table_name, kcu.ordinal_position",
        (table_names,),
    )
    for tname, cname, _ in cur.fetchall():
        if tname in tables:
            tables[tname]["pk"].append(cname)
    # Unique indexes (including unique constraints): include expression indexes
    # conservatively so hypertable planning fails closed when an existing unique
    # index cannot be verified to contain the partition column.
    cur.execute(
        "SELECT t.relname, i.relname, ix.indisprimary, "
        "array_agg(a.attname ORDER BY k.ord) FILTER (WHERE k.attnum > 0) AS cols, "
        "bool_or(k.attnum = 0) AS has_expression "
        "FROM pg_index ix "
        "JOIN pg_class t ON t.oid = ix.indrelid "
        "JOIN pg_namespace n ON n.oid = t.relnamespace "
        "JOIN pg_class i ON i.oid = ix.indexrelid "
        "JOIN LATERAL unnest(ix.indkey) WITH ORDINALITY AS k(attnum, ord) ON true "
        "LEFT JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum "
        "WHERE n.nspname = current_schema() AND t.relname = ANY(%s) AND ix.indisunique "
        "GROUP BY t.relname, i.relname, ix.indisprimary "
        "ORDER BY t.relname, i.relname",
        (table_names,),
    )
    for tname, idxname, is_primary, cols, has_expr in cur.fetchall():
        if tname in tables:
            tables[tname]["unique_indexes"].append(
                {
                    "name": idxname,
                    "primary": bool(is_primary),
                    "columns": list(cols or []),
                    "has_expression": bool(has_expr),
                }
            )
    # Existing index names per table (for collision detection)
    cur.execute(
        "SELECT tablename, indexname FROM pg_indexes "
        "WHERE schemaname = current_schema() AND tablename = ANY(%s)",
        (table_names,),
    )
    existing_indexes: dict[str, set[str]] = {}
    for tname, idxname in cur.fetchall():
        existing_indexes.setdefault(tname, set()).add(idxname)
    for tname, entry in tables.items():
        entry["index_names"] = existing_indexes.get(tname, set())
    conn.rollback()
    return tables


def _query_ledger_info(conn) -> dict[str, Any]:
    cur = conn.cursor()
    cur.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = current_schema() AND table_name = %s",
        (LEDGER_TABLE,),
    )
    cols = {r[0] for r in cur.fetchall()}
    info: dict[str, Any] = {"exists": bool(cols), "columns": sorted(cols), "counts": {}, "total": 0}
    if cols:
        missing = {"table_name", "row_key", "row_hash", "source_db"} - cols
        if missing:
            conn.rollback()
            raise SchemaError(
                f"Existing migration ledger {LEDGER_TABLE!r} is missing columns: {sorted(missing)}"
            )
        cur.execute(f"SELECT table_name, COUNT(*) FROM {qtable(LEDGER_TABLE)} GROUP BY table_name")
        counts = {r[0]: int(r[1]) for r in cur.fetchall()}
        info["counts"] = counts
        info["total"] = sum(counts.values())
    conn.rollback()
    return info


def _query_existing_hypertables(conn, extension_info: dict[str, Any]) -> set[str]:
    if not extension_info.get("installed"):
        return set()
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT hypertable_name FROM timescaledb_information.hypertables "
            "WHERE hypertable_schema = current_schema()"
        )
        names = {r[0] for r in cur.fetchall()}
        conn.rollback()
        return names
    except psycopg2.Error:
        conn.rollback()
        return set()


def _translate_column_specs(plan: TablePlan) -> list[TargetColumn]:
    """Internal helper kept for clarity; see build_table_plans."""
    return plan.columns


def _map_column(source_col: SourceColumn, target_name: str) -> tuple[str, str]:
    pg_type, category = translate_sqlite_type(source_col.declared_type)
    return pg_type, category


def _build_columns_for_table(
    table: SourceTable,
    alias_map: dict[str, str],
    canonical_specs: list[CanonicalSpec] | None,
) -> tuple[list[TargetColumn], dict[str, str], list[str]]:
    source_by_name = {c.name: c for c in table.columns}
    applied_alias: dict[str, str] = {}
    for legacy, modern in alias_map.items():
        if legacy in source_by_name and modern not in source_by_name:
            applied_alias[legacy] = modern
    source_to_target = {c.name: applied_alias.get(c.name, c.name) for c in table.columns}
    columns: list[TargetColumn] = []
    used_targets: set[str] = set()

    canonical_pk_name: str | None = None
    if canonical_specs:
        for name, kind, notnull, default, is_pk in canonical_specs:
            if is_pk:
                canonical_pk_name = name
                break
    source_pk_names = list(table.pk_columns)
    skip_canonical_pk = bool(
        canonical_pk_name
        and source_pk_names
        and canonical_pk_name not in source_pk_names
        and canonical_pk_name not in source_by_name
    )

    if canonical_specs:
        for name, kind, notnull, default, is_pk in canonical_specs:
            if is_pk and skip_canonical_pk and name == canonical_pk_name:
                continue
            source_name = None
            for src in table.columns:
                if source_to_target[src.name] == name:
                    source_name = src.name
                    break
            pg_type, category = KIND_TO_PG.get(kind, (kind.upper(), kind))
            src_col = source_by_name.get(source_name) if source_name else None
            col = TargetColumn(
                name=name,
                desired_pg_type=pg_type,
                desired_kind=kind,
                category=category,
                not_null=(src_col.not_null if src_col is not None else notnull),
                default=default,
                primary_key=False,
                serial=kind == "serial" or (is_pk and int(category == "integer") and kind == "serial"),
                canonical=True,
                source_column=source_name,
            )
            columns.append(col)
            used_targets.add(name)
    # Add aliased/source-only columns.  If a source column maps to a canonical
    # name it was already added above; source columns not covered become extra
    # preserved columns using their translated SQLite type.
    canonical_names = {c[0] for c in canonical_specs or []}
    for src in table.columns:
        target_name = source_to_target[src.name]
        if target_name in used_targets:
            continue
        if canonical_specs and target_name in canonical_names and skip_canonical_pk and target_name == canonical_pk_name:
            # Should not occur; preserve source name instead.
            target_name = src.name
            source_to_target[src.name] = target_name
        pg_type, category = _map_column(src, target_name)
        if canonical_specs and target_name in canonical_names:
            spec = next(s for s in canonical_specs if s[0] == target_name)
            kind = spec[1]
            pg_type, category = KIND_TO_PG.get(kind, (kind.upper(), kind))
        else:
            kind = "serial" if (category == "integer" and src.name in source_pk_names and len(source_pk_names) == 1) else category
        if kind == "serial":
            pg_type = "SERIAL"
        col = TargetColumn(
            name=target_name,
            desired_pg_type="SERIAL" if kind == "serial" else pg_type,
            desired_kind=kind,
            category="serial" if kind == "serial" else category,
            not_null=(src.name in source_pk_names) or src.not_null,
            default=translate_sqlite_default(src.default, category),
            canonical=False,
            source_column=src.name,
            serial=kind == "serial",
        )
        columns.append(col)
        used_targets.add(target_name)

    # Preserve source PK choice; otherwise fall back to canonical primary key.
    pk_names: list[str] = []
    if source_pk_names:
        pk_names = [source_to_target[name] for name in source_pk_names if name in source_to_target]
    elif canonical_pk_name and canonical_pk_name in used_targets:
        pk_names = [canonical_pk_name]
    return columns, source_to_target, pk_names


def _prepare_primary_key_types(columns: list[TargetColumn], pk_names: list[str]) -> None:
    by_name = {c.name: c for c in columns}
    for name in pk_names:
        col = by_name.get(name)
        if col is None:
            raise SchemaError(f"Primary-key column {name!r} not found in planned columns")
        col.primary_key = True
        col.not_null = True
        if len(pk_names) == 1:
            if col.desired_kind in ("serial", "integer", "bigint") or col.category in ("integer", "serial"):
                col.desired_kind = "serial"
                col.desired_pg_type = "SERIAL"
                col.category = "serial"
                col.serial = True
            elif col.desired_kind == "text":
                col.desired_pg_type = "TEXT"
                col.category = "text"
                col.serial = False
            else:
                # Preserve other PK types (e.g. UUID text / integer aliases).
                col.serial = False
        else:
            # Composite primary key: a column that was already SERIAL (for
            # example a TimescaleDB-compatible (id, timestamp) key) keeps its
            # sequence default so application inserts that omit id still work.
            if col.serial or col.desired_kind == "serial" or col.desired_pg_type == "SERIAL":
                col.desired_kind = "serial"
                col.desired_pg_type = "SERIAL"
                col.category = "serial"
                col.serial = True
            else:
                col.serial = False


def _build_indexes_and_fks(
    table: SourceTable,
    columns_by_name: dict[str, TargetColumn],
    source_to_target: dict[str, str],
    source_tables: dict[str, SourceTable],
) -> tuple[list[PlannedIndex], list[PlannedForeignKey], list[str]]:
    indexes: list[PlannedIndex] = []
    warnings: list[str] = []
    existing_names: set[str] = set()
    for idx in table.indexes:
        if idx.partial:
            warnings.append(f"partial index {idx.name!r} is not translated")
            continue
        mapped_cols = [source_to_target.get(c, c) for c in idx.columns]
        missing = [c for c in mapped_cols if c not in columns_by_name]
        if missing:
            warnings.append(f"index {idx.name!r} skipped: columns {missing} not in destination plan")
            continue
        if idx.origin == "u" or idx.name.startswith("sqlite_autoindex"):
            name = "uq_" + table.name + "_" + "_".join(mapped_cols)
            if len(name) > 60:
                name = name[:45] + "_" + hashlib.sha256(name.encode()).hexdigest()[:10]
        else:
            name = idx.name
        base_name = name
        counter = 2
        while name in existing_names:
            suffix = f"_{counter}"
            name = base_name[: 60 - len(suffix)] + suffix
            counter += 1
        existing_names.add(name)
        indexes.append(PlannedIndex(name=name, columns=mapped_cols, unique=idx.unique, source=idx.name))
    foreign_keys: list[PlannedForeignKey] = []
    for fk in table.foreign_keys:
        if fk.ref_table not in source_tables:
            warnings.append(
                f"foreign key to {fk.ref_table!r} skipped: referenced table is not in the source database"
            )
            continue
        ref_table = source_tables[fk.ref_table]
        ref_pk = list(ref_table.pk_columns)
        ref_source_cols = fk.ref_columns or ref_pk[: len(fk.columns)]
        if len(ref_source_cols) != len(fk.columns) or not ref_source_cols:
            warnings.append(f"foreign key {fk.fk_id} on {table.name!r} has unresolved referenced columns")
            continue
        ref_aliases = COLUMN_ALIASES.get(fk.ref_table, {})
        cols = [source_to_target.get(c, c) for c in fk.columns]
        ref_cols = [ref_aliases.get(c, c) for c in ref_source_cols]
        if any(c not in columns_by_name for c in cols):
            warnings.append(f"foreign key {fk.fk_id} on {table.name!r} references unmapped local columns")
            continue
        name_seed = f"{table.name}:{fk.fk_id}:{','.join(cols)}:{fk.ref_table}:{','.join(ref_cols)}"
        fk_name = "fk_" + hashlib.sha256(name_seed.encode()).hexdigest()[:16]
        foreign_keys.append(
            PlannedForeignKey(
                name=fk_name,
                columns=cols,
                ref_table=fk.ref_table,
                ref_columns=ref_cols,
                on_update=fk.on_update if fk.on_update in ("NO ACTION", "RESTRICT", "CASCADE", "SET NULL", "SET DEFAULT") else "NO ACTION",
                on_delete=fk.on_delete if fk.on_delete in ("NO ACTION", "RESTRICT", "CASCADE", "SET NULL", "SET DEFAULT") else "NO ACTION",
            )
        )
    return indexes, foreign_keys, warnings


def build_table_plans(
    source_db: SourceDatabase,
    conn,
    mode: str,
    *,
    extension_info: dict[str, Any],
    existing_hypertables: set[str],
    existing_tables: dict[str, dict[str, Any]],
) -> list[TablePlan]:
    plans: list[TablePlan] = []
    for table_name in sorted(source_db.tables):
        table = source_db.tables[table_name]
        canonical_specs = CANONICAL_TABLES.get(table_name)
        alias_map = COLUMN_ALIASES.get(table_name, {})
        columns, source_to_target, pk_names = _build_columns_for_table(table, alias_map, canonical_specs)
        _prepare_primary_key_types(columns, pk_names)

        # Build indexes/FKs against mapped destination columns.
        by_name = {c.name: c for c in columns}
        indexes, fks, warnings = _build_indexes_and_fks(table, by_name, source_to_target, source_db.tables)

        destination_exists = table_name in existing_tables
        existing_entry = existing_tables.get(table_name, {"columns": {}, "pk": [], "unique_indexes": [], "index_names": set()})
        existing_cols = existing_entry.get("columns", {})
        extra_existing = sorted(set(existing_cols) - {c.name for c in columns})

        # Apply existing-column compatibility and determine additive columns.
        for col in columns:
            if not destination_exists:
                col.io_kind = default_io_kind(col.category)
                continue
            existing = existing_cols.get(col.name)
            if existing is None:
                col.needs_add = True
                col.io_kind = default_io_kind(col.category)
                continue
            actual_cat = pg_category(existing["data_type"])
            io_kind = choose_io_kind(col.category, actual_cat)
            if io_kind is None:
                raise SchemaError(
                    f"Incompatible existing destination column {table_name}.{col.name}: "
                    f"planned {col.desired_pg_type} ({col.category}) but found "
                    f"{existing['data_type']} ({actual_cat}); refusing to coerce/drop/overwrite"
                )
            col.existing = True
            col.existing_type = actual_cat
            col.exists_type_full = existing["data_type"]
            col.existing_nullable = existing["is_nullable"]
            col.existing_default = existing["column_default"]
            col.io_kind = io_kind
            if io_kind != default_io_kind(col.category):
                col.adapted_from_existing = True
                warnings.append(
                    f"destination column {table_name}.{col.name} is {existing['data_type']}; "
                    f"adapting {col.desired_pg_type} values to it without altering the column"
                )

        # Extra existing columns would break inserts if NOT NULL with no default.
        for extra in extra_existing:
            meta = existing_cols[extra]
            if not meta["is_nullable"] and meta["column_default"] is None:
                raise SchemaError(
                    f"Existing destination table {table_name!r} has NOT NULL column {extra!r} "
                    "with no default that is absent from the source; refusing partial inserts"
                )
            warnings.append(f"preserving existing destination column {table_name}.{extra}")

        columns_to_add = [c.name for c in columns if c.needs_add]
        # Avoid adding NOT NULL columns without defaults to non-empty tables.
        if destination_exists and columns_to_add:
            row_count = _table_count_readonly(conn, table_name)
            for col in columns:
                if not col.needs_add:
                    continue
                if col.name in existing_entry.get("pk", []):
                    raise SchemaError(
                        f"Existing destination table {table_name!r} is missing primary-key column {col.name!r}"
                    )
                if col.not_null and col.default is None and not col.serial and row_count > 0:
                    raise SchemaError(
                        f"Cannot add NOT NULL column {table_name}.{col.name} without default "
                        f"to non-empty existing table ({row_count} rows)"
                    )

        # Existing PK vs planned PK checks.
        existing_pk = list(existing_entry.get("pk", []))
        if destination_exists and existing_pk != pk_names and existing_pk:
            warnings.append(
                f"existing primary key on {table_name} is ({', '.join(existing_pk)}); "
                f"planned/source key is ({', '.join(pk_names)}); column is not altered"
            )
        if destination_exists and not existing_pk and pk_names:
            # We will try to add the PK during schema apply; verify no duplicates
            # now so dry-run and real runs fail consistently before writes.
            rows_to_check = _readonly_duplicate_pk_check(conn, table_name, existing_cols, pk_names)
            if rows_to_check:
                raise SchemaError(
                    f"Existing destination table {table_name!r} has duplicate values for planned "
                    f"primary key ({', '.join(pk_names)}); cannot add primary key automatically"
                )

        # TimescaleDB hypertable requirements.
        hypertable_required = mode == "timescaledb" and table_name in MANDATORY_HYPERTABLES
        hypertable_action = "none"
        hypertable_reason = ""
        if hypertable_required:
            ts_cols = [c.name for c in columns if c.name == "timestamp" and c.category in ("timestamptz", "timestamp")]
            if not ts_cols:
                raise SchemaError(
                    f"Mandatory hypertable {table_name!r} has no timestamp partition column"
                )
            existing_hypertable = table_name in existing_hypertables
            if destination_exists and not existing_hypertable:
                # Any existing unique index/PK must include the partition column.
                for uq in existing_entry.get("unique_indexes", []):
                    uq_cols = list(uq.get("columns") or [])
                    if uq.get("has_expression") or "timestamp" not in uq_cols:
                        raise TimescaleError(
                            f"Cannot create mandatory hypertable {table_name!r}: existing unique "
                            f"index/constraint {uq.get('name')!r} on ({', '.join(uq_cols)}) does not "
                            "include partition column 'timestamp'. Migration will not drop constraints "
                            "automatically; rebuild/migrate that table explicitly or use PostgreSQL mode."
                        )
                hypertable_action = "create"
            elif existing_hypertable:
                hypertable_action = "exists"
                if ts_cols and table_name not in ():
                    pass
            else:
                hypertable_action = "create"
                if pk_names and "timestamp" not in pk_names:
                    # Fresh hypertable-compatible primary key includes partition column.
                    pk_names = pk_names + ["timestamp"]
                    _prepare_primary_key_types(columns, pk_names)
                for idx in indexes:
                    if idx.unique and "timestamp" not in idx.columns:
                        raise SchemaError(
                            f"Cannot create mandatory hypertable {table_name!r}: unique index "
                            f"{idx.name!r} on ({', '.join(idx.columns)}) does not include partition column 'timestamp'"
                        )
            if destination_exists and not existing_hypertable and existing_pk and "timestamp" not in existing_pk:
                # Checked above through unique_indexes; this guards environments
                # where PK metadata is present without index metadata.
                raise TimescaleError(
                    f"Cannot create mandatory hypertable {table_name!r}: existing primary key "
                    f"({', '.join(existing_pk)}) does not include partition column 'timestamp'"
                )
            if mode == "timescaledb" and not extension_info.get("installed") and existing_hypertable:
                raise TimescaleError(
                    f"Destination reports {table_name!r} as a hypertable but the timescaledb "
                    "extension is not installed/visible"
                )
        elif mode == "timescaledb":
            if table_name in HYPERTABLE_EXCLUSION_REASONS:
                hypertable_reason = HYPERTABLE_EXCLUSION_REASONS[table_name]
            else:
                hypertable_reason = "not in mandatory hypertable allowlist; migrated as a regular table"

        plan = TablePlan(
            name=table_name,
            source_table=table,
            columns=columns,
            source_to_target=source_to_target,
            pk_columns=pk_names,
            source_pk_columns=list(table.pk_columns),
            create_table=not destination_exists,
            table_exists=destination_exists,
            existing_pk_columns=existing_pk,
            existing_columns=existing_cols,
            extra_existing_columns=extra_existing,
            columns_to_add=columns_to_add,
            indexes=indexes,
            foreign_keys=fks,
            warnings=warnings,
            action="create" if not destination_exists else ("alter" if columns_to_add else "exists"),
            hypertable_required=hypertable_required,
            hypertable_action=hypertable_action,
            hypertable_reason=hypertable_reason,
            existing_hypertable=table_name in existing_hypertables,
        )
        if destination_exists:
            plan.destination_before_count = _table_count_readonly(conn, table_name)
        plans.append(plan)
    conn.rollback()
    return plans


def _table_count_readonly(conn, table_name: str) -> int:
    cur = conn.cursor()
    cur.execute(f"SELECT COUNT(*) FROM {qtable(table_name)}")
    count = int(cur.fetchone()[0])
    conn.rollback()
    return count


def _readonly_duplicate_pk_check(
    conn, table_name: str, existing_cols: dict[str, dict[str, Any]], pk_names: list[str]
) -> list[tuple]:
    if any(c not in existing_cols or existing_cols[c]["is_nullable"] for c in pk_names):
        return [("NULLABLE_PK_COLUMN",)]
    cur = conn.cursor()
    cols_sql = ", ".join(qident(c) for c in pk_names)
    cur.execute(
        f"SELECT {cols_sql}, COUNT(*) FROM {qtable(table_name)} "
        f"GROUP BY {cols_sql} HAVING COUNT(*) > 1 LIMIT 5"
    )
    rows = cur.fetchall()
    conn.rollback()
    return rows


# ---------------------------------------------------------------------------
# Schema DDL and apply
# ---------------------------------------------------------------------------
def column_ddl(col: TargetColumn, *, include_primary_key: bool = False) -> str:
    parts = [qident(col.name), col.desired_pg_type]
    if include_primary_key and col.primary_key:
        parts.append("PRIMARY KEY")
    if col.not_null and not (include_primary_key and col.primary_key):
        parts.append("NOT NULL")
    if col.default is not None:
        parts.append(f"DEFAULT {col.default}")
    return " ".join(parts)


def table_create_sql(plan: TablePlan) -> str:
    parts: list[str] = []
    composite_pk = len(plan.pk_columns) > 1
    for col in plan.columns:
        ddl = column_ddl(col, include_primary_key=(not composite_pk and col.primary_key))
        parts.append(ddl)
    if composite_pk:
        pk_cols = ", ".join(qident(c) for c in plan.pk_columns)
        parts.append(f"PRIMARY KEY ({pk_cols})")
    return f"CREATE TABLE IF NOT EXISTS {qtable(plan.name)} ({', '.join(parts)})"


def column_add_sql(plan: TablePlan, col: TargetColumn) -> str:
    # Additive only; existing columns are never dropped or altered.
    return f"ALTER TABLE {qtable(plan.name)} ADD COLUMN {column_ddl(col)}"


def _ensure_timescaledb_extension(conn, extension_info: dict[str, Any]) -> bool:
    """Install timescaledb when it is available; return True if created."""
    if extension_info.get("installed"):
        return False
    if not extension_info.get("available"):
        raise TimescaleError(
            "TimescaleDB extension is not available on this PostgreSQL server. "
            "Refusing to silently fall back to plain PostgreSQL; use migrate_to_postgres.py "
            "if a regular PostgreSQL destination is intended."
        )
    old_autocommit = conn.autocommit
    try:
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute("CREATE EXTENSION IF NOT EXISTS timescaledb")
        cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'timescaledb'")
        row = cur.fetchone()
        if not row or not row[0]:
            raise TimescaleError("CREATE EXTENSION timescaledb did not install the extension")
        return True
    except psycopg2.Error as exc:
        raise TimescaleError(f"Failed to create TimescaleDB extension: {exc}") from exc
    finally:
        conn.autocommit = old_autocommit


def _ensure_ledger_exists(conn) -> None:
    cur = conn.cursor()
    cur.execute(
        f"CREATE TABLE IF NOT EXISTS {qtable(LEDGER_TABLE)} ("
        "table_name TEXT NOT NULL, "
        "row_key TEXT NOT NULL, "
        "row_hash TEXT NOT NULL, "
        "source_db TEXT NOT NULL, "
        "migrated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), "
        "PRIMARY KEY (table_name, row_key))"
    )


def _create_hypertable_checked(conn, table_name: str) -> None:
    cur = conn.cursor()
    cur.execute(
        "SELECT create_hypertable(%s, 'timestamp', if_not_exists => TRUE, migrate_data => TRUE)",
        (table_name,),
    )
    cur.execute(
        "SELECT hypertable_name FROM timescaledb_information.hypertables "
        "WHERE hypertable_schema = current_schema() AND hypertable_name = %s",
        (table_name,),
    )
    row = cur.fetchone()
    if not row:
        raise TimescaleError(
            f"create_hypertable did not register {table_name!r} as a genuine TimescaleDB hypertable"
        )


def _existing_index_owner(conn, index_name: str) -> str | None:
    # Never roll back here: this helper is called inside the schema transaction.
    cur = conn.cursor()
    cur.execute(
        "SELECT tablename FROM pg_indexes WHERE schemaname = current_schema() AND indexname = %s",
        (index_name,),
    )
    row = cur.fetchone()
    return row[0] if row else None


def _existing_fk_names(conn, table_name: str) -> set[str]:
    # Never roll back here: this helper is called inside the FK transaction.
    cur = conn.cursor()
    cur.execute(
        "SELECT conname FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid "
        "JOIN pg_namespace n ON n.oid = t.relnamespace "
        "WHERE n.nspname = current_schema() AND t.relname = %s AND c.contype = 'f'",
        (table_name,),
    )
    names = {r[0] for r in cur.fetchall()}
    return names


def apply_schema_changes(
    conn,
    plans: list[TablePlan],
    *,
    mode: str,
    extension_info: dict[str, Any],
) -> dict[str, Any]:
    """Apply additive schema changes, extension, hypertables, indexes, and FKs."""
    result: dict[str, Any] = {"extension_created": False, "hypertables_created": [], "schema_actions": []}
    extension_created = _ensure_timescaledb_extension(conn, extension_info) if mode == "timescaledb" else False
    result["extension_created"] = extension_created
    if extension_created:
        extension_info["installed"] = True

    try:
        with conn:
            _ensure_ledger_exists(conn)
            cur = conn.cursor()
            # Tables/additive columns first.
            for plan in plans:
                if plan.create_table:
                    try:
                        cur.execute(table_create_sql(plan))
                    except psycopg2.Error as exc:
                        raise SchemaError(
                            f"Failed to create table {plan.name!r}: {exc}"
                        ) from exc
                    plan.action = "create"
                    result["schema_actions"].append(f"CREATE TABLE {plan.name}")
                else:
                    for col_name in plan.columns_to_add:
                        col = plan.columns_by_name()[col_name]
                        try:
                            cur.execute(column_add_sql(plan, col))
                        except psycopg2.Error as exc:
                            raise SchemaError(
                                f"Failed to add column {plan.name}.{col_name}: {exc}"
                            ) from exc
                        plan.action = "alter"
                        result["schema_actions"].append(f"ALTER TABLE {plan.name} ADD COLUMN {col_name}")
                    if not plan.existing_pk_columns and plan.pk_columns:
                        pk_sql = ", ".join(qident(c) for c in plan.pk_columns)
                        try:
                            cur.execute(
                                f"ALTER TABLE {qtable(plan.name)} ADD PRIMARY KEY ({pk_sql})"
                            )
                        except psycopg2.Error as exc:
                            raise SchemaError(
                                f"Failed to add primary key to existing table {plan.name!r}: {exc}"
                            ) from exc
                        result["schema_actions"].append(f"ALTER TABLE {plan.name} ADD PRIMARY KEY ({pk_sql})")
            # Hypertables before indexes/FKs (TimescaleDB checks constraints).
            for plan in plans:
                if plan.hypertable_action == "create":
                    try:
                        _create_hypertable_checked(conn, plan.name)
                    except TimescaleError:
                        raise
                    except psycopg2.Error as exc:
                        raise TimescaleError(
                            f"Failed to create mandatory hypertable {plan.name!r}: {exc}"
                        ) from exc
                    result["hypertables_created"].append(plan.name)
                    result["schema_actions"].append(f"CREATE HYPERTABLE {plan.name}")
                elif plan.hypertable_action == "exists":
                    # Confirm visible in the catalog rather than trusting names.
                    cur.execute(
                        "SELECT 1 FROM timescaledb_information.hypertables "
                        "WHERE hypertable_schema = current_schema() AND hypertable_name = %s",
                        (plan.name,),
                    )
                    if not cur.fetchone():
                        raise TimescaleError(
                            f"Expected existing hypertable {plan.name!r} is not in timescaledb_information.hypertables"
                        )
            # Indexes (source indexes + standard application performance indexes).
            for plan in plans:
                for idx in plan.indexes:
                    if plan.hypertable_required and idx.unique and "timestamp" not in idx.columns:
                        raise SchemaError(
                            f"Unique index {idx.name!r} on hypertable {plan.name!r} lacks partition column"
                        )
                    owner = _existing_index_owner(conn, idx.name)
                    if owner is not None:
                        if owner != plan.name:
                            raise SchemaError(
                                f"Destination index name collision: {idx.name!r} already exists on {owner!r}"
                            )
                        continue
                    cols = ", ".join(qident(c) for c in idx.columns)
                    unique = "UNIQUE " if idx.unique else ""
                    try:
                        cur.execute(
                            f"CREATE {unique}INDEX IF NOT EXISTS {qident(idx.name)} "
                            f"ON {qtable(plan.name)} ({cols})"
                        )
                    except psycopg2.Error as exc:
                        raise SchemaError(
                            f"Failed to create index {idx.name!r} on {plan.name!r}: {exc}"
                        ) from exc
                    result["schema_actions"].append(f"CREATE {unique}INDEX {idx.name}")
                # Standard application indexes, only when their columns exist.
                app_indexes = {
                    "metrics": [
                        ("idx_metrics_timestamp", ["timestamp"], False),
                        ("idx_metrics_type_timestamp", ["metric_type", "timestamp"], False),
                    ],
                    "alerts": [("idx_alerts_resolved", ["resolved", "timestamp"], False)],
                    "signal_performance": [("idx_signal_perf_timestamp", ["timestamp"], False)],
                    "paper_trades": [("idx_paper_trades_timestamp", ["timestamp"], False)],
                    "paper_positions": [("idx_paper_positions_status", ["status"], False)],
                }.get(plan.name, [])
                existing_cols = {c.name for c in plan.columns}
                for idx_name, idx_cols, unique_flag in app_indexes:
                    if not set(idx_cols) <= existing_cols:
                        continue
                    owner = _existing_index_owner(conn, idx_name)
                    if owner is not None:
                        if owner != plan.name:
                            raise SchemaError(
                                f"Destination index name collision: {idx_name!r} already exists on {owner!r}"
                            )
                        continue
                    try:
                        cur.execute(
                            f"CREATE INDEX IF NOT EXISTS {qident(idx_name)} ON {qtable(plan.name)} "
                            f"({', '.join(qident(c) for c in idx_cols)})"
                        )
                    except psycopg2.Error as exc:
                        raise SchemaError(
                            f"Failed to create application index {idx_name!r} on {plan.name!r}: {exc}"
                        ) from exc
                    result["schema_actions"].append(f"CREATE INDEX {idx_name}")
        result["schema_committed"] = True
    except MigrationError:
        raise
    except psycopg2.Error as exc:
        raise SchemaError(f"Schema apply failed and was rolled back: {exc}") from exc
    return result


def apply_foreign_keys(conn, plans: list[TablePlan]) -> list[str]:
    """Add and validate source foreign keys after all data has been copied.

    Foreign keys are deliberately applied after data migration so that arbitrary
    table ordering and existing destination constraints do not cause partial
    inserts to fail mid-run.  A genuine orphan row still fails closed.
    """
    actions: list[str] = []
    try:
        with conn:
            cur = conn.cursor()
            for plan in plans:
                existing_fks = _existing_fk_names(conn, plan.name)
                for fk in plan.foreign_keys:
                    if fk.name in existing_fks:
                        continue
                    local_cols = ", ".join(qident(c) for c in fk.columns)
                    ref_cols = ", ".join(qident(c) for c in fk.ref_columns)
                    sql = (
                        f"ALTER TABLE {qtable(plan.name)} ADD CONSTRAINT {qident(fk.name)} "
                        f"FOREIGN KEY ({local_cols}) REFERENCES {qtable(fk.ref_table)} ({ref_cols}) "
                        f"ON UPDATE {fk.on_update} ON DELETE {fk.on_delete}"
                    )
                    try:
                        cur.execute(sql)
                        # Validate explicitly; PostgreSQL validates immediately
                        # for a normal ADD CONSTRAINT, and this remains a
                        # fail-closed check for any server variations.
                        cur.execute(
                            f"ALTER TABLE {qtable(plan.name)} VALIDATE CONSTRAINT {qident(fk.name)}"
                        )
                    except psycopg2.Error as exc:
                        raise SchemaError(
                            f"Failed to add/validate foreign key {fk.name!r} on {plan.name!r}: {exc}"
                        ) from exc
                    actions.append(f"ADD FOREIGN KEY {plan.name}.{fk.name}")
    except MigrationError:
        raise
    except psycopg2.Error as exc:
        raise SchemaError(f"Foreign-key apply failed and was rolled back: {exc}") from exc
    return actions


# ---------------------------------------------------------------------------
# Source streaming and row conversion
# ---------------------------------------------------------------------------
def _stream_source_rows(source_db: SourceDatabase, table: SourceTable, batch_size: int):
    conn = _open_sqlite(source_db.path)
    try:
        cols_sql = ", ".join(qident(c.name) for c in table.columns)
        rowid_alias: str | None = None
        select_prefix = ""
        order_by = ""
        if table.has_rowid and table.rowid_expr:
            rowid_alias = "__finsight_rowid__"
            while rowid_alias in {c.name for c in table.columns}:
                rowid_alias += "_"
            select_prefix = f"{table.rowid_expr} AS {qident(rowid_alias)}, "
            order_by = f" ORDER BY {table.rowid_expr}"
        elif table.pk_columns:
            order_by = " ORDER BY " + ", ".join(qident(c) for c in table.pk_columns)
        cursor = conn.execute(f"SELECT {select_prefix}{cols_sql} FROM {qtable(table.name)}{order_by}")
        while True:
            rows = cursor.fetchmany(batch_size)
            if not rows:
                break
            for row in rows:
                if rowid_alias:
                    yield row[0], row[1:]
                else:
                    yield None, row
    finally:
        conn.close()


@dataclass
class PreparedRow:
    row_key: str
    row_hash: str
    canonical_values: list[Any]
    insert_params: list[Any]
    lookup_params: list[Any]
    column_names: list[str]
    context: str


def _prepare_row(
    plan: TablePlan,
    raw_columns: tuple,
    rowid: Any,
    *,
    source_target_cols: list[TargetColumn],
    pk_target_names: list[str],
    lookup_key_used: list[str],
    source_col_names: list[str],
) -> PreparedRow:
    values_by_target: dict[str, Any] = {}
    canonical_by_target: dict[str, Any] = {}
    contexts_cols = list(source_col_names)
    for idx, col in enumerate(source_target_cols):
        raw_value = raw_columns[idx]
        source_col = plan.source_table.columns[idx]
        if col.source_column != source_col.name:
            raise DataError(
                f"Internal mapping mismatch for {plan.name}.{source_col.name} -> {col.name}"
            )
        context = f" at {plan.name}.{source_col.name} (source column {source_col.name!r})"
        transformed = transform_value(col.resolved_io_kind(), raw_value, context)
        canonical = canonical_value(col.resolved_io_kind(), transformed, context)
        values_by_target[col.name] = transformed
        canonical_by_target[col.name] = canonical

    if pk_target_names:
        key_values = [canonical_by_target[name] for name in pk_target_names]
        row_key = "pk:" + json.dumps(key_values, ensure_ascii=False, separators=(",", ":"))
    else:
        row_key = f"rowid:{rowid}"
    canonical_values = [canonical_by_target[col.name] for col in source_target_cols]
    row_hash = hash_canonical(canonical_values)
    insert_params = [adapt_param(col.resolved_io_kind(), values_by_target[col.name]) for col in source_target_cols]
    lookup_params = [
        adapt_param(plan.columns_by_name()[name].resolved_io_kind(), values_by_target[name])
        for name in lookup_key_used
    ]
    key_display = row_key if len(row_key) <= 120 else row_key[:117] + "..."
    return PreparedRow(
        row_key=row_key,
        row_hash=row_hash,
        canonical_values=canonical_values,
        insert_params=insert_params,
        lookup_params=lookup_params,
        column_names=contexts_cols,
        context=f"{plan.name} key {key_display}",
    )


# ---------------------------------------------------------------------------
# Data migration (committed per batch, idempotent via ledger)
# ---------------------------------------------------------------------------
def _select_columns_sql(plan: TablePlan, names: list[str]) -> str:
    return ", ".join(qident(n) for n in names)


def _fetch_destination_by_key(
    conn,
    plan: TablePlan,
    lookup_names: list[str],
    prepared_rows: list[PreparedRow],
    select_names: list[str],
) -> dict[str, list[tuple]]:
    if not prepared_rows or not lookup_names:
        return {}
    cur = conn.cursor()
    cols_sql = _select_columns_sql(plan, select_names)
    if len(lookup_names) == 1:
        col = lookup_names[0]
        values = [r.lookup_params[0] for r in prepared_rows]
        cur.execute(
            f"SELECT {cols_sql} FROM {qtable(plan.name)} WHERE {qident(col)} = ANY(%s)",
            (values,),
        )
    else:
        pk_sql = ", ".join(qident(n) for n in lookup_names)
        tuple_placeholders = "(" + ", ".join(["%s"] * len(lookup_names)) + ")"
        placeholders = ", ".join([tuple_placeholders] * len(prepared_rows))
        params: list[Any] = []
        for r in prepared_rows:
            params.extend(r.lookup_params)
        cur.execute(
            f"SELECT {cols_sql} FROM {qtable(plan.name)} WHERE ({pk_sql}) IN ({placeholders})",
            params,
        )
    fetched = cur.fetchall()
    by_key: dict[str, list[tuple]] = {}
    by_name = plan.columns_by_name()
    lookup_io = [by_name[n].resolved_io_kind() for n in lookup_names]
    lookup_positions = [select_names.index(n) for n in lookup_names]
    for row in fetched:
        canonical_key_values = [
            canonical_value(lookup_io[i], row[lookup_positions[i]]) for i in range(len(lookup_names))
        ]
        key = "pk:" + json.dumps(canonical_key_values, ensure_ascii=False, separators=(",", ":"))
        by_key.setdefault(key, []).append(row)
    return by_key


def _destination_canonical_tuple(plan: TablePlan, select_names: list[str], row: tuple) -> list[Any]:
    by_name = plan.columns_by_name()
    return [
        canonical_value(by_name[name].resolved_io_kind(), value, context=f" in destination {plan.name}.{name}")
        for name, value in zip(select_names, row)
    ]


def _migrate_table_data(
    conn,
    source_db: SourceDatabase,
    plan: TablePlan,
    batch_size: int,
) -> None:
    source_target_cols = plan.source_target_columns()
    target_names = [c.name for c in source_target_cols]
    source_col_names = [c.name for c in plan.source_table.columns]
    lookup_names = plan.pk_target_names()  # source PK columns mapped to destination names
    total_source = plan.source_table.row_count
    if total_source == 0:
        plan.destination_after_count = _table_count_readonly(conn, plan.name)
        return
    batch_number = 0
    batch: list[tuple[Any, tuple]] = []
    insert_sql = (
        f"INSERT INTO {qtable(plan.name)} ({_select_columns_sql(plan, target_names)}) VALUES %s"
    )
    ledger_insert_sql = (
        f"INSERT INTO {qtable(LEDGER_TABLE)} (table_name, row_key, row_hash, source_db) VALUES %s "
        "ON CONFLICT (table_name, row_key) DO NOTHING"
    )

    def flush(batch_rows: list[tuple[Any, tuple]], number: int) -> None:
        if not batch_rows:
            return
        prepared: list[PreparedRow] = []
        for rowid, raw_cols in batch_rows:
            try:
                prepared.append(
                    _prepare_row(
                        plan,
                        raw_cols,
                        rowid,
                        source_target_cols=source_target_cols,
                        pk_target_names=lookup_names,
                        lookup_key_used=lookup_names,
                        source_col_names=source_col_names,
                    )
                )
            except MigrationError:
                raise
            except Exception as exc:
                raise DataError(
                    f"Failed to convert row in {plan.name} (batch {number}): {exc}"
                ) from exc
        keys = [r.row_key for r in prepared]
        try:
            cur = conn.cursor()
            cur.execute(
                f"SELECT row_key, row_hash FROM {qtable(LEDGER_TABLE)} "
                "WHERE table_name = %s AND row_key = ANY(%s)",
                (plan.name, keys),
            )
            ledger_existing = {r[0]: r[1] for r in cur.fetchall()}
            dest_existing = _fetch_destination_by_key(conn, plan, lookup_names, prepared, target_names) if lookup_names else {}
            new_inserts: list[PreparedRow] = []
            ledger_additions: list[tuple] = []
            skipped = 0
            for row in prepared:
                ledger_hash = ledger_existing.get(row.row_key)
                if ledger_hash is not None:
                    if ledger_hash != row.row_hash:
                        raise DataError(
                            f"Migration ledger conflict for {row.context}: source row changed since "
                            "it was migrated (refusing to overwrite destination data)"
                        )
                    if lookup_names:
                        existing_rows = dest_existing.get(row.row_key, [])
                        if not existing_rows:
                            raise DataError(
                                f"Migration ledger says {row.context} was migrated, but the destination row is missing"
                            )
                        if len(existing_rows) > 1:
                            raise DataError(
                                f"Duplicate destination rows for {row.context}: {len(existing_rows)} rows match"
                            )
                        dest_tuple = _destination_canonical_tuple(plan, target_names, existing_rows[0])
                        if dest_tuple != row.canonical_values:
                            raise DataError(
                                f"Destination row for {row.context} differs from the migration ledger/source"
                            )
                    skipped += 1
                    continue
                if lookup_names:
                    existing_rows = dest_existing.get(row.row_key, [])
                    if existing_rows:
                        if len(existing_rows) > 1:
                            raise DataError(
                                f"Duplicate existing destination rows for {row.context}: "
                                f"{len(existing_rows)} rows match"
                            )
                        dest_tuple = _destination_canonical_tuple(plan, target_names, existing_rows[0])
                        if dest_tuple != row.canonical_values:
                            raise DataError(
                                f"Existing destination row for {row.context} differs from source; "
                                "refusing to overwrite production data"
                            )
                        skipped += 1
                        ledger_additions.append((plan.name, row.row_key, row.row_hash, source_db.path))
                        continue
                new_inserts.append(row)
                ledger_additions.append((plan.name, row.row_key, row.row_hash, source_db.path))
            try:
                if new_inserts:
                    psycopg2.extras.execute_values(
                        cur,
                        insert_sql,
                        [r.insert_params for r in new_inserts],
                        page_size=batch_size,
                    )
                if ledger_additions:
                    psycopg2.extras.execute_values(
                        cur,
                        ledger_insert_sql,
                        ledger_additions,
                        page_size=batch_size,
                    )
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
            plan.inserted += len(new_inserts)
            plan.already_present += skipped
            plan.batches += 1
            plan.committed_rows += len(prepared)
        except MigrationError:
            raise
        except KeyboardInterrupt:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        except psycopg2.Error as exc:
            try:
                conn.rollback()
            except Exception:
                pass
            limited = redact_message(str(exc), "")
            raise BatchFailure(
                f"Batch {number} for table {plan.name!r} failed and was rolled back; "
                f"destination contains only previously committed batches: {limited}",
                partial={
                    "table": plan.name,
                    "batch": number,
                    "committed_rows": plan.inserted + plan.already_present,
                    "inserted_before_failure": plan.inserted,
                },
            ) from exc

    try:
        for rowid, raw_cols in _stream_source_rows(source_db, plan.source_table, batch_size):
            batch.append((rowid, raw_cols))
            if len(batch) >= batch_size:
                batch_number += 1
                flush(batch, batch_number)
                batch = []
        if batch:
            batch_number += 1
            flush(batch, batch_number)
    except MigrationError as exc:
        if not exc.partial:
            exc.partial = {
                "table": plan.name,
                "batch": batch_number,
                "inserted_before_failure": plan.inserted,
                "already_present_before_failure": plan.already_present,
            }
        raise
    except KeyboardInterrupt as exc:
        raise MigrationInterrupted(
            f"Migration interrupted while processing {plan.name} (committed {plan.inserted + plan.already_present} rows)",
            partial={
                "table": plan.name,
                "batch": batch_number,
                "inserted_before_failure": plan.inserted,
                "already_present_before_failure": plan.already_present,
            },
        ) from exc
    plan.destination_after_count = _table_count_readonly(conn, plan.name)


def _sync_serial_sequences(conn, plans: list[TablePlan]) -> None:
    with conn:
        cur = conn.cursor()
        for plan in plans:
            for col in plan.columns:
                if not col.serial:
                    continue
                cur.execute(
                    "SELECT pg_get_serial_sequence(%s, %s)",
                    (plan.name, col.name),
                )
                row = cur.fetchone()
                seq = row[0] if row else None
                if not seq:
                    continue
                cur.execute(
                    f"SELECT MAX({qident(col.name)}) FROM {qtable(plan.name)}"
                )
                max_value = cur.fetchone()[0]
                if max_value is None or int(max_value) < 1:
                    cur.execute("SELECT setval(%s, 1, false)", (seq,))
                else:
                    cur.execute("SELECT setval(%s, %s, true)", (seq, int(max_value)))


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------
def _live_source_count(source_db: SourceDatabase, table: SourceTable) -> int:
    conn = _open_sqlite(source_db.path)
    try:
        return int(conn.execute(f"SELECT COUNT(*) FROM {qtable(table.name)}").fetchone()[0])
    except sqlite3.Error as exc:
        raise SourceError(f"Cannot count source rows in {table.name!r}: {exc}") from exc
    finally:
        conn.close()


def _ledger_hashes(conn, table_name: str, keys: list[str]) -> dict[str, str]:
    if not keys:
        return {}
    cur = conn.cursor()
    try:
        cur.execute(
            f"SELECT row_key, row_hash FROM {qtable(LEDGER_TABLE)} "
            "WHERE table_name = %s AND row_key = ANY(%s)",
            (table_name, keys),
        )
        return {r[0]: r[1] for r in cur.fetchall()}
    except (psycopg2.errors.UndefinedTable, psycopg2.errors.InFailedSqlTransaction):
        try:
            conn.rollback()
        except Exception:
            pass
        return {}


def _verify_table(conn, source_db: SourceDatabase, plan: TablePlan, batch_size: int) -> dict[str, Any]:
    source_target_cols = plan.source_target_columns()
    target_names = [c.name for c in source_target_cols]
    source_col_names = [c.name for c in plan.source_table.columns]
    lookup_names = plan.pk_target_names()
    source_count = _live_source_count(source_db, plan.source_table)

    cur = conn.cursor()
    cur.execute(f"SELECT COUNT(*) FROM {qtable(plan.name)}")
    destination_count = int(cur.fetchone()[0])
    try:
        cur.execute(
            f"SELECT COUNT(*) FROM {qtable(LEDGER_TABLE)} WHERE table_name = %s",
            (plan.name,),
        )
        ledger_count: int | None = int(cur.fetchone()[0])
    except (psycopg2.errors.UndefinedTable, psycopg2.errors.InFailedSqlTransaction):
        conn.rollback()
        ledger_count = None
        cur = conn.cursor()

    duplicate_id_groups: list[dict[str, Any]] = []
    duplicate_rows = 0
    null_key_rows = 0
    if lookup_names:
        group_sql = ", ".join(qident(c) for c in lookup_names)
        null_sql = " OR ".join(f"{qident(c)} IS NULL" for c in lookup_names)
        cur.execute(f"SELECT COUNT(*) FROM {qtable(plan.name)} WHERE {null_sql}")
        null_key_rows = int(cur.fetchone()[0])
        cur.execute(
            f"SELECT {group_sql}, COUNT(*) FROM {qtable(plan.name)} "
            f"GROUP BY {group_sql} HAVING COUNT(*) > 1 ORDER BY COUNT(*) DESC LIMIT 5"
        )
        for row in cur.fetchall():
            values = row[:-1]
            count = int(row[-1])
            duplicate_rows += count - 1
            duplicate_id_groups.append(
                {
                    "key": [str(v) for v in values],
                    "count": count,
                }
            )

    missing_rows = 0
    mismatched_rows = 0
    extra_rows = 0
    ledger_missing = 0
    ledger_mismatch = 0
    samples: list[str] = []
    source_hashes: list[str] = []
    destination_hashes: list[str] = []

    def add_sample(message: str) -> None:
        if len(samples) < 5:
            samples.append(message)

    if lookup_names:
        for raw_batch in _iter_source_batches(source_db, plan, batch_size):
            prepared: list[PreparedRow] = []
            for rowid, raw_cols in raw_batch:
                prepared.append(
                    _prepare_row(
                        plan,
                        raw_cols,
                        rowid,
                        source_target_cols=source_target_cols,
                        pk_target_names=lookup_names,
                        lookup_key_used=lookup_names,
                        source_col_names=source_col_names,
                    )
                )
            keys = [r.row_key for r in prepared]
            ledger_map = _ledger_hashes(conn, plan.name, keys)
            dest_map = _fetch_destination_by_key(conn, plan, lookup_names, prepared, target_names)
            for prepared_row in prepared:
                source_hashes.append(prepared_row.row_hash)
                ledger_hash = ledger_map.get(prepared_row.row_key)
                if ledger_hash is None:
                    ledger_missing += 1
                    add_sample(f"{prepared_row.context}: missing migration ledger entry")
                elif ledger_hash != prepared_row.row_hash:
                    ledger_mismatch += 1
                    add_sample(f"{prepared_row.context}: migration ledger checksum mismatch")
                matches = dest_map.get(prepared_row.row_key, [])
                if not matches:
                    missing_rows += 1
                    destination_hashes.append("MISSING")
                    add_sample(f"{prepared_row.context}: row missing from destination")
                elif len(matches) > 1:
                    mismatched_rows += 1
                    destination_hashes.append("DUPLICATE")
                    add_sample(
                        f"{prepared_row.context}: {len(matches)} destination rows match the key"
                    )
                else:
                    dest_tuple = _destination_canonical_tuple(plan, target_names, matches[0])
                    dest_hash = hash_canonical(dest_tuple)
                    destination_hashes.append(dest_hash)
                    if dest_tuple != prepared_row.canonical_values or dest_hash != prepared_row.row_hash:
                        mismatched_rows += 1
                        add_sample(f"{prepared_row.context}: row content differs from source")
        matched_rows = source_count - missing_rows
        extra_rows = max(0, destination_count - matched_rows)
        if extra_rows:
            add_sample(f"{plan.name}: {extra_rows} destination row(s) have no matching source key")
    else:
        source_counter: Counter[str] = Counter()
        for raw_batch in _iter_source_batches(source_db, plan, batch_size):
            prepared = [
                _prepare_row(
                    plan,
                    raw_cols,
                    rowid,
                    source_target_cols=source_target_cols,
                    pk_target_names=lookup_names,
                    lookup_key_used=lookup_names,
                    source_col_names=source_col_names,
                )
                for rowid, raw_cols in raw_batch
            ]
            keys = [r.row_key for r in prepared]
            ledger_map = _ledger_hashes(conn, plan.name, keys)
            for prepared_row in prepared:
                source_counter[prepared_row.row_hash] += 1
                source_hashes.append(prepared_row.row_hash)
                ledger_hash = ledger_map.get(prepared_row.row_key)
                if ledger_hash is None:
                    ledger_missing += 1
                    add_sample(f"{prepared_row.context}: missing migration ledger entry")
                elif ledger_hash != prepared_row.row_hash:
                    ledger_mismatch += 1
                    add_sample(f"{prepared_row.context}: migration ledger checksum mismatch")
        destination_counter: Counter[str] = Counter()
        cols_sql = ", ".join(qident(n) for n in target_names)
        cur.execute(f"SELECT {cols_sql} FROM {qtable(plan.name)}")
        while True:
            rows = cur.fetchmany(batch_size)
            if not rows:
                break
            for row in rows:
                dest_tuple = _destination_canonical_tuple(plan, target_names, row)
                dest_hash = hash_canonical(dest_tuple)
                destination_counter[dest_hash] += 1
                destination_hashes.append(dest_hash)
        missing_rows = sum((source_counter - destination_counter).values())
        extra_rows = sum((destination_counter - source_counter).values())
        mismatched_rows = missing_rows + extra_rows
        if missing_rows:
            add_sample(f"{plan.name}: {missing_rows} source row(s) missing from destination")
        if extra_rows:
            add_sample(f"{plan.name}: {extra_rows} destination row(s) not present in source")

    source_digest = hashlib.sha256(
        json.dumps(sorted(source_hashes), separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    destination_digest = hashlib.sha256(
        json.dumps(sorted(destination_hashes), separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    digest_match = (
        source_digest == destination_digest
        and source_count == destination_count
        and extra_rows == 0
    )
    if source_count == 0:
        failed_insertions = 0
    else:
        failed_insertions = max(0, source_count - plan.committed_rows)
    ledger_ok = ledger_count is not None and ledger_count == source_count
    ok = (
        source_count == destination_count
        and missing_rows == 0
        and mismatched_rows == 0
        and extra_rows == 0
        and duplicate_rows == 0
        and null_key_rows == 0
        and ledger_missing == 0
        and ledger_mismatch == 0
        and ledger_ok
        and digest_match
        and failed_insertions == 0
    )
    result = {
        "performed": True,
        "ok": ok,
        "source_count": source_count,
        "destination_count": destination_count,
        "ledger_count": ledger_count,
        "missing_rows": missing_rows,
        "extra_rows": extra_rows,
        "mismatched_rows": mismatched_rows,
        "duplicate_id_groups": duplicate_id_groups,
        "duplicate_rows": duplicate_rows,
        "null_key_rows": null_key_rows,
        "ledger_missing_rows": ledger_missing,
        "ledger_mismatch_rows": ledger_mismatch,
        "failed_insertions": failed_insertions,
        "source_digest": source_digest,
        "destination_digest": destination_digest,
        "digest_match": digest_match,
        "samples": samples,
    }
    return result


def _iter_source_batches(source_db: SourceDatabase, plan: TablePlan, batch_size: int):
    stream = _stream_source_rows(source_db, plan.source_table, batch_size)
    batch: list[tuple[Any, tuple]] = []
    for item in stream:
        batch.append(item)
        if len(batch) >= batch_size:
            yield batch
            batch = []
    if batch:
        yield batch


def verify_migration(
    conn,
    source_db: SourceDatabase,
    plans: list[TablePlan],
    batch_size: int = 1000,
) -> list[dict[str, Any]]:
    """Verify every migrated table record-by-record and raise on any mismatch."""
    results: list[dict[str, Any]] = []
    failed: list[str] = []
    try:
        for plan in plans:
            result = _verify_table(conn, source_db, plan, batch_size)
            plan.verification = result
            plan.source_digest = result["source_digest"]
            plan.destination_digest = result["destination_digest"]
            results.append({"table": plan.name, **result})
            if not result["ok"]:
                failed.append(
                    f"{plan.name} (source={result['source_count']}, "
                    f"destination={result['destination_count']}, "
                    f"missing={result['missing_rows']}, "
                    f"mismatched={result['mismatched_rows']}, "
                    f"extra={result['extra_rows']}, "
                    f"duplicates={result['duplicate_rows']}, "
                    f"ledger_missing={result['ledger_missing_rows']}, "
                    f"ledger_mismatch={result['ledger_mismatch_rows']}, "
                    f"ledger_count={result['ledger_count']}, "
                    f"failed_insertions={result['failed_insertions']})"
                )
    finally:
        try:
            conn.rollback()
        except Exception:
            pass
    if failed:
        raise VerificationError(
            "Verification failed for " + str(len(failed)) + " table(s): " + "; ".join(failed)
        )
    return results


# ---------------------------------------------------------------------------
# TimescaleDB catalog verification
# ---------------------------------------------------------------------------
def verify_timescaledb_state(
    conn,
    plans: list[TablePlan],
    mode: str,
) -> dict[str, Any]:
    info: dict[str, Any] = {
        "requested": mode == "timescaledb",
        "extension_installed": False,
        "extension_version": None,
        "hypertables_required": [],
        "hypertables_verified": [],
        "hypertables_created": [],
        "hypertables_existing": [],
    }
    if mode != "timescaledb":
        return info
    cur = conn.cursor()
    try:
        cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'timescaledb'")
        row = cur.fetchone()
        if not row or not row[0]:
            raise TimescaleError(
                "TimescaleDB mode was requested but the timescaledb extension is not installed"
            )
        info["extension_installed"] = True
        info["extension_version"] = row[0]
        for plan in plans:
            if not plan.hypertable_required:
                continue
            info["hypertables_required"].append(plan.name)
            cur.execute(
                "SELECT hypertable_name FROM timescaledb_information.hypertables "
                "WHERE hypertable_schema = current_schema() AND hypertable_name = %s",
                (plan.name,),
            )
            found = cur.fetchone()
            if not found:
                raise TimescaleError(
                    f"Mandatory hypertable {plan.name!r} is not present in "
                    "timescaledb_information.hypertables after migration"
                )
            info["hypertables_verified"].append(plan.name)
            if plan.hypertable_action == "create":
                info["hypertables_created"].append(plan.name)
            elif plan.hypertable_action == "exists":
                info["hypertables_existing"].append(plan.name)
    except MigrationError:
        raise
    except psycopg2.Error as exc:
        raise TimescaleError(f"Failed to verify TimescaleDB catalog state: {exc}") from exc
    finally:
        try:
            conn.rollback()
        except Exception:
            pass
    return info


# ---------------------------------------------------------------------------
# Connection and orchestration
# ---------------------------------------------------------------------------
def connect_destination(database_url: str):
    if not database_url or not str(database_url).strip():
        raise ConfigError(
            "DATABASE_URL environment variable is required (credentials are read from the environment only)"
        )
    try:
        conn = psycopg2.connect(database_url, connect_timeout=15)
    except (psycopg2.Error, ValueError) as exc:
        raise ConnectionFailure(
            "Could not connect to destination database: "
            + redact_message(str(exc).strip(), database_url)
        ) from exc
    try:
        with conn:
            cur = conn.cursor()
            cur.execute("SET TIME ZONE 'UTC'")
            cur.execute("SET client_encoding TO 'UTF8'")
    except psycopg2.Error as exc:
        try:
            conn.close()
        except Exception:
            pass
        raise ConnectionFailure(
            "Could not initialize destination session: "
            + redact_message(str(exc).strip(), database_url)
        ) from exc
    return conn


def _classify_state(plans: list[TablePlan], ledger_info: dict[str, Any], source_total: int) -> str:
    if ledger_info.get("total", 0) == 0 and all(p.destination_before_count == 0 for p in plans):
        return "fresh"
    ledger_counts = ledger_info.get("counts", {})
    all_ledger_match = all(
        ledger_counts.get(p.name, 0) == p.source_table.row_count for p in plans
    )
    all_dest_match = all(
        p.destination_before_count == p.source_table.row_count for p in plans
    )
    if all_ledger_match and all_dest_match and (ledger_info.get("total", 0) > 0 or source_total > 0):
        return "already_migrated"
    if ledger_info.get("total", 0) > 0 or any(p.destination_before_count > 0 for p in plans):
        return "resume"
    return "fresh"


def _migration_order(plans: list[TablePlan]) -> list[TablePlan]:
    remaining = {p.name: p for p in plans}
    ordered: list[TablePlan] = []
    while remaining:
        ready = [
            name
            for name in sorted(remaining)
            if all(
                fk.ref_table == name or fk.ref_table not in remaining
                for fk in remaining[name].foreign_keys
            )
        ]
        if not ready:
            # Cycle or self-reference: deterministic fallback; FKs are applied
            # only after all data is copied.
            ordered.extend(remaining[name] for name in sorted(remaining))
            break
        for name in ready:
            ordered.append(remaining.pop(name))
    return ordered


def _table_report(plan: TablePlan, dry_run: bool) -> dict[str, Any]:
    columns = []
    for col in plan.columns:
        columns.append(
            {
                "name": col.name,
                "type": col.desired_pg_type,
                "category": col.category,
                "not_null": col.not_null,
                "default": col.default,
                "primary_key": col.primary_key,
                "serial": col.serial,
                "canonical": col.canonical,
                "source_column": col.source_column,
                "existing": col.existing,
                "existing_type": col.existing_type,
                "adapted_from_existing": col.adapted_from_existing,
                "io_kind": col.resolved_io_kind(),
            }
        )
    return {
        "name": plan.name,
        "action": plan.action,
        "schema_action": plan.schema_action_label(),
        "columns": columns,
        "source_columns": [c.name for c in plan.source_table.columns],
        "pk_columns": list(plan.pk_columns),
        "source_pk_columns": list(plan.source_pk_columns),
        "existing_pk_columns": list(plan.existing_pk_columns),
        "columns_added": list(plan.columns_to_add),
        "source_count": plan.source_table.row_count,
        "destination_before_count": plan.destination_before_count,
        "destination_after_count": None if dry_run else plan.destination_after_count,
        "inserted": 0 if dry_run else plan.inserted,
        "already_present": 0 if dry_run else plan.already_present,
        "batches": 0 if dry_run else plan.batches,
        "committed_rows": 0 if dry_run else plan.committed_rows,
        "hypertable": {
            "required": plan.hypertable_required,
            "action": plan.hypertable_action if not dry_run else (
                "would_create" if plan.hypertable_action == "create" else plan.hypertable_action
            ),
            "reason": plan.hypertable_reason,
            "existing": plan.existing_hypertable,
        },
        "warnings": list(plan.warnings),
        "verification": plan.verification if plan.verification else {
            "performed": False,
            "reason": "dry_run" if dry_run else "not_run",
        },
    }


def run_migration(
    *,
    sqlite_path: str,
    database_url: str,
    mode: str = "postgresql",
    batch_size: int = 1000,
    dry_run: bool = False,
    verify: bool = True,
) -> dict[str, Any]:
    """Run the full migration and return a JSON-serializable report.

    Raises a MigrationError subclass on any failure; the exception carries a
    stable process exit code.  Verification is mandatory for real runs.
    """
    started_at = datetime.now(timezone.utc)
    if mode not in ("postgresql", "timescaledb"):
        raise ConfigError(f"Unsupported migration mode: {mode!r}")
    if not isinstance(batch_size, int) or batch_size < 1:
        raise ConfigError("batch_size must be a positive integer")
    source_db = introspect_sqlite(sqlite_path)
    conn = connect_destination(database_url)
    try:
        extension_info = _query_extension_info(conn)
        if mode == "timescaledb":
            if not extension_info.get("installed") and not extension_info.get("available"):
                raise TimescaleError(
                    "TimescaleDB extension is not installed or available on this server "
                    f"(PostgreSQL server_version={extension_info.get('server_version')!r}). "
                    "Refusing to pretend plain PostgreSQL is genuine TimescaleDB; use "
                    "migrate_to_postgres.py for a PostgreSQL-only destination."
                )
        existing_tables = _query_existing_tables(conn, sorted(source_db.tables))
        ledger_info = _query_ledger_info(conn)
        existing_hypertables = _query_existing_hypertables(conn, extension_info)
        plans = build_table_plans(
            source_db,
            conn,
            mode,
            extension_info=extension_info,
            existing_hypertables=existing_hypertables,
            existing_tables=existing_tables,
        )
        state_before = _classify_state(plans, ledger_info, source_db.total_rows)
        schema_actions: list[str] = []
        extension_created = False
        hypertable_info: dict[str, Any] = {
            "requested": mode == "timescaledb",
            "extension_installed_before": bool(extension_info.get("installed")),
            "extension_available": bool(extension_info.get("available")),
            "extension_version_before": extension_info.get("installed_version"),
            "extension_would_be_created": bool(
                mode == "timescaledb" and not extension_info.get("installed") and extension_info.get("available")
            ),
            "hypertables_required": [],
            "hypertables_created": [],
            "hypertables_existing": [],
            "hypertables_verified": [],
            "excluded": {
                p.name: p.hypertable_reason
                for p in plans
                if mode == "timescaledb" and not p.hypertable_required
            },
        }
        if dry_run:
            for plan in plans:
                if plan.hypertable_required:
                    hypertable_info["hypertables_required"].append(plan.name)
                    if plan.hypertable_action == "exists":
                        hypertable_info["hypertables_existing"].append(plan.name)
            report = {
                "mode": mode,
                "backend": "timescaledb" if mode == "timescaledb" else "postgresql",
                "genuine_timescaledb": bool(
                    mode == "timescaledb" and extension_info.get("installed")
                ),
                "destination_url": redact_url(database_url),
                "sqlite_path": source_db.path,
                "dry_run": True,
                "state_before": state_before,
                "state_after": state_before,
                "batch_size": batch_size,
                "server_version": extension_info.get("server_version"),
                "timescaledb": hypertable_info,
                "extension_created": False,
                "schema_actions": [],
                "schema_committed": False,
                "tables": [_table_report(p, True) for p in plans],
                "verification": {
                    "performed": False,
                    "ok": None,
                    "reason": "dry_run validates the plan without writing",
                    "tables_checked": 0,
                },
                "totals": {
                    "tables": len(plans),
                    "source_rows": source_db.total_rows,
                    "destination_rows_before": sum(p.destination_before_count for p in plans),
                    "inserted": 0,
                    "already_present": 0,
                    "verified": False,
                },
                "started_at": started_at.isoformat(),
                "finished_at": datetime.now(timezone.utc).isoformat(),
                "ok": True,
            }
            return report

        schema_result = apply_schema_changes(
            conn, plans, mode=mode, extension_info=extension_info
        )
        schema_actions.extend(schema_result.get("schema_actions", []))
        extension_created = bool(schema_result.get("extension_created"))

        # Confirm the extension is now installed before relying on it.
        if mode == "timescaledb":
            refreshed_extension = _query_extension_info(conn)
            if not refreshed_extension.get("installed"):
                raise TimescaleError(
                    "TimescaleDB extension is still not installed after schema setup"
                )
            extension_info = refreshed_extension
            # Pre-data catalog verification: every required hypertable must
            # exist as a genuine hypertable even before data is copied.
            verify_timescaledb_state(conn, plans, mode)

        order = _migration_order(plans)
        for plan in order:
            _migrate_table_data(conn, source_db, plan, batch_size)
        _sync_serial_sequences(conn, plans)
        fk_actions = apply_foreign_keys(conn, plans)
        schema_actions.extend(fk_actions)

        ts_state = verify_timescaledb_state(conn, plans, mode)
        if mode == "timescaledb":
            hypertable_info.update(
                {
                    "extension_installed": ts_state["extension_installed"],
                    "extension_version": ts_state["extension_version"],
                    "hypertables_required": ts_state["hypertables_required"],
                    "hypertables_created": ts_state["hypertables_created"],
                    "hypertables_existing": ts_state["hypertables_existing"],
                    "hypertables_verified": ts_state["hypertables_verified"],
                }
            )
        else:
            for plan in plans:
                if plan.hypertable_required:
                    hypertable_info["hypertables_required"].append(plan.name)

        verification_results: list[dict[str, Any]] = []
        verification_ok = False
        if verify:
            verification_results = verify_migration(conn, source_db, plans, batch_size)
            verification_ok = True
        else:
            raise ConfigError("Verification may not be disabled for a real migration run")

        state_after = "already_migrated"
        finished_at = datetime.now(timezone.utc)
        report = {
            "mode": mode,
            "backend": "timescaledb" if mode == "timescaledb" else "postgresql",
            "genuine_timescaledb": bool(
                mode == "timescaledb" and extension_info.get("installed")
            ),
            "destination_url": redact_url(database_url),
            "sqlite_path": source_db.path,
            "dry_run": False,
            "state_before": state_before,
            "state_after": state_after,
            "batch_size": batch_size,
            "server_version": extension_info.get("server_version"),
            "timescaledb": hypertable_info,
            "extension_created": extension_created,
            "schema_actions": schema_actions,
            "schema_committed": True,
            "tables": [_table_report(p, False) for p in plans],
            "verification": {
                "performed": True,
                "ok": verification_ok,
                "tables_checked": len(verification_results),
                "tables": verification_results,
            },
            "totals": {
                "tables": len(plans),
                "source_rows": source_db.total_rows,
                "destination_rows_before": sum(p.destination_before_count for p in plans),
                "destination_rows_after": sum(p.destination_after_count for p in plans),
                "inserted": sum(p.inserted for p in plans),
                "already_present": sum(p.already_present for p in plans),
                "verified": verification_ok,
            },
            "started_at": started_at.isoformat(),
            "finished_at": finished_at.isoformat(),
            "ok": True,
        }
        return report
    except MigrationError:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    except psycopg2.Error as exc:
        try:
            conn.rollback()
        except Exception:
            pass
        raise ConnectionFailure(
            "Destination database error during migration: "
            + redact_message(str(exc).strip(), database_url)
        ) from exc
    finally:
        try:
            conn.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def build_arg_parser(mode: str) -> argparse.ArgumentParser:
    label = "TimescaleDB" if mode == "timescaledb" else "PostgreSQL"
    parser = argparse.ArgumentParser(
        prog="migrate_to_timescaledb.py" if mode == "timescaledb" else "migrate_to_postgres.py",
        description=(
            f"Fail-closed SQLite to {label} migration. Reads DATABASE_URL from the "
            "environment (credentials are never accepted on the command line or printed). "
            "Every source table must migrate and pass record-level verification."
        ),
    )
    parser.add_argument(
        "--sqlite",
        "--source",
        "--sqlite-path",
        dest="sqlite_path",
        default=os.path.join("data", "monitoring.db"),
        help="Path to the SQLite source database (default: data/monitoring.db)",
    )
    parser.add_argument(
        "--batch-size",
        type=positive_int,
        default=1000,
        help="Rows committed per batch (default: 1000)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate source/destination schema plan and print it without writing anything",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        default=True,
        help="Verify every migrated table (always enabled for real runs)",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose diagnostic logging on stderr",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Print the migration report as JSON instead of a human summary",
    )
    return parser


def _print_human_report(report: dict[str, Any], stream=None) -> None:
    out = stream or sys.stdout
    print("=" * 66, file=out)
    print(f"SQLite -> {report['backend'].upper()} migration", file=out)
    print("=" * 66, file=out)
    print(f"Source: {report['sqlite_path']}", file=out)
    print(f"Destination: {report['destination_url']}", file=out)
    print(f"Mode: {report['mode']} (genuine TimescaleDB: {report['genuine_timescaledb']})", file=out)
    print(f"State before: {report['state_before']} | State after: {report['state_after']}", file=out)
    print(f"Dry run: {report['dry_run']} | Batch size: {report['batch_size']}", file=out)
    if report["dry_run"]:
        print("DRY RUN: no schema or data writes were performed.", file=out)
    print("-" * 66, file=out)
    for table in report["tables"]:
        line = (
            f"{table['name']:<26} source={table['source_count']:<7} "
            f"dest_before={table['destination_before_count']:<7} action={table['schema_action']}"
        )
        if not report["dry_run"]:
            line += (
                f" inserted={table['inserted']} existing={table['already_present']} "
                f"dest_after={table['destination_after_count']}"
            )
        print(line, file=out)
        if table["hypertable"]["required"]:
            print(
                f"  hypertable: required action={table['hypertable']['action']} "
                f"verified={table['name'] in report['timescaledb'].get('hypertables_verified', [])}",
                file=out,
            )
        elif table["hypertable"]["reason"]:
            print(f"  regular table: {table['hypertable']['reason']}", file=out)
        for warning in table["warnings"]:
            print(f"  note: {warning}", file=out)
        verification = table.get("verification") or {}
        if verification.get("performed"):
            print(
                f"  verification: ok={verification['ok']} "
                f"source={verification['source_count']} dest={verification['destination_count']} "
                f"missing={verification['missing_rows']} mismatched={verification['mismatched_rows']} "
                f"extra={verification['extra_rows']} duplicates={verification['duplicate_rows']} "
                f"ledger={verification['ledger_count']} "
                f"digest_match={verification['digest_match']}",
                file=out,
            )
            for sample in verification.get("samples", []):
                print(f"    ! {sample}", file=out)
    print("-" * 66, file=out)
    totals = report["totals"]
    print(
        f"Tables: {totals['tables']} | Source rows: {totals['source_rows']} | "
        f"Inserted: {totals.get('inserted', 0)} | Already present: {totals.get('already_present', 0)}",
        file=out,
    )
    if report["timescaledb"]["requested"]:
        ts = report["timescaledb"]
        print(
            f"TimescaleDB extension: installed={ts.get('extension_installed', ts.get('extension_installed_before'))} "
            f"version={ts.get('extension_version', ts.get('extension_version_before'))}",
            file=out,
        )
        if ts.get("hypertables_verified") or report["dry_run"]:
            print(
                f"Hypertables required: {', '.join(ts.get('hypertables_required', [])) or '(none)'}",
                file=out,
            )
            if ts.get("hypertables_verified"):
                print(f"Hypertables verified: {', '.join(ts['hypertables_verified'])}", file=out)
    if report["dry_run"]:
        if report["timescaledb"].get("extension_would_be_created"):
            print("Would install timescaledb extension during a real run.", file=out)
        print("Dry-run plan validation: OK", file=out)
    else:
        print(
            f"Verification: {'PASS' if report['verification']['ok'] else 'FAIL'} "
            f"({report['verification']['tables_checked']} table(s))",
            file=out,
        )
        print("Migration: COMPLETE" if report["ok"] else "Migration: FAILED", file=out)
    print("=" * 66, file=out)


def cli_main(mode: str, argv: list[str] | None = None) -> int:
    parser = build_arg_parser(mode)
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )
    database_url = os.environ.get("DATABASE_URL", "")
    try:
        report = run_migration(
            sqlite_path=args.sqlite_path,
            database_url=database_url,
            mode=mode,
            batch_size=args.batch_size,
            dry_run=args.dry_run,
            verify=True,
        )
    except MigrationError as exc:
        safe = redact_message(str(exc), database_url)
        print(f"ERROR: {safe}", file=sys.stderr)
        if args.verbose and exc.partial:
            print(f"PARTIAL STATE: {json.dumps(exc.partial, sort_keys=True)}", file=sys.stderr)
        return exc.exit_code
    except KeyboardInterrupt:
        print("ERROR: migration interrupted by user", file=sys.stderr)
        return EXIT_INTERRUPTED
    except Exception as exc:  # defensive: never print raw credentials
        safe = redact_message(f"{type(exc).__name__}: {exc}", database_url)
        print(f"ERROR: unexpected migration failure: {safe}", file=sys.stderr)
        return EXIT_ERROR
    if args.json_output:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        _print_human_report(report)
    return EXIT_OK if report.get("ok") else EXIT_VERIFY
