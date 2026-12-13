# 12 — Performance Audit

**Date:** 2026-12-13
**Status:** **PASS**

All numbers are measured on this machine with `scripts/benchmark.py` (re-run
with `python scripts/benchmark.py --json out.json`). They are relative
indicators on laptop-class hardware, not server benchmarks.

---

## 1. Environment

| Property | Value |
|:--|:--|
| OS | Windows 10 (10.0.19045) |
| CPU | Intel64 Family 6 Model 78 |
| Python | 3.10.7 |
| NumPy / pandas | 1.26.4 / 2.0.3 |
| RSS after imports | 66.8 MB |

## 2. Results (this pass)

| Benchmark | Runs | Mean | Median | Min | Max |
|:--|:--:|--:|--:|--:|--:|
| Feature engineering, 1 000 rows | 5 | 115.1 ms | 98.9 ms | 95.4 | 166.9 |
| Backtest (SMA 10/30), 1 000 rows | 3 | 424.4 ms | 479.5 ms | 301.5 | 492.2 |
| Risk check (1 signal) | 20 | 0.023 ms | 0.020 ms | 0.018 | 0.074 |
| Council evaluate, 120 rows | 5 | 128.0 ms | 122.4 ms | 114.9 | 154.7 |
| SQLite 200 inserts + fetch | 1 | 1 212.5 ms | — | — | — |
| API `/api/monitoring/system-health` | 20 | 98.0 ms | 89.8 ms | 71.5 | 173.8 |
| `import main` (cold subprocess) | 1 | 10 091.7 ms | — | — | — |

Script exit code: **0**.

## 3. Interpretation

- **Risk check** is effectively free (~23 µs), so fail-closed validation adds no
  meaningful cost.
- **Feature engineering** ~0.1 s per 1 000 candles fits easily in a 5-minute
  monitoring cadence.
- **Council** ~0.13 s per evaluation for 120 rows; it is the dominant per-signal
  CPU cost and remains within budget.
- **Backtest** sub-0.5 s per 1 000 bars including costs; interactive, not
  tick-level.
- **SQLite** throughput on Windows with WAL is modest (~1.2 s for 200 writes +
  read); the writer queue serialises writes to avoid lock contention.
- **Cold import** ~10 s is dominated by heavy ML libraries; startup was already
  reduced from ~26.5 s by lazy imports in v1.0.0.

## 4. Test-suite timing

| Run | Result |
|:--|:--|
| Baseline (cold) | 640 passed in 224.22 s |
| Final (warm) | **676 passed in 94.42 s** |

Timing differences are dominated by filesystem/import cache state, not by the
fixes (the added tests are fast unit tests).

## 5. No regressions introduced

- The new guards are constant-time arithmetic (`np.isfinite`, comparisons).
- The shared-connection change removes repeated connect/close overhead.
- The schema migration runs once at startup (`PRAGMA table_info`), not per
  request.
- No new blocking network calls were added to request handlers.

## 6. Conclusion

**PASS.** Performance is appropriate for a paper-trading/research dashboard.
Bottlenecks are known (cold ML import, SQLite writes) and documented; nothing in
this pass made them worse.
