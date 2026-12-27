# Python 3.11 CI & Compatibility Verification - v1.2.0 Hardening

> **Superseding verification note (updated 2026-12-27):** Authoritative follow-up
> results are in `V1_2_0_RELEASE_BLOCKER_REPORT.md`,
> `SECURITY_REMEDIATION_REPORT.md`, `DOCKER_TIMESCALEDB_VERIFICATION.md` and
> `UPDATED_REMAINING_ISSUES.md`. Key corrections: Python 3.11.15 audit
> reports **2 blocked no-fix advisories** (`pillow` CVE-2026-137940,
> `lightgbm` CVE-2026-92786), not 0; requirements tests are **25 passed** on
> both interpreters; full suites are **868 passed, 1 skipped** on both (with
> temp plain PostgreSQL 12.2); smoke-api is **33 passed, 2 skipped** on both;
> SoupSieve marker is now `python_full_version >= "3.11"` so 3.11.0-3.11.4 fail
> resolution fail-closed; `Dockerfile` base is now `python:3.11.15-slim`; CI
> `smoke-api` now has a `["3.10","3.11.15"]` matrix and Docker job asserts
> PostgreSQL backend. Hardening commits `40df9f2`, `19e7570`, `b20d209` and
> docs-only commits `1552a7d`, `4ed2c76` were
> pushed to `origin/v1.2.0-deps-ci-hardening`; draft PR #21 is open against
> `main` with head `4ed2c76`. Remote CI run `52031925650` on `b20d209` completed **success**
> (2026-12-27T00:45:12Z) across all 11 jobs (lint, typecheck, compile, SAST,
> security/smoke-api/test on 3.10 and 3.11.15, and Docker build/compose/
> `/healthz`/backend assertion/teardown); docs-only head `4ed2c76` also
> completed **success** in run `52153083074` (all 11 jobs green). Local Docker remains unavailable;
> real TimescaleDB extension/hypertable behavior (CI ran the TimescaleDB image
> but has no explicit extension/hypertable assertion), migration-script
> defects, built-image audit, live feeds, production ML calibration and
> residual advisory acceptance remain open. Release verdict remains **NOT READY
> FOR RELEASE** (see reports).

**Date:** 2026-12-21
**Branch:** `v1.2.0-deps-ci-hardening` (created from `v1.2.0-engineering` at `99db06b`; `origin/main` remains `3858115`)
**Scope:** SoupSieve marker correction, Python 3.10/3.11 dependency installation, test/lint/compile/import verification, dependency audit and CI matrix update.
**Release verdict:** **NOT READY FOR RELEASE.** The snapshot below is the 2026-12-21 local verification; later results (including green remote CI run `52031925650` and Docker compose smoke) are superseded by the top note and authoritative reports. No merge, tag or release was performed.

---

## 1. Environment

| Item | Value |
|:--|:--|
| Host | Windows, PowerShell, 4 logical CPUs |
| System Python | Python 3.10.7 (`C:\Users\Admin\AppData\Local\Programs\Python\Python310\python.exe`) |
| Python 3.11 | CPython 3.11.15 installed/downloaded by `uv 0.11.19` |
| Python 3.10 | CPython 3.10.20 downloaded by `uv 0.11.19` |
| Python 3.11 venv | `C:\Users\Admin\AppData\Local\Temp\opencode\venv311` (outside repository) |
| Python 3.10 venv | `C:\Users\Admin\AppData\Local\Temp\opencode\venv310` (outside repository) |
| Docker | **Unavailable** (`docker: command not found`) |

The clean venvs were created outside the repository so no environment artifacts are committed. The shared system Python 3.10.7 environment is not requirements-faithful (`pip check` fails on unrelated globally installed packages), so it is not used as clean-install evidence.

---

## 2. CI changes (updated 2026-12-26/27)

`.github/workflows/ci.yml`:

- `test` job has a non-fail-fast matrix `["3.10", "3.11.15"]` (initially `3.11.9`; changed in `19e7570` because setup-python does not offer `3.11.9` on Ubuntu 26.04).
- The existing TimescaleDB `postgres` service, dependency install command, `pip check`, import smoke, excluded CLI smoke files, test command, env and artifact steps are preserved.
- `security` matrix is now `["3.10", "3.11.15"]` so the audited patch release satisfies `soupsieve Requires-Python >=3.11.5`; comments corrected to `3.11.5+`.
- `smoke-api` matrix is now `["3.10", "3.11.15"]` with `pip check` before smoke tests.
- `docker` job adds a backend connectivity assertion (`PostgreSQL backend verified`) and supplies `DB_PASSWORD` to the always-run teardown (`b20d209`).

