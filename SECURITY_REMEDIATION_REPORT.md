# Security Remediation Report - v1.2.0 Hardening

**Date:** 2026-12-24 (local verification session; EAT timestamps)
**Branch:** `v1.2.0-deps-ci-hardening` (local branch extending prior hardening commit `870fb79`; `main` and `origin/main` remain `3858115`)
**Scope:** Investigate all Python 3.10 dependency advisories, the SoupSieve Python 3.11.0-3.11.4 exposure, and available mitigations without lowering security floors or misrepresenting unresolved vulnerabilities.
**Release verdict:** **NOT READY FOR RELEASE** overall. See `V1_2_0_RELEASE_BLOCKER_REPORT.md`; this report records security work completed, remaining advisories, and untested items.

---

## 1. Verified versus assumed scope

**Verified locally**

- Dependency audit runs in clean Python 3.10.20 and Python 3.11.15 virtual environments outside the repository:
  - Python 3.11.15: `scripts/audit_dependencies.py` exit 0; **273 resolved dependencies, 0 actionable, 2 blocked advisories with no released fix**: `pillow 13.0.0 [CVE-2026-137940]` and `lightgbm 4.7.0 [CVE-2026-92786]`.
  - Python 3.10.20: exit 0; **277 resolved dependencies, 0 actionable, 96 blocked advisories**: `filelock 4.1.0` (44), `pillow 12.3.0` (43), `soupsieve 2.10` (3), `tornado 6.5.10` (4), `transformers 5.20.2` (1), `lightgbm 4.7.0` (1).
- PyPI metadata (`Requires-Python`) and OSV advisory data checked directly for the affected packages.
- Controlled pip probe for the SoupSieve guard:
  - Python 3.11.4 target: `pip download --only-binary=:all: --python-version 3.11.4 "soupsieve>=4.1.4,<5.0.0"` failed with `No matching distribution found` (all 3.0.2+/4.x releases require Python >=3.11.5).
  - Python 3.11.5 target: same command downloaded `soupsieve-4.1.6-py3-none-any.whl`.
- Direct tracked-code search for affected package usage (results in section 3).
- Requirements regression tests: **25 passed** on Python 3.11.15 and **25 passed** on Python 3.10.20.

**Not verified / assumptions**

- Remote GitHub Actions `security`, `sast`, `test`, `docker` jobs have not run; branch has not been pushed.
- No vulnerability reproduction/exploit was attempted. Exposure statements below are based on source-code reachability review, not runtime penetration testing.
- Exact CI Python 3.11.9 was not installed locally; local 3.11 evidence is Python 3.11.15 (both are >=3.11.5 and satisfy the patched floors). Python 3.10 evidence is 3.10.20.
- Docker image-level audit was not executed (Docker unavailable). A `pip-audit` of the built image remains pending.

---

## 2. Python 3.10 advisory inventory (96 blocked records)

Counts are `pip-audit` advisory records after `scripts/audit_dependencies.py` classification. OSV can return duplicate aliases per advisory, so raw OSV records differ from this deduplicated pip-audit count.

