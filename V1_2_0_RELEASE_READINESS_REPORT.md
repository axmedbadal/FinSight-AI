# FinSight AI v1.2.0 — Release Readiness Report

> **Status updated (2026-12-27):** This is the 2026-12-20 readiness snapshot. Later hardening commits `40df9f2`, `19e7570` and `b20d209` were pushed to `origin/v1.2.0-deps-ci-hardening`; draft PR #21 is open against `main` (`main` remains `3858115`); remote CI run `52031925650` on `b20d209` completed **success** across all 11 jobs (lint, typecheck, compile, SAST, security/smoke-api/test on 3.10 and 3.11.15, and Docker build/compose/health/backend assertion/teardown). Release verdict remains **NOT READY FOR RELEASE**; current blockers and evidence are in `V1_2_0_RELEASE_BLOCKER_REPORT.md`, `SECURITY_REMEDIATION_REPORT.md`, `DOCKER_TIMESCALEDB_VERIFICATION.md` and `UPDATED_REMAINING_ISSUES.md`.

**Date:** 2026-12-20
**Verified branch:** `v1.2.0-engineering` at `99db06b345b5591fad8bf32bd19cc2dccd617dd2`
**Expected base / `main`:** `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c`
**Scope:** Independent release-readiness verification of the existing v1.2.0
engineering work. No implementation, push, PR update, merge, tag, release,
deploy, GitHub setting/secret change or `main` modification was performed.
No application source code, tests or infrastructure files were modified.

**Overall verdict: NOT READY FOR RELEASE. Safe to push for maintainer review
only after the maintainer decides what to do with the unexpected
`ROADMAP.md` working-tree edit.**

---

## 1. Executive summary

The eight expected commits exist, in order, on `v1.2.0-engineering`, and
`main` is untouched at `3858115`. The core code changes and the previously
recorded test evidence are credible and largely supported by the repository:
the live signal path fails closed to `HOLD`, the dashboard has authenticated
API/Socket.IO routes plus a minimal unauthenticated `/healthz`, the Docker
healthcheck now probes `/healthz`, and the CI workflow parses with the eight
reported jobs.

However, the release is **not ready** because:

1. **Working tree is not clean.** `ROADMAP.md` has an uncommitted edit
   (`# Roadmap` → `ioe# Roadmap`) that is not one of the eight expected
   commits. This must be resolved by the maintainer; it was left untouched.
2. **No remote CI has run for these commits.** The branch has never been
   pushed; `origin` has only `main` at `3858115`.
3. **Python 3.11 was not installed or tested locally**, and CI has no Python
   3.11 test job — only a 3.10 full test job and a 3.10/3.11 dependency-audit
   matrix.
4. **Docker build/runtime and PostgreSQL/TimescaleDB E2E were not executed**
   locally (no Docker CLI/daemon, no local PostgreSQL/TimescaleDB).
5. **A dependency marker is incorrect.** `requirements.txt` uses
   `soupsieve>=4.1.4,<5.0.0; python_version >= "3.11"`, but soupsieve 4.1.4
   requires Python **>=3.11.5**. The reports' claim that the marker installs
   the patched floor on "Python 3.11+" is therefore inaccurate for
   3.11.0–3.11.4. (Pillow, filelock and tornado floors are consistent with
   their `>=3.11` markers; tornado is in `requirements-dev.txt`, not
   `requirements.txt`.)
6. **Live exchange connectivity and production ML calibration remain
   unverified.** The code mitigates this by failing closed, but no release
   claim of live-trading or calibrated-production-ML readiness is supported.

The branch is **safe to push to a remote feature branch for maintainer
review** (no secrets or unexpected commits were found in the eight commits),
but the dirty `ROADMAP.md` should be resolved first so the pushed/PR state is
intentional. It should **not** be merged, tagged or released until the
blockers in §9 are cleared.

### Gate summary

