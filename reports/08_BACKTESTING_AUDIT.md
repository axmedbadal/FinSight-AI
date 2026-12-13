# 08 — Backtesting Audit

**Date:** 2026-12-13
**Status:** **PASS** (with one documented modelling caveat)

---

## 1. Fixes applied in this pass

### BT-F1 — Short equity formula was wrong (High, fixed)
Closing a short used `cash -= abs(position_value) + cost` and PnL
`(entry - exit) * abs(position)`. The equity curve and PnL could disagree. Shorts
now settle symmetrically with longs, including entry cost.

### BT-F2 — Entry cost missing from realized PnL (High, fixed)
Closed-trade PnL deducted only the exit cost. It now deducts
`entry_transaction_cost + exit_cost`, so expectancy and profit factor are net of
both legs.

### BT-F3 — Open positions survived the end of the test (High, fixed)
A position still open on the final bar was never liquidated, so total return
depended on an unrealized mark and no trade record existed. The engine now
force-closes at the last close and records the trade and holding period.

### BT-F4 — Win rate denominator included entries (Medium, fixed)
`win_rate = winners / len(self.trades)` counted opening rows (PnL = NaN).
It now uses closed trades only (`trade_count`), which is what the dashboard
labels.

### BT-F5 — Sortino annualised downside deviation twice (Medium, fixed)
`downside_deviation` was multiplied by `sqrt(ppy)` and the ratio was multiplied
again. It is now computed per-period and annualised once.

### BT-F6 — Annualised return could produce `NaN` (Medium, fixed)
`(1 + total_return) ** (ppy / n)` is undefined when equity is wiped out
(base ≤ 0). It now returns `-1.0` (−100%) in that case.

### BT-F7 — Missing standard metrics (Medium, added)
`PerformanceMetrics` now includes `expectancy`, `average_win`,
`average_loss`, `trade_count`, `exposure` (fraction of bars with capital at
risk) and `average_holding_seconds`. These are computed and tested.

## 2. Verification

`tests/unit/test_paper_accounting.py::TestBacktestMetrics` builds a trade frame
with 2 entries and 2 exits and asserts:

- `trade_count == 2` (entries excluded),
- `win_rate == 0.5`,
- `expectancy == 30.0`,
- `average_win == 100.0`, `average_loss == -40.0`,
- `exposure == 0.75`,
- `average_holding_seconds == 15.0`.

Existing backtester tests (`test_backtester.py`, `tests/unit/test_exit_logic.py`,
`test_trade_performance_schema_regression.py`) remain green.

## 3. Documented caveat

### BT-C1 — Same-bar signal and fill (Medium, open)
Signals are generated on a bar's close and executed at that same close. This is
optimistic: it assumes you can act on the close you just observed. A
next-bar-open fill is the correct model. It is **not** changed in this pass
because it alters every historical result and should ship with a side-by-side
comparison. Tracked in report 19.

## 4. Results semantics

- Costs: commission + spread + adaptive slippage model.
- Forced liquidation at the end of data.
- Metrics are computed from the realized equity curve, not from trade averages.
- No profitability claim is made anywhere; backtests are a research tool.

## 5. Conclusion

**PASS** on accounting correctness and metric coverage. The one open item is a
known optimistic fill assumption, explicitly documented rather than hidden.
