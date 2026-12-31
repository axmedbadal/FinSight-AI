# Dependency Compatibility Report - v1.2.0 Hardening

> **Superseding note (updated 2026-12-27):** The SoupSieve marker was later
> tightened to `soupsieve>=4.1.4,<5.0.0; python_full_version >= "3.11"` so
> Python 3.11.0-3.11.4 fail resolution fail-closed (pip probe verified 3.11.4
> fails, 3.11.5 resolves 4.1.6) instead of resolving vulnerable 3.0.1. Python
> 3.11.15 audit reports 2 no-fix advisories (`pillow` CVE-2026-137940,
> `lightgbm` CVE-2026-92786), not 0; Python 3.10.20 reports 96 blocked
> advisories. Current counts/results are in `SECURITY_REMEDIATION_REPORT.md`
> and `V1_2_0_RELEASE_BLOCKER_REPORT.md`. Hardening commits `40df9f2`,
> `19e7570` and `b20d209`, plus docs-only `1552a7d` and `4ed2c76`, were
> pushed to `origin/v1.2.0-deps-ci-hardening`;
> draft PR #21 is open against `main` (`main` remains `3858115`), head `4ed2c76`. Remote CI
> run `52031925650` on `b20d209` completed **success** across all 11 jobs
> (lint, typecheck, compile, SAST, security/smoke-api/test on 3.10 and
> 3.11.15, and Docker build/start/health/backend assertion/teardown);
> docs-only head `4ed2c76` also passed run `52153083074` (all 11 jobs green).
> Release verdict remains **NOT READY FOR RELEASE** (real TimescaleDB
> extension/hypertable behavior, migration-script fixes, residual advisory
> acceptance, built-image audit, live feeds and production ML calibration
> remain open).

**Date:** 2026-12-21
**Branch:** `v1.2.0-deps-ci-hardening` (created from `v1.2.0-engineering` at `99db06b`; `origin/main` is `3858115`)
**Scope:** SoupSieve marker correction, Dependabot PR #20 review (52 updates), Python 3.10/3.11 compatibility, and CI test coverage.
**Status:** Dependency work committed on the hardening branch and pushed
(`40df9f2`, `19e7570`, `b20d209`, plus docs-only `1552a7d`, `4ed2c76`; PR head
`4ed2c76`), with draft PR #21 open and remote CI runs `52031925650` and
`52153083074` green (see superseding note). No merge, tag or release.

---

## 1. Method and evidence

- Read `requirements.txt`, `requirements-dev.txt`, all nested requirement shims, `pyproject.toml`, and the dependency audit script.
- Read PR #19 and PR #20 metadata and check-run results from the public GitHub API.
- Compared every PR #20 target floor with PyPI `Requires-Python` metadata.
- Checked direct imports/usages in tracked Python files with `git grep`.
- Verified SoupSieve release metadata directly from PyPI, including 3.0/3.0.1/3.0.2 and 4.1.x.
- Python 3.10.7 is the system interpreter; Python 3.11.15 is available through `uv`.

The review is intentionally evidence-limited: no per-package changelog review was performed for all 52 updates. “Requires testing” means the update has a major/minor behavioral risk or is used in the runtime path; it does **not** mean a failure was observed.

---

## 2. SoupSieve correction

Current runtime declaration before this change:

```text
soupsieve>=4.1.4,<5.0.0; python_version >= "3.11"
```

PyPI metadata:

| Release | `Requires-Python` |
|:--|:--|
| soupsieve 3.0 | `>=3.11` |
| soupsieve 3.0.1 | `>=3.11` |
| soupsieve 3.0.2 | `>=3.11.5` |
| soupsieve 4.0–4.1.6 | `>=3.11.5` |

Consequences:

- `soupsieve>=4.1.4` cannot resolve on Python 3.11.0–3.11.4; the marker must be `python_full_version >= "3.11.5"`.
- **Marker syntax correction:** the hardening brief proposed `python_version >= "3.11.5"`, but PEP 508 `python_version` is only `3.11` on Python 3.11.x, so that comparison is false on every 3.11 release (verified with `packaging.markers`). `python_full_version` is required for a patch-level boundary.
- No fully patched SoupSieve release installs on 3.11.0–3.11.4: 3.0.1 supports those patch releases but predates the 3.0.2 fixes; 3.0.2 and later require 3.11.5.
- On 3.11.0–3.11.4, `beautifulsoup4`’s own `soupsieve>=1.6.1` dependency will resolve to SoupSieve 3.0.1 (the newest release supporting 3.11.0), which is not fully patched. This is a documented residual gap, not a reason to lower the security floor.
- On Python 3.10, SoupSieve 2.10 remains the newest installable release; the existing Python 3.10 advisory gap is unchanged.

