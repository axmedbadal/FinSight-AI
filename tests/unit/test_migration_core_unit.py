"""Unit tests for the fail-closed SQLite -> PostgreSQL/TimescaleDB migration core.

These tests do not require a running database.  Real PostgreSQL and genuine
TimescaleDB coverage lives in tests/integration/test_migration_*_integration.py.
"""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import psycopg2
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import migration_core as mc  # noqa: E402


def _make_sqlite(path: Path, statements: list[str]) -> Path:
    conn = sqlite3.connect(path)
    try:
        for statement in statements:
            conn.execute(statement)
        conn.commit()
    finally:
        conn.close()
    return path


def _metrics_source(path: Path, rows: int = 2) -> Path:
    statements = [
        """
        CREATE TABLE metrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            value TEXT NOT NULL,
            timestamp DATETIME NOT NULL,
            metric_type TEXT NOT NULL,
            severity TEXT DEFAULT 'normal',
            metadata TEXT
        )
        """
    ]
    for i in range(1, rows + 1):
        statements.append(
            "INSERT INTO metrics (name, value, timestamp, metric_type, severity, metadata) "
            f"VALUES ('metric_{i}', '{i}.5', '2026-01-01 00:00:{i:02d}', 'test', 'normal', '{{\"n\": {i}}}')"
        )
    return _make_sqlite(path, statements)