| Gate | Status | Evidence |
|:--|:--|:--|
| Expected branch and commit chain | **PASS** | `git rev-list --count main..HEAD` = 8; all eight SHAs present in order |
| `main` untouched | **PASS** | `main` and `origin/main` both `3858115`; `main` is ancestor of HEAD |
| Clean working tree | **FAIL** | Only `ROADMAP.md` modified (`# Roadmap` → `ioe# Roadmap`) |
| No unexpected commits | **PASS** | Exactly the eight expected commits on `main..HEAD` |
| Report claims vs source/tests/CI | **PASS with corrections** | Corrections listed in §3 |
| Previously recorded full pytest | **PASS (prior evidence)** | Log tail: `870 passed, 8 warnings in 382.43s`; not rerun in full |
| Targeted tests personally rerun | **PASS** | 118 passed (requirements/signal gate/risk/paper), 34 passed (auth/security/live council) |
| Ruff / compile / import smoke / mypy / Bandit high-high | **PASS** | Personally rerun this audit; all exit 0 |
| Secret scan evidence | **PASS (prior evidence)** | Converted JSON has 0 findings in 0 files; 321-file count not independently recounted |
| Dependency audit (Python 3.10.7) | **PASS (prior evidence)** | Prior log: exit 0, 277 resolved, 0 actionable, 93 blocked advisories; not rerun |
| Python 3.10 compatibility | **PASS (local 3.10.7)** | Tests/imports/compile run on 3.10.7 |
| Python 3.11 compatibility | **BLOCKED** | No local Python 3.11; remote CI not run; soupsieve marker mismatch |
| Dependency marker correctness | **FAIL** | `soupsieve` marker `>=3.11` is lower than 4.1.4's `Requires-Python >=3.11.5` |
| CI workflow configuration | **PASS (parse)** | YAML parse: 8 jobs, docker has 4 steps; `test` job has no 3.11 matrix |
| Remote CI execution | **BLOCKED** | Branch unpushed; no remote run for these commits |
| `/healthz` implementation and Docker healthcheck | **PASS (source/tests)** | Unauthenticated minimal `GET /healthz`; Dockerfile probes it; regression tests passed |
| Docker build/runtime smoke | **BLOCKED** | `docker` unavailable locally; CI job not executed |
| PostgreSQL/TimescaleDB integration | **BLOCKED** | No local PostgreSQL/TimescaleDB; local tests use SQLite; CI service not executed |
| Fail-closed live path / no uncalibrated ML approval | **PASS (source/tests)** | Missing orchestrator/meta-labeler/gate failure yields `HOLD`; 34 targeted tests passed |
| Live exchange feed validation | **BLOCKED** | No live network/feed validation performed |
| Production ML calibration | **BLOCKED / NOT VERIFIED** | Mechanics tested with fixtures only; untrained/uncalibrated models rejected |
| Overall release readiness | **FAIL / BLOCKED** | Multiple release blockers open (§9) |

---

## 2. Git and commit verification

Personally verified on 2026-12-20:

| Check | Result |
|:--|:--|
| Current branch | `v1.2.0-engineering` |
| HEAD | `99db06b345b5591fad8bf32bd19cc2dccd617dd2` |
| `main` / `origin/main` | `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c` (unchanged) |
| Commit count `main..HEAD` | `8` |
| Commit list in order | `ec6c4a1`, `7bee834`, `a1d45a7`, `35469a0`, `e1ccfa9`, `d468d1c`, `87a7829`, `99db06b` |
| `main` ancestor of HEAD | yes (`git merge-base --is-ancestor main HEAD` exit 0) |
| Tags | `v1.0.0`, `v1.1.0` (no v1.2.0 tag) |
| Remote heads (`git ls-remote --heads origin`) | `refs/heads/main` at `3858115`; no `v1.2.0-engineering` remote branch |
| Working tree | **not clean**: ` M ROADMAP.md` |
| `ROADMAP.md` diff | `1 insertion, 1 deletion`: `# Roadmap` → `ioe# Roadmap`; file mtime 2026-12-20 04:37 |
| Diff stat `main..HEAD` | 60 files changed, +6367 / −1768 |

All eight commits exist locally and match the commit map in
`V1_2_0_ENGINEERING_AUDIT.md` (file lists were spot-checked with
`git show --stat`). No unexpected commits exist. The only unexpected local
change is the uncommitted `ROADMAP.md` corruption/edit, which is not part of
either the committed work or the reports. It was **not** reset or
modified during this audit.

---

## 3. Engineering report review

### 3.1 Claims confirmed

- **Commit/report status:** Reports accurately state that the seven code
  commits plus documentation commit exist locally, are not pushed, have no
  PR/merge/tag/release, and have no remote CI run.
- **Test evidence:** The full pytest log tail matches
  `870 passed, 8 warnings in 382.43s (0:06:22)` with the three CLI smoke
  files excluded as stated.
- **Dependency audit evidence:** The prior audit log shows exit 0, 277
  resolved dependencies, 0 actionable advisories, and 93 blocked advisories
  (`filelock 4.1.0` 44, `pillow 12.3.0` 42, `soupsieve 2.10` 3,
  `tornado 6.5.10` 4).
