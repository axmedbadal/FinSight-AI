# Performance Report â€” v1.2.0

> **Status updated (2026-12-27):** This is the 2026-12-19 snapshot. Hardening commits `40df9f2`, `19e7570`, `b20d209` were pushed to `origin/v1.2.0-deps-ci-hardening`; draft PR #21 is open against `main` (`main` remains `3858115`); remote CI run `52031925650` completed **success** across all 11 jobs including Docker compose smoke. Release verdict remains **NOT READY FOR RELEASE**; see `V1_2_0_RELEASE_BLOCKER_REPORT.md` and `UPDATED_REMAINING_ISSUES.md`.

**Date:** 2026-12-19
**Branch:** `v1.2.0-engineering` (code commits `ec6c4a1..87a7829`; committed
locally, not pushed/released)
**Scope:** PERF-1 (batched monitoring metric writes); PERF-2 status.

---

## 1. PERF-1 â€” batched monitoring writes

### Change

- `DatabaseWriterQueue` now drains all immediately waiting items from its
  queue into one batch, groups consecutive writes sharing the same SQL into
  `cursor.executemany`, and commits once per drained batch under the existing
  file lock. Single items still use `cursor.execute`.
- `DatabaseWriterQueue.enqueue_many(query, params_list)` queues a batched
  parameter list; empty iterables are ignored.
- If a batch raises, the worker logs the error and retries each item
  individually so one malformed write does not drop unrelated writes.
  Queue `task_done` accounting was corrected for drained batches and sentinels.
- `DatabaseManager.insert_metrics(metrics)` builds parameter tuples once and
  enqueues a single many-item (falling back to individual enqueues if a legacy
  queue lacks `enqueue_many`).
- `monitoring_system/start_monitoring.py` builds sample monitoring metrics and
  calls `insert_metrics` once instead of individual row enqueues.

### Evidence

`tests/unit/test_monitoring_batch_writes.py` verifies:

- same-SQL burst grouped into one `executemany`, with different SQL and
  explicit many-items ordered correctly;
- single item uses `execute`;
- `insert_metrics` enqueues one many-item with correct JSON encoding/pass-through;
- legacy queue fallback enqueues each row;
- worker persists a 40-row batch plus single writes (42 rows total) in SQLite;
- batch failure falls back to per-item persistence.

Targeted monitoring subset (including batch writes, auth, schema, runtime
fixes, API endpoints): **55 passed** in prior verification. Full suite:
**870 passed, 8 warnings in 382.43 s (0:06:22)**.

### Measurement honesty

No quantitative speedup percentage or benchmark claim is made for v1.2.0 in
this report. The change is verified for correctness and write grouping by
tests; no controlled before/after timing benchmark was performed in this pass.

---

## 2. PERF-2 and other performance notes

- PERF-2 (`/api/monitoring/system-health` noisy 15.5% slower in one earlier
  20-sample benchmark) was not re-benchmarked in this pass and remains
  unverified/open.
- `tests/performance`/prior benchmark artifacts in `reports/` are historical
  v1.1.0 data and should not be presented as v1.2.0 measurements.
- Full-suite test duration is recorded in
  [`FINAL_VERIFICATION_REPORT.md`](FINAL_VERIFICATION_REPORT.md) as test-run
  metadata only (not a product performance benchmark).
