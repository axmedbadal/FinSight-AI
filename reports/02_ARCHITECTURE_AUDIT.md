# 02 — Architecture Audit

**Date:** 2026-12-13
**Status:** **PARTIAL**

---

## Summary

The layering is sound and documented in `ARCHITECTURE.md`: data ingestion →
feature engineering → signal generation (Council of Experts) → integrity gate →
risk → paper execution → persistence → monitoring/dashboard. The audit confirms
the modules exist and import cleanly. Two integration gaps remain, and they are
architectural rather than bugs.

---

## 1. Verified layers

| Layer | Modules | Status |
|:--|:--|:--:|
| Ingestion | `data_collector.py`, `ws_streamer.py`, `sentiment_providers.py`, `news_analyzer.py`, `onchain_data.py`, `whale_tracker.py` | PASS |
| Features | `feature_engineer.py`, `signal_preprocessor.py`, `alpha_filters.py` | PASS |
| Regime | `regime_detector.py`, `hmm_regime_benchmark.py` | PASS |
| Signal | `signal_generator.py`, `council_v2.py`, `hierarchical_consensus_manager.py`, `dynamic_committee_weights.py`, `signal_integrity_gate.py`, `meta_labeler.py` | PASS |
| Risk | `risk_manager.py`, `portfolio_optimizer.py`, `correlation_manager.py`, `dual_correlation_window.py`, `circuit_breakers.py` | PASS |
| Execution | `order_executor.py`, `monitoring_system/execution_engine.py`, `slippage_model.py` | PASS |
| Backtest | `backtester.py`, `probation_manager.py` | PASS |
| Persistence | `db_layer.py`, `migrate_to_postgres.py`, `migrate_to_timescaledb.py` | PASS |
| Monitoring/API | `monitoring_system/*` | PASS |
| Orchestration | `main.py`, `trading_orchestrator.py`, `demo_main.py` | PASS |

`scripts/import_smoke.py` imports 20 core modules; 20/20 succeed.

## 2. Data flow (as built)

```
exchange/REST/WS ─▶ data_collector ─▶ feature_engineer ─┐
sentiment/news/on-chain ───────────────────────────────┤
regime_detector ───────────────────────────────────────┤
                                                       ▼
                                          signal_generator (Council)
                                                       │
                                          signal_integrity_gate
                                                       │
                                              risk_manager
                                                       │
                                       order_executor ─▶ paper engine
                                                       │
                                             db_layer (SQLite/Timescale)
                                                       │
                                        monitoring API + dashboard
```

## 3. Findings

### F1 — Live signal path does not use `CouncilOrchestrator` / `SignalIntegrityGate`
- **Severity:** High
- **Status:** Open (documented in report 19)
- `signal_generator.py` runs its own "Council of Experts" and saves council
  state, but `council_v2.CouncilOrchestrator` (which wires
  `SignalIntegrityGate`, meta-labelling and hierarchical consensus) is only
  exercised by `trading_orchestrator.py`. The live path therefore does not get
  the gate's multi-timeframe and integrity checks.
- **Why not fixed now:** rewiring the live path is a behaviour change that needs
  a staged rollout and new equivalence tests; doing it blind in this pass would
  risk silently changing every signal. It is scoped for v1.2.0.

### F2 — `ws_streamer.py` is implemented but not wired into the live loop
- **Severity:** Medium
- **Status:** Open
- The streamer and its unit tests exist, but `monitoring_manager` still starts a
  polling `MarketDataStreamer`. Real-time ticks therefore come from REST polls.
- **Why not fixed now:** requires lifecycle/backpressure design plus feed-health
  semantics (see report 04).

### F3 — Two consensus implementations coexist
- **Severity:** Low
- **Status:** Accepted for v1.1.0
- `hierarchical_consensus_manager.py` and the inline consensus in
  `signal_generator.py` overlap. This is documented, not accidental; unifying
  them is part of the F1 work.

## 4. Conclusion

Architecture is **PARTIAL**: the design is coherent, documented and all layers
are importable, but the live signal path bypasses the newest integrity
components. No layer is missing; the gap is wiring.