- **Secret-scan evidence:** The converted detect-secrets JSON contains
  0 findings across 0 files with results. (The "321 files scanned" count
  comes from the prior report and was not independently recounted.)
- **CI YAML:** Parses successfully; 8 jobs (`lint`, `typecheck`, `compile`,
  `test`, `smoke-api`, `security`, `sast`, `docker`); docker job has 4
  steps and probes `/healthz`.
- **Docker healthcheck fix:** `Dockerfile` healthcheck calls
  `http://localhost:5000/healthz`; `monitoring_api.py` defines an
  unauthenticated `/healthz` returning `{"status":"ok"}` outside `/api/`
  and `/admin/`; targeted auth/security tests passed.
- **Fail-closed live path:** `signal_generator.py` documents and implements
  fail-closed `HOLD` on missing/unavailable council v2, uncalibrated
  meta-labeler, or gate rejection. `main.py` refuses paper trade execution
  when `RiskManager` is unavailable rather than using mock approval.
- **Single-process rate limiter:** `monitoring_system/rate_limiter.py` is
  explicitly a thread-safe, single-process in-memory limiter; dashboard
  token is stored in `localStorage` as documented.

### 3.2 Inaccuracies and ambiguities found

1. **`SECURITY_AUDIT.md` §2 dependency-audit row — incorrect marker claim.**
   It says the marker lines in requirements install patched floors
   (`pillow>=13.0.0`, `soupsieve>=4.1.4`, `filelock>=4.3.0`,
   `tornado>=6.6.2`) "on Python 3.11+". PyPI metadata checked during this
   audit shows:
   - `soupsieve==4.1.4` has `Requires-Python: >=3.11.5` (all 4.1.4+ releases
     require >=3.11.5), while `requirements.txt` gates it on
     `python_version >= "3.11"`. On Python 3.11.0–3.11.4 pip cannot resolve
     `soupsieve>=4.1.4`, so installation fails.
   - `tornado>=6.6.2` is in **`requirements-dev.txt`**, not
     `requirements.txt`; the report's phrasing "marker lines in requirements"
     conflates the two files. It is a dev/Jupyter transitive pin, not a
     runtime requirement.
   - `pillow==13.0.0` and `filelock==4.3.0` do require `>=3.11`, matching
     their markers.
2. **`V1_2_0_ENGINEERING_AUDIT.md` §2.2 note — inaccurate installed-package
   statement.** It says "No package was installed from PR #20 targets locally
   except the marker-gated ranges." The current local Python 3.10.7
   environment has `soupsieve 2.5`, `pandas 2.0.3`, `numpy 1.26.4`,
   `pillow 10.2.0`, `filelock 3.13.1`, `tornado 6.5.2`, which are older than
   the marker-gated 3.11 floors and do not indicate a marker-range install.
   In particular `pandas 2.0.3` is below the declared
   `pandas>=2.3.0,<3.0.0` Python 3.10 range. The sentence should say no
   PR #20 target package was installed locally and the local environment was
   not recreated from the edited requirements.
3. **`V1_2_0_ENGINEERING_AUDIT.md` §2.3 — `test` job "existing matrix"
   wording.** The CI `test` job has no `strategy.matrix`; it runs only on
   Python 3.10 with the TimescaleDB service. Only the `security` job has a
   `["3.10", "3.11"]` matrix. The report should not imply the test suite runs
   on both Python versions in CI.
4. **Local test environment caveat.** `python -m pip check` exits 1 in the
   local global Python 3.10.7 environment due to numerous unrelated packages
   (e.g., `lumibot`, `quantfreedom`, `tensorflow-intel`, `vectorbt`,
   `web3`). The previous 870-pass run used this shared environment, not a
   clean requirements-faithful venv. This does not invalidate the test
   results, but the clean-environment gate must come from CI (or a fresh
   virtual environment).
5. **Stale report dates relative to current tree.** Reports are dated
   2026-12-19; the `ROADMAP.md` modification is timestamped 2026-12-20
   04:37 and is not mentioned in any report. Release notes/checklist should
   be updated by the maintainer once the working tree is resolved.

No evidence was found that any report fabricated a passing check, but the
three wording/metadata issues above should be corrected before publication.

---

## 4. Test evidence

### 4.1 Previously completed (not rerun in full during this audit)