| Package | Installed on 3.10 | Blocked records | Fixed release(s) and Python requirement | Verified mitigation / status |
|:--|:--|--:|:--|:--|
| `filelock` | 4.1.0 | 44 | Fixes 4.2.1, 4.2.12, 4.3.0 require Python >=3.11 | No installable fix on 3.10. Patched floor `filelock>=4.3.0` selected on 3.11+; 3.11.15 resolves 4.7.0 with 0 advisories. App directly uses only `FileLock` in `monitoring_system/execution_engine.py` and `monitoring_manager.py`, not the `StrictSoftFileLock`/`ReadWriteLock` APIs named in many advisories; that reduces likely exposure but is not an exploitability proof. 3.10 remains exposed and blocked. |
| `pillow` | 12.3.0 | 43 | 42 fixed in 13.0.0 (requires Python >=3.11); one no-fix advisory `CVE-2026-137940` (ImageMath integer division/modulo) | Patched floor `pillow>=13.0.0` selected on 3.11+; 3.11.15 resolves 13.0.0 and still reports the 1 no-fix advisory. Pillow usage in tracked app code is limited to `scripts/make_social_preview.py` for repository-owned static preview assets; no untrusted image upload/ingestion path was found. Residual no-fix CVE remains on all interpreters. |
| `soupsieve` | 2.10 | 3 | Patched 3.0.2+/4.x require Python >=3.11.5; 3.0.2 still lacks the final descendant-combinator fix; 4.1.4/4.1.6 have 0 OSV advisories | Patched floor `soupsieve>=4.1.4` selected on 3.11+; 3.11.15 resolves 4.1.6 with 0 advisories. App imports BeautifulSoup with `html.parser` in `news_analyzer.py` and `focused_validation.py`; no `.select()`/`.select_one()` CSS-selector calls were found, so the selector engine appears unreachable. 3.10 still resolves 2.10 transitively and remains blocked. |
| `tornado` | 6.5.10 | 4 | 6.6/6.6.1/6.6.2 require Python >=3.11 | Dev-only transitive via Jupyter; `requirements-dev.txt` selects `tornado>=6.6.2,<7.0.0` on 3.11+. 3.11.15 resolves 6.6.2 with 0 advisories. Not in runtime `requirements.txt`; 3.10 dev installs remain blocked. |
| `transformers` | 5.20.2 | 1 | Fixed 5.25.0 requires Python >=3.11.0; advisory `CVE-2026-145808` affects the `transformers serve` model-pin path | `transformers>=5.10.0` remains declared; 3.11.15 resolves 5.27.1 with 0 advisories. App uses the library `pipeline()` in `finsight_ai/models/sentiment_model.py`; no `transformers serve` usage found. 3.10 remains blocked; do not run `transformers serve` on 3.10. |
| `lightgbm` | 4.7.0 | 1 | No fixed release published (`CVE-2026-92786` / `GHSA-fhjh-xqqj-cjf5`: crafted text model out-of-bounds write during SHAP prediction); latest PyPI version is 4.7.0 | No import or runtime usage found in tracked Python code (only requirements/docs/tests). Exposure is effectively absent for current app code, and dependency pruning is a reasonable follow-up, but the package remains declared and the no-fix advisory is still reported. Not suppressed. |
| **Total** | | **96** | | |

SAST/secret scans and the fail-closed live-trading behavior were not changed in this pass. No vulnerability ignore list or suppression file was added, and `scripts/audit_dependencies.py` was left unchanged.

---

## 3. SoupSieve Python 3.11.0-3.11.4 exposure and remediation

**Finding**

- PyPI metadata: `soupsieve 3.0.1` supports Python >=3.11; `3.0.2` and all `4.x` releases require Python >=3.11.5. `3.0.1` and `3.0.2` are yanked on PyPI; `4.1.4`/`4.1.6` support >=3.11.5 and have 0 OSV advisories.
- OSV query for `soupsieve 3.0.1`: 3 vulnerabilities:
  - `GHSA-6655-6qjp-jx7x` / `CVE-2026-126191` - exponential ReDoS in selector compilation.
  - `GHSA-7g44-g9rc-x53w` / `CVE-2026-126193` - uncontrolled recursion in CSS parser.
  - `GHSA-mmhr-3c5m-f64f` / `CVE-2026-126190` - polynomial-time denial of service in descendant combinator.
  - `soupsieve 3.0.2` still has `CVE-2026-126190`; `4.1.4` has 0 OSV advisories.
- Before this pass, `requirements.txt` only selected `soupsieve>=4.1.4` on `python_full_version >= "3.11.5"`. On Python 3.11.0-3.11.4 the marker was false, so BeautifulSoup4's transitive dependency could resolve to old vulnerable SoupSieve (notably 3.0.1) silently.

**Remediation implemented**

- `requirements.txt` now contains:

```text
soupsieve>=4.1.4,<5.0.0; python_full_version >= "3.11"
```