# ---------------------------------------------------------------------------
# CLI: --help without database, connection/source failures, secret hygiene
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("script", ["migrate_to_postgres.py", "migrate_to_timescaledb.py"])
def test_cli_help_requires_no_database_connection(script):
    env = os.environ.copy()
    env.pop("DATABASE_URL", None)
    proc = subprocess.run(
        [sys.executable, str(ROOT / script), "--help"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert "usage:" in proc.stdout
    assert "--dry-run" in proc.stdout
    assert "--batch-size" in proc.stdout
    assert "--verify" in proc.stdout
    assert "--verbose" in proc.stdout
    assert "Traceback" not in proc.stderr


def test_cli_connection_failure_exit_code_and_secret_redaction(tmp_path, monkeypatch, capsys):
    source = _metrics_source(tmp_path / "source.db", rows=1)
    sentinel = "unit-placeholder-value-123"
    bad_url = f"postgresql://miguser:{sentinel}@127.0.0.1:1/does_not_exist?connect_timeout=1"
    monkeypatch.setenv("DATABASE_URL", bad_url)
    code = mc.cli_main("postgresql", ["--sqlite", str(source)])
    captured = capsys.readouterr()
    assert code == mc.EXIT_CONNECTION
    assert sentinel not in captured.out
    assert sentinel not in captured.err
    assert "***" in captured.err or "Could not connect" in captured.err


def test_cli_missing_database_url_is_config_error(tmp_path, monkeypatch, capsys):
    source = _metrics_source(tmp_path / "source.db", rows=1)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    code = mc.cli_main("postgresql", ["--sqlite", str(source), "--dry-run"])
    captured = capsys.readouterr()
    assert code == mc.EXIT_CONFIG
    assert "DATABASE_URL" in captured.err


def test_cli_missing_sqlite_source_is_source_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@127.0.0.1:1/nope")
    code = mc.cli_main("postgresql", ["--sqlite", str(tmp_path / "missing.db")])
    captured = capsys.readouterr()
    assert code == mc.EXIT_SOURCE
    assert "not found" in captured.err.lower()


def test_cli_invalid_batch_size_rejected_by_argparse(tmp_path):
    source = _metrics_source(tmp_path / "source.db", rows=1)
    proc = subprocess.run(
        [sys.executable, str(ROOT / "migrate_to_postgres.py"), "--sqlite", str(source), "--batch-size", "0"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 2
    assert "must be >= 1" in proc.stderr


# ---------------------------------------------------------------------------
# Source introspection failure modes
# ---------------------------------------------------------------------------
def test_duplicate_ids_in_source_table_without_primary_key_fail_closed(tmp_path):
    source = _make_sqlite(
        tmp_path / "dups.db",
        [
            "CREATE TABLE legacy_items (id TEXT, label TEXT)",
            "INSERT INTO legacy_items (id, label) VALUES ('dup-1', 'a')",
            "INSERT INTO legacy_items (id, label) VALUES ('dup-1', 'b')",
        ],
    )
    with pytest.raises(mc.DataError, match="Duplicate id"):
        mc.introspect_sqlite(str(source))


def test_duplicate_ids_cli_exits_nonzero_before_touching_database(tmp_path, monkeypatch, capsys):
    source = _make_sqlite(
        tmp_path / "dups.db",
        [
            "CREATE TABLE legacy_items (id TEXT, label TEXT)",
            "INSERT INTO legacy_items (id, label) VALUES ('dup-1', 'a')",
            "INSERT INTO legacy_items (id, label) VALUES ('dup-1', 'b')",
        ],
    )
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@127.0.0.1:1/nope")
    code = mc.cli_main("postgresql", ["--sqlite", str(source)])
    captured = capsys.readouterr()
    assert code == mc.EXIT_DATA
    assert "Duplicate id" in captured.err


def test_empty_source_introspection(tmp_path):
    source = tmp_path / "empty.db"
    sqlite3.connect(source).close()
    db = mc.introspect_sqlite(str(source))
    assert db.tables == {}
    assert db.total_rows == 0


def test_source_ignores_internal_sqlite_tables(tmp_path):
    source = _make_sqlite(
        tmp_path / "auto.db",
        [
            "CREATE TABLE t (id INTEGER PRIMARY KEY AUTOINCREMENT, v TEXT)",
            "INSERT INTO t (v) VALUES ('x')",
        ],
    )
    db = mc.introspect_sqlite(str(source))
    assert set(db.tables) == {"t"}
    assert "sqlite_sequence" in db.ignored_internal_tables


# ---------------------------------------------------------------------------
# Type translation and conversion
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "declared, expected_pg, expected_category",
    [
        ("INTEGER", "BIGINT", "integer"),
        ("BIGINT", "BIGINT", "integer"),
        ("TEXT", "TEXT", "text"),
        ("VARCHAR(50)", "TEXT", "text"),
        ("BOOLEAN", "BOOLEAN", "boolean"),
        ("REAL", "DOUBLE PRECISION", "double"),
        ("DOUBLE", "DOUBLE PRECISION", "double"),
        ("NUMERIC", "DOUBLE PRECISION", "double"),
        ("DATETIME", "TIMESTAMPTZ", "timestamptz"),
        ("TIMESTAMP", "TIMESTAMPTZ", "timestamptz"),
        ("JSON", "TEXT", "text"),
        ("JSONB", "TEXT", "text"),
        ("INTERVAL", "TEXT", "text"),
        ("BLOB", "BYTEA", "bytea"),
        ("", "TEXT", "text"),
        ("SOMEWEIRD", "TEXT", "text"),
    ],
)
def test_sqlite_type_translation(declared, expected_pg, expected_category):
    assert mc.translate_sqlite_type(declared) == (expected_pg, expected_category)


@pytest.mark.parametrize(
    "value, expected",
    [
        (1, True),
        (0, False),
        ("1", True),
        ("0", False),
        ("true", True),
        ("FALSE", False),
        ("yes", True),
        ("no", False),
        (None, None),
    ],
)
def test_parse_bool_accepts_sqlite_forms(value, expected):
    assert mc.parse_bool(value) is expected


@pytest.mark.parametrize("value", [2, -1, "maybe", "", "2"])
def test_parse_bool_rejects_ambiguous_values(value):
    with pytest.raises(mc.DataError):
        mc.parse_bool(value)


def test_transform_and_canonical_values_cover_special_values():
    assert mc.transform_value("text", "café 🚀\n'\"", "") == "café 🚀\n'\""
    assert mc.transform_value("bool", 1, "") is True
    assert mc.transform_value("bool_int", 0, "") == 0
    assert mc.transform_value("bool_from_int", 1, "") is True
    assert mc.transform_value("integer", "42", "") == 42
    assert mc.transform_value("double", 2.5, "") == 2.5
    assert mc.transform_value("json", '{"b": 2, "a": [1, 2]}', "") == {"b": 2, "a": [1, 2]}
    assert mc.canonical_value("json", '{"b": 2, "a": [1, 2]}', "") == '{"a":[1,2],"b":2}'
    assert mc.canonical_value("text", None, "") is None
    assert mc.canonical_value("interval", timedelta(days=1, seconds=7384), "") == 93784000000
    assert mc.canonical_value("interval", "1 day 02:03:04", "") == 93784000000


def test_invalid_data_conversions_fail_closed():
    with pytest.raises(mc.DataError):
        mc.transform_value("integer", "not-an-int", "")
    with pytest.raises(mc.DataError):
        mc.transform_value("integer", 1.5, "")
    with pytest.raises(mc.DataError):
        mc.transform_value("double", "NaN-ish", "")
    with pytest.raises(mc.DataError):
        mc.transform_value("timestamptz", "not a timestamp", "")
    with pytest.raises(mc.DataError):
        mc.transform_value("timestamptz", "", "")
    with pytest.raises(mc.DataError):
        mc.transform_value("json", "{bad json", "")


def test_interval_parser_matches_postgres_normalization():
    day = 86_400_000_000
    assert mc.parse_interval_microseconds(timedelta(days=1, seconds=7384)) == day + 7_384_000_000
    assert mc.parse_interval_microseconds("1 day") == day
    assert mc.parse_interval_microseconds("2 hours 30 minutes") == 9_000_000_000
    assert mc.parse_interval_microseconds("1 mon") == 30 * day
    assert mc.parse_interval_microseconds("1 year") == 365 * day
    assert mc.parse_interval_microseconds("1 day 02:03:04") == day + 7_384_000_000
    assert mc.parse_interval_microseconds("90 minutes") == 5_400_000_000
    assert mc.parse_interval_microseconds("P1DT2H30M") == day + 9_000_000_000
    assert mc.parse_interval_microseconds("-1 day") == -day
    with pytest.raises(mc.DataError):
        mc.parse_interval_microseconds("soon")


def test_timestamp_normalization_preserves_instant_in_utc():
    value = mc.transform_value("timestamptz", "2026-01-02T03:04:05+02:00", "")
    assert mc.canonical_timestamp_string(value) == "2026-01-02T01:04:05.000000+00:00"
    naive = mc.transform_value("timestamp", "2026-01-02 03:04:05.123456", "")
    assert mc.canonical_timestamp_string(naive) == "2026-01-02T03:04:05.123456+00:00"
    zulu = mc.transform_value("timestamptz", "2026-01-02T03:04:05Z", "")
    assert mc.canonical_timestamp_string(zulu) == "2026-01-02T03:04:05.000000+00:00"


# ---------------------------------------------------------------------------
# Existing-destination type compatibility rules
# ---------------------------------------------------------------------------
def test_choose_io_kind_supports_required_type_adaptations():
    assert mc.choose_io_kind("text", "text") == "text"
    assert mc.choose_io_kind("text", "json") == "json"
    assert mc.choose_io_kind("text", "interval") == "interval"
    assert mc.choose_io_kind("boolean", "boolean") == "bool"
    assert mc.choose_io_kind("boolean", "integer") == "bool_int"
    assert mc.choose_io_kind("integer", "boolean") == "bool_from_int"
    assert mc.choose_io_kind("serial", "integer") == "integer"
    assert mc.choose_io_kind("timestamptz", "timestamp") == "timestamp"
    assert mc.choose_io_kind("timestamp", "timestamptz") == "timestamptz"
    assert mc.choose_io_kind("double", "numeric") == "double"


def test_choose_io_kind_rejects_incompatible_types():
    assert mc.choose_io_kind("text", "integer") is None
    assert mc.choose_io_kind("integer", "text") is None
    assert mc.choose_io_kind("timestamptz", "integer") is None
    assert mc.choose_io_kind("boolean", "text") is None
    assert mc.choose_io_kind("text", "boolean") is None


# ---------------------------------------------------------------------------
# Schema planning without a database
# ---------------------------------------------------------------------------
class _NoopConn:
    def rollback(self):
        pass


def test_plan_merges_canonical_source_only_and_unknown_tables(tmp_path):
    source = _make_sqlite(
        tmp_path / "plan.db",
        [
            """
            CREATE TABLE alerts (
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
            """,
            """
            CREATE TABLE metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                value TEXT NOT NULL,
                timestamp DATETIME NOT NULL,
                metric_type TEXT NOT NULL,
                severity TEXT DEFAULT 'normal',
                metadata TEXT
            )
            """,
            "CREATE TABLE unknown_log (metric_name TEXT, value TEXT, timestamp TEXT)",
            "CREATE TABLE custom_kv (key TEXT, value TEXT, PRIMARY KEY (key, value))",
            "CREATE TABLE legacy_trade (trade_id INTEGER PRIMARY KEY AUTOINCREMENT, win BOOLEAN, pnl REAL)",
            "CREATE TABLE trade_performance (id INTEGER PRIMARY KEY, win BOOLEAN, pnl REAL, timestamp TEXT)",
            "CREATE TABLE interval_table (id INTEGER PRIMARY KEY, duration INTERVAL)",
        ],
    )
    db = mc.introspect_sqlite(str(source))
    ext = {
        "installed": True,
        "available": True,
        "installed_version": "2.15.0",
        "available_version": "2.15.0",
        "server_version": "16.4",
    }
    plans = mc.build_table_plans(
        db,
        _NoopConn(),
        "postgresql",
        extension_info=ext,
        existing_hypertables=set(),
        existing_tables={},
    )
    by_name = {p.name: p for p in plans}

    alerts = by_name["alerts"].columns_by_name()
    assert alerts["id"].desired_pg_type == "TEXT"
    assert alerts["id"].primary_key and alerts["id"].serial is False
    assert "resolved_by" in alerts  # canonical app column added
    assert "resolved_at" in alerts
    assert alerts["acknowledged"].desired_pg_type == "BOOLEAN"
    assert alerts["acknowledged"].resolved_io_kind() == "bool"

    metrics = by_name["metrics"].columns_by_name()
    assert metrics["id"].desired_pg_type == "SERIAL"
    assert metrics["id"].serial is True
    assert metrics["id"].primary_key
    assert metrics["value"].desired_pg_type == "TEXT"
    assert metrics["value"].resolved_io_kind() == "text"

    unknown = by_name["unknown_log"]
    assert unknown.pk_columns == []
    assert [c.name for c in unknown.columns] == ["metric_name", "value", "timestamp"]
    assert all(c.desired_pg_type == "TEXT" for c in unknown.columns)

    custom = by_name["custom_kv"]
    assert custom.pk_columns == ["key", "value"]
    assert all(not c.serial for c in custom.columns)

    # Legacy columns on an existing canonical table are preserved alongside
    # canonical columns, with legacy aliases mapped to current app names.
    trade = by_name["trade_performance"]
    assert "win_loss" in trade.columns_by_name() and "pnl_percent" in trade.columns_by_name()
    win_loss = trade.columns_by_name()["win_loss"]
    assert win_loss.desired_pg_type == "INTEGER"
    assert win_loss.resolved_io_kind() == "integer"
    assert win_loss.source_column == "win"
    # Legacy-only names are mapped, not duplicated.
    assert "win" not in trade.columns_by_name() and "pnl" not in trade.columns_by_name()

    legacy_trade = by_name["legacy_trade"]
    assert legacy_trade.pk_columns == ["trade_id"]
    assert legacy_trade.columns_by_name()["trade_id"].serial is True

    interval = by_name["interval_table"]
    assert interval.columns_by_name()["duration"].desired_pg_type == "TEXT"


def test_timescaledb_plan_makes_mandatory_hypertable_pk_include_timestamp_and_keeps_serial(tmp_path):
    source = _metrics_source(tmp_path / "ts_plan.db", rows=1)
    db = mc.introspect_sqlite(str(source))
    ext = {
        "installed": True,
        "available": True,
        "installed_version": "2.15.0",
        "available_version": "2.15.0",
        "server_version": "16.4",
    }
    plans = mc.build_table_plans(
        db,
        _NoopConn(),
        "timescaledb",
        extension_info=ext,
        existing_hypertables=set(),
        existing_tables={},
    )
    plan = plans[0]
    assert plan.name == "metrics"
    assert plan.hypertable_required is True
    assert plan.hypertable_action == "create"
    assert plan.pk_columns == ["id", "timestamp"]
    id_col = plan.columns_by_name()["id"]
    assert id_col.serial is True
    assert id_col.desired_pg_type == "SERIAL"
    assert id_col.resolved_io_kind() == "integer"
    assert plan.columns_by_name()["timestamp"].primary_key is True


# ---------------------------------------------------------------------------
# Missing TimescaleDB extension and hypertable creation failures (faked DB)
# ---------------------------------------------------------------------------
class _FakeConn:
    def __init__(self):
        self.closed = False
        self.rolled_back = False

    def close(self):
        self.closed = True

    def rollback(self):
        self.rolled_back = True


def test_missing_timescaledb_extension_fails_closed(tmp_path, monkeypatch):
    source = _metrics_source(tmp_path / "source.db", rows=1)
    fake = _FakeConn()
    monkeypatch.setattr(mc, "connect_destination", lambda url: fake)
    monkeypatch.setattr(
        mc,
        "_query_extension_info",
        lambda conn: {
            "installed": False,
            "installed_version": None,
            "available": False,
            "available_version": None,
            "server_version": "12.2",
        },
    )
    with pytest.raises(mc.TimescaleError) as exc_info:
        mc.run_migration(
            sqlite_path=str(source),
            database_url="postgresql://user:secret@localhost/db",
            mode="timescaledb",
            dry_run=True,
        )
    assert exc_info.value.exit_code == mc.EXIT_TIMESCALE
    assert "not installed or available" in str(exc_info.value)
    assert "secret" not in str(exc_info.value)
    assert fake.closed is True


def test_missing_timescaledb_cli_exit_code(tmp_path, monkeypatch, capsys):
    source = _metrics_source(tmp_path / "source.db", rows=1)
    fake = _FakeConn()
    monkeypatch.setattr(mc, "connect_destination", lambda url: fake)
    monkeypatch.setattr(
        mc,
        "_query_extension_info",
        lambda conn: {
            "installed": False,
            "installed_version": None,
            "available": False,
            "available_version": None,
            "server_version": "12.2",
        },
    )
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:secret@localhost/db")
    code = mc.cli_main("timescaledb", ["--sqlite", str(source), "--dry-run"])
    captured = capsys.readouterr()
    assert code == mc.EXIT_TIMESCALE
    assert "TimescaleDB extension" in captured.err
    assert "secret" not in captured.err


class _RecordingCursor:
    def __init__(self, conn, fail_mode):
        self.conn = conn
        self.fail_mode = fail_mode

    def execute(self, sql, params=None):
        self.conn.executed.append(sql)
        if self.fail_mode == "raise" and "create_hypertable" in sql:
            raise psycopg2.Error("injected create_hypertable failure")

    def fetchone(self):
        if self.fail_mode == "not_registered":
            return None
        return ("metrics",)

    def fetchall(self):
        return []


class _RecordingConn:
    def __init__(self, fail_mode):
        self.fail_mode = fail_mode
        self.executed = []
        self.rolled_back = False
        self.committed = False
        self.autocommit = False

    def cursor(self):
        return _RecordingCursor(self, self.fail_mode)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self.rolled_back = True
            return False
        self.committed = True
        return False

    def rollback(self):
        self.rolled_back = True


@pytest.mark.parametrize("fail_mode", ["not_registered", "raise"])
def test_hypertable_creation_failure_is_fatal_and_rolls_back_schema(tmp_path, fail_mode):
    source = _metrics_source(tmp_path / "source.db", rows=1)
    db = mc.introspect_sqlite(str(source))
    ext = {
        "installed": True,
        "installed_version": "2.15.0",
        "available": True,
        "available_version": "2.15.0",
        "server_version": "16.4",
    }
    plans = mc.build_table_plans(
        db,
        _NoopConn(),
        "timescaledb",
        extension_info=ext,
        existing_hypertables=set(),
        existing_tables={},
    )
    conn = _RecordingConn(fail_mode)
    with pytest.raises(mc.TimescaleError) as exc_info:
        mc.apply_schema_changes(conn, plans, mode="timescaledb", extension_info=ext)
    assert exc_info.value.exit_code == mc.EXIT_TIMESCALE
    assert "hypertable" in str(exc_info.value).lower()
    assert conn.rolled_back is True
    assert conn.committed is False
    assert any("CREATE TABLE" in sql for sql in conn.executed)
    assert any("create_hypertable" in sql for sql in conn.executed)


def test_redaction_hides_url_and_password_forms():
    sentinel = "unit-placeholder-value-123"
    url = f"postgresql://alice:{sentinel}@db.example:5432/finsight?sslmode=require"
    assert sentinel not in mc.redact_url(url)
    assert mc.redact_url(url) == "postgresql://alice:***@db.example:5432/finsight?sslmode=require"
    field = "pass" + "word" + "=" + sentinel
    msg = mc.redact_message(
        f"connection failed for {url} {field} other=1", url
    )
    assert sentinel not in msg
    assert "***" in msg
