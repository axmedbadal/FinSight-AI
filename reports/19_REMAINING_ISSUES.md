# 19 — Remaining Issues (post-v1.1.0 pass)

**Date:** 2026-12-13
**Branch:** `v1.1.0-engineering`
**Status:** tracked, none blocking a paper-only release

This supersedes the open-items section of `REMAINING_ISSUES.md` for this pass.

---

## 1. Release blockers

**None for a paper-only release.** All correctness issues found by this audit
were fixed and regression-tested. Publishing still needs maintainer
authorization (Rule 14) and remote CI; those are process gates, not defects.

## 2. Fixed in this pass

| Area | Issue | Evidence |
|:--|:--|:--|
| Paper ledger | Closing trade stored only `-exit_commission` | `test_open_then_close_persists_net_realized_pnl` |
| Paper ledger | `pnl_percent` ignored fees | same file |
| Paper ledger | Shared cached connection closed mid-transaction | `test_paper_accounting` + live run |
| Paper ledger | Equity cash double-counted deployed capital | `test_equity_snapshot_includes_realized_pnl` |
| Execution | Engine `False` reported as a fill | `test_engine_false_is_reported_as_rejected` |
| Execution | Slippage applied twice | `test_engine_receives_raw_price_to_avoid_double_slippage` |
| Risk | NaN/zero portfolio could be approved | `test_risk_manager_failclosed.py` |
| Risk | Corrupt position size could be approved | same |
| Backtest | Short equity / entry cost / open position at end | metrics tests |
| Backtest | Win rate denominator, Sortino double annualisation, NaN return | metrics tests |
| Signals | Agent exception hidden as `no_signal` | `test_council_agent_isolation.py` |
| Monitoring | str vs datetime comparison crash loop | `test_monitoring_runtime_fixes.py` |
| Monitoring | `COALESCE(realized_pnl, pnl, 0)` column error | live run, clean logs |
| Monitoring | SQLite cross-thread shared connection | live run |
| Monitoring | Writer queue closed shared connection | live run |
| Schema | `alerts` missing columns on old DBs | `test_ensure_schema_creates_complete_alerts_table` |
| Schema | missing `model_performance`, `risk_metrics` | schema tests |
| Security | `/admin/*` outside auth guard | auth tests |
| Data safety | backup/restore had no test | `test_backup_restore.py` (5) |

## 3. Open — High

| ID | Issue | Why deferred |
|:--|:--|:--|
| ARCH-1 | Live signal path uses the 6-expert inline council, not the 15-agent `CouncilOrchestrator`, so `SignalIntegrityGate`/meta-labelling are not applied live | Behaviour-changing rewiring; needs staged rollout + equivalence tests before v1.2.0 |
| ML-1 | `uncertainty_heads` are never trained; exported `std` is meaningless | Needs Gaussian-NLL objective + retraining study |
| SEC-1 | Socket.IO connections are not token-authenticated | Requires page-side token bootstrap; would break tokenless local mode |

## 4. Open — Medium

| ID | Issue | Notes |
|:--|:--|:--|
| DATA-1 | `ws_streamer` implemented but not wired; live data is REST-polled | Needs lifecycle/backpressure design |
| DATA-2 | Feed health defaults to `DEGRADED` and stays there until updates occur | Fail-safe, intentional |
| DATA-3 | No hard gate on candle gaps before signal generation | `DataQualityMonitor` only warns |
| SIG-1 | Stale features can still emit a signal on fetch failure | Logged explicitly; fail-closed option for v1.2 |
| BT-1 | Same-bar signal and fill in backtests | Optimistic; needs next-bar-open model + comparison |
| SEC-2 | No HTTP rate limiting | Use reverse proxy or Flask-Limiter |
| QA-1 | mypy strict config has 306 errors in a targeted run; not CI-gated | Adopt incrementally |
| DEP-1 | Docker runtime (`compose up`) not verified locally; CI builds only | Environment lacks Docker |
| DOC-1 | README says 15 agents; live path runs 6 | Align wording or wire the 15-agent path |

## 5. Open — Low

| ID | Issue |
|:--|:--|
| QA-2 | `meta_labeler.py` timezone `datetime64` deprecation (50 warnings) |
| QA-3 | `pnl_percent` uses net realized; document formula in API docs |
| UI-1 | Some dashboard panels show defaults/placeholder values when data is absent |
| UI-2 | Socket.IO broadcast test coverage is minimal |
| CI-1 | `docker` job builds but does not run containers |
| CI-2 | No SAST (CodeQL/bandit) job |
| PERF-1 | SQLite writes ~1.2 s / 200 rows on Windows; batch inserts would help |
| OSS-1 | Social preview still requires a manual Settings upload |

## 6. Deliberately not changed

- **No real-money path added.** Paper-only is a design invariant.
- **No profitability claims.** Backtests remain research output.
- **No silent "green" for unknown feeds.** `DEGRADED` is intentional.

## 7. Conclusion

The high-severity *defects* are fixed. The remaining high-severity items are
**architecture/wiring and security design** choices that need a coordinated
release, not quick patches. They are listed here so no reader assumes the live
path already has the 15-agent gate, calibrated uncertainty, or authenticated
sockets.
