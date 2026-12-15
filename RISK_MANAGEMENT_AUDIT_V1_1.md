# Risk Management Audit — v1.1.0

**Date:** 2026-12-14
**Primary code:** `risk_manager.py`, `trading_orchestrator.py`, `order_executor.py`
**Primary tests:** `tests/unit/test_risk_gate.py` (32), `tests/unit/test_trading_orchestrator.py` (10)
**Code commit:** `ac224c6`
**Verdict:** the pre-execution gate now **fails closed** and is exercised before
every paper fill. Not a claim of complete portfolio-risk coverage.

---

## 1. Gate call path

```
TradingOrchestrator.process()
  -> council.evaluate()
  -> risk.can_open_position(symbol, default_qty, side=direction)
       - denied  -> executor not called
       - raised  -> denied + error recorded
  -> executor.execute_council_signal()
       -> risk.can_open_position(symbol, default_qty, side=direction)   (early)
       -> quantity scaled by risk.get_scaled_position_pct()
       -> risk.can_open_position(symbol, actual_qty, price, side)       (actual notional)
       -> PaperTradingEngine.execute_signal()
       -> sync_open_positions(ledger positions, ledger equity)
       -> record_realized_pnl(equity delta)
```

Both orchestrator and executor parse `dict`, `tuple` and `bool` decisions.
Unknown shapes and exceptions reject. A legacy two-argument risk manager is
still supported via a `TypeError` fallback on the `side` keyword.

---

## 2. Checks performed by `can_open_position`

In order:

| Check | Rule | Failure behavior |
|:--|:--|:--|
| Symbol | non-empty after strip | deny |
| Portfolio equity | finite and > 0 | deny "Invalid portfolio value" |
| Daily loss | realized ≤ −`max_daily_loss` × equity | deny |
| Weekly loss | realized ≤ −`max_weekly_loss` × equity | deny |
| Drawdown | `(peak − equity) / peak ≥ max_drawdown` | deny |
| Duplicate | same symbol already open; same side or unspecified side | deny |
| Opposite side | request side differs from held side | allow **as a close**; the paper engine fills only the held quantity |
| Quantity | finite and > 0 | deny |
| Unit | `fraction` or `units` | deny |
| Price (when required) | finite and > 0 | deny |
| Per-asset size | notional / equity ≤ `max_position_size` (5% default) | deny |
| Total exposure | `(gross exposure + notional) / equity ≤ max_total_exposure` (80% default) | deny |
| Available capital | notional ≤ equity − gross exposure | deny |
| Unexpected exception | any bug or malformed state | deny + log |

Default limits: per-position 5%, total exposure 80%, daily loss 2%, weekly loss
5%, maximum drawdown 15%.

`quantity_unit="fraction"` treats values ≤1 as a fraction of equity; values >1
follow the paper-engine convention and are treated as absolute units, which is
why a price is required. `quantity_unit="units"` always requires a price.

---

## 3. State reconciliation

The gate depends on state that must match the durable paper ledger:

- `open_trade()` converts fraction/units, rejects NaN/zero/negative values and
  duplicate symbols, and registers the side.
- `close_trade()` removes a position.
- `record_realized_pnl()` rolls daily/weekly windows and updates equity and the
  high-water mark.
- `update_portfolio_value()` ignores non-finite/negative values and updates the
  drawdown peak.
- `sync_open_positions()` rebuilds the in-memory book from the paper ledger after
  every fill. Malformed rows (empty symbol, non-finite quantity, non-positive
  price, bad volatility/beta) are skipped, and an invalid equity hint is ignored.

The executor computes `equity_before` and `equity_after` around the fill and
feeds the delta into `record_realized_pnl`. This is how a closed position both
leaves the book and contributes to the daily/weekly/drawdown gates.

Regression evidence:

- `test_sync_open_positions_replaces_book`
- `test_sync_open_positions_skips_malformed_rows`
- `test_record_realized_pnl_updates_equity`
- `test_closing_a_trade_releases_risk_exposure` (E2E)
- `test_restart_recovers_open_position_and_trade_history` (E2E)

---

## 4. Test inventory — 32 gate tests

| Group | Count | Examples |
|:--|--:|:--|
| Valid / duplicate / opposite side | 5 | valid order, duplicate, explicit side, close allowed, close not charged exposure |
| Position/total/capital limits | 3 | 6% order denied at 5%; 16% total denied at 15%; insufficient available capital |
| Loss and drawdown | 3 | −2,000 daily, −5,000 weekly, 15% drawdown |
| Invalid equity | 4 parametrized | 0, negative, NaN, infinity |
| Invalid quantity | 5 parametrized | 0, negative, NaN, infinity, string |
| Invalid price | 4 parametrized | 0, negative, NaN, infinity |
| Unit/price requirements | 1 | units without price |
| Book operations | 4 | unusable `open_trade`, close, replace, malformed skip |
| PnL / conversion / defaults | 3 | realized PnL, fraction→units, 80% total default |

Command:

```
python -m pytest tests/unit/test_risk_gate.py -q --tb=short --timeout=180
=> 32 passed
```

All expected values are hand-calculated from a 100,000 equity baseline; no
random data and no live service are involved.

---

## 5. What is still not covered

These are real limitations, not hidden defects:

1. **Sector, geographic, asset-class and correlation limits** exist as
   configuration/analytics but are **not enforced by this pre-trade gate**.
2. **Opposite-side orders are approved as closes.** The current paper engine
   closes exactly the held quantity, so an oversized close cannot reverse the
   position. Any future executor must preserve that clamp or tighten the gate to
   distinguish reduce vs. reverse.
3. **Available capital uses gross entry/current notional**, not a full margin or
   borrow model. There are no borrow fees or locate checks.
4. **Stop-loss/take-profit monitoring is not part of `can_open_position`.** It is
   applied in the paper engine's unrealized-PnL path.
5. **VaR/expected shortfall remain estimates** computed elsewhere; they are not
   hard execution stops in this gate.
6. **No multi-process test** of the risk book. The durable ledger is authoritative
   and SQLite is in WAL mode, but concurrent writers were not load-tested.
7. **No live/backtest risk equivalence study.**

---

## 6. Verdict

The fail-open risk path found in `0463a8f` is fixed:

- exceptions no longer flow through to execution,
- malformed decisions no longer default to approved,
- the actual order notional is checked, not just a placeholder size,
- daily/weekly/drawdown state is updated from realized PnL,
- the book is reconciled from the ledger after every fill,
- exits are no longer blocked by the duplicate guard.

The gate is suitable for a paper/research release. It is **not** a complete
institutional risk engine, and the uncovered portfolio limits are listed above
so they cannot be mistaken for implemented controls.