YAML parse verification (current):

```text
jobs: ['lint', 'typecheck', 'compile', 'test', 'smoke-api', 'security', 'sast', 'docker']
test matrix: {'python-version': ['3.10', '3.11.15']}
smoke-api matrix: {'python-version': ['3.10', '3.11.15']}
security matrix: {'python-version': ['3.10', '3.11.15']}
test service: ['postgres']
docker steps: 5 (build, start/health, backend assertion, teardown)
```

Remote verification: run `52031925650` on `b20d209` completed **success** across all 11 jobs (details in section 4.5); docs-only head `4ed2c76` also passed run `52153083074` with all 11 jobs green.

---

## 3. SoupSieve marker correction

Changed in `requirements.txt`:

```diff
-soupsieve>=4.1.4,<5.0.0; python_version >= "3.11"
+soupsieve>=4.1.4,<5.0.0; python_full_version >= "3.11.5"
```

- The patched floor `4.1.4` is preserved; no security floor was lowered.
- PyPI metadata: `soupsieve` 3.0.2+ and 4.x releases require Python `>=3.11.5`; 3.0.1 supports 3.11.0-3.11.4 but predates the 3.0.2 fixes.
- The literal target `python_version >= "3.11.5"` is invalid for patch gating: PEP 508 `python_version` evaluates to `"3.11"` on all 3.11.x releases, so it is false everywhere. `python_full_version` is required for the `3.11.5` boundary.
- On Python 3.11.0-3.11.4, BeautifulSoup4's own `soupsieve>=1.6.1` dependency resolves to SoupSieve 3.0.1 (last release supporting 3.11.0), which does not include the 3.0.2 fixes. This residual gap is documented, not hidden by lowering the floor.
- Python 3.10 remains unable to install the patched `filelock`, `pillow`, `soupsieve` or `tornado` releases.
- Regression test added: `tests/test_requirements_parse.py::test_patched_soupsieve_floor_selected_only_on_3115_plus` asserts the floor, `python_full_version` marker, and selection on 3.10.7, 3.11.4, 3.11.5, 3.11.9 and 3.12.9.

---

## 4. Verification results

### 4.1 Python 3.11.15 (clean venv)

| Check | Command | Result |
|:--|:--|:--|
| Interpreter | `& $py -V` | `Python 3.11.15` |
| Dependency install | `uv pip install --python ...\venv311\Scripts\python.exe -r requirements.txt -r requirements-dev.txt` | Installed 275 packages (`Resolved 275 packages in 1m 22s`; `Prepared 253 packages in 22m 06s`; `Installed 275 packages in 2m 48s`); post-marker-fix rerun: `Checked 63 packages in 17.19s`, exit 0, up to date |
| `pip check` | `& $py -m pip check` | `No broken requirements found.` (exit 0) |
| Requirements regression tests | `& $py -m pytest tests/test_requirements_parse.py -q -p no:cacheprovider` | `24 passed in 1.67s` (exit 0) |
| Import smoke | `& $py scripts/import_smoke.py` | `Import smoke OK: 20 core modules imported.` (exit 0) |
| Compile | `& $py -m py_compile main.py`; `& $py -m compileall -q finsight_ai monitoring_system scripts` | exit 0 / exit 0 |
| Ruff | `& $py -m ruff check .` | `All checks passed!` (exit 0) |
| Full pytest | `& $py -m pytest tests -q --tb=short --timeout=120 --ignore=tests/test_monitor_startup_smoke.py --ignore=tests/test_other_modes_smoke.py --ignore=tests/test_trade_mode_smoke.py -p no:cacheprovider` | `867 passed, 1 skipped, 35 warnings in 138.38s (0:02:18)` (exit 0) |
| Dependency audit | `& $py scripts/audit_dependencies.py -r requirements.txt -r requirements-dev.txt --json ...\audit311.json` | exit 0; `No actionable dependency vulnerabilities` and no blocked advisories listed; `audit311.json` has 273 resolved dependencies and 0 third-party advisories (`vuln_pkgs=0`) |

