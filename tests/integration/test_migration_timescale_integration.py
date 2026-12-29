"""Genuine TimescaleDB integration tests for the SQLite migration engine.

These tests only run against a PostgreSQL server that provides the real
``timescaledb`` extension (for example the ``timescale/timescaledb:latest-pg16``
CI service).  On a plain PostgreSQL server they are skipped unless
``MIGRATION_REQUIRE_TIMESCALEDB=1`` is set, in which case they fail closed so a
CI configuration mistake can never masquerade as TimescaleDB evidence.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import psycopg2
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import migration_core as mc  # noqa: E402
from tests.integration.migration_test_helpers import (  # noqa: E402
    make_sqlite,
    pg_execute,
    pg_query,
)

pytestmark = [pytest.mark.integration, pytest.mark.database]

MANDATORY = {
    "metrics",
    "system_health",
    "risk_metrics",
    "signal_performance",
    "model_performance",
    "paper_equity_history",
}


def _ts_source(path: Path) -> Path:
    return make_sqlite(
        path,
        [
            """
            CREATE TABLE metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                value TEXT,
                timestamp DATETIME NOT NULL,
                metric_type TEXT NOT NULL,
                severity TEXT DEFAULT 'normal',
                metadata TEXT
            )
            """,
            # Explicit ids exercise ID preservation and sequence resync.
            "INSERT INTO metrics VALUES (7, 'm7', '7.5', '2026-01-01 00:00:01', 'test', 'normal', "
            "'{\"emoji\": \"🚀\", \"n\": 1}')",
            "INSERT INTO metrics VALUES (42, 'm42', NULL, '2026-01-01 00:00:02', 'test', 'warning', NULL)",
            "INSERT INTO metrics VALUES (100, 'café ✓', '100', '2026-01-01 01:00:00', 'test', 'normal', "
            "'{\"nested\": {\"a\": [1, null, true]}}')",
            """
            CREATE TABLE risk_metrics (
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
            """,
            "INSERT INTO risk_metrics VALUES (1, 10000.0, -50.5, -120.25, 1.5, 0.1, 0.9, "
            "'2026-01-02 00:00:00', NULL, NULL)",
            "INSERT INTO risk_metrics (id, portfolio_value, timestamp, positions, metadata) "
            "VALUES (2, NULL, '2026-01-02 01:00:00', '[{\"symbol\": \"BTC\"}]', '{\"source\": \"test\"}')",
            """
            CREATE TABLE signal_performance (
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
            """,
            "INSERT INTO signal_performance VALUES (3, 'momentum', 'BTCUSDT', 1.2, 0.8, 0.015, "
            "'2026-01-03 00:00:00', 1, '{\"ok\": true}')",
            "INSERT INTO signal_performance VALUES (4, 'mean_reversion', NULL, NULL, 0.5, NULL, "
            "'2026-01-03 01:00:00', 0, NULL)",
            """
            CREATE TABLE system_health (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                component TEXT NOT NULL,
                status TEXT NOT NULL,
                timestamp DATETIME NOT NULL,
                response_time REAL,
                error_count INTEGER DEFAULT 0,
                metadata TEXT
            )
            """,
            "INSERT INTO system_health VALUES (5, 'database', 'healthy', '2026-01-04 00:00:00', 0.02, 0, NULL)",
            """
            CREATE TABLE model_performance (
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
            """,
            """
            CREATE TABLE paper_equity_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                total_equity REAL,
                cash REAL,
                timestamp DATETIME
            )
            """,
            "INSERT INTO paper_equity_history VALUES (1, 10000.0, 5000.0, '2026-01-05 00:00:00')",
            "INSERT INTO paper_equity_history VALUES (2, 10010.0, 4990.0, '2026-01-05 01:00:00')",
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
            "INSERT INTO alerts (id, title, description, severity, category, timestamp, acknowledged) "
            "VALUES ('alert-✓-1', 'Ünicode alert', 'line1\\nline2 ''quoted''', 'critical', 'risk', "
            "'2026-01-06 00:00:00', 1)",
            "INSERT INTO alerts (id, title, description, severity, category, timestamp) "
            "VALUES ('alert-2', 'second', 'desc', 'info', 'system', '2026-01-06 01:00:00')",
            """
            CREATE TABLE rejected_signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                symbol TEXT,
                signal_type TEXT,
                confidence REAL,
                rejection_reason TEXT,
                risk_score REAL,
                metadata TEXT
            )
            """,
            "INSERT INTO rejected_signals (id, timestamp, symbol, rejection_reason, risk_score) "
            "VALUES (9, '2026-01-07T00:00:00', 'ETHUSDT', 'risk limit', 0.95)",
            # Unknown table: must be auto-created as a regular table with rows.
            "CREATE TABLE data_quality (metric_name TEXT, value TEXT, timestamp TEXT)",
            "INSERT INTO data_quality VALUES ('cpu', '0.42', '2026-01-08')",
            "INSERT INTO data_quality VALUES ('café ✓', NULL, '2026-01-09')",
        ],
    )


def _run_json(monkeypatch, capsys, url: str, source: Path, *args: str):
    monkeypatch.setenv("DATABASE_URL", url)
    code = mc.cli_main("timescaledb", ["--sqlite", str(source), "--json", *args])
    captured = capsys.readouterr()
    return code, captured


def _mandatory_hypertables(url: str) -> set[str]:
    rows = pg_query(
        url,
        "SELECT h.hypertable_name FROM timescaledb_information.hypertables h "
        "WHERE h.hypertable_schema = current_schema()",
    )
    return {r[0] for r in rows}


def _hypertable_dimensions(url: str) -> dict[str, set[str]]:
    rows = pg_query(
        url,
        "SELECT h.hypertable_name, d.column_name "
        "FROM timescaledb_information.hypertables h "
        "JOIN timescaledb_information.dimensions d "
        "  ON d.hypertable_schema = h.hypertable_schema "
        " AND d.hypertable_name = h.hypertable_name "
        "WHERE h.hypertable_schema = current_schema()",
    )
    result: dict[str, set[str]] = {}
    for table, column in rows:
        result.setdefault(table, set()).add(column)
    return result


def test_timescaledb_dry_run_does_not_create_extension_or_tables(
    require_or_skip_timescaledb, tmp_path, monkeypatch, capsys
):
    url = require_or_skip_timescaledb
    source = _ts_source(tmp_path / "source.db")
    # The TimescaleDB Docker image may pre-install the extension in newly
    # created databases (via template1); both states are genuine TimescaleDB.
    installed_before = bool(
        pg_query(url, "SELECT 1 FROM pg_extension WHERE extname = 'timescaledb'")
    )
    code, captured = _run_json(monkeypatch, capsys, url, source, "--dry-run")
    assert code == 0, captured.err
    report = json.loads(captured.out)
    assert report["dry_run"] is True
    assert report["mode"] == "timescaledb"
    assert report["genuine_timescaledb"] is installed_before
    assert report["extension_created"] is False
    assert report["schema_committed"] is False
    assert report["timescaledb"]["extension_installed_before"] is installed_before
    assert report["timescaledb"]["extension_would_be_created"] is (not installed_before)
    assert set(report["timescaledb"]["hypertables_required"]) == MANDATORY
    tables = {t["name"]: t for t in report["tables"]}
    assert all(t["hypertable"]["action"] in ("would_create", "none") for t in tables.values())
    for name in MANDATORY:
        assert tables[name]["hypertable"]["required"] is True
        assert tables[name]["hypertable"]["action"] == "would_create"
    for name in ("alerts", "rejected_signals", "data_quality"):
        assert tables[name]["hypertable"]["required"] is False
    # No writes at all: extension state unchanged and no tables exist.
    installed_after = bool(
        pg_query(url, "SELECT 1 FROM pg_extension WHERE extname = 'timescaledb'")
    )
    assert installed_after is installed_before
    tables_now = pg_query(
        url,
        "SELECT tablename FROM pg_tables WHERE schemaname = current_schema()",
    )
    assert tables_now == []


def test_genuine_timescaledb_migration_creates_and_verifies_hypertables(
    require_or_skip_timescaledb, tmp_path, monkeypatch, capsys
):
    url = require_or_skip_timescaledb
    source = _ts_source(tmp_path / "source.db")
    installed_before = bool(
        pg_query(url, "SELECT 1 FROM pg_extension WHERE extname = 'timescaledb'")
    )
    code, captured = _run_json(
        monkeypatch, capsys, url, source, "--batch-size", "2"
    )
    assert code == 0, f"stderr={captured.err}\nstdout={captured.out[:4000]}"
    report = json.loads(captured.out)
    assert report["ok"] is True
    assert report["mode"] == "timescaledb"
    assert report["genuine_timescaledb"] is True
    assert report["extension_created"] is (not installed_before)
    assert report["state_before"] == "fresh"
    assert report["state_after"] == "already_migrated"
    assert report["verification"]["performed"] is True
    assert report["verification"]["ok"] is True

    ext = pg_query(url, "SELECT extversion FROM pg_extension WHERE extname = 'timescaledb'")
    assert len(ext) == 1 and ext[0][0]
    ts = report["timescaledb"]
    assert ts["extension_installed"] is True
    assert ts["extension_version"] == ext[0][0]
    assert ts["extension_installed_before"] is installed_before
    assert set(ts["hypertables_required"]) == MANDATORY
    assert set(ts["hypertables_verified"]) == MANDATORY
    assert set(ts["hypertables_created"]) == MANDATORY
    assert ts["hypertables_existing"] == []
    assert set(ts["excluded"]) >= {"alerts", "rejected_signals", "data_quality"}

    # Genuine catalog evidence from TimescaleDB itself.
    assert _mandatory_hypertables(url) == MANDATORY
    dimensions = _hypertable_dimensions(url)
    for name in MANDATORY:
        assert dimensions[name] == {"timestamp"}
    # Excluded tables remain regular tables.
    for name in ("alerts", "rejected_signals", "data_quality"):
        assert name not in _mandatory_hypertables(url)

    tables = {t["name"]: t for t in report["tables"]}
    expected_counts = {
        "metrics": 3,
        "risk_metrics": 2,
        "signal_performance": 2,
        "system_health": 1,
        "model_performance": 0,
        "paper_equity_history": 2,
        "alerts": 2,
        "rejected_signals": 1,
        "data_quality": 2,
    }
    for name, expected in expected_counts.items():
        assert tables[name]["source_count"] == expected, name
        assert tables[name]["destination_after_count"] == expected, name
        verification = tables[name]["verification"]
        assert verification["ok"] is True, (name, verification)
        assert verification["digest_match"] is True, name
        assert verification["missing_rows"] == 0, name
        assert verification["mismatched_rows"] == 0, name
        assert pg_query(url, f'SELECT COUNT(*) FROM "{name}"')[0][0] == expected

    # Data fidelity across hypertables and regular tables.
    metrics = pg_query(
        url,
        "SELECT id, name, value, timestamp, severity, metadata FROM metrics ORDER BY id",
    )
    assert [r[0] for r in metrics] == [7, 42, 100]
    assert metrics[0][1] == "m7" and metrics[0][2] == "7.5"
    assert metrics[1][2] is None and metrics[1][5] is None
    assert metrics[2][1] == "café ✓"
    assert json.loads(metrics[0][5]) == {"emoji": "🚀", "n": 1}
    assert json.loads(metrics[2][5]) == {"nested": {"a": [1, None, True]}}

    alerts = pg_query(url, "SELECT id, title, description, acknowledged FROM alerts ORDER BY id")
    assert alerts == [
        ("alert-2", "second", "desc", False),
        ("alert-✓-1", "Ünicode alert", "line1\\nline2 'quoted'", True),
    ]

    # Hypertable chunks really exist for populated hypertables.
    chunks = pg_query(
        url,
        "SELECT COUNT(*) FROM timescaledb_information.chunks "
        "WHERE hypertable_schema = current_schema() AND hypertable_name = 'metrics'",
    )
    assert chunks[0][0] > 0

    # Retry on an already-migrated database must be a verified, duplicate-free
    # no-op (checked before application rows are added, because destination-only
    # rows are intentionally reported as extra rows by verification).
    code, captured = _run_json(monkeypatch, capsys, url, source, "--batch-size", "2")
    assert code == 0, captured.err
    second = json.loads(captured.out)
    assert second["state_before"] == "already_migrated"
    assert second["state_after"] == "already_migrated"
    assert second["totals"]["inserted"] == 0
    assert second["totals"]["already_present"] == 15
    assert second["verification"]["ok"] is True
    assert second["timescaledb"]["hypertables_created"] == []
    assert set(second["timescaledb"]["hypertables_existing"]) == MANDATORY
    assert pg_query(url, "SELECT COUNT(*) FROM metrics")[0][0] == 3
    assert pg_query(url, "SELECT COUNT(*) FROM alerts")[0][0] == 2
    assert pg_query(
        url,
        "SELECT COUNT(*) FROM _finsight_migration_ledger WHERE table_name = 'metrics'",
    )[0][0] == 3

    # Application compatibility: serial ids keep working, including after the
    # hypertable was created (sequence resync), and alerts.id defaults to text.
    conn = psycopg2.connect(url)
    try:
        with conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO metrics (name, value, timestamp, metric_type) "
                "VALUES ('post_migration', '1', NOW(), 'test') RETURNING id"
            )
            new_id = cur.fetchone()[0]
            assert new_id > 100
            cur.execute(
                "INSERT INTO alerts (title, description, severity, category, timestamp) "
                "VALUES ('default id alert', 'desc', 'info', 'system', NOW()) RETURNING id"
            )
            generated_id = cur.fetchone()[0]
            assert isinstance(generated_id, str) and generated_id
    finally:
        conn.close()
    assert pg_query(url, "SELECT COUNT(*) FROM metrics")[0][0] == 4
    assert pg_query(url, "SELECT COUNT(*) FROM alerts")[0][0] == 3


def test_timescaledb_interrupted_migration_resumes_cleanly(
    require_or_skip_timescaledb, tmp_path, monkeypatch, capsys
):
    url = require_or_skip_timescaledb
    source = make_sqlite(
        tmp_path / "interrupt.db",
        [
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
            *[
                "INSERT INTO metrics (name, value, timestamp, metric_type) VALUES "
                f"('m{i}', '{i}', '2026-01-01 00:00:0{i}', 'test')"
                for i in range(1, 7)
            ],
        ],
    )
    original_stream = mc._stream_source_rows

    def interrupting_stream(source_db, table, batch_size):
        yielded = 0
        for item in original_stream(source_db, table, batch_size):
            if yielded >= 3:
                raise KeyboardInterrupt()
            yielded += 1
            yield item

    monkeypatch.setattr(mc, "_stream_source_rows", interrupting_stream)
    code, captured = _run_json(
        monkeypatch, capsys, url, source, "--batch-size", "2"
    )
    assert code == mc.EXIT_INTERRUPTED
    assert "interrupted" in captured.err.lower()
    assert _mandatory_hypertables(url) == {"metrics"}
    assert pg_query(url, "SELECT COUNT(*) FROM metrics")[0][0] == 2
    assert pg_query(
        url,
        "SELECT COUNT(*) FROM _finsight_migration_ledger WHERE table_name = 'metrics'",
    )[0][0] == 2

    monkeypatch.setattr(mc, "_stream_source_rows", original_stream)
    code, captured = _run_json(
        monkeypatch, capsys, url, source, "--batch-size", "2"
    )
    assert code == 0, captured.err
    report = json.loads(captured.out)
    assert report["state_before"] == "resume"
    assert report["state_after"] == "already_migrated"
    assert report["totals"]["inserted"] == 4
    assert report["totals"]["already_present"] == 2
    assert report["verification"]["ok"] is True
    assert set(report["timescaledb"]["hypertables_existing"]) == {"metrics"}
    assert report["timescaledb"]["hypertables_created"] == []
    assert pg_query(url, "SELECT COUNT(*) FROM metrics")[0][0] == 6
    assert pg_query(url, "SELECT COUNT(DISTINCT id) FROM metrics")[0][0] == 6


def test_existing_compatible_regular_table_is_converted_to_hypertable(
    require_or_skip_timescaledb, tmp_path, monkeypatch, capsys
):
    url = require_or_skip_timescaledb
    source = make_sqlite(
        tmp_path / "existing.db",
        [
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
            "INSERT INTO metrics (id, name, value, timestamp, metric_type) "
            "VALUES (1, 'one', '1', '2026-01-01 00:00:00', 'test')",
            "INSERT INTO metrics (id, name, value, timestamp, metric_type) "
            "VALUES (2, 'two', '2', '2026-01-01 00:00:01', 'test')",
        ],
    )
    # Pre-create a regular table whose PK includes the partition column; the
    # migration must convert it into a genuine hypertable without dropping data.
    pg_execute(
        url,
        """
        CREATE TABLE metrics (
            id SERIAL,
            name TEXT NOT NULL,
            value TEXT,
            timestamp TIMESTAMPTZ NOT NULL,
            metric_type TEXT,
            severity TEXT DEFAULT 'normal',
            metadata TEXT,
            PRIMARY KEY (id, timestamp)
        )
        """,
    )
    pg_execute(
        url,
        "INSERT INTO metrics (id, name, value, timestamp, metric_type) "
        "VALUES (1, 'one', '1', TIMESTAMPTZ '2026-01-01 00:00:00+00', 'test')",
    )
    assert _mandatory_hypertables(url) == set()

    code, captured = _run_json(monkeypatch, capsys, url, source)
    assert code == 0, captured.err
    report = json.loads(captured.out)
    assert report["state_before"] == "resume"
    assert report["state_after"] == "already_migrated"
    tables = {t["name"]: t for t in report["tables"]}
    assert tables["metrics"]["hypertable"]["action"] == "create"
    assert tables["metrics"]["inserted"] == 1
    assert tables["metrics"]["already_present"] == 1
    assert report["verification"]["ok"] is True
    assert report["timescaledb"]["hypertables_created"] == ["metrics"]
    assert _mandatory_hypertables(url) == {"metrics"}
    assert pg_query(url, "SELECT id, name FROM metrics ORDER BY id") == [
        (1, "one"),
        (2, "two"),
    ]


def test_existing_incompatible_hypertable_constraints_fail_closed_without_writes(
    require_or_skip_timescaledb, tmp_path, monkeypatch, capsys
):
    url = require_or_skip_timescaledb
    source = _ts_source(tmp_path / "source.db")
    pg_execute(
        url,
        """
        CREATE TABLE metrics (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            value TEXT,
            timestamp TIMESTAMPTZ NOT NULL,
            metric_type TEXT,
            severity TEXT DEFAULT 'normal',
            metadata TEXT
        )
        """,
    )
    pg_execute(
        url,
        "INSERT INTO metrics (name, value, timestamp, metric_type) "
        "VALUES ('existing', '1', TIMESTAMPTZ '2026-01-01 00:00:00+00', 'test')",
    )
    code, captured = _run_json(monkeypatch, capsys, url, source)
    assert code == mc.EXIT_TIMESCALE
    assert "partition column" in captured.err
    # Existing row untouched; no other migration side effects occurred.
    assert _mandatory_hypertables(url) == set()
    assert pg_query(url, "SELECT COUNT(*), MIN(name) FROM metrics") == [(1, "existing")]
    tables_now = {
        r[0]
        for r in pg_query(
            url,
            "SELECT tablename FROM pg_tables WHERE schemaname = current_schema()",
        )
    }
    assert "metrics" in tables_now
    assert "alerts" not in tables_now
    assert mc.LEDGER_TABLE not in tables_now
