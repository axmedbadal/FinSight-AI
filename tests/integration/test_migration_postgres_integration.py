"""Real PostgreSQL integration tests for the fail-closed SQLite migration.

These tests use isolated temporary databases created from the ``DATABASE_URL``
server specified by the environment.  They never touch ``data/monitoring.db``
and never modify an existing application database.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg2
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import migration_core as mc  # noqa: E402
from tests.integration.migration_test_helpers import (  # noqa: E402
    all_tables,
    make_metrics_source,
    make_sqlite,
    pg_execute,
    pg_query,
    table_exists,
)

pytestmark = [pytest.mark.integration, pytest.mark.database]


def _run_cli(monkeypatch, capsys, url: str, mode: str, source: Path, *args: str):
    monkeypatch.setenv("DATABASE_URL", url)
    code = mc.cli_main(mode, ["--sqlite", str(source), *args])
    captured = capsys.readouterr()
    return code, captured


def _run_json(monkeypatch, capsys, url: str, mode: str, source: Path, *args: str) -> dict:
    code, captured = _run_cli(monkeypatch, capsys, url, mode, source, "--json", *args)
    assert code == 0, f"exit={code}\nstdout={captured.out}\nstderr={captured.err}"
    return json.loads(captured.out)


def _alerts_and_metrics_source(path: Path) -> Path:
    statements = [
        """
        CREATE TABLE alerts (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            description TEXT,
            severity TEXT,
            category TEXT,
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
            value TEXT,
            timestamp DATETIME NOT NULL,
            metric_type TEXT,
            severity TEXT DEFAULT 'normal',
            metadata TEXT
        )
        """,
        """
        INSERT INTO alerts
            (id, title, description, severity, category, timestamp, acknowledged,
             acknowledged_by, acknowledged_at, escalation_level, resolved, metadata)
        VALUES
            ('alert-✓-001', 'Échec réseau 🚨', 'line1\nline2 ''single'' "double" ; --',
             'critical', 'risk', '2026-01-02 03:04:05.123456', 1, NULL, NULL, 2, 0,
             '{"emoji": "🚀", "nested": {"a": [1, 2, null]}, "text": "café"}')
        """,
        """
        INSERT INTO alerts
            (id, title, description, severity, category, timestamp, acknowledged,
             acknowledged_by, acknowledged_at, escalation_level, resolved, metadata)
        VALUES
            ('12345', 'Numeric-looking text id', NULL, 'info', 'system',
             '2026-02-03T04:05:06Z', 0, 'ops', '2026-02-03T04:06:00', 0, 1, NULL)
        """,
        """
        INSERT INTO metrics (id, name, value, timestamp, metric_type, severity, metadata)
        VALUES (7, 'unicode_metric_✓', '{"k": "v", "n": 1}', '2026-01-01 00:00:00',
                NULL, NULL, NULL)
        """,
        """
        INSERT INTO metrics (id, name, value, timestamp, metric_type, severity, metadata)
        VALUES (42, 'null_metric', NULL, '2026-01-02 00:00:00', 'test', 'normal',
                '{"arr": [true, false, null]}')
        """,
    ]
    return make_sqlite(path, statements)


# ---------------------------------------------------------------------------
# CLI dry-run, empty source, multiple tables / data fidelity / IDs
# ---------------------------------------------------------------------------
def test_cli_dry_run_validates_plan_without_writes_then_real_run(
    temp_pg_url, tmp_path, monkeypatch, capsys
):
    source = _alerts_and_metrics_source(tmp_path / "source.db")
    report = _run_json(monkeypatch, capsys, temp_pg_url, "postgresql", source, "--dry-run")
    assert report["dry_run"] is True
    assert report["mode"] == "postgresql"
    assert report["genuine_timescaledb"] is False
    assert report["state_before"] == "fresh"
    assert report["schema_committed"] is False
    assert report["schema_actions"] == []
    assert report["verification"]["performed"] is False
    assert report["verification"]["ok"] is None
    assert {t["name"] for t in report["tables"]} == {"alerts", "metrics"}
    assert report["totals"]["source_rows"] == 4
    # Dry-run must not create any schema or ledger objects.
    assert all_tables(temp_pg_url) == set()

    report = _run_json(monkeypatch, capsys, temp_pg_url, "postgresql", source)
    assert report["dry_run"] is False
    assert report["state_before"] == "fresh"
    assert report["state_after"] == "already_migrated"
    assert report["schema_committed"] is True
    assert report["verification"]["performed"] is True
    assert report["verification"]["ok"] is True
    assert report["verification"]["tables_checked"] == 2
    assert report["totals"]["inserted"] == 4
    assert table_exists(temp_pg_url, "alerts")
    assert table_exists(temp_pg_url, "metrics")
    assert pg_query(temp_pg_url, "SELECT COUNT(*) FROM alerts")[0][0] == 2
    assert pg_query(temp_pg_url, "SELECT COUNT(*) FROM metrics")[0][0] == 2


def test_empty_source_migrates_and_verifies(temp_pg_url, tmp_path, monkeypatch, capsys):
    source = make_sqlite(tmp_path / "empty.db")
    report = _run_json(monkeypatch, capsys, temp_pg_url, "postgresql", source)
    assert report["totals"]["tables"] == 0
    assert report["totals"]["source_rows"] == 0
    assert report["verification"]["performed"] is True
    assert report["verification"]["ok"] is True
    assert report["verification"]["tables_checked"] == 0
    assert report["ok"] is True
    # A second run on an empty source is also a clean no-op.
    report2 = _run_json(monkeypatch, capsys, temp_pg_url, "postgresql", source)
    assert report2["ok"] is True
    assert report2["totals"]["inserted"] == 0


def test_multiple_tables_nulls_unicode_json_ids_and_sequences(
    temp_pg_url, tmp_path, monkeypatch, capsys
):
    source = _alerts_and_metrics_source(tmp_path / "source.db")
    report = _run_json(
        monkeypatch, capsys, temp_pg_url, "postgresql", source, "--batch-size", "1"
    )
    assert report["totals"]["inserted"] == 4
    for table in report["tables"]:
        assert table["verification"]["ok"] is True
        assert table["verification"]["digest_match"] is True

    alerts = pg_query(
        temp_pg_url,
        "SELECT id, title, description, severity, category, timestamp, acknowledged, "
        "acknowledged_at, escalation_level, resolved, metadata FROM alerts ORDER BY id",
    )
    by_id = {row[0]: row for row in alerts}
    assert set(by_id) == {"alert-✓-001", "12345"}
    unicode_row = by_id["alert-✓-001"]
    assert unicode_row[1] == "Échec réseau 🚨"
    assert unicode_row[2] == 'line1\nline2 \'single\' "double" ; --'
    assert unicode_row[5] == datetime(2026, 1, 2, 3, 4, 5, 123456, tzinfo=timezone.utc)
    assert unicode_row[6] is True
    assert unicode_row[7] is None
    assert unicode_row[8] == 2
    assert unicode_row[9] is False
    assert json.loads(unicode_row[10]) == {
        "emoji": "🚀",
        "nested": {"a": [1, 2, None]},
        "text": "café",
    }
    text_id_row = by_id["12345"]
    assert text_id_row[2] is None
    assert text_id_row[3] == "info"
    assert text_id_row[5] == datetime(2026, 2, 3, 4, 5, 6, tzinfo=timezone.utc)
    assert text_id_row[6] is False
    assert text_id_row[7] == datetime(2026, 2, 3, 4, 6, 0, tzinfo=timezone.utc)
    assert text_id_row[9] is True
    assert text_id_row[10] is None

    metrics = pg_query(
        temp_pg_url,
        "SELECT id, name, value, timestamp, metric_type, severity, metadata "
        "FROM metrics ORDER BY id",
    )
    assert [r[0] for r in metrics] == [7, 42]
    assert metrics[0][1] == "unicode_metric_✓"
    assert json.loads(metrics[0][2]) == {"k": "v", "n": 1}
    assert metrics[0][3] == datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    assert metrics[0][4] is None and metrics[0][5] is None and metrics[0][6] is None
    assert metrics[1][2] is None
    assert json.loads(metrics[1][6]) == {"arr": [True, False, None]}

    # IDs are preserved and the serial sequence must not collide with max(id).
    conn = psycopg2.connect(temp_pg_url)
    try:
        with conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO metrics (name, value, timestamp, metric_type) "
                "VALUES ('sequence_check', '1', NOW(), 'test') RETURNING id"
            )
            new_metric_id = cur.fetchone()[0]
            assert new_metric_id > 42
            cur.execute(
                "INSERT INTO alerts (title, description, severity, category, timestamp) "
                "VALUES ('default id alert', '', 'info', 'system', NOW()) RETURNING id"
            )
            generated_alert_id = cur.fetchone()[0]
            assert isinstance(generated_alert_id, str) and generated_alert_id
    finally:
        conn.close()

    alerts_meta = pg_query(
        temp_pg_url,
        "SELECT data_type FROM information_schema.columns "
        "WHERE table_name='alerts' AND column_name='id'",
    )
    assert alerts_meta == [("text",)]


def test_large_tables_over_1000_and_10000_rows(temp_pg_url, tmp_path, monkeypatch, capsys):
    source = tmp_path / "large.db"
    conn = sqlite3.connect(source)
    try:
        conn.execute(
            """
            CREATE TABLE metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                value TEXT,
                timestamp DATETIME NOT NULL,
                metric_type TEXT,
                severity TEXT DEFAULT 'normal',
                metadata TEXT
            )
            """
        )
        conn.executemany(
            "INSERT INTO metrics (name, value, timestamp, metric_type, severity, metadata) "
            "VALUES (?, ?, ?, 'bulk', 'normal', ?)",
            [
                (f"metric_{i}", str(i), f"2026-01-01 00:{i % 60:02d}:00", f'{{"i": {i}}}')
                for i in range(1500)
            ],
        )
        conn.execute(
            "CREATE TABLE bulk_events (id INTEGER PRIMARY KEY, label TEXT, payload TEXT, created_at TEXT)"
        )
        conn.executemany(
            "INSERT INTO bulk_events (id, label, payload, created_at) VALUES (?, ?, ?, ?)",
            [
                (i, f"lbl_✓_{i}", f"payload-{i}-'quoted'", f"2026-02-01 00:{i % 60:02d}:00")
                for i in range(1, 10051)
            ],
        )
        conn.commit()
    finally:
        conn.close()

    report = _run_json(
        monkeypatch, capsys, temp_pg_url, "postgresql", source, "--batch-size", "1000"
    )
    assert report["totals"]["source_rows"] == 11550
    assert report["totals"]["inserted"] == 11550
    tables = {t["name"]: t for t in report["tables"]}
    assert tables["metrics"]["source_count"] == 1500
    assert tables["bulk_events"]["source_count"] == 10050
    assert tables["metrics"]["batches"] == 2
    assert tables["bulk_events"]["batches"] == 11
    assert tables["bulk_events"]["verification"]["ok"] is True
    assert tables["bulk_events"]["verification"]["digest_match"] is True
    assert pg_query(temp_pg_url, "SELECT COUNT(*) FROM metrics")[0][0] == 1500
    assert pg_query(temp_pg_url, "SELECT COUNT(*) FROM bulk_events")[0][0] == 10050
    assert pg_query(temp_pg_url, "SELECT label FROM bulk_events WHERE id = 10050") == [
        ("lbl_✓_10050",)
    ]
    assert pg_query(
        temp_pg_url, "SELECT COUNT(DISTINCT id) FROM bulk_events"
    )[0][0] == 10050


# ---------------------------------------------------------------------------
# Tables absent from expected schema, indexes/FKs, type adaptation
# ---------------------------------------------------------------------------
def test_unexpected_sqlite_tables_are_auto_created_with_indexes_fks_and_types(
    temp_pg_url, tmp_path, monkeypatch, capsys
):
    source = make_sqlite(
        tmp_path / "unknown.db",
        [
            "CREATE TABLE data_quality (metric_name TEXT, value TEXT, timestamp TEXT)",
            "INSERT INTO data_quality VALUES ('cpu', '0.5', '2026-01-01')",
            "INSERT INTO data_quality VALUES ('café ✓', NULL, '2026-01-02')",
            """
            CREATE TABLE signal_validation_log (
                signal_id TEXT PRIMARY KEY,
                timestamp TEXT,
                symbol TEXT,
                tv_validated INTEGER DEFAULT 0,
                divergence_pct REAL
            )
            """,
            "INSERT INTO signal_validation_log (signal_id, timestamp, symbol, tv_validated, divergence_pct) "
            "VALUES ('sig-1', '2026-01-01T00:00:00', 'BTCUSDT', 1, 0.25)",
            """
            CREATE TABLE parent_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                label TEXT UNIQUE NOT NULL
            )
            """,
            "INSERT INTO parent_log (label) VALUES ('parent-1')",
            "INSERT INTO parent_log (label) VALUES ('parent-2')",
            """
            CREATE TABLE child_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                parent_id INTEGER NOT NULL REFERENCES parent_log(id) ON DELETE CASCADE,
                note TEXT
            )
            """,
            "INSERT INTO child_log (parent_id, note) VALUES (1, 'child-1')",
            "INSERT INTO child_log (parent_id, note) VALUES (2, 'child-2')",
            "CREATE TABLE custom_interval (id INTEGER PRIMARY KEY, duration INTERVAL, payload BLOB)",
            "INSERT INTO custom_interval (id, duration, payload) VALUES (1, '1 day 02:03:04', X'0001FF')",
            "INSERT INTO custom_interval (id, duration, payload) VALUES (2, '2 hours', NULL)",
        ],
    )
    report = _run_json(monkeypatch, capsys, temp_pg_url, "postgresql", source)
    tables = {t["name"]: t for t in report["tables"]}
    assert {
        "data_quality",
        "signal_validation_log",
        "parent_log",
        "child_log",
        "custom_interval",
    } <= set(tables)
    assert all(t["action"] == "create" for t in tables.values())
    assert all(t["verification"]["ok"] for t in tables.values())
    assert sorted(
        pg_query(temp_pg_url, "SELECT metric_name, value FROM data_quality"),
        key=lambda row: row[0],
    ) == sorted(
        [("cpu", "0.5"), ("café ✓", None)],
        key=lambda row: row[0],
    )
    assert pg_query(
        temp_pg_url,
        "SELECT signal_id, tv_validated, divergence_pct FROM signal_validation_log",
    ) == [("sig-1", 1, 0.25)]
    assert pg_query(temp_pg_url, "SELECT COUNT(*) FROM parent_log")[0][0] == 2
    assert pg_query(temp_pg_url, "SELECT COUNT(*) FROM child_log")[0][0] == 2
    # Text primary key preserved for unknown table.
    pk_cols = pg_query(
        temp_pg_url,
        "SELECT a.attname FROM pg_index i JOIN pg_attribute a "
        "ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey) "
        "WHERE i.indrelid = 'signal_validation_log'::regclass AND i.indisprimary",
    )
    assert pk_cols == [("signal_id",)]
    # Source UNIQUE index translated.
    idx_rows = pg_query(
        temp_pg_url,
        "SELECT indexname FROM pg_indexes WHERE tablename = 'parent_log'",
    )
    assert any(name.startswith("uq_parent_log") for (name,) in idx_rows)
    # Source FK translated and validated.
    fk_rows = pg_query(
        temp_pg_url,
        "SELECT conname, confrelid::regclass::text FROM pg_constraint c "
        "JOIN pg_class t ON t.oid = c.conrelid "
        "WHERE t.relname = 'child_log' AND c.contype = 'f'",
    )
    assert len(fk_rows) == 1 and fk_rows[0][1] == "parent_log"
    # INTERVAL-declared source column becomes TEXT and preserves its string.
    assert pg_query(
        temp_pg_url,
        "SELECT data_type FROM information_schema.columns "
        "WHERE table_name='custom_interval' AND column_name='duration'",
    ) == [("text",)]
    assert pg_query(temp_pg_url, "SELECT duration FROM custom_interval WHERE id = 1") == [
        ("1 day 02:03:04",)
    ]
    payload = pg_query(temp_pg_url, "SELECT payload FROM custom_interval WHERE id = 1")[0][0]
    assert bytes(payload) == b"\x00\x01\xff"


def test_incompatible_existing_destination_column_fails_closed(
    temp_pg_url, tmp_path, monkeypatch, capsys
):
    source = _alerts_and_metrics_source(tmp_path / "source.db")
    pg_execute(
        temp_pg_url,
        "CREATE TABLE metrics ("
        "id SERIAL PRIMARY KEY, name VARCHAR(255) NOT NULL, value INTEGER, "
        "timestamp TIMESTAMPTZ NOT NULL, metric_type VARCHAR(100), "
        "severity VARCHAR(50), metadata TEXT)",
    )
    code, captured = _run_cli(monkeypatch, capsys, temp_pg_url, "postgresql", source)
    assert code == mc.EXIT_SCHEMA
    assert "Incompatible existing destination column metrics.value" in captured.err
    assert "refusing" in captured.err
    # Planning fails before any write: no rows, no other tables, no ledger.
    assert pg_query(temp_pg_url, "SELECT COUNT(*) FROM metrics")[0][0] == 0
    assert not table_exists(temp_pg_url, "alerts")
    assert not table_exists(temp_pg_url, mc.LEDGER_TABLE)


def test_existing_destination_type_adaptations_pk_addition_and_resume(
    temp_pg_url, tmp_path, monkeypatch, capsys
):
    source = make_sqlite(
        tmp_path / "adapt.db",
        [
            """
            CREATE TABLE alerts (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT,
                severity TEXT,
                category TEXT,
                timestamp DATETIME NOT NULL,
                acknowledged BOOLEAN DEFAULT FALSE,
                acknowledged_by TEXT,
                acknowledged_at DATETIME,
                escalation_level INTEGER DEFAULT 0,
                resolved BOOLEAN DEFAULT FALSE,
                metadata TEXT
            )
            """,
            "INSERT INTO alerts (id, title, description, severity, category, timestamp, acknowledged, resolved, metadata) "
            "VALUES ('alert-1', 'first', 'desc', 'warn', 'cat', '2026-01-01 00:00:00', 1, 0, '{\"b\": 2, \"a\": 1}')",
            "INSERT INTO alerts (id, title, description, severity, category, timestamp, acknowledged, resolved, metadata) "
            "VALUES ('alert-2', 'second', 'desc2', 'info', 'cat', '2026-01-02 00:00:00', 0, 0, NULL)",
            "CREATE TABLE durations (label TEXT, duration INTERVAL)",
            "INSERT INTO durations VALUES ('one', '1 day 02:03:04')",
            "INSERT INTO durations VALUES ('two', '2 hours')",
            """
            CREATE TABLE trade_performance (
                id INTEGER PRIMARY KEY,
                position_id INTEGER,
                win_loss INTEGER,
                pnl_percent REAL,
                confidence_at_entry REAL,
                signal_strength REAL,
                timestamp TEXT
            )
            """,
            "INSERT INTO trade_performance VALUES (1, 10, 1, 5.5, 0.7, 0.8, '2026-01-03 12:00:00')",
            "CREATE TABLE custom_items (id INTEGER PRIMARY KEY, label TEXT)",
            "INSERT INTO custom_items VALUES (1, 'a')",
            "INSERT INTO custom_items VALUES (2, 'b')",
        ],
    )
    # Existing alerts table with adapted types: TIMESTAMP, INTEGER booleans,
    # JSONB metadata, plus an extra legacy column with a default and one
    # already-migrated identical row (no ledger yet -> resume path).
    pg_execute(
        temp_pg_url,
        """
        CREATE TABLE alerts (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            description TEXT,
            severity TEXT,
            category TEXT,
            timestamp TIMESTAMP WITHOUT TIME ZONE,
            acknowledged INTEGER DEFAULT 0,
            acknowledged_by TEXT,
            acknowledged_at TIMESTAMP WITHOUT TIME ZONE,
            escalation_level INTEGER DEFAULT 0,
            resolved INTEGER DEFAULT 0,
            resolved_by TEXT,
            resolved_at TIMESTAMP WITHOUT TIME ZONE,
            metadata JSONB,
            legacy_note TEXT NOT NULL DEFAULT 'legacy'
        )
        """,
    )
    pg_execute(
        temp_pg_url,
        "INSERT INTO alerts (id, title, description, severity, category, timestamp, acknowledged, "
        "escalation_level, resolved, metadata) VALUES "
        "('alert-1', 'first', 'desc', 'warn', 'cat', TIMESTAMP '2026-01-01 00:00:00', 1, 0, 0, "
        "'{\"a\": 1, \"b\": 2}'::jsonb)",
    )
    pg_execute(temp_pg_url, "CREATE TABLE durations (label TEXT, duration INTERVAL)")
    pg_execute(
        temp_pg_url,
        "CREATE TABLE trade_performance ("
        "id INTEGER PRIMARY KEY, position_id INTEGER, win_loss BOOLEAN, "
        "pnl_percent DOUBLE PRECISION, confidence_at_entry DOUBLE PRECISION, "
        "signal_strength DOUBLE PRECISION, timestamp TIMESTAMP WITHOUT TIME ZONE, "
        "note TEXT NOT NULL DEFAULT 'legacy')",
    )
    pg_execute(temp_pg_url, "CREATE TABLE custom_items (id INTEGER NOT NULL, label TEXT)")

    report = _run_json(
        monkeypatch, capsys, temp_pg_url, "postgresql", source, "--batch-size", "1"
    )
    assert report["state_before"] == "resume"
    assert report["state_after"] == "already_migrated"
    tables = {t["name"]: t for t in report["tables"]}
    assert tables["alerts"]["destination_before_count"] == 1
    assert tables["alerts"]["inserted"] == 1
    assert tables["alerts"]["already_present"] == 1
    assert tables["durations"]["inserted"] == 2
    assert tables["trade_performance"]["inserted"] == 1
    assert tables["custom_items"]["inserted"] == 2
    for table in report["tables"]:
        assert table["verification"]["ok"] is True, table["verification"]
        assert table["verification"]["digest_match"] is True

    alerts = pg_query(
        temp_pg_url,
        "SELECT id, acknowledged, resolved, metadata, legacy_note FROM alerts ORDER BY id",
    )
    assert alerts[0][0] == "alert-1" and alerts[0][1] == 1 and alerts[0][2] == 0
    assert alerts[0][3] == {"a": 1, "b": 2}
    assert alerts[0][4] == "legacy"
    assert alerts[1][0] == "alert-2" and alerts[1][4] == "legacy"
    durations = pg_query(temp_pg_url, "SELECT label, duration FROM durations ORDER BY label")
    assert durations == [
        ("one", timedelta(days=1, seconds=7384)),
        ("two", timedelta(hours=2)),
    ]
    trade = pg_query(temp_pg_url, "SELECT win_loss, note FROM trade_performance")
    assert trade == [(True, "legacy")]
    pk_custom = pg_query(
        temp_pg_url,
        "SELECT a.attname FROM pg_index i JOIN pg_attribute a "
        "ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey) "
        "WHERE i.indrelid = 'custom_items'::regclass AND i.indisprimary",
    )
    assert pk_custom == [("id",)]


# ---------------------------------------------------------------------------
# Interruption, failed batch, invalid data, verification failures, retries
# ---------------------------------------------------------------------------
def test_interrupted_migration_commits_only_completed_batches_and_resumes(
    temp_pg_url, tmp_path, monkeypatch, capsys
):
    source = make_metrics_source(tmp_path / "interrupt.db", rows=6)
    original_stream = mc._stream_source_rows

    def interrupting_stream(source_db, table, batch_size):
        yielded = 0
        for item in original_stream(source_db, table, batch_size):
            if yielded >= 3:
                raise KeyboardInterrupt()
            yielded += 1
            yield item

    monkeypatch.setattr(mc, "_stream_source_rows", interrupting_stream)
    code, captured = _run_cli(
        monkeypatch, capsys, temp_pg_url, "postgresql", source, "--batch-size", "2"
    )
    assert code == mc.EXIT_INTERRUPTED
    assert "interrupted" in captured.err.lower()
    assert pg_query(temp_pg_url, "SELECT COUNT(*) FROM metrics")[0][0] == 2
    assert pg_query(
        temp_pg_url, "SELECT COUNT(*) FROM _finsight_migration_ledger WHERE table_name='metrics'"
    )[0][0] == 2

    monkeypatch.setattr(mc, "_stream_source_rows", original_stream)
    report = _run_json(
        monkeypatch, capsys, temp_pg_url, "postgresql", source, "--batch-size", "2"
    )
    assert report["state_before"] == "resume"
    assert report["totals"]["inserted"] == 4
    assert report["totals"]["already_present"] == 2
    assert report["totals"]["source_rows"] == 6
    assert report["verification"]["ok"] is True
    assert pg_query(temp_pg_url, "SELECT COUNT(*) FROM metrics")[0][0] == 6
    assert pg_query(temp_pg_url, "SELECT COUNT(DISTINCT id) FROM metrics")[0][0] == 6


def test_failed_batch_rolls_back_atomically_and_retry_completes(
    temp_pg_url, tmp_path, monkeypatch, capsys
):
    source = make_metrics_source(tmp_path / "batch.db", rows=7)
    first = _run_json(monkeypatch, capsys, temp_pg_url, "postgresql", source, "--batch-size", "2")
    assert first["totals"]["inserted"] == 7

    # Simulate a partially migrated database whose tail was never copied.
    pg_execute(temp_pg_url, "DELETE FROM metrics WHERE id IN (5, 6, 7)")
    pg_execute(
        temp_pg_url,
        "DELETE FROM _finsight_migration_ledger WHERE table_name = 'metrics' "
        "AND row_key IN ('pk:[5]', 'pk:[6]', 'pk:[7]')",
    )
    # make_metrics_source numbers names from 0, so id 5 has name 'm4' and id 6
    # has name 'm5'.  Reject the SECOND row of the (5, 6) batch ('m5') after the
    # first row ('m4', id 5) has already been inserted inside the transaction;
    # rollback must remove that partial insertion as well.
    pg_execute(
        temp_pg_url,
        """
        CREATE OR REPLACE FUNCTION reject_m5() RETURNS trigger AS $$
        BEGIN
            IF NEW.name = 'm5' THEN
                RAISE EXCEPTION 'injected batch failure for id 6 (m5)';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """,
    )
    pg_execute(
        temp_pg_url,
        "CREATE TRIGGER trg_reject_m5 BEFORE INSERT ON metrics "
        "FOR EACH ROW EXECUTE FUNCTION reject_m5()",
    )
    code, captured = _run_cli(
        monkeypatch, capsys, temp_pg_url, "postgresql", source, "--batch-size", "2"
    )
    assert code == mc.EXIT_BATCH
    assert "Batch" in captured.err and "rolled back" in captured.err
    # Batch containing ids 5 and 6 failed atomically; neither row nor ledger entry exists.
    assert [r[0] for r in pg_query(temp_pg_url, "SELECT id FROM metrics ORDER BY id")] == [1, 2, 3, 4]
    assert pg_query(
        temp_pg_url, "SELECT COUNT(*) FROM _finsight_migration_ledger WHERE table_name='metrics'"
    )[0][0] == 4

    pg_execute(temp_pg_url, "DROP TRIGGER trg_reject_m5 ON metrics")
    pg_execute(temp_pg_url, "DROP FUNCTION reject_m5()")
    report = _run_json(
        monkeypatch, capsys, temp_pg_url, "postgresql", source, "--batch-size", "2"
    )
    assert report["state_before"] == "resume"
    assert report["totals"]["inserted"] == 3
    assert report["totals"]["already_present"] == 4
    assert report["verification"]["ok"] is True
    assert [r[0] for r in pg_query(temp_pg_url, "SELECT id FROM metrics ORDER BY id")] == list(
        range(1, 8)
    )
    assert pg_query(
        temp_pg_url, "SELECT COUNT(*) FROM _finsight_migration_ledger WHERE table_name='metrics'"
    )[0][0] == 7


def test_adversarial_bad_source_value_fails_batch_closed(temp_pg_url, tmp_path, monkeypatch, capsys):
    source = make_sqlite(
        tmp_path / "bad_data.db",
        [
            """
            CREATE TABLE metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                value TEXT,
                timestamp DATETIME NOT NULL,
                metric_type TEXT,
                severity TEXT DEFAULT 'normal',
                metadata TEXT
            )
            """,
            "INSERT INTO metrics (name, timestamp) VALUES ('m0', '2026-01-01 00:00:00')",
            "INSERT INTO metrics (name, timestamp) VALUES ('m1', '2026-01-01 00:00:01')",
            "INSERT INTO metrics (name, timestamp) VALUES ('m2', 'not-a-timestamp')",
            "INSERT INTO metrics (name, timestamp) VALUES ('m3', '2026-01-01 00:00:03')",
        ],
    )
    code, captured = _run_cli(
        monkeypatch, capsys, temp_pg_url, "postgresql", source, "--batch-size", "2"
    )
    assert code == mc.EXIT_DATA
    assert "Cannot parse timestamp" in captured.err
    # First valid batch is committed; the second (containing the invalid row)
    # is not written at all.
    assert pg_query(temp_pg_url, "SELECT COUNT(*) FROM metrics")[0][0] == 2
    assert pg_query(
        temp_pg_url, "SELECT COUNT(*) FROM _finsight_migration_ledger WHERE table_name='metrics'"
    )[0][0] == 2


@pytest.mark.parametrize(
    "tamper_sql, expected_fragment",
    [
        ("DELETE FROM metrics WHERE id = 2", "missing=1"),
        ("UPDATE metrics SET name = 'tampered' WHERE id = 2", "mismatched=1"),
        (
            "INSERT INTO metrics (id, name, value, timestamp, metric_type) "
            "VALUES (999, 'extra', '1', NOW(), 'test')",
            "extra=1",
        ),
    ],
)
def test_downstream_tampering_and_count_mismatch_fail_verification(
    temp_pg_url, tmp_path, monkeypatch, capsys, tamper_sql, expected_fragment
):
    source = make_metrics_source(tmp_path / "verify.db", rows=4)
    original_verify = mc.verify_migration

    def tampering_verify(conn, source_db, plans, batch_size=1000):
        tamper_conn = psycopg2.connect(temp_pg_url)
        try:
            with tamper_conn:
                tamper_conn.cursor().execute(tamper_sql)
        finally:
            tamper_conn.close()
        return original_verify(conn, source_db, plans, batch_size)

    monkeypatch.setattr(mc, "verify_migration", tampering_verify)
    code, captured = _run_cli(
        monkeypatch, capsys, temp_pg_url, "postgresql", source, "--batch-size", "2"
    )
    assert code == mc.EXIT_VERIFY
    assert "Verification failed" in captured.err
    assert expected_fragment in captured.err


def test_duplicate_destination_ids_fail_verification(temp_pg_url, tmp_path, monkeypatch, capsys):
    source = make_sqlite(
        tmp_path / "dup_dest.db",
        [
            "CREATE TABLE items (id INTEGER PRIMARY KEY, label TEXT)",
            "INSERT INTO items VALUES (1, 'one')",
            "INSERT INTO items VALUES (2, 'two')",
        ],
    )
    # Existing destination uses a different, wider primary key.  Migration must
    # not silently drop/alter it, and verification must detect duplicate ids.
    pg_execute(
        temp_pg_url,
        "CREATE TABLE items (id INTEGER NOT NULL, label TEXT, PRIMARY KEY (id, label))",
    )
    original_verify = mc.verify_migration

    def duplicate_injecting_verify(conn, source_db, plans, batch_size=1000):
        dup_conn = psycopg2.connect(temp_pg_url)
        try:
            with dup_conn:
                dup_conn.cursor().execute(
                    "INSERT INTO items (id, label) VALUES (1, 'duplicate-label')"
                )
        finally:
            dup_conn.close()
        return original_verify(conn, source_db, plans, batch_size)

    monkeypatch.setattr(mc, "verify_migration", duplicate_injecting_verify)
    code, captured = _run_cli(monkeypatch, capsys, temp_pg_url, "postgresql", source)
    assert code == mc.EXIT_VERIFY
    assert "duplicates=1" in captured.err


def test_changed_source_row_after_migration_fails_closed_without_overwrite(
    temp_pg_url, tmp_path, monkeypatch, capsys
):
    source = make_metrics_source(tmp_path / "changed.db", rows=3)
    first = _run_json(monkeypatch, capsys, temp_pg_url, "postgresql", source)
    assert first["verification"]["ok"] is True
    assert pg_query(temp_pg_url, "SELECT name FROM metrics WHERE id = 1") == [("m0",)]

    conn = sqlite3.connect(source)
    try:
        conn.execute("UPDATE metrics SET name = 'changed-after-migration' WHERE id = 1")
        conn.commit()
    finally:
        conn.close()

    code, captured = _run_cli(monkeypatch, capsys, temp_pg_url, "postgresql", source)
    assert code == mc.EXIT_DATA
    assert "Migration ledger conflict" in captured.err
    assert "refusing to overwrite" in captured.err
    # Neither the destination row nor its ledger entry was overwritten.
    assert pg_query(temp_pg_url, "SELECT name FROM metrics WHERE id = 1") == [("m0",)]
    assert pg_query(temp_pg_url, "SELECT COUNT(*) FROM metrics")[0][0] == 3


def test_retry_is_idempotent_and_reports_already_migrated(
    temp_pg_url, tmp_path, monkeypatch, capsys
):
    source = _alerts_and_metrics_source(tmp_path / "idempotent.db")
    # Add an unknown table with no primary key to exercise rowid ledger keys.
    conn = sqlite3.connect(source)
    try:
        conn.execute("CREATE TABLE data_quality (metric_name TEXT, value TEXT, timestamp TEXT)")
        conn.execute("INSERT INTO data_quality VALUES ('cpu', '0.5', '2026-01-01')")
        conn.execute("INSERT INTO data_quality VALUES ('mem', '0.7', '2026-01-02')")
        conn.commit()
    finally:
        conn.close()

    first = _run_json(monkeypatch, capsys, temp_pg_url, "postgresql", source, "--batch-size", "2")
    assert first["state_before"] == "fresh"
    assert first["totals"]["inserted"] == 6
    counts_first = {
        name: pg_query(temp_pg_url, f"SELECT COUNT(*) FROM {name}")[0][0]
        for name in ("alerts", "metrics", "data_quality")
    }
    ledger_first = pg_query(temp_pg_url, "SELECT COUNT(*) FROM _finsight_migration_ledger")[0][0]

    second = _run_json(monkeypatch, capsys, temp_pg_url, "postgresql", source, "--batch-size", "2")
    assert second["state_before"] == "already_migrated"
    assert second["state_after"] == "already_migrated"
    assert second["totals"]["inserted"] == 0
    assert second["totals"]["already_present"] == 6
    assert second["verification"]["ok"] is True
    for table in second["tables"]:
        assert table["inserted"] == 0
        assert table["already_present"] == table["source_count"]
        assert table["verification"]["ok"] is True
    counts_second = {
        name: pg_query(temp_pg_url, f"SELECT COUNT(*) FROM {name}")[0][0]
        for name in ("alerts", "metrics", "data_quality")
    }
    assert counts_second == counts_first
    assert pg_query(temp_pg_url, "SELECT COUNT(*) FROM _finsight_migration_ledger")[0][0] == ledger_first


# ---------------------------------------------------------------------------
# TimescaleDB refusal on plain PostgreSQL (genuine TimescaleDB tests live in
# test_migration_timescale_integration.py and run on the CI service image)
# ---------------------------------------------------------------------------
def test_timescaledb_mode_refuses_plain_postgresql(temp_pg_url, tmp_path, monkeypatch, capsys):
    available = pg_query(
        temp_pg_url, "SELECT 1 FROM pg_available_extensions WHERE name = 'timescaledb'"
    )
    if available:
        pytest.skip("Server provides TimescaleDB; genuine integration test covers this path")
    source = make_metrics_source(tmp_path / "plain_pg.db", rows=2)
    code, captured = _run_cli(
        monkeypatch, capsys, temp_pg_url, "timescaledb", source, "--dry-run"
    )
    assert code == mc.EXIT_TIMESCALE
    assert "TimescaleDB extension is not installed or available" in captured.err
    assert all_tables(temp_pg_url) == set()
    code, captured = _run_cli(monkeypatch, capsys, temp_pg_url, "timescaledb", source)
    assert code == mc.EXIT_TIMESCALE
    assert all_tables(temp_pg_url) == set()
