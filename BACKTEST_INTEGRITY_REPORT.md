# Backtest Integrity Report — v1.1.0

**Date:** 2026-12-14
**Engine:** `backtester.py`
**Tests:** `tests/unit/test_backtest_integrity.py` (8 passed)
**Code commit:** `ac224c6`

---

## 1. What changed

The engine now defaults to **next-bar-open execution**:

```python
BacktestConfig(execution_delay_bars=1)  # default
```

A signal computed from bar *N*'s completed OHLCV is shifted by one bar and
filled at bar *N+1*'s open. The previous same-bar close fill is still available
only as an explicit legacy choice:

```python
BacktestConfig(execution_delay_bars=0)  # opt-in reproduction of old output
```

This removes the classic look-ahead bias where a strategy "sees" the close that
generated its signal and transacts at that same price. Entry, exit, stop-loss
and take-profit prices all use the execution price (the chosen bar's open) for
the transaction; the bar close is used only for marking the portfolio to
market.

If an open price is missing, non-finite or non-positive, the engine falls back
to the bar close for that fill. That fallback is defensive, not a normal path.

---

## 2. Test evidence

| Test | Assertion | Result |
|:--|:--|:--:|
| `test_entry_and_exit_use_next_bar_open` | Signal on index 2 fills at index 3 open; exit signal on index 3 fills at index 4 open | PASS |
| `test_legacy_zero_delay_is_opt_in_only` | Explicit delay 0 fills at the signal bar's open | PASS |
| `test_future_price_changes_do_not_rewrite_earlier_trades` | Doubling prices from index 5 onward leaves all trades before index 5 byte-identical | PASS |
| `test_costs_are_charged_on_both_legs` | Both legs have positive cost; total ≈ $600; final equity ≈ $99,883 | PASS |
| `test_higher_costs_reduce_return` | A 0.01 commission / 25 bps configuration returns less than 0.0001 / 1 bp | PASS |
| `test_hand_calculated_drawdown` | 100 → 120 → 90 → 110 gives +10% return and 25% max drawdown | PASS |
| `test_equity_curve_matches_final_equity` | Curve length equals bar count; all values finite | PASS |
| `test_walk_forward_requires_chronological_windows` | Every window key has `start <= end` and returns metrics | PASS |

Command:

```
python -m pytest tests/unit/test_backtest_integrity.py -q --tb=short --timeout=180
=> 8 passed
```

These tests are deterministic: fixed 8-bar OHLCV series, fixed scripted
strategy, no network, no database.

---

## 3. Cost arithmetic checked by hand

The cost test uses two legs of roughly $50,000 notional with:

- commission = 0.10% (0.001)
- base slippage = 5 bps
- impact = 10 bps per 1% of portfolio
- slippage cap = 50 bps

Expected total cost is approximately:

```
2 legs × $50,000 × (0.10% + 0.50%) ≈ $600
final equity ≈ $100,000 − $600 + small price gain ≈ $99,883
```

The test asserts total cost ≈ $600 (5% relative tolerance) and final equity
≈ $99,883 (±$5). This is a hand-check of fee application, not a claim that the
strategy is profitable.

---

## 4. Drawdown and return math

For equity `[100, 120, 90, 110]`:

- total return = `(110 − 100) / 100 = +10%`
- running peak = `[100, 120, 120, 120]`
- drawdown = `[0, 0, 25%, 8.33%]`
- max drawdown = `25%`

The test asserts exactly these values. Sortino annualisation and win-rate
denominator behaviour from the earlier v1.1.0 pass remain covered by
`tests/unit/test_backtest_integrity.py`-adjacent metric tests added previously.

---

## 5. Look-ahead / future-data check

The future-data test is the important integrity check:

1. Run a strategy that enters at index 2 and exits at index 3.
2. Copy the data and multiply every price from index 5 onward by 2.
3. Re-run.
4. Compare only trades whose timestamp is before index 5.

The early trades are identical, including timestamp, price, shares and cost.
This demonstrates that future bars do not rewrite already-executed trades in
the engine.

**Scope limit:** this proves the engine does not use future bars for the early
trades in this fixture. It is not a formal proof for every strategy, nor a
substitute for reviewing a strategy's own `generate_signals` implementation for
leakage.

---

## 6. What was not tested / remains open

| Item | Status |
|:--|:--|
| Intraday sequencing within a bar (stop and target both touched) | Not modelled; one OHLC path is assumed |
| Order-book depth / queue position | Not modelled |
| Short borrow cost and locate availability | Not modelled |
| Multi-asset portfolio backtests | Not covered; the engine is single-instrument per run |
| Walk-forward strategy re-optimisation | Windows are chronological and metrics are returned, but parameter search is strategy-owned |
| Live/backtest equivalence | Not established |
| Same-bar legacy comparison study | Not run; delay 0 is available for maintainers |
| Profitability | Not claimed; results are research output |

The default change means **old and new backtest results must not be compared
directly**. Any release note or dashboard history that mixes them should state
the execution assumption.

---

## 7. Verdict

- Look-ahead bias from same-bar close fills: **fixed by default**, regression-tested.
- Costs on both legs: **charged and hand-checked**.
- Drawdown and equity math: **hand-checked**.
- Future bars rewriting earlier trades: **not observed in the fixture**.
- Remaining model limitations: **documented above**, not hidden.

Backtest integrity is materially stronger than `0463a8f`, but the engine remains
a research simulator, not an execution-grade market simulator.