Correction applied:

```text
soupsieve>=4.1.4,<5.0.0; python_full_version >= "3.11.5"
```

The patched floor (4.1.4) is preserved. The requirement comment was updated to state the 3.11.5 boundary and the 3.11.0–3.11.4 fallback behavior.

---

## 3. Dependabot PR #20 review

PR #20: `ci: bump the python-dependencies group with 52 updates`
Head: `722c2e847bb8c22e24cca0fdd49acba7d73d9d0f`; base: `main` at `3858115`.
Changed files: `requirements.txt`, `requirements-dev.txt`.

Public check-run results for the PR head:

| Check | Result |
|:--|:--|
| `lint` | success |
| `compile` | success |
| `security (3.11)` | success |
| `security (3.10)` | **failure** |
| `test` | **failure** |
| `smoke-api` | **failure** |
| `docker` | skipped |

The failure pattern is consistent with 3.11-only floors breaking the 3.10 test/security jobs. Job logs require authentication, so the exact failure text was not retrieved; the status evidence and PyPI metadata support the conclusion.

**Verdict: do not merge PR #20 as-is.** Twelve unmarked updates require Python >=3.11 and break the documented 3.10 floor; two more are marker-gated (`filelock`, `soupsieve`), and SoupSieve’s marker is still wrong for 3.11.0–3.11.4. Several other updates are major-version jumps that have not been exercised against this codebase.

### 3.1 Python 3.10 compatibility summary

- **12 unmarked updates require Python >=3.11** and would break a Python 3.10 install:
  `accelerate`, `black`, `matplotlib`, `numpy`, `pandas`, `pre-commit`, `scikit-learn`, `scipy`, `shap`, `torch`, `transformers`, `websockets`.
- **2 marker-gated updates**:
  `filelock` (4.5.3 requires >=3.11; marker `>=3.11` is correct), `soupsieve` (4.1.5 requires >=3.11.5; marker was `>=3.11` and is corrected separately).
- **38 updates** are metadata-compatible with Python 3.10 at their target floor; several still require runtime testing because of major/minor API changes.

---

## 4. Full 52-update assessment

Legend: **Safe** = low-risk adoption after normal CI; **Requires testing** = core/runtime or major/minor behavior change, run full suite on 3.10 and 3.11; **Breaking or incompatible** = cannot be adopted for the 3.10 floor as written; **Unnecessary** = no direct import/use found; decline or remove rather than update blindly.