| Check | Result | Source |
|:--|:--|:--|
| Full pytest (3 CLI smoke files excluded, same as CI) | `870 passed, 8 warnings in 382.43s (0:06:22)` | Prior log `full-pytest-final.log` |
| Baseline on `3858115` | `759 passed, 4 skipped, 59 warnings in 365.82s` | Prior report |
| Dependency audit on Python 3.10.7 | exit 0; 277 resolved; 0 actionable; 93 blocked advisories | Prior log `audit-after.log` |
| detect-secrets + script gate | 0 findings across 321 reported tracked/new files | Prior JSON `detect-secrets-utf8.json`; JSON parsed this audit: 0 findings |
| Broader Bandit medium/low scan | Prior totals: high 0, medium 60, low 210 (exit 1 informational, not CI gate) | Prior report |

The full suite was not rerun because no source change was made and the
previously recorded run is within one day of this audit.

### 4.2 Personally rerun during this audit (lightweight)

| Check | Command | Result |
|:--|:--|:--|
| Requirements + signal gate + risk + paper accounting tests | `python -m pytest tests/test_requirements_parse.py tests/unit/test_signal_integrity_gate.py tests/unit/test_risk_gate.py tests/unit/test_paper_accounting.py -q` | **118 passed in 17.31s** |
| Monitoring auth + security hardening + live council integration | `python -m pytest tests/unit/test_monitoring_auth.py tests/unit/test_security_hardening.py tests/unit/test_live_council_v2_integration.py -q -p no:cacheprovider` | **34 passed in 44.76s** |
| Ruff | `python -m ruff check .` | `All checks passed!` (exit 0) |
| Compile (core + packages) | `python -m compileall -q main.py signal_generator.py signal_integrity_gate.py council_v2.py risk_manager.py order_executor.py ml_trainer.py meta_labeler.py backtester.py monitoring_system` and `python -m compileall -q finsight_ai monitoring_system scripts` | exit 0 both |
| Import smoke | `python scripts/import_smoke.py` | `Import smoke OK: 20 core modules imported.` (exit 0) |
| Incremental strict mypy | `python -m mypy --config-file mypy.ini monitoring_system/rate_limiter.py signal_integrity_gate.py meta_labeler.py` | `Success: no issues found in 3 source files` (exit 0) |
| Bandit high/high | `python -m bandit -r . -lll -iii -x "./.git,./tests,./venv,./.venv,./output,./data,./logs,./models" -q` | exit 0, no high/high findings |
| CI YAML parse | `yaml.safe_load('.github/workflows/ci.yml')` | 8 jobs; docker 4 steps |
| Local environment consistency | `python -m pip check` | **exit 1** due to unrelated global packages; environment is not clean |

---

## 5. Python compatibility

- **Python 3.10:** Local interpreter is Python 3.10.7 only (`py -0p` showed
  only `-3.10-64`). Core tests, compile, imports, Ruff, mypy and Bandit pass
  on 3.10.7. The prior dependency audit on 3.10.7 reports 93 blocked
  advisories whose patched releases require Python >=3.11.
- **Python 3.11:** **BLOCKED / NOT VERIFIED.** No Python 3.11 interpreter
  is installed locally. The branch has not been pushed, so the CI
  `security` 3.11 audit job has never run. The full test suite has no
  Python 3.11 job in CI.
- **Marker correctness:** pandas (`<3.11` vs `>=3.11`), NumPy (`<3.11` vs
  `>=3.11`), Pillow (`>=3.11`), filelock (`>=3.11`) and tornado
  (`requirements-dev.txt`, `>=3.11`) are consistent with their floors'
  `Requires-Python`. **`soupsieve>=4.1.4,<5.0.0; python_version >= "3.11"`
  is not:** 4.1.4 requires `>=3.11.5`. On 3.11.0–3.11.4 dependency
  resolution will fail. Required correction (maintainer authorization
  needed):
  `soupsieve>=4.1.4,<5.0.0; python_version >= "3.11.5"` (or raise the floor
  to `>=4.1.5` and use the same `>=3.11.5` marker). The existing
  `test_requirements_parse.py` tests passed but do not cover this
  `Requires-Python` boundary.

---

## 6. CI verification

### 6.1 Configuration review (PASS)

`.github/workflows/ci.yml` parses and defines 8 jobs:

