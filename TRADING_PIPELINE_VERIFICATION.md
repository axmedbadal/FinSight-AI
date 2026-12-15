# Trading Pipeline Verification — v1.1.0

**Date:** 2026-12-14
**Required test:** `tests/integration/test_complete_trading_pipeline.py`
**Result:** **12 passed**, plus the surrounding targeted suite (98 passed)
**Code commit:** `ac224c6`
**Mode:** paper trading only; no exchange is contacted.

---

## 1. Verified path

```
OHLCV / features
  -> CouncilOrchestrator (15 agents)
  -> SignalIntegrityGate
  -> HierarchicalConsensusManager
  -> CouncilSignal
  -> TradingOrchestrator risk gate
  -> OrderExecutor (early + actual-notional risk passes)
  -> PaperTradingEngine
  -> SQLite paper_positions / paper_trades / paper_equity_history
  -> RiskManager position book reconciliation
```

The test imports the production classes directly. It does not use a fake
council, fake executor or sample-only pipeline. Test doubles appear only where
the requirement is to inject a failure (for example an engine whose
`execute_signal` returns `False`, or a connection getter that raises).

---

## 2. Deterministic success fixture

- 80 daily bars, flat at 100, final close 101.
- Final volume 3,000 versus 1,000 baseline (3× average).
- Regime `TRENDING_UP`.
- Meta-label probability 0.9.
- `tf_directions={"1d": "up"}`.
- Fresh market snapshot (age 0 s).
- Initial paper equity 100,000.

Observed result: BUY, confidence ≈ 0.375, gate passed, exactly one filled paper
trade, one open position, one risk-book position. The ledger row has a positive
price and quantity, a position id, and a timestamp; entry PnL is non-positive
because it includes the entry commission.

The gate thresholds that make this pass are the production ones: volume at
least 2× average, confidence above the regime threshold
(`TRENDING_UP=0.65`, `SIDEWAYS=0.75`, `VOLATILE=0.85`), meta probability ≥0.75,
ATR/stop consistency, MTF agreement (1h requires 2 of 4h/1d; 1d requires none),
and data freshness ≤60 s.

---

## 3. Required scenarios

| # | Scenario | Test | Expected and observed | Result |
|--:|:--|:--|:--|:--:|
| 1 | Success path | `test_successful_signal_reaches_paper_ledger` | BUY, gate passed, one FILLED trade, one open position, one risk-book entry | PASS |
| 2 | Invalid signal | `test_invalid_signal_is_rejected_by_integrity_gate` | 0.1× volume → gate rejected, no order, empty ledger | PASS |
| 3 | Insufficient capital | `test_insufficient_capital_is_rejected_by_paper_engine` | 2,000 units × $100 = $200,000 against $100,000 → engine `False`, empty ledger | PASS |
| 4 | Excessive exposure | `test_excessive_portfolio_exposure_blocks_execution` | Existing 8% ETH + new order breaches 15% cap → no executor fill, reason includes "exposure limit" | PASS |
| 5 | Stale data | `test_stale_market_data_is_rejected` | 600 s old snapshot → gate rejected, no order | PASS |
| 6 | Missing predictions | `test_missing_model_predictions_are_rejected` | Meta labeler returns `None` → gate rejected, no order | PASS |
| 7 | DB/execution failure | `test_database_failure_is_reported_and_never_enters_ledger` | Connection getter raises `OperationalError` → `ERROR`, executor filled = 0, risk book empty, ledger 0 rows | PASS |
| 8 | Duplicate signal | `test_duplicate_signal_submission_does_not_double_execute` | Second identical process call → no order, "Duplicate", one trade only | PASS |
| 9 | Restart recovery | `test_restart_recovers_open_position_and_trade_history` | Fresh engine on same SQLite file sees one OPEN position and one trade with matching position id; duplicate still rejected by durable ledger | PASS |
| 10 | Engine rejection | `test_paper_execution_failure_never_enters_ledger` | Engine returns `False` → result `REJECTED`, no ledger row, no risk-book entry | PASS |
| 11 | Close releases risk | `test_closing_a_trade_releases_risk_exposure` | Backdated position can close; risk book empties, equity and realized PnL reconcile, a new position is allowed | PASS |
| 12 | MTF plumbing | `test_mtf_directions_are_required_and_plumbed_through_council` | 1h with no directions → gate blocked; with `1h/4h/1d` up → passes and fills | PASS |

Commands and measured results:

```
python -m pytest tests/integration/test_complete_trading_pipeline.py -q --tb=short --timeout=180
=> 12 passed

python -m pytest tests/unit/test_risk_gate.py tests/unit/test_trading_orchestrator.py \
  tests/integration/test_complete_trading_pipeline.py tests/unit/test_order_executor.py \
  tests/unit/test_paper_accounting.py tests/unit/test_db_recovery.py -q --tb=short --timeout=180
=> 98 passed in 11.50 s

python -m pytest tests/unit/test_risk_gate.py tests/integration/test_complete_trading_pipeline.py
=> 44 passed in 7.19 s (after final malformed-row hardening)
```

---

## 4. Failure semantics verified

- **Risk gate denied** → executor is not called at all.
- **Risk gate raised** → execution denied and an error is recorded.
- **Risk response malformed / `False` / unknown shape** → denied.
- **Engine returned `False`** → executor reports `REJECTED`, not filled.
- **Engine raised (DB outage)** → executor reports `ERROR`, increments no fill,
  and leaves the ledger and risk book untouched.
- **Duplicate signal** → no second fill; the durable paper ledger also rejects a
  duplicate after a restart even when the in-memory risk book is new.

The DB-failure test injects the failure at the engine's connection boundary.
That is intentional: it exercises the real executor catch/rollback path rather
than replacing the pipeline with a stub that cannot fail.

---

## 5. Restart and durable-ledger recovery

After a successful fill, the test drops the process-local SQLite handle cache
and constructs a new `PaperTradingEngine` against the same file. The recovered
engine sees the OPEN position and trade history. A subsequent duplicate BUY is
rejected by the durable ledger. Independent interrupted-write tests
(`tests/unit/test_db_recovery.py`, 7 passed) force SQLite triggers that abort
the trade insert or position insert and verify rollback, exactly-once retry, and
clean restart.

This covers process restart and interrupted writes, not power-loss durability
of the storage hardware.

---

## 6. Not covered / deferred

| Item | Status |
|:--|:--|
| Real exchange order placement | **Out of scope by design**; no live path exists |
| Live market data | Mocked/external calls absent; freshness and duplicate handling are unit-tested |
| Multi-process concurrent writers | Not load-tested; WAL + busy timeout configured |
| PostgreSQL/TimescaleDB pipeline run | Tests force SQLite; CI has a DB job but this E2E path was not run against Postgres |
| Socket.IO / dashboard-driven order submission | Not an order path; dashboard is read-only for trading views |
| 15-agent live wiring equivalence | Open item: the live signal path is the 6-expert inline council, not this E2E council route |
| Paper fill realism (depth, queue, partial fills) | Not modelled |

---

## 7. Verdict

The required pipeline scenarios are implemented and pass against production
components with deterministic fixtures. The pipeline fails closed at every
tested boundary. The verification is honest about being a **paper-only,
single-process SQLite** exercise; it does not establish live-trading readiness.