Resolved key versions on Python 3.11.15: `soupsieve 4.1.6`, `beautifulsoup4 4.15.0`, `numpy 2.4.6`, `pandas 3.1.2`, `scipy 1.17.1`, `scikit-learn 1.9.1`, `torch 2.16.0+cpu`, `transformers 5.27.1`, `websockets 11.0.3`, `plotly 5.24.1`, `packaging 26.4`.

### 4.2 Python 3.10.20 (clean venv)

| Check | Command | Result |
|:--|:--|:--|
| Interpreter | `uv venv --python 3.10.20 ...\venv310` | CPython 3.10.20 |
| Dependency install | `uv pip install --python ...\venv310\Scripts\python.exe -r requirements.txt -r requirements-dev.txt` | exit 0; `Resolved 279 packages in 12.47s`; `Prepared 4 packages in 9m 51s`; `Installed 279 packages in 59.22s` |
| `pip check` | `& $py -m pip check` | `No broken requirements found.` (exit 0) |
| Requirements regression tests | `& $py -m pytest tests/test_requirements_parse.py -q -p no:cacheprovider` | `24 passed in 1.70s` (exit 0) |
| Import smoke | `& $py scripts/import_smoke.py` | `Import smoke OK: 20 core modules imported.` (exit 0) |
| Compile | `& $py -m py_compile main.py`; `& $py -m compileall -q finsight_ai monitoring_system scripts` | exit 0 / exit 0 |
| Ruff | `& $py -m ruff check .` | `All checks passed!` (exit 0) |
| Full pytest | same exclusions as CI / section 4.1 | `867 passed, 1 skipped, 4 warnings in 175.96s (0:02:55)` (exit 0) |
| Dependency audit | `& $py scripts/audit_dependencies.py -r requirements.txt -r requirements-dev.txt --json ...\audit310.json` | exit 0; 277 resolved dependencies, 0 actionable advisories, 96 Python-3.10-blocked advisories (`filelock 44`, `pillow 43`, `soupsieve 3`, `tornado 4`, `transformers 1`, `lightgbm 1`); see section 4.4 |

Resolved key versions on Python 3.10.20: `soupsieve 2.10`, `beautifulsoup4 4.15.0`, `numpy 2.2.6`, `pandas 2.3.3`, `scipy 1.15.3`, `scikit-learn 1.7.2`, `torch 2.14.1`, `transformers 5.20.2`, `websockets 11.0.3`, `filelock 4.1.0`, `pillow 12.3.0`, `tornado 6.5.10`, `Flask-SocketIO 5.7.3`, `python-socketio 5.20.0`.

The single skipped test in both full runs is
`tests/browser/test_dashboard_browser.py` (`Playwright is not installed`,
module-level `pytest.importorskip`); this matches the existing optional browser
test behavior.

### 4.3 Dependency audit

| Interpreter | Command | Result |
|:--|:--|:--|
| Python 3.11.15 | `& $py scripts/audit_dependencies.py -r requirements.txt -r requirements-dev.txt --json ...\audit311.json` | exit 0; `No actionable dependency vulnerabilities...` **Superseded:** the corrected audit run reports **2 non-actionable no-fix advisories** (`pillow 13.0.0` CVE-2026-137940, `lightgbm 4.7.0` CVE-2026-92786), 273 resolved dependencies; remote CI `security (3.11.15)` confirms both. |
| Python 3.10.20 | `& $py scripts/audit_dependencies.py -r requirements.txt -r requirements-dev.txt --json ...\audit310.json` | exit 0; 277 resolved dependencies, 0 actionable, **96 blocked advisories** across 6 packages: `filelock 4.1.0` (44), `pillow 12.3.0` (43), `soupsieve 2.10` (3), `tornado 6.5.10` (4), `transformers 5.20.2` (1), `lightgbm 4.7.0` (1). |

The 3.10 audit's exit 0 means no *actionable* fix installable on Python 3.10 was missed; the 96 blocked advisories remain a documented Python 3.10 security limitation (patched `filelock`/`pillow`/`soupsieve`/`tornado` require newer Python; `transformers 5.25.0` requires `>=3.11`; `lightgbm` CVE-2026-92786 has no patched release; one `pillow` advisory CVE-2026-137940 also has no patched release). **Superseded:** the corrected 3.11.15 audit reports the 2 non-actionable no-fix advisories, not zero advisories. Audit counts differ slightly (273 vs 277) because resolver results differ by Python environment/markers.

### 4.4 Docker and database

