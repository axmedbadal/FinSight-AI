# Performance Benchmark Report

**Date:** 2026-12-11
**Script:** `scripts/benchmark.py` (re-run to reproduce)
**Status:** measured, not estimated. Every number below comes from the machine
described here.

---

## 1. Environment

| Property | Value |
|:--|:--|
| OS | Windows 10 (10.0.19045-SP0) |
| CPU | Intel64 Family 6 Model 78 Stepping 3 (GenuineIntel) |
| Python | 3.10.7 |
| NumPy | 1.26.4 |
| pandas | 2.0.3 |
| Torch | 2.2.2 (installed locally) |
| Process RSS after import | 66.9 MB |

This is a laptop-class CPU, not a server. Absolute numbers will differ on other
hardware; the **relative** improvements are the useful signal.

---

## 2. Results

Command:

```bash
python scripts/benchmark.py --json performance_report.json
```

All timings are wall-clock milliseconds.

| Benchmark | Runs | Mean | Median | Min | Max |
|:--|:--:|--:|--:|--:|--:|
| Feature engineering, 1 000 rows | 5 | 125.8 | 125.0 | 111.1 | 135.2 |
| Backtest (SMA 10/30), 1 000 rows | 3 | 357.5 | 345.1 | 342.0 | 385.5 |
| Risk check (1 signal, portfolio) | 20 | 0.005 | 0.004 | 0.004 | 0.018 |
| Council evaluate, 120 rows | 5 | 74.4 | 75.4 | 66.4 | 84.6 |
| SQLite, 200 inserts + fetch | 1 | 489.1 | — | — | — |
| API `/api/monitoring/system-health` | 20 | 83.1 | 79.3 | 68.5 | 110.6 |
| `import main` (cold subprocess) | 1 | **10 281.7** | — | — | — |

Interpretation:

- **Feature engineering** is about 126 ms per 1 000 candles, dominated by pandas
  rolling windows. That is comfortably inside a 5-minute monitoring loop.
- **Backtest** is under 0.4 s for 1 000 bars including costs and metrics. Useful
  for interactive iteration; not a tick-level engine.
- **Risk check** is effectively free at ~5 µs per signal because it is pure
  arithmetic over already-computed values.
- **Council** is ~74 ms for the full 15-agent evaluation on 120 rows. It is the
  largest per-signal cost after feature engineering but still well within
  budget.
- **SQLite** writes 200 rows and reads them back in ~0.49 s on Windows with WAL,
  which includes connection setup and per-statement overhead.
- **API** health endpoint responds in ~83 ms, dominated by SQLite queries rather
  than Python.

---

## 3. Startup improvement (the headline)

Lazy imports were introduced in three places:

1. `backtester.py` — Matplotlib imported only when charts are generated.
2. `main.py` — `ml_trainer` imported inside the orchestrator, not at module load.
3. `signal_generator.py` — `ModelCalibrator` imported only when a calibration
   artefact is loaded.

Measured `import main` on this machine:

| Before | After |
|--:|--:|
| 26.5 s | **~9.6–10.3 s** |

That is roughly a **16 s (≈60%) reduction** in cold CLI startup. The remaining
~10 s is dominated by `signal_generator` importing pandas, scikit-learn and
ccxt, plus torch still being loaded indirectly. `python -X importtime` shows
torch at ~5 s cumulative even after the lazy change, because `transformers`
(or a transitive import path) still pulls it in during `signal_generator`
import. Further gains would require moving those imports behind call sites.

> The exact figure fluctuates with OS file cache. Both runs above are from the
> same machine and the same command (`python -c "import main"`).

---

## 4. Test-suite performance

The slowest single test was the heterogeneous-ensemble walk-forward test. It was
bounded (3 walk-forward rounds, hidden dim 16, 5 epochs, 120 samples) while
still exercising the stacking/walk-forward path.

| File | Before | After |
|:--|--:|--:|
| `tests/unit/test_phase2_infrastructure.py` | ~104 s | ~57 s |

A full local run of the suite (excluding the three CLI smoke files) completes
in about **1 min 45 s**. See `SYSTEM_VERIFICATION_REPORT.md` for the exact
pass/fail count of the final run.

---

## 5. What was **not** benchmarked

To keep this report honest, these are explicitly not measured:

- GPU training or inference.
- TimescaleDB throughput (no server on the benchmark machine; CI has one).
- Long-running memory stability or leak testing.
- Dashboard browser rendering (no headless-browser harness in this pass).
- Network latency to Binance/Yahoo/NewsAPI (network-dependent, excluded by
  design so the benchmark is reproducible offline).
- Docker image size/build time (CI builds the image, but build duration is not
  captured as a benchmark; Docker CLI is unavailable on the local machine).

---

## 6. Reproducing

```bash
python scripts/benchmark.py                 # human-readable + JSON
python scripts/benchmark.py --json out.json  # also write JSON
python scripts/benchmark.py --skip-backtest  # faster, skips the backtest
```

The script uses synthetic OHLCV with a fixed seed and makes no network calls.
Results are only comparable on similar hardware.

---

## 7. Performance backlog

1. **Move ccxt/sklearn imports** in `signal_generator` behind their call sites;
   expect several more seconds off startup.
2. **Batch SQLite inserts** using `executemany` for metric writes; the current
   per-row path is the main persistence cost.
3. **Cache feature frames** keyed by `(symbol, timeframe, last_candle_ts)` to
   avoid recomputing indicators on every council call.
4. **Profile the API** under concurrent load; the current 83 ms is single
   request on an idle process.
5. **Measure TimescaleDB** write throughput in CI with the service container.