| # | Package | PR #20 target | Direct use | 3.10 | Classification | Rationale |
|--:|:--|:--|:--|:--|:--|:--|
| 1 | accelerate | `0.20.0 → 1.16.0` | No direct import | FAIL | **Unnecessary** | Optional transformers accelerator; not imported in tracked code; 3.11-only. |
| 2 | aiofiles | `23.0.0 → 25.1.0` | 3 files | OK | **Requires testing** | Major jump; used by async file I/O. |
| 3 | aiohttp | `3.8.0 → 3.14.5` | 6 files | OK | **Requires testing** | Used by collectors/API validation; verify client/session behavior. |
| 4 | alpha-vantage | `2.3.0 → 3.0.0` | No direct import | OK | **Unnecessary** | API is called via HTTP; package is not imported; major jump. |
| 5 | asyncpg | `0.29.0 → 0.32.0` | 2 files | OK | **Requires testing** | PostgreSQL driver used by DB/migration paths. |
| 6 | beautifulsoup4 | `4.11.0 → 4.15.0` | 2 files | OK | **Requires testing** | Parser behavior/API can change; used for news scraping. |
| 7 | black | `26.10.1 → 26.12.0` | Dev CLI | FAIL | **Breaking or incompatible** | 26.12.0 requires >=3.11; no marker; formatting behavior also changes. |
| 8 | ccxt | `4.0.0 → 4.5.97` | 2 files | OK | **Requires testing** | Exchange client used in signal/integration paths; API drift risk. |
| 9 | datasets | `2.0.0 → 5.2.0` | No direct import | OK | **Unnecessary** | No direct use; major jump; not needed by current training code. |
| 10 | filelock | `4.3.0 → 4.5.3` | 2 files | Gated | **Safe** | Marker `>=3.11` matches floor; 3.10 is unaffected; security pin preserved. |
| 11 | flask-cors | `6.0.0 → 6.0.5` | 1 file | OK | **Safe** | Patch update; monitoring API usage unchanged. |
| 12 | flask-socketio | `5.4.1 → 5.7.2` | 1 file | OK | **Requires testing** | Socket.IO runtime used by dashboard; verify auth/connect behavior. |
| 13 | huggingface_hub | `0.23.0 → 2.7.0` | No direct import | OK | **Unnecessary** | No direct import; major jump; transitive via transformers. |
| 14 | ipywidgets | `8.0.0 → 8.1.9` | Optional dev | OK | **Safe** | Optional notebook tooling; minor update. |
| 15 | jupyter | `1.0.0 → 1.1.1` | Optional dev | OK | **Safe** | Optional notebook tooling; minor update. |
| 16 | lightgbm | `4.6.0 → 4.7.0` | No direct import | OK | **Unnecessary** | No import; tree models use xgboost/sklearn; minor update. |
| 17 | loguru | `0.7.0 → 0.8.0` | No direct import | OK | **Unnecessary** | No import; project uses standard logging. |
| 18 | mapie | `0.7.0 → 1.6.0` | No direct import | OK | **Unnecessary** | No import; major jump; not in active ML path. |
| 19 | matplotlib | `3.6.0 → 3.11.2` | 1 file | FAIL | **Breaking or incompatible** | 3.11.2 requires >=3.11; no marker; backtester plotting uses it. |
| 20 | mypy | `1.5.0 → 2.4.1` | Dev CLI | OK | **Requires testing** | Major version; typing diagnostics/config may change. |
| 21 | nltk | `3.8.0 → 3.10.4` | No direct import | OK | **Unnecessary** | No import in tracked code; optional NLP corpus tooling. |
| 22 | numpy | `1.26.0 → 2.4.6` | 53 files | FAIL | **Breaking or incompatible** | 2.4.6 requires >=3.11; no marker; NumPy 2.x is a major behavior change. |
| 23 | pandas | `2.3.0 → 3.1.2` | 64 files | FAIL | **Breaking or incompatible** | 3.1.2 requires >=3.11; no marker; pandas 3.x is a major behavior change. |
| 24 | pip-audit | `2.7.0 → 2.10.1` | CI tool | OK | **Safe** | Audit tool; minor update; rerun audit after adoption. |
| 25 | plotly | `5.14.0 → 7.2.0` | 1 file | OK | **Requires testing** | Major 5→7 jump; report/chart API and output behavior need verification. |
| 26 | pre-commit | `3.3.0 → 4.7.0` | Dev CLI | FAIL | **Breaking or incompatible** | 4.7.0 requires >=3.11; no marker; hook/config behavior changes. |
| 27 | psycopg2-binary | `2.9.9 → 2.9.13` | 2 files | OK | **Safe** | Patch update; DB driver usage unchanged. |
| 28 | pydantic | `2.4.0 → 2.14.4` | 2 files | OK | **Requires testing** | Config schema/runtime validation; minor range but behavior may tighten. |
| 29 | pytest | `9.0.3 → 9.2.0` | Test CLI | OK | **Safe** | Minor test-runner update; full suite will validate. |
| 30 | pytest-asyncio | `0.21.0 → 1.5.0` | Test plugin | OK | **Requires testing** | Major 0.x→1.x; async fixture/event-loop behavior and config. |
| 31 | pytest-cov | `4.1.0 → 7.1.0` | Test plugin | OK | **Requires testing** | Major 4→7; coverage plugin behavior/config. |
| 32 | pytest-timeout | `2.2.0 → 2.4.0` | Test plugin | OK | **Safe** | Minor timeout plugin update; CI timeout behavior preserved. |
| 33 | python-binance | `1.0.0 → 1.0.38` | 1 file | OK | **Safe** | Patch-level client update; exchange API usage unchanged. |
| 34 | python-dotenv | `1.2.2 → 1.2.4` | 1 file | OK | **Safe** | Patch update; env loading behavior unchanged. |
| 35 | requests | `2.33.0 → 2.34.2` | 9 files | OK | **Safe** | Minor HTTP client update; verify no transport regressions. |
| 36 | ruff | `0.4.0 → 0.17.7` | Lint CLI | OK | **Requires testing** | 0.x minor range changes rule behavior; rerun lint gate. |
| 37 | scikit-learn | `1.5.0 → 1.9.1` | 6 files | FAIL | **Breaking or incompatible** | 1.9.1 requires >=3.11; no marker; used by ML/ensemble paths. |
| 38 | scipy | `1.11.0 → 1.17.1` | 3 files | FAIL | **Breaking or incompatible** | 1.17.1 requires >=3.11; no marker; used by backtester/optimizer. |
| 39 | selenium | `4.10.0 → 4.55.0` | No direct import | OK | **Unnecessary** | No import; browser tests use Playwright; not needed at runtime. |
| 40 | shap | `0.44.0 → 0.51.0` | 1 file | FAIL | **Breaking or incompatible** | 0.51.0 requires >=3.11; no marker; explainer used by ML tests. |
| 41 | soupsieve | `4.1.4 → 4.1.5` | Transitive (bs4) | FAIL | **Safe after marker fix** | Floor is patched; marker corrected to >=3.11.5. |
| 42 | spacy | `3.5.0 → 3.8.21` | No direct import | OK | **Unnecessary** | No import; optional NLP tooling; not in runtime path. |
| 43 | statsmodels | `0.14.0 → 0.15.0` | 1 file | OK | **Requires testing** | Pairs-trading agent uses it; minor version behavior changes. |
| 44 | ta | `0.10.0 → 0.11.0` | No direct import | OK | **Unnecessary** | No import; indicators are implemented elsewhere. |
| 45 | tenacity | `8.2.0 → 9.2.1` | No direct import | OK | **Unnecessary** | No import; project has custom retry logic. |
| 46 | tokenizers | `0.13.0 → 0.23.3` | Transitive | OK | **Requires testing** | Transformers tokenizer runtime; major range shift. |
| 47 | torch | `2.13.0 → 2.15.0` | 7 files | FAIL | **Breaking or incompatible** | 2.15.0 requires >=3.11; no marker; core ML runtime. |
| 48 | tqdm | `4.64.0 → 4.70.1` | No direct import | OK | **Unnecessary** | No import; progress bars not used in tracked code. |
| 49 | transformers | `5.10.0 → 5.27.1` | 1 file | FAIL | **Breaking or incompatible** | 5.27.1 requires >=3.11; no marker; sentiment model runtime. |
| 50 | websockets | `11.0.0 → 17.4` | 3 files | FAIL | **Breaking or incompatible** | 17.4 requires >=3.11; no marker; major 11→17 API/runtime change. |
| 51 | xgboost | `1.7.0 → 3.2.0` | 2 files | OK | **Requires testing** | Major 1→3 jump; ensemble/meta-labeler runtime. |
| 52 | yfinance | `0.2.0 → 1.8.0` | 1 file | OK | **Requires testing** | Major 0→1 jump; market-data client behavior. |