| Check | Result |
|:--|:--|
| Docker build / runtime smoke / `/healthz` container probe | **Locally NOT RUN** (`docker` CLI not installed). **Verified in remote CI run `52031925650`** (`docker` job id `160881991668`): build success, compose stack up with `timescale/timescaledb:latest-pg16` + `finsight`, `dashboard /healthz responded`, `PostgreSQL backend verified`, teardown success. Dockerfile `HEALTHCHECK` execution itself not independently verified; built-image `pip-audit` not run. |
| PostgreSQL/TimescaleDB integration | **Locally verified only on plain PostgreSQL 12.2** (temp cluster): sync/async connectivity, 6-table schema, API queries, SQLite fallback; `create_hypertable` failed and was caught on plain PG. Remote CI `test` jobs ran and passed with the `timescale/timescaledb:latest-pg16` service on both 3.10 and 3.11.15, and compose backend connectivity passed, but real TimescaleDB extension/hypertable behavior is **not explicitly asserted**. Migration-script defects remain open. |

### 4.5 Remote CI

**Green.** Hardening commits `40df9f2`, `19e7570` and `b20d209` were pushed to `origin/v1.2.0-deps-ci-hardening`; draft PR #21 is open against `main`. Final run `52031925650` on `b20d209` completed **success** (2026-12-27T00:31:44Z-00:45:12Z) across all 11 jobs: `lint`, `typecheck`, `compile`, `sast` (secret scan clean, artifact `17944602147`), `security (3.10)`, `security (3.11.15)`, `smoke-api (3.10)` / `(3.11.15)` (33 passed, 2 skipped each), `test (3.10)` / `(3.11.15)` (868 passed, 1 skipped each), and `docker` (build, compose up/healthy, `/healthz` response, `PostgreSQL backend verified`, `docker compose down -v`). Earlier failures — run `51947386671` on `40df9f2` (`sast` four synthetic fixtures; `3.11.9` unavailable on Ubuntu 26.04) and run `51950191337` on `19e7570` (Docker teardown missing `DB_PASSWORD`) — were fixed in `19e7570`/`b20d209` and verified green in `52031925650`. Docs-only commit `1552a7d` failed `sast` on a documentation-line false positive (run `52152217662`, cancelled), fixed in `4ed2c76`; run `52153083074` on `4ed2c76` (2026-12-27T18:33:07Z-18:43:55Z) completed **success** across all 11 jobs including `docker` job id `161270117048`. PR #19 and PR #20 were inspected read-only via the public GitHub API and were not modified.

---

## 5. Diagnostics notes

- An earlier Python 3.11 full-suite run was executed concurrently with the Python 3.10 dependency install and while other pytest processes were running on a 4-CPU host. It recorded one failure in `tests/unit/test_cache.py::TestDiskCache::test_ttl_expiry` (a `0.1s` TTL / `0.15s` wall-clock sleep test that passes on rerun) and hit the 120s pytest timeout in `tests/unit/test_ml_uncertainty.py` inside `torch` LSTM training. The targeted `test_ml_uncertainty.py` file then passed alone: `17 passed, 1 warning in 31.03s`; `test_cache.py` passed alone: `13 passed in 2.24s`. Host clock anomalies (`pytest` reporting `22116.39s` for a 1.67s test on the global interpreter) were also observed. Final sequential results above were obtained without concurrent install/test load.
- Fresh clean-install regression discovered on both Python 3.10.20 and 3.11.15: the latest allowed `Flask-SocketIO 5.7.3` / `python-socketio 5.20.0` returns a disconnected test client from `socketio.test_client()` when `handle_connect` rejects a connection, instead of raising `ConnectionRefusedError` as older releases did. The server still logged `Rejected unauthenticated Socket.IO connection` and `client.is_connected()` was `False`, but two tests in `tests/unit/test_security_hardening.py` asserted the old exception behavior. The tests were updated with `_assert_socket_connect_rejected()` to accept both library behaviors and assert the client is disconnected and `get_received()` raises `not connected`; no server authentication behavior was weakened. Targeted rerun on Python 3.11: `13 passed in 27.76s`.
- Python 3.11 full-suite collection count for the same exclusions: 867 tests. The first clean full run (before the security-test compatibility update) finished in 184.22s with `2 failed, 865 passed, 1 skipped`; the only failures were the two `python-socketio 5.20.0` test-client expectation failures above.