| Job | Python | Notes |
|:--|:--|:--|
| `lint` | 3.10 | `ruff check .` |
| `typecheck` | 3.10 | incremental strict mypy on 3 files |
| `compile` | 3.10 | `py_compile main.py` + `compileall` packages |
| `test` | 3.10 | TimescaleDB service; excludes 3 CLI smoke files |
| `smoke-api` | 3.10 | monitoring API + startup smoke tests |
| `security` | matrix 3.10, 3.11 | `pip-audit` via `scripts/audit_dependencies.py`; uploads JSON |
| `sast` | 3.10 | Bandit high/high + detect-secrets gate; uploads JSON |
| `docker` | — | depends on lint/typecheck/compile/test/smoke-api; `docker compose build`, `up -d`, polls `/healthz`, logs on failure, `down -v` |

`actions/upload-artifact@v7` is used in `security` and `sast` upload steps.
No workflow syntax errors were found.

**Gap:** the full test suite is only executed on Python 3.10. A Python 3.11
test job (or a 3.10/3.11 test matrix) is recommended before claiming full
3.11 support, especially since the 3.11 marker path selects pandas 3.1.2 /
NumPy 2.4.6 and newer transitive packages that were never executed locally.

### 6.2 Remote execution (BLOCKED)

No remote CI run exists for `v1.2.0-engineering`. `git ls-remote` shows only
`main` at `3858115`. The PR #20 check conclusions cited in the audit are
about the Dependabot PR, not this branch.

---

## 7. Docker and database verification

### 7.1 Configuration / source (PASS)

- `Dockerfile` exposes ports 5000/5050 and defines
  `HEALTHCHECK ... urllib.request.urlopen('http://localhost:5000/healthz', timeout=3)`.
- `monitoring_system/monitoring_api.py` defines `/healthz` returning
  `{"status":"ok"}` with HTTP 200, outside the `/api/` and `/admin/`
  auth/rate-limit prefixes, so it is reachable without a token.
- `tests/unit/test_monitoring_auth.py` and `test_security_hardening.py`
  passed (part of the 34-test targeted run).
- `docker-compose.yml` uses `timescale/timescaledb:latest-pg16`, requires
  `DB_PASSWORD`, checks `pg_isready`, and wires `DATABASE_URL` into the app.
- CI `test` job declares the TimescaleDB service; CI `docker` job builds,
  starts, probes `/healthz` for up to 60s and tears down.

### 7.2 Runtime execution (BLOCKED)

- Local `docker` CLI/daemon is unavailable; no image build, compose startup,
  container healthcheck or log verification was performed.
- Local PostgreSQL/TimescaleDB is unavailable (`psql` not present). Local
  tests are SQLite-backed (as stated in `TEST_VERIFICATION_REPORT.md`).
- Consequently the PostgreSQL/TimescaleDB integration path, migrations,
  and the container `/healthz` probe have **not** been executed end-to-end
  for these commits.

---

## 8. Security and operational risks