---

## 5. Key package notes

- **NumPy / Pandas:** The 3.11-only floors are the main reason PR #20 fails the 3.10 jobs. Even on 3.11, these are major upgrades (NumPy 1→2, pandas 2→3) and need the full suite plus a data-path smoke test. The conditional markers already in `requirements.txt` are the correct strategy; do not merge the PR’s unconditional floors.
- **SciPy / PyTorch / Transformers / Scikit-learn / SHAP / WebSockets:** All target floors require Python >=3.11 and have no marker. They are used in runtime or ML paths. Adopt only with a 3.11 test matrix and explicit 3.10 gating.
- **Python 3.10 clean-env resolution and audit:** Fresh installs from the
  edited manifests were run in clean `uv` venvs on Python 3.10.20 and
  3.11.15. On 3.11.15 the ranges resolved `numpy 2.4.6`, `pandas 3.1.2`,
  `scipy 1.17.1`, `scikit-learn 1.9.1`, `torch 2.16.0+cpu`,
  `transformers 5.27.1`, `plotly 5.24.1`, `beautifulsoup4 4.15.0`,
  `flask-cors 6.0.5`, `flask-socketio 5.7.3` and `soupsieve 4.1.6`; on 3.10.20
  it resolved `numpy 2.2.6`, `pandas 2.3.3`, `scipy 1.15.3`,
  `scikit-learn 1.7.2`, `torch 2.14.1`, `transformers 5.20.2`,
  `soupsieve 2.10`, `filelock 4.1.0`, `pillow 12.3.0` and `tornado 6.5.10`.
  This confirms the 3.10 floor works with its compatible generation and
  3.11.5+ selects the reviewed newer generation. **Superseded correction:**
  the 3.11.15 audit reports 2 non-actionable
  no-fix advisories (`pillow 13.0.0` CVE-2026-137940, `lightgbm 4.7.0`
  CVE-2026-92786), not 0; on
  3.10.20 it exited 0 with 277 resolved dependencies, 0 actionable and 96
  blocked advisories (`filelock 44`, `pillow 43`, `soupsieve 3`, `tornado 4`,
  `transformers 1`, `lightgbm 1`). Details in
  `PYTHON_311_CI_VERIFICATION.md`.