---

## 6. Exact code/config diff (excluding documentation)

Generated with:

```powershell
git diff -- .github/workflows/ci.yml requirements.txt tests/test_requirements_parse.py tests/unit/test_security_hardening.py
```

```diff
diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml
index 574e800..0f74eed 100644
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -53,6 +53,12 @@ jobs:

   test:
     runs-on: ubuntu-latest
+    strategy:
+      fail-fast: false
+      matrix:
+        # 3.10 is the supported floor. 3.11.9 is a supported patch release
+        # that satisfies the patched soupsieve Requires-Python (>=3.11.5).
+        python-version: ["3.10", "3.11.9"]
     services:
       postgres:
         image: timescale/timescaledb:latest-pg16
@@ -70,7 +76,7 @@ jobs:
       - uses: actions/checkout@v7
       - uses: actions/setup-python@v7
         with:
-          python-version: "3.10"
+          python-version: ${{ matrix.python-version }}
           cache: pip
           cache-dependency-path: requirements*.txt
       - run: pip install -r requirements.txt -r requirements-dev.txt
@@ -106,10 +112,10 @@ jobs:
     strategy:
       fail-fast: false
       matrix:
-        # 3.10 is the supported floor. 3.11+ is the recommended interpreter and
-        # the only one where the patched transitive releases (pillow, filelock,
-        # soupsieve, tornado) are installable, so audit both.
-        python-version: ["3.10", "3.11"]
+        # 3.10 is the supported floor. 3.11.5+ is the recommended interpreter
+        # and the only one where the patched transitive releases (pillow,
+        # filelock, soupsieve, tornado) are installable, so audit both.
+        python-version: ["3.10", "3.11.9"]
     steps:
       - uses: actions/checkout@v7
       - uses: actions/setup-python@v7
diff --git a/requirements.txt b/requirements.txt
index c9efdf6..8d44348 100644
--- a/requirements.txt
+++ b/requirements.txt
@@ -86,9 +86,14 @@ vaderSentiment>=3.3.2,<4.0.0
 statsmodels>=0.14.0,<0.15.0

 # Transitive security hardening. The patched releases of these packages
-# require Python >=3.11; on Python 3.10 no installable fix exists yet, so the
-# markers keep 3.10 installs working while 3.11+ deployments get the fixes.
+# require Python >=3.11 (soupsieve >=3.11.5); on Python 3.10 no installable
+# fix exists yet, so the markers keep 3.10 installs working while patched
+# 3.11.5+ deployments get the fixes. python_full_version is required for the
+# 3.11.5 boundary because PEP 508 python_version is only "3.11" on 3.11.x.
+# Python 3.11.0-3.11.4 cannot install the patched soupsieve floor;
+# BeautifulSoup4 will resolve soupsieve 3.0.1 there, which predates the
+# 3.0.2 fixes.
 # See SECURITY.md and REMAINING_ISSUES.md.
 pillow>=13.0.0,<14.0.0; python_version >= "3.11"
-soupsieve>=4.1.4,<5.0.0; python_version >= "3.11"
+soupsieve>=4.1.4,<5.0.0; python_full_version >= "3.11.5"
 filelock>=4.3.0,<5.0.0; python_version >= "3.11"
diff --git a/tests/test_requirements_parse.py b/tests/test_requirements_parse.py
index 3bfd7c2..ca20205 100644
--- a/tests/test_requirements_parse.py
+++ b/tests/test_requirements_parse.py
@@ -99,6 +99,27 @@ def test_reviewed_pandas_3_available_on_python_311():
     assert Version("2.4.6") in reql["numpy"].specifier


+def test_patched_soupsieve_floor_selected_only_on_3115_plus():
+    """PEP 508 python_version is only major.minor; patch gating needs full version."""
+    from packaging.version import Version
+
+    parsed = _parse_requirements(ROOT / "requirements.txt")
+    floor = _by_name(parsed)["soupsieve"]
+    assert Version("4.1.4") in floor.specifier
+    assert floor.marker is not None
+    assert "python_full_version" in str(floor.marker)
+    assert "python_version" not in str(floor.marker)
+
+    def selected(python_version: str) -> dict[str, Requirement]:
+        return _by_name(_selected_requirements(parsed, python_version))
+
+    assert "soupsieve" not in selected("3.10.7")
+    assert "soupsieve" not in selected("3.11.4")
+    assert "soupsieve" in selected("3.11.5")
+    assert "soupsieve" in selected("3.11.9")
+    assert "soupsieve" in selected("3.12.9")
+
+
 SECURITY_FLOORS = {
     "torch": "2.13.0",
     "transformers": "5.10.0",
diff --git a/tests/unit/test_security_hardening.py b/tests/unit/test_security_hardening.py
index 5e42470..e126986 100644
--- a/tests/unit/test_security_hardening.py
+++ b/tests/unit/test_security_hardening.py
@@ -97,26 +97,19 @@ class TestSocketIOAuth:
             client.disconnect()

     def test_local_cross_origin_connect_rejected(self):
-        with pytest.raises(ConnectionRefusedError):
-            monitoring_api.socketio.test_client(
-                monitoring_api.app,
-                headers={"Origin": "http://evil.example"},
-            )
+        _assert_socket_connect_rejected(
+            headers={"Origin": "http://evil.example"},
+        )

     def test_network_mode_requires_valid_token(self, monkeypatch):
         monkeypatch.setattr(monitoring_api, "_TOKEN_FROM_ENV", True)

-        with pytest.raises(ConnectionRefusedError):
-            monitoring_api.socketio.test_client(
-                monitoring_api.app,
-                headers={"Origin": "http://localhost"},
-            )
-
-        with pytest.raises(ConnectionRefusedError):
-            monitoring_api.socketio.test_client(
-                monitoring_api.app,
-                auth={"token": "wrong-token"},
-            )
+        _assert_socket_connect_rejected(
+            headers={"Origin": "http://localhost"},
+        )
+        _assert_socket_connect_rejected(
+            auth={"token": "wrong-token"},
+        )

         good = monitoring_api.socketio.test_client(
             monitoring_api.app,
@@ -138,6 +131,24 @@ class TestSocketIOAuth:
             client.disconnect()


+def _assert_socket_connect_rejected(**client_kwargs) -> None:
+    """A rejected Socket.IO handshake must leave the client disconnected.
+
+    Older python-socketio releases raised ``ConnectionRefusedError`` from
+    ``test_client()``; newer releases return a disconnected test client.
+    Both outcomes represent a rejected connection.
+    """
+    try:
+        client = monitoring_api.socketio.test_client(
+            monitoring_api.app, **client_kwargs
+        )
+    except ConnectionRefusedError:
+        return
+    assert client.is_connected() is False
+    with pytest.raises(RuntimeError, match="not connected"):
+        client.get_received()
+
+
 def _local_socket_client():
     return monitoring_api.socketio.test_client(
         monitoring_api.app,
```