| Risk | Classification | Explanation |
|:--|:--|:--|
| Single-process in-memory rate limiter | **Acceptable documented risk** (future improvement for multi-worker) | `monitoring_system/rate_limiter.py` is explicitly designed for the single-process local dashboard. It is not a distributed edge/WAF control; behind multiple workers or a public deployment, per-process limits do not aggregate. Documented in `SECURITY_AUDIT.md`; acceptable for the documented local/research threat model. |
| Dashboard token stored in `localStorage` | **Acceptable documented risk** for local research use; future improvement for hosted deployments | `dashboard.html` stores `finapi_token` in `localStorage`. This is readable by any XSS on the origin. Acceptable for locally served single-user dashboard; for network exposure, set `FINAPI_TOKEN`, terminate TLS, and prefer an HttpOnly cookie/session design later. |
| Medium/low Bandit findings | **Future improvement** | High-severity/high-confidence scan is clean (exit 0). Prior broader scan reports 0 high, 60 medium, 210 low; these were not triaged as blocking and should be burned down over time. |
| Lack of DAST and fuzzing | **Future improvement** | No dynamic application security testing or fuzzing in CI. SAST, secret scanning, dependency audit and unit auth tests exist, but runtime HTTP/Socket.IO fuzzing and DAST would strengthen assurance for future releases. |
| Python 3.10 dependency advisories (filelock 44, pillow 42, soupsieve 3, tornado 4) | **Acceptable documented risk ONLY if release documents Python 3.11+ as recommended/required for patched deps and CI 3.11 audit passes; otherwise release blocker for 3.10 deployments** | Patched releases require Python >=3.11 (soupsieve >=3.11.5), so Python 3.10 cannot install them. The 3.10 path remains supported for compatibility, but users cannot remediate those advisories while staying on 3.10. This must be explicitly stated in release notes and verified by the CI 3.11 audit. |
| soupsieve marker `>=3.11` vs `Requires-Python >=3.11.5` | **Release blocker (packaging correctness, low severity)** | Contradicts PyPI metadata and the report's own claim; fails install on Python 3.11.0–3.11.4. Fix is a one-line marker change, but it changes a committed file and therefore requires maintainer authorization. |
| Unverified live exchange feeds | **Release blocker for any live-trading claim**; acceptable documented risk only if v1.2.0 is explicitly scoped to paper/research mode and fails closed | `signal_generator.py` fails closed on missing/stale data and starts feed health as DEGRADED, but no real Binance/Yahoo connectivity, WebSocket lifecycle or network failure path was exercised. Release notes must not claim validated live operation without a read-only/paper live smoke test. |
| Production ML model calibration | **Acceptable documented risk (because gate fails closed); future improvement** | Uncertainty/calibration mechanics are tested with synthetic fixtures only; no production model is trained on real history. The live gate rejects uncalibrated meta-labeler predictions (`meta_labeler_uncalibrated` → `None` → `HOLD`). Do not claim calibrated production ML performance. |
| Unclean `ROADMAP.md` edit | **Release blocker (process/hygiene)** | Unexpected uncommitted modification; must be deliberately reverted or committed by the maintainer. Untouched during this audit. |
| Remote CI not executed | **Release blocker** | No lint/typecheck/compile/test/smoke/security-3.10/security-3.11/SAST/docker evidence for these commits. |
| Docker runtime smoke not executed | **Release blocker** | `/healthz` config is correct but container build/start/healthcheck is unverified. |
| PostgreSQL/TimescaleDB E2E not executed | **Release blocker** | CI test service exists but has not run; local tests use SQLite only. |
| Python 3.11 install/import/audit not executed | **Release blocker** | Only Python 3.10.7 available locally; CI matrix not run. |

---

## 9. Outstanding release blockers

1. **Resolve the uncommitted `ROADMAP.md` modification** so the working tree
   is clean and the intended commit history is unambiguous.
2. **Fix the `soupsieve` marker** to `python_version >= "3.11.5"` (or adjust
   the floor accordingly) and correct the report wording about tornado being
   in `requirements-dev.txt` and the local-install statement.
3. **Push `v1.2.0-engineering` and run remote CI**, including both
   Python 3.10 and 3.11 dependency-audit jobs, SAST, and the Docker
   `compose up` + `/healthz` smoke job. Add a Python 3.11 test job/matrix if
   full 3.11 runtime support is claimed.
4. **Verify a clean Python 3.10 environment** from `requirements.txt` +
   `requirements-dev.txt` (`pip check`, import smoke, pytest) so evidence is
   not dependent on the shared global environment.
5. **Verify Python 3.11 locally or in CI**: install, `pip check`, import
   smoke, tests and dependency audit.
6. **Verify Docker build and runtime** (`docker compose build`, `up -d`,
   `curl /healthz`, `docker compose down -v`).
7. **Verify PostgreSQL/TimescaleDB integration** (CI test job or local
   compose DB with `DATABASE_URL`).
8. **Decide the release scope**: if v1.2.0 is a paper/research release with
   live gates fail-closed, document that live feeds and production ML
   calibration are unverified and must remain disabled/unused. Otherwise,
   run live-feed smoke tests and real-history ML calibration validation
   before release.
9. **Maintainer review** of the corrected reports and release notes, then
   explicit authorization to merge, tag and publish.

---

## 10. Exact next actions for the maintainer

All commands are for the **maintainer** to run after reviewing this report.
They were not executed during this audit.

1. **Inspect and resolve the unexpected `ROADMAP.md` edit** (choose one;
   do not lose intentional work):
   ```powershell
   git diff -- ROADMAP.md
   # Option A: revert the unexpected corruption
   git restore -- ROADMAP.md
   # Option B: if intentional, commit it separately with a clear message
   # git add ROADMAP.md; git commit -m "docs: ..."
   git status --short
   ```