- **Fresh-install compatibility finding (not in PR #20):** `Flask-SocketIO 5.7.3` / `python-socketio 5.20.0` returns a disconnected test client from `socketio.test_client()` when `handle_connect` raises `ConnectionRefusedError`/rejects, rather than propagating `ConnectionRefusedError` as older releases did. Runtime rejection was confirmed (server log warning, `is_connected() is False`); the two affected assertions in `tests/unit/test_security_hardening.py` were updated to accept both behaviors while still asserting disconnection and `get_received()` raising `not connected`. Authentication behavior was not weakened.
- **Flask:** Not changed by PR #20. `Flask>=3.1.3,<4.0.0` remains the runtime declaration.
- **Plotly:** Major 5→7; used by `report_writer.py` for charts. Requires visual/output regression testing.
- **BeautifulSoup4 / SoupSieve:** BeautifulSoup4 4.15 is metadata-compatible with 3.10, but SoupSieve is not fully patched on 3.10 or 3.11.0–3.11.4. Keep the hardened marker and document the residual gap.
- **Unused direct dependencies:** `accelerate`, `alpha-vantage`, `datasets`, `huggingface_hub`, `lightgbm`, `loguru`, `mapie`, `nltk`, `selenium`, `spacy`, `ta`, `tenacity`, `tqdm` have no direct import in tracked Python. Some are optional/transitive; updating them adds risk without runtime benefit. A separate dependency-pruning pass should confirm and remove them.

---

## 6. Security assessment

- The SoupSieve correction preserves the patched floor and removes an install-time failure on Python 3.11.0–3.11.4.
- No security floor was lowered. `torch>=2.13.0`, `transformers>=5.10.0`, `Flask>=3.1.3`, `requests>=2.33.0`, `python-dotenv>=1.2.2`, `scikit-learn>=1.5.0`, `lightgbm>=4.6.0`, `pydantic>=2.4.0`, `pillow>=13.0.0`, `filelock>=4.3.0` remain unchanged.
- PR #20 was **not** merged. It would break the 3.10 floor and has not been validated on 3.11.
- Python 3.10 still cannot install the patched `filelock`, `pillow`, `soupsieve` or `tornado` releases. This remains a documented compatibility/security limitation; the 3.11 path is the hardened path.
- No per-CVE security improvement claim is made for the 52 PR updates. Re-run `scripts/audit_dependencies.py` after any selective adoption.

---

## 7. Recommendation

1. Keep the SoupSieve marker correction (`>=3.11.5`) and the CI test matrix (3.10 + 3.11.15; see the superseding status note above).
2. Do **not** merge PR #20 wholesale. Use it as a catalogue, not a patch.
3. Prioritize selective, tested updates for packages actually used and compatible with 3.10; gate 3.11-only upgrades behind markers or a future Python-floor change.
4. Remove or explicitly mark unused direct dependencies in a separate PR after maintainer review.
5. Re-run the dependency audit and full test suite on both interpreters after any selective adoption.

---

## 8. Evidence commands

```text
git diff origin/main...origin/dependabot/pip/python-dependencies-6e6ff5e7f2 -- requirements.txt requirements-dev.txt
PyPI JSON: https://pypi.org/pypi/<package>/<version>/json
GitHub API: /repos/axmedbadal/FinSight-AI/pulls/19, /pulls/20
GitHub API: /repos/axmedbadal/FinSight-AI/commits/<sha>/check-runs
git grep -n -E 'import <module>|from <module>' -- '*.py'
```