---

## 7. Outstanding blockers and next steps

1. Push `v1.2.0-deps-ci-hardening` and obtain green remote CI — **completed**: branch pushed (`40df9f2`, `19e7570`, `b20d209`), draft PR #21 open, and run `52031925650` green on `test`/`smoke-api`/`security` (3.10 + 3.11.15), `sast`, `docker`, `lint`, `typecheck` and `compile`.
2. Run Docker build + `docker compose up -d` + `/healthz` probe + `docker compose down -v` in CI — **completed in run `52031925650`** (`docker` job id `160881991668`, including `PostgreSQL backend verified`). Remaining: Dockerfile `HEALTHCHECK` execution, built-image `pip-audit`, local Docker verification.
3. Run PostgreSQL/TimescaleDB E2E via the CI `test` service — **CI jobs passed on both interpreters with the TimescaleDB image**, but real TimescaleDB extension/hypertable/retention behavior remains not explicitly asserted; local plain PostgreSQL 12.2 verification and migration-script defects are in `DOCKER_TIMESCALEDB_VERIFICATION.md`.
4. Do not merge PR #20 as-is (12 unmarked updates require Python >=3.11; 2 more marker-gated; major upgrades unverified). Use `DEPENDENCY_COMPATIBILITY_REPORT.md` for selective adoption.
5. Keep `ROADMAP.md` untouched/uncommitted; resolve its accidental `ioe` prefix separately with maintainer approval.
6. Python 3.11.0-3.11.4 and Python 3.10 remain exposed to transitive advisories whose patched releases require Python >=3.11 (soupsieve >=3.11.5); this is a documented compatibility/security limitation.
7. Live exchange feeds and production ML calibration remain unverified; the live path stays fail-closed (`HOLD`) by default. Paper/research scope only; no profitability claim.
