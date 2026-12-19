# Updated Remaining Issues - v1.2.0 Engineering Branch

**Last updated:** 2026-12-19
**Branch:** `v1.2.0-engineering` (base `3858115`; `main` untouched)
**Status:** 7 code commits created locally (`ec6c4a1`, `7bee834`, `a1d45a7`,
`35469a0`, `e1ccfa9`, `d468d1c`, `87a7829`) plus the documentation commit.
Not pushed, no PR, no merge, no tag, no release, no remote CI run. Latest
published release remains `v1.1.0`.

"Open" means not implemented or not verified; it does not mean the local
build is broken. Evidence is in `TEST_VERIFICATION_REPORT.md`,
`V1_2_0_ENGINEERING_AUDIT.md` and `SECURITY_AUDIT.md`.

---

## 1. Release gates (open for v1.2.0)

| Gate | Status | Notes |
|:--|:--|:--|
| Commit v1.2.0 code changes | Completed + verified | 7 reviewable code commits on `v1.2.0-engineering`; reports/docs in final docs commit. |
| Push branch / PR review | Not implemented / blocked | Not authorized; requires maintainer approval. Do not modify `main` directly. |
| Remote CI on pushed commit | Not implemented / blocked | Not run for v1.2.0; jobs: `lint`, `typecheck`, `compile`, `test`, `smoke-api`, `security` (3.10/3.11), `sast`, `docker`. |
| Merge and tag `v1.2.0` / GitHub release | Not implemented / blocked | Requires green CI and explicit maintainer authorization. |
| Local Docker runtime smoke (`compose up` + `/healthz`) | Not implemented locally | Docker CLI unavailable; **CI `docker` job now implements build + `compose up` + `/healthz` poll + `compose down -v`**, not yet executed remotely. |
| PostgreSQL/TimescaleDB runtime E2E | Not implemented locally | Local PostgreSQL/TimescaleDB unavailable; local tests use SQLite. CI test job is configured with a TimescaleDB service but has not run for these commits. |
| Python 3.11 install/import/audit | Not implemented locally | Only Python 3.10.7 installed; metadata/marker tests pass, CI `security` matrix covers 3.11 after push. |
| Social preview upload (OSS-1) | Not implemented | Manual GitHub Settings action still pending. |

Rule: release only after remote CI is green on both Python floors and the
maintainer authorizes merge, tag and release.

---

## 2. Completed + verified in this v1.2.0 pass

