# Remaining Issues

**Date:** 2026-12-13 (updated after the v1.1.0 engineering pass)
**Branch:** `v1.1.0-engineering`

> **v1.1.0 update:** nine modules were fixed and 36 regression tests added; the
> full suite is green at **676 passed**. The detailed, current list lives in
> [`reports/19_REMAINING_ISSUES.md`](reports/19_REMAINING_ISSUES.md). The new
> high-priority open items are: the live path uses the 6-expert inline council
> rather than the 15-agent `CouncilOrchestrator`, ML uncertainty heads are
> untrained, and Socket.IO is not authenticated. Socket/docker/type-check items
> below remain accurate.

This file lists everything still open after the completion pass. Items are
grouped by whether they **block a release**, are **deferred engineering work**,
or are **known limitations** that should stay documented. It was originally
written for `v1.0.0` on 2026-12-11.

---

## 1. Release blockers

**None.** `v1.0.0` was released on 2026-12-11 after the merge commit
`6404063` passed the full CI matrix on `main` (run `48744481993`): lint,
compile, test against TimescaleDB, smoke-api, security on 3.10 and 3.11, and
the Docker build.

### Resolved in this pass

| Item | Resolution | Evidence |
|:--|:--|:--|
| Docker build unverified | `docker compose build` passed in CI | run `48694325524`, `docker` job success |
| Python 3.11+ audit not run | Audited in CI on 3.11.18: 0 actionable, 4 blocked `orjson` (no fix) | `security (3.11)` job success |
| Social preview missing | `docs/social-preview.png` (1280×640) added with generator | `scripts/make_social_preview.py` |

> The social card still has to be **uploaded** manually under
> Settings → General → Social preview; GitHub has no REST API for that field.


---

## 2. Dependency advisories with no installable fix

These are tracked, not hidden. The CI audit gate reports them without failing
because no installable patch exists for the running interpreter.

**Verified on the recommended interpreter (Python 3.11.18):** 0 actionable,
**4 blocked advisories, all `orjson`** (no patched release published). The
Pillow/soupsieve/filelock/tornado advisories are resolved there by the
version markers.

On the supported floor (Python 3.10.7) the same patched transitive releases are
not installable, so 97 advisories are reported as blocked:

| Package | Situation | Mitigation |
|:--|:--|:--|
| `orjson` | 4 advisories, no upstream patch on any interpreter | Not used directly; wait for upstream. |
| `pillow` | Patch (`13.0.0`) requires Python ≥3.11 | Marker installs it on 3.11+; on 3.10 there is no fix. |
| `soupsieve` | Patch requires Python ≥3.11 | Marker installs it on 3.11+; one additional advisory has no released patch. |
| `filelock` | Patch (`4.3.0`) requires Python ≥3.11 | Marker installs it on 3.11+. |
| `tornado` | Patch (`6.6.2`) requires Python ≥3.11 | Dev-only (Jupyter); marker installs it on 3.11+. |

**Decision:** keep Python 3.10 support, apply the markers, and recommend 3.11+
in the docs. Revisit dropping 3.10 when the upstream `orjson` fix lands.

---

## 3. Deferred engineering work

| Priority | Item | Notes |
|:--|:--|:--|
| High | Wire the 15-agent `CouncilOrchestrator` + `SignalIntegrityGate` into the live path | Live path currently runs a 6-expert inline council (see `reports/19`). |
| High | Train the uncertainty heads | They currently receive no loss term; exported std is not calibrated. |
| High | Split hub modules | `main.py` (1838 lines), `data_collector.py` (1921), `signal_generator.py` (1832), `adaptive_retraining.py` (1665). |
| High | Relocate validation scripts | `api_integration_validation.py` (3236), `focused_validation.py` (1029), `validation_test_suite.py` (806) overlap and live in the production root. |
| Medium | Lazy-import ccxt/sklearn in `signal_generator` | Remaining ~10 s startup is dominated by these imports. |
| Medium | End-to-end test for council → gate → risk → paper ledger | Uses a mocked feed; no current full-path integration test. |
| Medium | Type the signal boundary | Replace dict payloads with dataclasses to prevent key drift. |
| Medium | Add Socket.IO authentication | Current dashboard is a local tool; tokenless same-origin loopback by design. |
| Low | Unify execution paths | `order_executor.py` vs `monitoring_system/execution_engine.py`. |
| Low | Dashboard frontend tests | Python API is covered; the static JS/HTML is not. |
| Low | Batch SQLite writes | Use `executemany` for metric inserts. |

---

## 4. Test-suite caveats

- Three CLI smoke files are excluded from the default/CI test run:
  `tests/test_monitor_startup_smoke.py`, `tests/test_other_modes_smoke.py`,
  `tests/test_trade_mode_smoke.py`. They spawn full subprocesses and may touch
  the network; they run in the separate `smoke-api` job or via `make test-smoke`.
- Some ML tests are inherently slow (tens of seconds). They are bounded but
  still benefit from `--timeout=180` on slower machines.
- No coverage percentage is claimed; line coverage was not measured in this
  pass.

---

## 5. Known product limitations (documented, not defects)

- **No live trading.** There is no exchange order-placement path. Paper trading
  is the default and the only execution mode.
- **No profitability claim.** Backtests and paper results are research outputs,
  not evidence of future returns.
- **Yahoo Finance is delayed**, not a live feed.
- **Paper fills do not model order-book depth** or queue position.
- **VaR/CVaR are estimates**, not worst-case bounds.
- **Docker and TimescaleDB production tuning** are not load-tested.

---

## 6. Repository / process notes

- Branches must be merged via pull request; `main` is protected with
  `enforce_admins=true`.
- Obsolete Dependabot PRs (#6–#11, #13, #14) were closed as superseded by the
  consolidated manifests, so the dependency surface is one file.
- Do not merge or delete the private archive
  `axmedbadal/FinSight-AI-pre-oss-archive` without owner confirmation.
- The local `.env` may contain a development database password. It is
  git-ignored and was not committed; rotate it if it was ever shared.
