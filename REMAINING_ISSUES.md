# Remaining Issues

**Last updated:** 2026-12-15
**Branch:** `v1.1.0-engineering`
**Code commits:** `ac224c6`, `054bcd9`
**PR:** [#17](https://github.com/axmedbadal/FinSight-AI/pull/17)
**CI:** PR run [`49609732408`](https://github.com/axmedbadal/FinSight-AI/actions/runs/49609732408)
and post-merge `main` run [`49623853743`](https://github.com/axmedbadal/FinSight-AI/actions/runs/49623853743)
— all jobs green.
**Release:** [v1.1.0](https://github.com/axmedbadal/FinSight-AI/releases/tag/v1.1.0)
published 2026-12-15 (tag → merge commit `2c3616e`).
**Status:** **no known release blocker for a paper-only build.** v1.1.0 is
released; the remaining items are documented engineering/security gaps.

This file supersedes earlier v1.1.0 notes. Items are separated into fixed work,
open release-process gates, engineering gaps, test caveats and product
limitations. "Open" means it is not implemented or not verified; it does not
mean the build is broken.

---

## 1. Release process gates (not defects)

| Gate | Status |
|:--|:--|
| Push `v1.1.0-engineering` | Done; final PR head `6e98642` |
| Remote CI on the pushed commit (lint, compile, test, smoke, security, docker) | **Green** — PR run `49609732408`; post-merge `main` run `49623853743` (test job: 759 passed, 1 skipped, live TimescaleDB) |
| PR #17 review and merge | **Merged** 2026-12-15 as `2c3616e` |
| Tag `v1.1.0` / GitHub release | **Published** — [release](https://github.com/axmedbadal/FinSight-AI/releases/tag/v1.1.0) |
| Social preview upload | Manual GitHub Settings action (only unfinished process step) |
| Docker runtime smoke (`compose up`) | Not run locally; Docker CLI absent; CI image build green |

**Rule (satisfied for v1.1.0):** CI was green and the maintainer authorized
the merge, tag and release. Apply the same rule to future releases.

---

## 2. Fixed in this pass

### Pipeline, risk and execution

| Item | Fix | Evidence |
|:--|:--|:--|
| Risk-gate exceptions allowed execution | Fail closed + error recorded | `test_trading_orchestrator.py` |
| Malformed risk decisions defaulted to allowed | Allowed only for recognized truthy shapes | same |
| Executor checked a placeholder size | Second check with actual notional | `test_order_executor.py`, E2E |
| Duplicate guard blocked exits | Side-aware close/reduce path | `test_risk_gate.py`, E2E close |
| Risk book kept closed positions | Reconciliation from durable ledger | `test_risk_gate.py`, E2E close |
| Daily/weekly/drawdown state never updated | `record_realized_pnl` + rollover + peak | `test_risk_gate.py` |
| MTF directions not forwarded | Plumbed to council/gate | `test_trading_orchestrator.py`, E2E |
| Meta-label exception crashed council | Caught, prediction treated as missing | E2E missing predictions |
| No end-to-end failure coverage | 12-case E2E pipeline test | `test_complete_trading_pipeline.py` |

### Backtest, data and database

| Item | Fix | Evidence |
|:--|:--|:--|
| Same-bar close look-ahead | Next-bar-open default; delay 0 opt-in | `test_backtest_integrity.py` |
| Costs/drawdown math unverified | Hand-calculated deterministic tests | same |
| Duplicate OHLCV timestamps | Keep latest revision | `test_data_feed_resilience.py` |
| Clean-close reconnect hot loop | Backoff on clean closes and errors | same |
| No read-only paper equity | `get_equity()` shares equity calculation | `test_paper_accounting.py`, E2E |
| Interrupted DB writes untested | Trigger-injected rollback/retry/restart tests | `test_db_recovery.py` |
| Dashboard frontend untested | 4 real-Chromium tests, 9 tabs, 0 errors | `test_dashboard_browser.py` |
| CI found missing monitoring tables on TimescaleDB: SQLite `PRAGMA` inside the PostgreSQL DDL transaction aborted it, so `commit()` silently rolled back the tables | Schema DDL committed first on its own connection; SQLite migration gated to SQLite on a separate connection | `test_monitoring_schema.py` (3 new tests); CI `test` job green |

The earlier v1.1.0 commit `40649bc` fixed 17 additional defects in paper
accounting, risk fail-closed input validation, backtest metrics, monitoring
runtime/schema, signal agent isolation and backup/restore. Those remain covered
by the suite.

---

## 3. Open — High

| ID | Issue | Why it is deferred |
|:--|:--|:--|
| ARCH-1 | The live signal path still uses the 6-expert inline council, not the 15-agent `CouncilOrchestrator` + `SignalIntegrityGate` route exercised by the E2E test | Behavior-changing rewiring; needs staged rollout and equivalence tests before v1.2.0 |
| ML-1 | `uncertainty_heads` are never trained; exported `std` is not calibrated | Needs Gaussian-NLL objective and a retraining study |
| SEC-1 | Socket.IO connections/events are not token-authenticated | Requires page-side token bootstrap; would break tokenless local mode |

No high-severity **correctness** defect from this pass remains open. These are
architecture/security design items.

---

## 4. Open — Medium

| ID | Issue | Notes |
|:--|:--|:--|
| RISK-1 | Sector, geographic, asset-class and correlation limits are not enforced by `can_open_position` | Configuration/analytics exist; pre-trade gate only enforces duplicate, per-asset, total exposure, capital, daily/weekly loss and drawdown |
| RISK-2 | Opposite-side orders are approved as closes without checking quantity | The paper engine closes only the held quantity; any replacement executor must preserve that clamp |
| RISK-3 | No margin/borrow model or short locate check | Paper-only limitation |
| DATA-1 | `ws_streamer` is implemented but not wired; live data is REST-polled | Needs lifecycle/backpressure design |
| DATA-2 | Feed health defaults to `DEGRADED` until updates occur | Fail-safe, intentional |
| DATA-3 | No hard gate on candle gaps before signal generation | `DataQualityMonitor` only warns |
| SIG-1 | A stale feature fetch can still emit a signal | Logged explicitly; fail-closed option deferred |
| SEC-2 | No HTTP rate limiting | Use a reverse proxy or Flask-Limiter |
| SEC-3 | No SAST/secret-scanning CI job | Gitleaks/TruffleHog/Bandit/Semgrep are not installed locally |
| QA-1 | mypy strict config is not CI-gated | Adopt incrementally |
| DEP-1 | Docker runtime (`compose up`) not verified locally | CI builds the image only |
| DOC-1 | README/architecture wording must not imply the 15-agent gate is live | Align wording or wire the path |
| DEP-2 | PostgreSQL/TimescaleDB pipeline E2E not run | Tests force SQLite; CI has a database job |

---

## 5. Open — Low

| ID | Issue |
|:--|:--|
| QA-2 | `meta_labeler.py` timezone `datetime64` deprecation (warnings) |
| QA-3 | Document the net-realized `pnl_percent` formula in API docs |
| UI-1 | Some dashboard panels show defaults/placeholders when data is absent |
| UI-2 | Socket.IO broadcast test coverage is minimal |
| CI-1 | `docker` job builds but does not start containers |
| PERF-1 | SQLite writes would benefit from batch `executemany` for metrics |
| PERF-2 | `/api/monitoring/system-health` was 15.5% slower in one noisy 20-sample benchmark |
| OSS-1 | Social preview still requires a manual Settings upload |
| DOC-2 | Old backtest results must not be compared to next-bar-open results without noting the assumption |

---

## 6. Evidence and test caveats

| Check | Result |
|:--|:--|
| Full suite (local, 3 CLI smoke files excluded) | **763 passed**, 59 warnings |
| Full suite (CI, live TimescaleDB) | **759 passed, 1 skipped** in 9.80 s |
| New tests in this pass | **87** across 8 files |
| Required E2E | 12 passed |
| Risk + E2E after final hardening | 44 passed in 7.19 s |
| Surrounding targeted suite | 98 passed in 11.50 s |
| Monitoring schema + API subset | 41 passed in 49.85 s |
| Browser | 4 passed in 22.55 s |
| Ruff | all checks passed |
| Compile / import smoke | exit 0 / OK |
| Dependency audit | exit 0; 0 actionable, 93 blocked on Python 3.10 |
| Benchmarks | `reports/benchmark_v1_1_0.json` vs baseline `0463a8f` |
| Remote CI run `49609732408` | lint, compile, test, smoke-api, security (3.10 + 3.11), docker — all success |

Caveats:

- The three CLI smoke files (`test_monitor_startup_smoke.py`,
  `test_other_modes_smoke.py`, `test_trade_mode_smoke.py`) are excluded from the
  default run because they spawn subprocesses and may touch the network.
- Some ML tests are slow; `--timeout=180` is used.
- No line-coverage percentage is claimed.
- Browser tests skip automatically if Chromium/Playwright is unavailable.
- Docker and TimescaleDB runtime behaviour are not load-tested.
- No live/backtest equivalence or profitability claim is made.

---

## 7. Product limitations (documented, not defects)

- **No live trading.** Paper trading is the only execution mode.
- **No profitability claim.** Backtests and paper results are research output.
- **Yahoo Finance is delayed**, not a live feed.
- **Paper fills do not model order-book depth or queue position.**
- **VaR/CVaR are estimates**, not worst-case bounds.
- **Short borrow costs/locate availability are not modelled.**
- **SQLite is single-host**; WAL/busy-timeout are configured but concurrent
  writer testing is limited.
- **The dashboard is a local research tool**, not a hardened public service.

---

## 8. Repository and process notes

- `main` is protected with `enforce_admins=true`; merge through a pull request.
- Obsolete Dependabot PRs #6–#11, #13, #14 were closed as superseded by the
  consolidated manifests.
- Do not merge or delete the private archive
  `axmedbadal/FinSight-AI-pre-oss-archive` without owner confirmation.
- The local `.env` may contain a development database password. It is
  git-ignored and was not committed; rotate it if it was ever shared.
- CI is green; release publication still requires maintainer authorization.