| ID | Change | Evidence |
|:--|:--|:--|
| PR #20 audit | Reviewed all 52 dependency updates; 14 require Python >=3.11; PR not merged; pandas/NumPy ranges gated by Python version markers | `V1_2_0_ENGINEERING_AUDIT.md`, `test_requirements_parse.py` (30-test targeted run includes marker tests) |
| PR #19 / CI | Adopted `actions/upload-artifact@v7` (PR #19 checks succeeded); added `typecheck`, `sast` jobs and Docker runtime smoke (workflow not remotely run) | `.github/workflows/ci.yml`, local YAML parse |
| Docker healthcheck fix | Added unauthenticated minimal `GET /healthz`; Dockerfile/DEPLOYMENT updated; regression test added | `test_monitoring_auth.py`, live local test passed |
| Dependency audit | Local Python 3.10 audit after marker edits: exit 0, 277 resolved, 0 actionable, 93 Python-3.10-blocked advisories | `TEST_VERIFICATION_REPORT.md`, `SECURITY_AUDIT.md` |
| ARCH-1 | Default live path uses 15-agent `CouncilOrchestrator` + mandatory `SignalIntegrityGate`; fail-closed HOLD/confidence 0; explicit legacy opt-out; calibrated/versioned meta-labeler required; fixed gate missing-attribute construction bug | `test_live_council_v2_integration.py`, `test_signal_integrity_gate.py` |
| DATA-3 / SIG-1 | Hard candle freshness/ordering/duplicate/gap gate; stale feature CSV fallback removed | `test_live_council_v2_integration.py`, `test_data_feed_resilience.py` |
| DATA-1 / DATA-2 | WebSocket lifecycle wired with REST fallback, rolling CSV; fail-safe feed health starts DEGRADED and LIVE only on WS event | `test_data_feed_resilience.py` |
| RISK-1 / RISK-2 | Sector/geographic/asset-class/correlation limits enforced pre-trade; optional fail-closed circuit breaker; mock risk approval removed; opposite-side close clamp preserved | `test_risk_gate.py`, E2E pipeline |
| QA-3 | Net-realized PnL persisted on stop/take-profit/max-hold close path; `pnl_percent` formula documented | `API.md`, `test_paper_accounting.py` |
| ML-1 | Gaussian-NLL uncertainty training; chronological OOS guard/metrics; Brier/ECE; chronological heterogeneous ensemble meta/calibration split; QA-2 timezone normalization | `test_ml_uncertainty.py` (17 passed targeted; in full suite) |
| Backtest / DOC-2 | Next-bar-open default preserved; CVaR 95/99, buy-and-hold baseline, execution-assumption metadata/comparison and comparability caveat | `BACKTESTING.md`, `test_backtest_integrity.py` (10 passed targeted) |
| PERF-1 | Batched monitoring metric writes (`executemany`, one commit per drained batch, per-item fallback) | `test_monitoring_batch_writes.py`; monitoring subset 55 passed earlier |
| UI-1 / UI-2 | Dashboard explicit missing-data placeholders/finite filtering; auth-aware bootstrapping; Socket.IO broadcast/auth tests | dashboard/API/browser subset 106 passed earlier; `test_security_hardening.py` |
| SEC-1 / SEC-2 | Socket.IO auth, same-origin loopback policy, per-client HTTP rate limiter with 429 + Retry-After | `test_security_hardening.py` (13 passed targeted), `test_monitoring_auth.py` |
| SEC-3 | Bandit high/high gate exit 0, 0 high; five high findings fixed; detect-secrets scan clean (0 findings across 321 files); CI SAST job added | `SECURITY_AUDIT.md`, `TEST_VERIFICATION_REPORT.md` |
| QA-1 (incremental) | Strict mypy gate on 3 clean modules passes locally; added CI `typecheck` job | `mypy.ini`, local mypy success |
| Docs | README/API/BACKTESTING/DEPLOYMENT and mandatory reports updated; CHANGELOG v1.2.0 section added | this documentation commit |

Earlier v1.1.0 fixes (pipeline risk fail-closed, look-ahead default,
accounting, schema, DB recovery, dashboard tests, etc.) remain in the baseline
and suite.

---

## 3. Implemented - not fully verified / partially implemented

| ID | Issue | Status / notes |
|:--|:--|:--|
| CI-1 / DEP-1 | Docker runtime smoke | Workflow now starts stack and probes `/healthz`; not run locally or remotely. Local Docker CLI unavailable. |
| DEP-2 | PostgreSQL/TimescaleDB E2E | CI configured; local runtime unavailable; not run for v1.2.0. |
| PR #20 / Python 3.11 | Marker-gated pandas 3.1.2 / NumPy 2.4.6 and patched 3.11 transitive floors | Implemented and parser-tested; actual Python 3.11 install/import/audit not locally executed. CI matrix will audit both. |
| QA-1 | Strict mypy across codebase | Partially implemented: CI gate covers only `monitoring_system/rate_limiter.py`, `signal_integrity_gate.py`, `meta_labeler.py`; legacy typing debt remains outside gate. |
| ML-CAL | Uncertainty/calibration mechanics verified, production model not trained | Partially implemented: synthetic fixture tests verify loss/guards/metrics/splits; no production-trained calibrated model or real-history validation. Live gate intentionally rejects uncalibrated predictions (`HOLD`). |
| PERF-1 | Batched monitoring writes | Partially implemented/verified for correctness only; no controlled before/after timing benchmark. |
| UI browser coverage | Browser subset passed locally earlier (106 passed) | Included in prior verification; final full run passed 870 tests; if Chromium is unavailable on another host browser tests skip automatically. |

