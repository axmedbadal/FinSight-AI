# Remaining Issues

**Date:** 2026-12-11
**Branch:** `engineering/completion-pass`

This file lists everything still open after the completion pass. Items are
grouped by whether they **block a release**, are **deferred engineering work**,
or are **known limitations** that should stay documented.

---

## 1. Release blockers

### 1.1 Docker build not verified locally

- **What:** `docker build` / `docker compose build` could not be executed on the
  maintainer's Windows machine — the Docker CLI is not installed.
- **What exists:** a `Dockerfile`, `docker-compose.yml`, `.dockerignore`, and a
  CI `docker` job that runs `docker compose build` after the required jobs pass.
- **Why it blocks:** a Docker badge and deployment instructions should not be
  claimed green until the build has actually run once.
- **Resolution:** let the CI `docker` job run on the pull request, or run
  `docker compose build` on any machine with Docker. If it fails, fix the
  `Dockerfile` before tagging.

### 1.2 Python 3.11+ dependency audit not run

- **What:** the audit gate was run on Python 3.10.7. The patched releases of
  Pillow, soupsieve, filelock and tornado require Python ≥3.11, so on 3.10 they
  are reported as blocked rather than fixed.
- **Why it blocks a *final* release:** we cannot claim the advisory set is clear
  on the recommended interpreter until it has been audited there.
- **Resolution:** run `python scripts/audit_dependencies.py -r requirements.txt
  -r requirements-dev.txt` under Python 3.11+ (locally or in a one-off CI job)
  and record the result. The `requirements.txt` markers already request the
  patched versions on 3.11+.

### 1.3 Social preview image missing

- **What:** GitHub social preview expects a 1280×640 PNG/JPG. The repository has
  an SVG banner but no raster social card.
- **Why it blocks polish, not code:** it does not affect functionality, but it is
  part of a professional release.
- **Resolution:** export a 1280×640 PNG from `docs/banner.svg` or add a
  dedicated card.

### 1.4 Release/tag authorization

- **What:** creating a GitHub release or pushing a tag requires the owner's
  explicit authorization.
- **Status:** not done. Recommended target is `v1.0.0-rc.1` until 1.1 and 1.2
  are green.

---

## 2. Dependency advisories with no installable fix

These are tracked, not hidden. The CI audit gate reports them without failing
because no installable patch exists for the running interpreter.

| Package | Situation | Mitigation |
|:--|:--|:--|
| `torch` | Advisories at audit time with no upstream patched release | Run only trusted model artefacts; do not load third-party `.pt` files. |
| `orjson` | Transitive advisories with no fix at audit time | Not used directly; wait for upstream. |
| `pillow` | Patch (`13.0.0`) requires Python ≥3.11 | Marker installs it on 3.11+; on 3.10 there is no fix. |
| `soupsieve` | Patch requires Python ≥3.11 | Marker installs it on 3.11+; one additional advisory has no released patch. |
| `filelock` | Patch (`4.3.0`) requires Python ≥3.11 | Marker installs it on 3.11+. |
| `tornado` | Patch (`6.6.2`) requires Python ≥3.11 | Dev-only (Jupyter); marker installs it on 3.11+. |

**Decision:** keep Python 3.10 support, apply the markers, and recommend 3.11+
in the docs. Revisit dropping 3.10 when the blockers above are cleared.

---

## 3. Deferred engineering work

| Priority | Item | Notes |
|:--|:--|:--|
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
- Obsolete Dependabot PRs (#6–#11) from before the manifest consolidation should
  be closed after the shims land, so the dependency surface is one file.
- Do not merge or delete the private archive
  `axmedbadal/FinSight-AI-pre-oss-archive` without owner confirmation.
- The local `.env` may contain a development database password. It is
  git-ignored and was not committed; rotate it if it was ever shared.
