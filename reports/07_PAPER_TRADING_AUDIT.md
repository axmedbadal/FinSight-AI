# 07 — Paper Trading Audit

**Date:** 2026-12-13
**Status:** **PASS**

No real-money execution exists in this repository. Every order path terminates
in the paper engine or a simulation.

---

## 1. Fixes applied in this pass

### PT-F1 — Closing trades discarded the realized PnL (High, fixed)
`PaperTradingEngine` recorded the closing trade with only `-exit_commission`:

```python
# before
INSERT INTO paper_trades (..., realized_pnl, ...) VALUES (..., -exit_commission, ...)
```

Because the opening leg stores `-entry_commission`, `SUM(realized_pnl)` should be
the true net result. It was instead just the fees. The engine now persists the
full net `realized_pnl`, so PnL, equity history and the dashboard agree.

- File: `monitoring_system/execution_engine.py`
- Test: `tests/unit/test_paper_accounting.py::test_open_then_close_persists_net_realized_pnl`
  (opens at $100, closes at $110; asserts the net sum is a real profit, not ~-$2).

### PT-F2 — `pnl_percent` was gross, not net (Medium, fixed)
`pnl_percent` was `(exit-entry)/entry` and ignored both commissions. It is now
`realized_pnl / entry_notional`, matching the stored PnL.

### PT-F3 — Shared cached connection closed mid-transaction (High, fixed)
`get_available_cash()` and the minimum-hold guard each fetched
`get_sync_connection(db_path)`. That helper returns a **cached shared**
connection; closing it inside `execute_signal` invalidated the caller's
transaction (observed as `database is locked` and failed inserts). Both paths
now reuse the active cursor via `_available_cash_from_cursor` and the
transaction cursor respectively.

- Production evidence: opening orders failed before the fix; they succeed after.
- Test: `test_equity_snapshot_includes_realized_pnl` plus the duplicate/cash
  rejection tests exercise the same transaction.

### PT-F4 — Equity snapshot cash ignored open positions (Medium, fixed)
`record_equity_snapshot` stored `initial + realized` as cash, double-counting
capital already deployed. It now stores `initial + realized - open_notional`,
while `total_equity` remains `initial + realized + unrealized`.

### PT-F5 — `OrderExecutor` reported rejected orders as filled (High, fixed)
When the engine returned `False` (risk/cash/duplicate guard), the executor fell
through and still counted a fill. It now returns `status="REJECTED"`,
`success=False` and increments `rejected` instead of `filled`.

- Test: `tests/unit/test_order_executor.py::test_engine_false_is_reported_as_rejected`.

### PT-F6 — Double slippage (Medium, fixed)
`OrderExecutor` applied slippage and then passed the **slipped** price to an
engine that applies its own adaptive slippage. The raw price is now passed; the
executor still reports its modelled estimate.

- Test: `test_engine_receives_raw_price_to_avoid_double_slippage`.

## 2. Guards verified

| Guard | Behaviour | Status |
|:--|:--|:--:|
| Invalid price (≤ 0) | Rejected, logged | PASS |
| Invalid quantity (≤ 0) | Rejected, logged | PASS |
| Insufficient cash | Rejected with need/have log | PASS |
| Duplicate same-direction order | Rejected | PASS |
| Opposite signal within 5 min | Whipsaw guard blocks flip | PASS |
| Stop-loss / take-profit exit | Bypasses min-hold guard | PASS |
| Net realized PnL persistence | `SUM(realized_pnl)` is true net | PASS |
| Equity snapshot | Cash excludes open notional | PASS |

## 3. Evidence

```
tests/unit/test_paper_accounting.py ................ 7 passed
tests/unit/test_order_executor.py   (extended)     passed
```

Full suite: **676 passed**. No real orders are placed at any point.

## 4. Residual items

- `_backdate_open_position` is a test helper, not production code.
- The engine is single-process; concurrent instances against one SQLite file
  still rely on WAL/timeout. Documented in report 09.
- Paper fill model is next-bar/price-based, not order-book based.

## 5. Conclusion

**PASS.** The paper ledger is now internally consistent: fees, realized PnL,
equity and cash all reconcile, and rejected orders are never reported as fills.
