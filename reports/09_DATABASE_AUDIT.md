# 09 — Database Audit

**Date:** 2026-12-13
**Status:** **PASS** (SQLite verified end-to-end; TimescaleDB path not runtime-tested locally)

---

## 1. Backends

`db_layer.py` selects SQLite or TimescaleDB/PostgreSQL from `DB_BACKEND`,
`DATABASE_URL`, `.env`, then `config.json`. Empty `DATABASE_URL` with a
TimescaleDB request falls back to SQLite (regression test
`tests/unit/test_db_layer_config.py`).

## 2. Fixes applied in this pass

### DB-F1 — Shared SQLite connection rejected cross-thread use (High, fixed)
`get_sync_connection` returns a **process-wide cached** connection, but created
it with the default `check_same_thread=True`. Dashboard routes, the writer
queue and background monitors run on different threads, producing:

```
SQLite objects created in a thread can only be used in that same thread.
```

The connection is now opened with `check_same_thread=False` (WAL + timeout
already enabled). `signal_replay_validator`'s own connection was fixed the same
way.

### DB-F2 — Writer queue closed the shared connection (High, fixed)
`DatabaseWriterQueue._worker` did `conn.close()` on the cached connection after
each write, breaking every other holder and surfacing as
`DatabaseWriterQueue worker DB Error: database is locked`. The close was
removed; the shared connection is committed, not closed.

### DB-F3 — Portfolio-risk query referenced a non-existent column (High, fixed)
`component_integrations` used `COALESCE(realized_pnl, pnl, 0)`. SQLite validates
every referenced column, so on a schema with only `realized_pnl` the whole query
failed with `no such column: pnl`, and portfolio risk was never computed. The
query now tries `realized_pnl` and falls back to `pnl`, with a rollback between
attempts.

### DB-F4 — `alerts` schema was incomplete / not migrated (High, fixed)
Fresh databases got an `alerts` table missing `acknowledged`,
`acknowledged_by`, `acknowledged_at`, `escalation_level`, `resolved` and
`metadata`; older databases could not be altered by `CREATE TABLE IF NOT
EXISTS`. The DDL is now complete **and** an idempotent
`PRAGMA table_info` → `ALTER TABLE ADD COLUMN` migration runs at startup.

### DB-F5 — Missing monitoring tables (Medium, fixed)
Added `model_performance` and `risk_metrics` tables queried by the dashboard.

### DB-F6 — `metrics.timestamp` type (already fixed, regression-guarded)
Declared `DATETIME` so the PostgreSQL translation is `TIMESTAMP`, not `TEXT`
(which caused `operator does not exist: text > timestamp`). Guarded by
`tests/unit/test_monitoring_schema.py`.

## 3. Backup and restore — tested

`error_handling/recovery/data_recovery.py::DataBackupManager` writes a pickle
payload plus a JSON registry, records an MD5 checksum, and validates it on
restore.

New end-to-end tests (`tests/unit/test_backup_restore.py`, **5 passed**):

| Test | Result |
|:--|:--:|
| dict round-trip preserves payload | PASS |
| DataFrame round-trip preserves shape/values | PASS |
| unknown backup id → `None` | PASS |
| corrupted file (checksum mismatch) → restore refused | PASS |
| deleted backup file → `None` | PASS |

## 4. Schema verification

- `test_schema_includes_model_and_risk_tables` — PASS
- `test_alerts_schema_has_acknowledgement_columns` — PASS
- `test_ensure_schema_creates_complete_alerts_table` (fresh DB) — PASS
- `test_metrics_timestamp_is_declared_as_datetime` — PASS
- `test_postgres_ddl_translates_datetime_to_timestamp` — PASS

## 5. Not tested / limits

- **TimescaleDB runtime**: the PostgreSQL DDL translation is unit-tested and CI
  runs the suite against a PostgreSQL service, but this local machine has no
  PostgreSQL server. Status: **NOT TESTED locally** (CI-covered).
- Concurrent multi-process writers against one SQLite file are supported only
  via WAL/timeout; not load-tested.
- Backup retention/cleanup logic was not exercised beyond creation.

## 6. Conclusion

**PASS.** The runtime connection/shared-state bugs are fixed, the schema is
self-healing, and backup→restore is proven by tests including corruption
rejection.
