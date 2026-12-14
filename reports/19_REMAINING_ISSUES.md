# 19 — Remaining Issues (v1.1.0 integrity pass)

**Date:** 2026-12-14
**Branch:** `v1.1.0-engineering`
**Code commit:** `ac224c6`
**Canonical list:** [`REMAINING_ISSUES.md`](../REMAINING_ISSUES.md)
**Status:** no known blocker for a paper-only build; publication gated on CI and
maintainer authorization.

---

## 1. Release blockers

**None for a paper-only release.** All correctness defects found in this pass
were fixed and regression-tested. The remaining release gates are process
gates: remote CI on the pushed commit, PR review, merge, tag, and publication.

## 2. Fixed in this pass

| Area | Issue | Evidence |
|:--|:--|:--|
| Execution | Risk-gate exceptions and malformed decisions could allow execution | `test_trading_orchestrator.py` |
| Execution | Risk checked a placeholder size, not the actual notional | `test_order_executor.py`, E2E |
| Risk | Duplicate guard blocked reduce/close orders | `test_risk_gate.py`, E2E close |
| Risk | Closed positions stayed in the book and consumed exposure | `test_risk_gate.py`, E2E |
| Risk | Daily/weekly/drawdown state never updated from realized PnL | `test_risk_gate.py` |
| Signals | MTF directions not plumbed to the gate | `test_trading_orchestrator.py`, E2E |
| Signals | Meta-labeler exception crashed the council | E2E missing predictions |
| Backtest | Same-bar close look-ahead | `test_backtest_integrity.py` |
| Data | Duplicate OHLCV timestamps double-counted bars | `test_data_feed_resilience.py` |
| Data | Clean WebSocket close caused a reconnect hot loop | same |
| Database | Interrupted writes were untested | `test_db_recovery.py` |
| Dashboard | Static frontend had no browser test | `test_dashboard_browser.py` |
| Pipeline | No full-path success/failure integration test | `test_complete_trading_pipeline.py` (12) |

The earlier commit `40649bc` fixed 17 additional defects in paper accounting,
risk input validation, backtest metrics, monitoring runtime/schema, signal agent
isolation and backup/restore.

## 3. Open — High

| ID | Issue | Why deferred |
|:--|:--|:--|
| ARCH-1 | Live signal path uses the 6-expert inline council, not the 15-agent `CouncilOrchestrator` + `SignalIntegrityGate` route exercised by E2E | Behavior-changing wiring; needs staged rollout and equivalence tests |
| ML-1 | Uncertainty heads are untrained; exported `std` is not calibrated | Needs Gaussian-NLL objective and retraining study |
| SEC-1 | Socket.IO events are not token-authenticated | Needs page-side token bootstrap; would break tokenless local mode |

## 4. Open — Medium

| ID | Issue |
|:--|:--|
| RISK-1 | Sector/geographic/asset-class/correlation limits are not in the pre-trade gate |
| RISK-2 | Opposite-side approval relies on the paper engine clamping closes to held quantity |
| RISK-3 | No margin/borrow model or short locate check |
| DATA-1 | `ws_streamer` not wired; live data is REST-polled |
| DATA-2 | Feed health defaults to `DEGRADED` until updates occur (intentional) |
| DATA-3 | No hard gate on candle gaps before signal generation |
| SIG-1 | A stale feature fetch can still emit a signal |
| SEC-2 | No HTTP rate limiting |
| SEC-3 | No SAST/secret-scanning CI job |
| QA-1 | mypy not CI-gated |
| DEP-1 | Docker runtime not verified locally |
| DEP-2 | PostgreSQL/TimescaleDB E2E pipeline not run |
| DOC-1 | Docs must not imply the 15-agent gate is live |

## 5. Open — Low

| ID | Issue |
|:--|:--|
| QA-2 | `meta_labeler.py` timezone deprecation warnings |
| QA-3 | Document net-realized `pnl_percent` formula |
| UI-1 | Placeholder values when dashboard data is absent |
| UI-2 | Minimal Socket.IO broadcast test coverage |
| CI-1 | Docker job builds but does not start containers |
| PERF-1 | Batch SQLite metric inserts |
| PERF-2 | API health benchmark regressed 15.5% in one noisy sample |
| OSS-1 | Social preview requires manual upload |
| DOC-2 | Old same-bar backtest results need a comparability warning |

## 6. Verification snapshot

| Check | Result |
|:--|:--|
| Full suite | **760 passed**, 59 warnings, 99.79 s |
| New tests | **84** |
| E2E | 12 passed |
| Browser | 4 passed, 9 tabs, 0 JS errors |
| Ruff / compile / import smoke | green / exit 0 / OK |
| Dependency audit | 0 actionable, 93 blocked on Python 3.10 |
| Benchmarks | `reports/benchmark_v1_1_0.json` vs `0463a8f` |

## 7. Conclusion

The high-severity *defects* are fixed. The remaining high-severity items are
architecture/security design choices requiring a coordinated release. No tag,
merge, publish, or deployment was performed.