- Effect:
  - Python 3.10.x: line not selected; 3.10 installs continue to work with the documented blocked advisories.
  - Python 3.11.0-3.11.4: line is selected, but no `soupsieve>=4.1.4` release supports those patch versions, so pip resolution fails closed with a clear error instead of silently installing a vulnerable fallback. Verified with pip download probe for 3.11.4 (exit 1) and 3.11.5 (exit 0, 4.1.6).
  - Python 3.11.5+: patched 4.1.4+ floor selected; local 3.11.15 resolves 4.1.6 with 0 advisories.
- `tests/test_requirements_parse.py` updated:
  - `test_markers_select_one_spec_per_package` now also checks Python 3.11.4 for no duplicate specs.
  - `test_patched_soupsieve_floor_selected_on_311_and_fails_closed_below_3115` asserts the floor is selected on 3.11.0/3.11.4/3.11.5/3.11.9/3.12.9, not selected on 3.10.7, requires >=4.1.4, and rejects 3.0.1.
- **Architectural decision:** Python 3.10 remains a supported legacy/local floor with documented unpatched advisories. Python 3.11.5+ (`3.11.9` in CI and Docker) is the hardened runtime. Python 3.11.0-3.11.4 is deliberately rejected for requirement installation rather than allowed to fall back to vulnerable SoupSieve. This preserves the 3.10 code compatibility promise while not silently shipping vulnerable dependency resolution.

---

## 4. Corrected audit reporting and residual risk

- Previous documents stating the Python 3.11.15 audit resolved **0 advisories** are stale/incomplete. The repeated audit (`audit311_final.json`) reports **2 non-actionable advisories with no published fix**: `pillow 13.0.0 [CVE-2026-137940]` and `lightgbm 4.7.0 [CVE-2026-92786]`. Both are printed by the audit gate and must not be described as absent.
- On Python 3.10.20, 96 advisories remain blocked by interpreter compatibility or lack of a fixed release. They are reported as blocked (exit 0 means no *installable* fix was missed), not resolved.
- No fix exists on PyPI at time of verification for `CVE-2026-137940` and `CVE-2026-92786`; the code-level mitigations are usage restrictions (trusted local images only; unused LightGBM dependency) and acceptance of residual no-fix risk for the documented threat model, not elimination.
- Recommended follow-ups: prune unused `lightgbm` in a dedicated dependency change; keep Pillow inputs trusted; run pip-audit against the built Docker image once Docker is available; keep Python 3.10 out of production exposure; monitor for fixed releases of the two no-fix CVEs and refresh the floors when published.
- Remote CI security matrix (`3.10`, `3.11.9`) and artifact upload have not executed. Local audits used Python 3.10.20 and 3.11.15.

---

## 5. Evidence commands and outputs

```text
# Python 3.11.15 requirements tests
25 passed in 1.52s

# Python 3.10.20 requirements tests
25 passed in 1.05s

# Python 3.11.15 audit
exit 0
No actionable dependency vulnerabilities...
Non-actionable advisories on Python 3.11.15 (tracked):
  pillow 13.0.0  [CVE-2026-137940] fix=none - no patched release published
  lightgbm 4.7.0  [CVE-2026-92786] fix=none - no patched release published

# Python 3.10.20 audit
exit 0
No actionable dependency vulnerabilities...
96 blocked advisories across 6 packages:
  filelock 4.1.0 (44), pillow 12.3.0 (43), soupsieve 2.10 (3),
  tornado 6.5.10 (4), transformers 5.20.2 (1), lightgbm 4.7.0 (1)

# Pip probe for the SoupSieve fail-closed guard
Python 3.11.4 target -> ERROR: No matching distribution found for soupsieve<5.0.0,>=4.1.4
Python 3.11.5 target -> Successfully downloaded soupsieve-4.1.6-py3-none-any.whl
```

Raw audit JSON/logs are outside the repository in the local temp directory (`audit311_final.json`, `audit310_final.json`) and are summarized in `UPDATED_REMAINING_ISSUES.md`.
