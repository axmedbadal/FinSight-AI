"""PERF-1 regression tests: batched monitoring database writes.

The monitoring writer queue used to commit every single metric row, which made
dashboards and monitoring loops slow on a growing ``metrics`` table. It now
drains queued writes and executes same-SQL bursts with one ``executemany`` and
one commit, with per-item retry fallback if the batch fails.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime

import pytest

import monitoring_system.monitoring_manager as mm
from monitoring_system.monitoring_manager import (
    DatabaseManager,
    DatabaseWriterQueue,
    MonitoringMetric,
)


class _RecordingCursor:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def execute(self, query, params=()):
        self.calls.append(("execute", query, params))

    def executemany(self, query, params_list):
        self.calls.append(("executemany", query, list(params_list)))


def _reset_singleton() -> None:
    inst = DatabaseWriterQueue._instance
    if inst is not None:
        try:
            inst.shutdown()
        except Exception:
            pass
    DatabaseWriterQueue._instance = None


@pytest.fixture
def clean_writer_queue():
    _reset_singleton()
    yield
    _reset_singleton()


def _insert_sql() -> str:
    return "INSERT INTO metrics (name, value, timestamp, metric_type) VALUES (?, ?, ?, ?)"


def test_execute_batch_groups_same_sql_and_uses_executemany():
    cursor = _RecordingCursor()
    insert = "INSERT INTO t VALUES (?)"
    delete = "DELETE FROM t WHERE x = 1"
    batch = [
        (insert, (1,)),
        (insert, (2,)),
        (insert, (3,)),
        (delete, ()),
        (delete, ()),
        ("INSERT INTO m VALUES (?, ?)", [(4, "a"), (5, "b")], "many"),
    ]

    DatabaseWriterQueue._execute_batch(object.__new__(DatabaseWriterQueue), cursor, batch)

    assert cursor.calls == [
        ("executemany", insert, [(1,), (2,), (3,)]),
        ("execute", delete, ()),
        ("executemany", "INSERT INTO m VALUES (?, ?)", [(4, "a"), (5, "b")]),
    ]


def test_execute_batch_single_item_uses_execute_not_executemany():
    cursor = _RecordingCursor()
    DatabaseWriterQueue._execute_batch(
        object.__new__(DatabaseWriterQueue),
        cursor,
        [("INSERT INTO t VALUES (?)", (1,))],
    )
    assert cursor.calls == [("execute", "INSERT INTO t VALUES (?)", (1,))]


def test_insert_metrics_enqueues_one_many_item():
    manager = DatabaseManager.__new__(DatabaseManager)
    recorded: list[tuple] = []

    class _FakeQueue:
        def enqueue(self, query, params=()):
            recorded.append(("one", query, params))

        def enqueue_many(self, query, params_list):
            recorded.append(("many", query, list(params_list)))

    manager.writer_queue = _FakeQueue()
    ts = datetime(2026, 1, 1, 12, 0, 0)
    metrics = [
        MonitoringMetric("cpu", 42.5, ts, "system"),
        MonitoringMetric("model", "ok", ts, "performance", metadata={"k": 1}),
    ]

    manager.insert_metrics(metrics)

    assert len(recorded) == 1
    kind, query, params_list = recorded[0]
    assert kind == "many"
    assert "INSERT INTO metrics" in query
    assert len(params_list) == 2
    assert params_list[0][0] == "cpu"
    assert params_list[0][1] == "42.5"  # numeric values are JSON encoded
    assert params_list[1][1] == "ok"  # strings pass through
    assert params_list[1][5] == '{"k": 1}'


def test_insert_metrics_falls_back_when_queue_has_no_batch_api():
    manager = DatabaseManager.__new__(DatabaseManager)
    recorded: list[tuple] = []

    class _LegacyQueue:
        def enqueue(self, query, params=()):
            recorded.append((query, params))

    manager.writer_queue = _LegacyQueue()
    ts = datetime(2026, 1, 1, 12, 0, 0)
    manager.insert_metrics(
        [
            MonitoringMetric("a", 1.0, ts, "system"),
            MonitoringMetric("b", 2.0, ts, "system"),
        ]
    )
    assert len(recorded) == 2


def test_worker_persists_batched_and_single_writes(tmp_path, monkeypatch, clean_writer_queue):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.execute(
        "CREATE TABLE metrics ("
        "name TEXT, value TEXT, timestamp TEXT, metric_type TEXT)"
    )
    conn.commit()
    monkeypatch.setattr(mm, "_db_get_sync_connection", lambda _path: conn)
    monkeypatch.setattr(mm, "get_backend_name", lambda: "sqlite")

    queue = DatabaseWriterQueue(str(tmp_path / "monitoring.db"))
    sql = _insert_sql()

    queue.enqueue_many(
        sql,
        [(f"batch_{i}", str(i), "2026-01-01", "system") for i in range(40)],
    )
    queue.enqueue(sql, ("single_1", "1", "2026-01-01", "system"))
    queue.enqueue(sql, ("single_2", "2", "2026-01-01", "system"))
    # enqueue_many with an empty iterable must not enqueue anything.
    queue.enqueue_many(sql, [])

    # Wait for the worker to finish the drained batch.
    done = threading.Event()

    def _wait() -> None:
        queue.queue.join()
        done.set()

    waiter = threading.Thread(target=_wait, daemon=True)
    waiter.start()
    assert done.wait(timeout=10), "writer queue did not drain in time"

    rows = conn.execute("SELECT name FROM metrics ORDER BY name").fetchall()
    names = {row[0] for row in rows}
    assert len(rows) == 42
    assert {"single_1", "single_2"} <= names
    assert {"batch_0", "batch_39"} <= names


def test_worker_batch_failure_falls_back_per_item(tmp_path, monkeypatch, clean_writer_queue):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.execute("CREATE TABLE ok (name TEXT)")
    conn.commit()
    monkeypatch.setattr(mm, "_db_get_sync_connection", lambda _path: conn)

    queue = DatabaseWriterQueue(str(tmp_path / "monitoring.db"))
    # Malformed statement: references a missing table.
    queue.enqueue("INSERT INTO missing_table VALUES (?)", ("bad",))
    queue.enqueue("INSERT INTO ok VALUES (?)", ("good",))

    done = threading.Event()
    threading.Thread(
        target=lambda: (queue.queue.join(), done.set()), daemon=True
    ).start()
    assert done.wait(timeout=10), "writer queue did not recover from bad batch"

    rows = conn.execute("SELECT name FROM ok").fetchall()
    assert rows == [("good",)]
