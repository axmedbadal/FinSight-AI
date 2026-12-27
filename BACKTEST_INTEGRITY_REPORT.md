# Backtest Integrity Report â€” v1.2.0

> **Status updated (2026-12-27):** This is the 2026-12-19 snapshot. Hardening commits `40df9f2`, `19e7570`, `b20d209` were pushed to `origin/v1.2.0-deps-ci-hardening`; draft PR #21 is open against `main` (`main` remains `3858115`); remote CI run `52031925650` completed **success** across all 11 jobs including Docker compose smoke. Release verdict remains **NOT READY FOR RELEASE**; see `V1_2_0_RELEASE_BLOCKER_REPORT.md` and `UPDATED_REMAINING_ISSUES.md`.

**Date:** 2026-12-19
**Branch:** `v1.2.0-engineering` (code commits `ec6c4a1..87a7829`; committed
locally, not pushed/released) (base `3858115`)
**Engine:** `backtester.py`
**Scope:** v1.1.0 execution-look-ahead fix retained, plus v1.2.0 CVaR,
execution-assumption metadata, buy-and-hold baseline, execution comparison and
comparability documentation (DOC-2).

---

## 1. Execution assumptions

- Default remains **next-bar-open** (`execution_delay_bars=1`): a signal
  computed from completed bar N is filled at bar N+1's open.
- Legacy same-bar-close fills require explicit `execution_delay_bars=0`.
- `PerformanceMetrics.execution_assumption` and serialized report JSON record
  `next_bar_open` or `same_bar_close_legacy`; `execution_delay_bars` is included
  in serialized result output.
- **Old same-bar-close results must not be compared directly with next-bar-open
  results** without stating the assumption. `Backtesting.md` and
  `compare_execution_assumptions` include this caveat.

---

## 2. New v1.2.0 additions

| Addition | Behavior |
|:--|:--|
| `cvar_95`, `cvar_99` on `PerformanceMetrics` | Mean per-bar return at or beyond the 5%/1% return quantile; empirical tail estimates |
| `metrics_to_dict(metrics)` | Converts `PerformanceMetrics` to a plain dict (empty for `None`) |
| `Backtester.buy_and_hold_baseline(data)` | Discount-free close-to-close passive reference (no fees/slippage/taxes); context only |
| `Backtester.compare_execution_assumptions(data, strategy)` | Runs legacy delay 0 and next-bar-open delay â‰¥1, returns both metric dicts, finite deltas, baseline and caveat |
| Report JSON | Includes `cvar_95`, `cvar_99`, `execution_assumption` |

No profitability claim is attached to the baseline or strategy output.

---

## 3. Verification evidence

- `tests/unit/test_backtest_integrity.py` â€” **10 passed** in targeted run
  (covers next-bar-open defaults, legacy opt-in, cost/drawdown arithmetic,
  finite equity curve, chronological walk-forward, and the new CVaR/baseline/
  execution-assumption tests).
- Additional metric checks in `tests/unit/test_paper_accounting.py`
  (`TestBacktestMetrics`) passed in the 27-test accounting/DB/E2E run.
- Full suite: **870 passed, 8 warnings in 382.43 s (0:06:22)**.

---

## 4. Limits

- Intraday path ordering when both stop and target are touched is not modelled;
  one OHLC path is assumed.
- Order-book depth, queue position, borrow costs and multi-asset portfolio
  backtests are not covered.
- Walk-forward windows are chronological, but parameter re-optimisation remains
  strategy-owned.
- Same-bar versus next-bar comparison is an engine assumption check, not an
  empirical profitability study.
- Historical data can contain gaps/artifacts; live/backtest equivalence is not
  established.