2. **Authorize and apply the marker correction** in `requirements.txt`
   (one-line fix):
   ```text
   soupsieve>=4.1.4,<5.0.0; python_version >= "3.11.5"
   ```
   (or `soupsieve>=4.1.5,<5.0.0; python_version >= "3.11.5"` to match
   PR #20's reviewed target). Update `SECURITY_AUDIT.md` and
   `V1_2_0_ENGINEERING_AUDIT.md` wording (soupsieve boundary, tornado in
   `requirements-dev.txt`, no local PR #20 target installation, CI `test`
   job has no matrix). Optionally add a Python 3.11 test job/matrix to
   `.github/workflows/ci.yml`. Because this adds a ninth commit, confirm
   whether the maintainer wants a new commit or to authorize rebasing the
   final docs/code commits (history rewrite requires explicit approval).
3. **Verify clean environments locally (if desired before pushing):**
   ```powershell
   # Python 3.10 clean venv
   py -3.10 -m venv .venv310
   .\.venv310\Scripts\python -m pip install -r requirements.txt -r requirements-dev.txt
   .\.venv310\Scripts\python -m pip check
   .\.venv310\Scripts\python scripts\import_smoke.py
   .\.venv310\Scripts\python -m pytest tests -q --timeout=180 `
     --ignore=tests/test_monitor_startup_smoke.py `
     --ignore=tests/test_other_modes_smoke.py `
     --ignore=tests/test_trade_mode_smoke.py -p no:cacheprovider

   # Python 3.11 clean venv (after 3.11 is installed)
   py -3.11 -m venv .venv311
   .\.venv311\Scripts\python -m pip install -r requirements.txt -r requirements-dev.txt
   .\.venv311\Scripts\python -m pip check
   .\.venv311\Scripts\python scripts\import_smoke.py
   .\.venv311\Scripts\python -m pytest tests -q --timeout=180 `
     --ignore=tests/test_monitor_startup_smoke.py `
     --ignore=tests/test_other_modes_smoke.py `
     --ignore=tests/test_trade_mode_smoke.py -p no:cacheprovider
   .\.venv311\Scripts\python scripts\audit_dependencies.py -r requirements.txt -r requirements-dev.txt --json audit-311.json
   ```
4. **Push the feature branch and open a PR for review (not merge):**
   ```powershell
   git status --short          # confirm only intended changes
   git push -u origin v1.2.0-engineering
   # Open PR against main; do not merge until all checks pass.
   ```
5. **Watch all 8 CI jobs** on the pushed commit and earliest-green review:
   - `lint`, `typecheck`, `compile`, `test`, `smoke-api`;
   - `security (3.10)` and `security (3.11)`: confirm 0 actionable and
     inspect downloaded `pip-audit-report-*.json`;
   - `sast`: confirm Bandit high/high clean and detect-secrets 0 findings;
   - `docker`: confirm build, compose up, `/healthz` probe, teardown all pass.
6. **Optional local Docker smoke** (requires Docker Desktop/daemon and
   `DB_PASSWORD`):
   ```powershell
   $env:DB_PASSWORD = "choose-a-strong-password"
   docker compose build
   docker compose up -d
   Start-Sleep -Seconds 15
   curl.exe -fsS http://localhost:5000/healthz
   docker compose ps
   docker compose logs --tail=200
   docker compose down -v
   ```
7. **PostgreSQL/TimescaleDB E2E** (once CI `test` job runs or locally with
   compose DB):
   ```powershell
   $env:DATABASE_URL = "postgresql://postgres:choose-a-strong-password@localhost:5432/finsight"
   python -m pytest tests/integration tests/test_db_recovery.py -q --timeout=180
   ```
8. **Live-feed and ML scope decision:** If claiming live or production ML
   readiness, perform a read-only/dry-run/paper smoke test against live
   Binance/Yahoo endpoints (no real orders) and a chronological real-history
   training/calibration run (`ml_trainer.py` / `meta_labeler.py`), tracking
   ECE/coverage/backtest metrics. Otherwise keep the live path fail-closed,
   leave meta-labeler uncalibrated (`HOLD`), and state the limitation in
   release notes.
9. **Final release actions (only after all gates are green and maintainer
   approves):** merge PR into `main`, tag `v1.2.0`, publish GitHub release,
   and complete the manual OSS-1 social preview upload. Do not modify
   PR #19 or PR #20 until explicitly decided.

---

## Appendix — Audit hygiene

- Files created by this audit:
  `V1_2_0_RELEASE_READINESS_REPORT.md` (untracked; intentionally not
  committed so the eight-commit chain is preserved).
- Files modified by this audit: none.
- Pre-existing uncommitted change left untouched: `ROADMAP.md`
  (`# Roadmap` → `ioe# Roadmap`).
- Remote actions performed: none. No push, remote branch creation, PR
  creation/modification, merge, tag, release, deploy, or GitHub
  settings/secrets changes. `main` remains `3858115` locally and remotely.

---

## Appendix B - Post-audit dependency/CI hardening update (2026-12-21)

Follow-up work was performed on the separate branch
`v1.2.0-deps-ci-hardening`, created from `v1.2.0-engineering` at `99db06b`
(`origin/main` and `main` remain `3858115`; PR #19 and PR #20 remain open and
untouched; no push/merge/tag/release). The original report above is retained as
the 2026-12-20 audit snapshot; the findings below supersede its stale items.

### B.1 Findings addressed

1. **SoupSieve marker fixed.** `requirements.txt` now declares
   `soupsieve>=4.1.4,<5.0.0; python_full_version >= "3.11.5"`. The floor
   `4.1.4` is preserved. `python_full_version` is required because PEP 508
   `python_version` is only `3.11` on all 3.11.x releases, so the literal
   `python_version >= "3.11.5"` suggested above would be false everywhere.
   Python 3.11.0-3.11.4 cannot install patched SoupSieve; BeautifulSoup4
   resolves SoupSieve 3.0.1 there (predating the 3.0.2 fixes). This residual
   gap and the unchanged Python 3.10 advisory gaps are documented in
   `SECURITY_AUDIT.md`, `REMAINING_ISSUES.md` and
   `DEPENDENCY_COMPATIBILITY_REPORT.md`.
2. **CI Python 3.11 test coverage added.** `.github/workflows/ci.yml` `test`
   job now runs a non-fail-fast matrix `["3.10", "3.11.9"]`, preserving the
   TimescaleDB service, dependency install, `pip check`, import smoke,
   exclusions and test command. The `security` matrix is aligned to
   `["3.10", "3.11.9"]`.
3. **PR #20 reviewed, not merged.** All 52 updates were classified in
   `DEPENDENCY_COMPATIBILITY_REPORT.md`: 12 unmarked target floors require
   Python >=3.11 and break 3.10, 2 are marker-gated (`filelock`, `soupsieve`),
   and 38 are metadata-compatible but several are unverified major upgrades.
4. **Clean-environment verification.** Clean `uv` venvs were created outside
   the repository for Python 3.10.20 and 3.11.15. Install, `pip check`, import
   smoke, compile, Ruff, requirements regression tests, full pytest and
   dependency audit were executed; exact commands/outputs are in
   `PYTHON_311_CI_VERIFICATION.md`. Full pytest: **867 passed, 1 skipped** on
   each interpreter (the skip is the optional Playwright browser module).
5. **Fresh-install compatibility fix.** `python-socketio 5.20.0` returns a
   disconnected test client instead of raising `ConnectionRefusedError` on a
   rejected handshake; the two affected tests were updated to assert
   disconnection for either library behavior. Authentication itself was not
   weakened.
6. **Report wording corrected.** `SECURITY_AUDIT.md`,
   `V1_2_0_ENGINEERING_AUDIT.md`, `REMAINING_ISSUES.md` and
   `UPDATED_REMAINING_ISSUES.md` now record the corrected marker, clean-env
   results and remaining gaps.

### B.2 Original blockers status

| Original blocker | Current status |
|:--|:--|
| Dirty `ROADMAP.md` edit | **OPEN / preserved untouched** - still modified and uncommitted; not included in the hardening commit |
| SoupSieve marker incorrect | **RESOLVED locally** - corrected marker + regression test |
| Clean Python 3.10 environment | **VERIFIED locally** (3.10.20 clean venv; see verification report) |
| Python 3.11 local install/import/audit/tests | **VERIFIED locally** (3.11.15 clean venv; see verification report) |
| Remote CI on pushed commits | **NOT RUN / BLOCKED** - branch not pushed; push requires authorization |
| Docker build/runtime `/healthz` smoke | **NOT RUN** - Docker CLI unavailable locally; CI job not executed |
| PostgreSQL/TimescaleDB E2E | **NOT RUN locally** - no local server; CI service configured |
| Live exchange feeds / production ML calibration | **NOT VERIFIED** - fail-closed `HOLD` default remains |
| PR #19 / PR #20 | **UNTOUCHED** - open; PR #20 must not be merged as-is |

**Updated verdict: NOT READY FOR RELEASE.** Local hardening verification is
complete on both interpreters, but remote CI (including the new 3.11.9 test
matrix and 3.11.9 security audit), Docker runtime smoke, PostgreSQL/TimescaleDB
E2E and maintainer-authorized push/merge/tag/release remain outstanding.
`ROADMAP.md` remains an unrelated dirty file and is intentionally excluded from
the hardening commit.
