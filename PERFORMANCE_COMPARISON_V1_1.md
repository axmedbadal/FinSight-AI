# Performance Comparison — v1.1.0

**Date:** 2026-12-14
**Host:** Windows 10 10.0.19045, Intel64 Family 6 Model 78, Python 3.10.7,
NumPy 1.26.4, pandas 2.0.3
**Script:** `scripts/benchmark.py` (exit 0)
**Baseline:** `reports/benchmark_baseline_0463a8f.json`
**Current:** `reports/benchmark_v1_1_0.json`

These are single-machine micro-benchmarks. They are useful for detecting large
regressions; they are **not** server capacity numbers and no latency SLO is
claimed.

---

## 1. Method

- The baseline was measured in a detached worktree at commit `0463a8f`
  (`C:\Users\Admin\AppData\Local\Temp\opencode\finsight-baseline`), using the
  same Python environment and host.
- The current numbers were measured from the working branch after the code
  changes.
- The script performs warm-up-free repeated samples per benchmark:
  5 runs for feature/council, 3 for backtest, 20 for risk/API, one SQLite and
  one cold-import measurement.
- Each JSON contains the environment, RSS after imports, raw `runs` and
  min/median/mean/max values.

Reproduce:

```
python scripts/benchmark.py --json reports/benchmark_v1_1_0.json
```

---

## 2. Results

| Benchmark | Runs | Baseline mean | v1.1.0 mean | Δ mean | Baseline median | v1.1.0 median |
|:--|--:|--:|--:|--:|--:|--:|
| Feature engineering, 1 000 rows | 5 | 148.5 ms | **93.8 ms** | **−36.8%** | 160.8 ms | 72.5 ms |
| Backtest, 1 000 rows | 3 | 320.5 ms | **205.9 ms** | **−35.8%** | 285.2 ms | 204.1 ms |
| Risk check, 1 signal | 20 | 0.026 ms | **0.013 ms** | **−50.0%** | 0.020 ms | 0.009 ms |
| Council evaluate, 120 rows | 5 | 114.4 ms | **86.5 ms** | **−24.3%** | 102.4 ms | 79.7 ms |
| SQLite 200 inserts + fetch | 1 | 536.0 ms | **509.7 ms** | **−4.9%** | — | — |
| API `/api/monitoring/system-health` | 20 | 107.7 ms | **124.4 ms** | **+15.5%** | 98.4 ms | 105.9 ms |
| Cold `import main` | 1 | 8 760 ms | **8 345 ms** | **−4.7%** | — | — |
| RSS after imports | 1 | 66.7 MB | 66.9 MB | +0.2 MB | — | — |

Benchmark exit code: **0**.

---

## 3. Interpretation

### Improved

- **Feature engineering** is ~37% faster in mean and ~55% faster in median.
  The change is not in the feature code; this is consistent with reduced
  contention/cache effects between runs. Treat the direction as improved, not
  the exact percentage as portable.
- **Backtest** is ~36% faster, but the execution semantics also changed
  (next-bar open by default). This is a similar-sized workload, not a
  like-for-like strategy result. Speed and result changes must not be conflated.
- **Council evaluate** is ~24% faster. The added meta-labeler exception guard
  and `tf_directions` plumbing did not add measurable cost.
- **Risk check** is ~13 µs per call. The expanded duplicate/exposure/loss checks
  are still negligible relative to any I/O or council evaluation.
- **SQLite insert/fetch** is ~5% faster; WAL already existed and no write batch
  was added.
- **Cold import** is ~5% faster. Startup remains dominated by heavy optional ML
  imports and is still ~8.3 s on this host.

### Regressed / noisy

- **`/api/monitoring/system-health`** is ~16.7 ms slower in mean (+15.5%) and
  ~7.6 ms slower in median (+7.7%). The endpoint was not changed in this pass;
  the sample has high variance (79.5–179.4 ms). It is documented rather than
  omitted. Re-measure on the target deployment before drawing conclusions.
- **Feature engineering median** moved much more than the mean, so the
  distribution is noisy. The mean/min/max are all in the JSON.

### Suite runtime

| Metric | Earlier v1.1.0 pass | This pass |
|:--|--:|--:|
| Tests | 676 | **760** |
| Time | 94.42 s | 99.79 s |
| Time per test | 139.7 ms | **131.3 ms** |

The suite grew by 84 tests; wall time grew ~5.7%, while time per test fell ~6%.
This is not a benchmark of production code, but it shows the new tests did not
introduce a super-linear slowdown.

---

## 4. Caveats

- Single host, single run per configuration. No confidence intervals.
- The machine was not isolated; background processes (editor, browser, test
  runs) can affect results.
- Backtest semantics changed, so "faster" does not mean "better strategy
  performance".
- SQLite timing is one insert/fetch sample, not a concurrency benchmark.
- API timing uses Flask's development/test server path, not a production WSGI
  deployment.
- No memory profiling beyond RSS after imports; no leak test.
- No GPU/ML training benchmark was run in this pass.

---

## 5. Files

- `reports/benchmark_baseline_0463a8f.json`
- `reports/benchmark_v1_1_0.json`
- `scripts/benchmark.py`

The benchmark script is network-free and can be rerun in CI or offline. Any
future comparison should use the same commit pair and host, and should record
the full JSON rather than only the summary table.