---

## 4. Not implemented / outstanding risks

| ID | Issue | Notes / risk |
|:--|:--|:--|
| ML production readiness | No trained/calibrated production meta-labeler or empirical validation study | Live default emits HOLD; do not treat untrained model output as trustworthy; no accuracy/profitability claim. |
| Live feed verification | No live Binance WebSocket/REST connectivity test | Exchange latency, disconnects, rate limits and real gap behavior unverified; Yahoo remains delayed fallback. |
| Remote CI | None of the 8 workflow jobs have run on these commits | Release blocker until pushed and green on both Python 3.10 and 3.11. |
| RISK-3 | No margin/borrow model or short-locate availability check | Paper-only limitation. |
| Correlation defaults | Without explicit correlation matrix, same-crypto 0.8 / same-sector 0.5 heuristics assumed | Conservative but approximate; supply explicit mapping for other instruments. |
| Security residual | Rate limiter single-process in-memory; dashboard token in `localStorage`; tokenless loopback mode intentional for local use | Not a hardened public multi-tenant service; set `FINAPI_TOKEN` and use TLS reverse proxy with own limits/rate limiting for network exposure. |
| Bandit medium/low | 60 medium / 210 low findings from broader scan remain ungated (pickle/torch.load, string-built SQL identifiers, urllib, bind interfaces, HF unpinned downloads, /tmp in tests) | Not high/high CI blockers; no DAST/fuzzing run; treat model/backup files and SQL identifiers as trusted inputs. |
| Dependency advisories on 3.10 | 93 advisories blocked on Python 3.10 (filelock 44, pillow 42, soupsieve 3, tornado 4) | No installable patched release on 3.10; markers install patched floors on 3.11+; Python 3.11 audit unverified locally. |
| PERF-2 | `/api/monitoring/system-health` noisy 15.5% slower in an earlier benchmark | Not re-benchmarked; no conclusion drawn. |
| CLI smoke tests | 3 subprocess CLI smoke files excluded from full local run (same as CI) | No claim they pass in all network environments. |
| OSS-1 | Social preview manual upload | GitHub Settings action pending. |

---

## 5. Evidence snapshot

| Check | Result |
|:--|:--|
| Baseline on `3858115` (exclusions) | 759 passed, 4 skipped, 59 warnings in 365.82 s |
| Final full suite after changes (exclusions) | **870 passed, 8 warnings in 382.43 s (0:06:22)** |
| Targeted requirements/monitoring auth rerun | **30 passed in 16.90 s** |
| Earlier targeted subsets | Dashboard 106; signal/security 53; accounting/E2E 27; ML 17; backtest 10; monitoring 55; security 13 |
| Ruff / compile / import smoke | passed / exit 0 / 20 modules imported |
| Incremental mypy | success on 3 files |
| Bandit high/high | exit 0, 0 high findings (broader scan: 60 medium, 210 low) |
| Secret scan (321 tracked/new files, documented exclusions) | clean, 0 findings |
| Dependency audit (Python 3.10.7) | exit 0, 277 resolved, 0 actionable, 93 blocked advisories |
| Remote CI / Docker runtime / local TimescaleDB / Python 3.11 / live feeds / real-data ML | not run / unverified |

---

## 6. Product limitations (documented, not defects)

- Paper trading is the only execution mode; no real orders or real-money path.
- Backtest and paper results are research output, not profitability claims.
- Untrained/uncalibrated ML predictions are rejected by the live gate; provision
  an independently trained/calibrated model before expecting live signals.
- Yahoo Finance is delayed; free data sources can lag or have gaps.
- VaR/CVaR are empirical estimates, not worst-case bounds.
- Paper fills do not model order-book depth, queue position or borrow costs.
- SQLite is single-host; concurrent writer testing is limited.
- Dashboard is a local research tool, not a hardened public service.
- Legacy same-bar-close backtests (`execution_delay_bars=0`) are not directly
  comparable to default next-bar-open results without stating the assumption.
