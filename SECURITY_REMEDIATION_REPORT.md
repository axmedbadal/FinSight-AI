# Security Remediation Report - v1.2.0

**Date:** 2026-12-31
**Branch:** `v1.2.0-deps-ci-hardening` (pushed to `origin/v1.2.0-deps-ci-hardening`)
**Verification commits:** `3678c21c1469b8f8addb4d90f303501e55417d4e` (implementation), `cb5c3ffda14de3179a5f3e08dcf3bc48c1e28dc4` (packaging/secret-scan fix), `cca88804e6fbc2d6854dc0f7a7a0b352f8dc8fa3` (runtime image cleanup), `8bbe2b0de91831d1e02e5f97b1b312c324dc4f79` (runtime pip removal and builder dependency check), `09dd56afbd3e4fad86741fe41d5f9a1d5b4eb7a3` (B4 base/CI refresh, B5 feed hardening, B6 real-history validation)
**`main` / `origin/main`:** `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c` (unchanged)
**Latest verified CI run:** `52970322759` on `09dd56afbd3e4fad86741fe41d5f9a1d5b4eb7a3` -
[run URL](https://github.com/axmedbadal/FinSight-AI/actions/runs/52970322759), **12/12 jobs success**
**Release verdict:** **NOT READY FOR RELEASE** (unfixed OS/dependency advisories and
proposed Python support/refresh policy still require documented maintainer
acceptance; see section 5)

---

## 1. Scope and safety constraints

Security remediation covers database readiness/credential handling (B2/B3),
container hardening (B1/B7), dependency audit, base-image/CI refresh, and unused
package removal (B4), plus market-data validation hardening (B5). No trading
strategy, signal, position sizing, risk calculation, or model logic was weakened
or changed; paper-only and fail-closed behavior is preserved. No credentials,
tokens, passwords, private keys, or connection strings were printed, committed,
or exposed in HTTP responses. `.env` was neither read nor committed. No security
advisories were suppressed and no tests were deleted.

---

## 2. Controls and remediations delivered

### 2.1 Database readiness and fail-closed backend selection (B2)

- Added `/readyz` readiness returning 200 ready or 503 not ready with only
  sanitized `status`, `backend`, and `reason`; `/healthz` remains liveness 200.
- Explicit backend selection: `config.json` default is local `sqlite`;
  PostgreSQL/TimescaleDB requires explicit `DB_BACKEND`, structured `DB_*`, or
  `DATABASE_URL`. Missing required config raises sanitized
  `DatabaseConfigurationError`.
- No silent fallback: PostgreSQL outage raises `DatabaseUnavailableError` and
  never provisions a SQLite file; `DB_ALLOW_SQLITE_FALLBACK=1` is explicit
  local-development opt-in and disabled when `DB_REQUIRE_DATABASE=1`.
- `PaperTradingEngine.execute_signal` re-raises DB failures after sanitized
  logging so trading fails closed and no order is recorded in the ledger.
- Regression tests: 29 tests in `tests/unit/test_database_readiness_and_config.py`
  including outage, failed connection/no SQLite file, backend selection,
  recovery, endpoint sanitization, and paper fail-closed path.

### 2.2 Secure `DATABASE_URL` and credential encoding (B3)

- `build_database_url()` percent-encodes structured credentials including
  reserved characters (`@`, `:`, `/`, `#`, `%`) and Unicode; tests cover all
  reserved characters and malformed URLs/ports.
- `validate_database_url()` rejects malformed URLs without echoing credentials;
  `redact_database_url()` masks credentials in diagnostics.
- Recommended production configuration is structured `DB_HOST`, `DB_PORT`,
  `DB_USER`, `DB_PASSWORD`, `DB_NAME`, optional `DB_SSLMODE` (documented in
  `.env.example`, `README.md`, `DEPLOYMENT.md`, `CONFIGURATION.md`, `DATABASE.md`);
  secrets are expected from operator environment/secret injection, not files.
- Real connection verified: CI `migration-integration` job on run `52970322759`
  passed the encoded `DATABASE_URL` credential integration test (`1 passed`)
  against PostgreSQL alongside 53 migration unit, 17 plain PostgreSQL, and 5
  genuine TimescaleDB integration tests.

### 2.3 Container hardening (B1/B7)

- Multi-stage `Dockerfile` pinned by digest to the refreshed Debian 13 (trixie)
  base `python:3.11.18-slim-trixie@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d`.
  This replaces the previous `python:3.11.15-slim-bookworm` pin
  (`sha256:d29f48a31a8b408ed19272ca1e7b10ebae13b240a27e862d3d4217c528e2e0c3`).
- CI matrix/reference interpreter updated from Python 3.11.15 to Python 3.11.18
  in test, smoke-api, security, and migration-image jobs.
- Runtime image contains only `ca-certificates`, `libgomp1`, `libpq5`; build
  toolchain (`gcc`, `libpq-dev`) remains in builder and is verified absent in
  runtime by CI.
- Dedicated non-root account `finsight` uid/gid `10001`, `USER 10001:10001`;
  CI verifies uid `10001` and `os.geteuid() == 10001`.
- Marked Python packaging tools in `/opt/venv` upgraded to patched releases
  (`pip>=26.3.1`, `setuptools>=84.2.1`, `wheel>=0.48.0`); system packaging
  tools and ensurepip bundled wheels removed from runtime image in `cca8880`,
  and `/opt/venv` `pip` removed in `8bbe2b0` after builder-stage
  `/opt/venv/bin/pip check` (`No broken requirements found.`). Runtime keeps
  patched `setuptools` 84.2.1 and `wheel` 0.48.0; CI asserts runtime `pip`
  absent, `setuptools` present, and `lightgbm` absent (189 installed
  distributions checked on the new image).
- `HEALTHCHECK` targets `/readyz`; compose pins
  `timescale/timescaledb:2.32.3-pg16@sha256:753531ae62fe50d3c9c0820b495521fac46652da6b6f21de634ab081114a8f7b`,
  uses structured `DB_*` env, `DB_REQUIRE_DATABASE=1`,
  `DB_ALLOW_SQLITE_FALLBACK=0`, `cap_drop: ALL`, `no-new-privileges`, `init:
  true`, tmpfs `/tmp`, named volumes, and healthchecks.
- Root filesystem is documented as intentionally writable because `/api/settings`
  atomically rewrites `/app/config.json`; read-only rootfs was not enabled.

### 2.4 Secret scanning remediation

Initial `sast` failure on commit `3678c21` consisted of 5 detect-secrets false
positives in README example placeholders and test literals. Remediation in
`cb5c3ff` replaced them with scanner-safe placeholders (`choose-a-strong-password`,
`testpass`, and constructed test password strings) without exposing real
credentials or weakening tests. On `09dd56a`, the new provenance manifest stores
SHA-256 digests grouped in 16-character hyphenated segments plus a
`checksum_format` note to avoid generic Hex High Entropy false positives;
consumers strip hyphens before comparing. Targeted local scan of the manifest
and CSV returned 0 findings. A full-repo local detect-secrets scan previously
hung and was terminated; CI `sast` is authoritative and reports
`Secret scan clean (0 files with findings)` with artifact `detect-secrets.json`
containing empty `results`.

### 2.5 Dependency remediation (B4)

- Removed unused `lightgbm>=4.6.0` from `requirements.txt` after repository
  search confirmed no tracked import or runtime usage; builder `pip check`
  passes and CI built-image check asserts `lightgbm` and `pip` are absent and
  `setuptools` is present.
- Added/kept explicit Python-version security floors and markers; updated
  comments for Python 3.11-only `pillow`/`transformers` fixes. CI audits Python
  3.10 and 3.11.18 separately.
- CI dependency audit on run `52970322759` (`scripts/audit_dependencies.py`):
  **0 actionable** (installable) vulnerabilities on both Python 3.10 and
  Python 3.11.18. All remaining advisories are blocked and reported, not
  suppressed.

| Environment | Resolved deps | Total advisories | Actionable | Blocked | Blocked packages (counts) |
|:--|--:|--:|--:|--:|:--|
| Python 3.10 (CI 3.10.22) | 294 | 96 | 0 | 96 | filelock 44, pillow 43, tornado 4, soupsieve 3, transformers 1, bleach 1 |
| Python 3.11.18 (CI) | 291 | 1 | 0 | 1 | pillow 13.0.0 1 (CVE-2026-137940, no patched release) |

On Python 3.10, 94 blocked advisories have fixes that require Python >=3.11
(confirmed by PyPI metadata checks in `audit_dependencies.py`) and 2 have no
patched release published (`pillow` CVE-2026-137940 and `bleach`
GHSA-g75f-g53v-794x). `pillow` 12.3.0 also appears in the counts above. The
container runtime uses Python 3.11.18 (pillow 13.0.0).

Proposed Python support/security-refresh policy added to `SECURITY.md` (recorded
2026-12-31, **status: proposed for maintainer approval**):
recommended production interpreter Python 3.11.18; Python 3.10 retained as a
compatibility/CI floor with blocked advisories tracked and must not be deployed
to production; review the pinned base digest at least monthly and within 7 days
of a HIGH/CRITICAL advisory; run pip-audit each CI run and fail on fixable
HIGH/CRITICAL findings; keep unfixed OS findings visible for maintainer risk
review. This policy does not accept risk on behalf of maintainers.

### 2.6 Built-image vulnerability audit (Trivy `v0.77.0`, HIGH/CRITICAL)

CI runs a full report (`ignore-unfixed: false`, exit 0, artifact
`trivy-image-audit`) and a separate fixable gate (`ignore-unfixed: true`,
exit 1 on fixable HIGH/CRITICAL findings). Run `52970322759` passed both gates.

| Image commit | Python packages | Debian OS | Notes |
|:--|:--|:--|:--|
| `3678c21` (first audit, bookworm) | 5 HIGH, 0 CRITICAL | Debian 12.15: 90 (88 HIGH, 2 CRITICAL), unfixed | Packaging tools (`jaraco.context 5.3.0`, `setuptools 70.3.0`, `wheel 0.45.1`) duplicated across system/venv copies. |
| `cb5c3ff` (venv+system packaging upgrade) | 1 HIGH, 0 CRITICAL | Debian 12.15: 90 (88 HIGH, 2 CRITICAL), unfixed | Remaining system `setuptools 70.3.0` CVE-2025-47273. |
| `cca8880` (system cleanup) | 1 HIGH, 0 CRITICAL | Debian 12.15: 90 (88 HIGH, 2 CRITICAL), unfixed | `setuptools 70.3.0` metadata vendored in remaining `/opt/venv` `pip`. |
| `8bbe2b0` (runtime pip removal) | **0 HIGH, 0 CRITICAL** | Debian 12.15: 90 (88 HIGH, 2 CRITICAL), unfixed | Runtime `/opt/venv` `pip` removed; builder `pip check` clean. |
| `09dd56a` (new base/CI refresh) | **0 HIGH, 0 CRITICAL** | **Debian 13.8: 66 HIGH, 0 CRITICAL, all unfixed** | New trixie base; no fixed package version listed in any finding (`affected`/`fix_deferred` statuses); no Python or node package findings. |

Debian OS findings are reported, not suppressed; the Trivy fixable gate fails
only on fixable HIGH/CRITICAL findings. The base-image refresh reduced the
Debian findings from 90 (including 2 CRITICAL) to 66 HIGH and 0 CRITICAL on
Debian 13.8, but the remaining 66 HIGH findings are still unfixed and require
maintainer review before release.

Artifact evidence (run `52970322759` on `09dd56a`):

- `trivy-image-audit`: artifact ID `18332159055`
- `pip-audit-report-3.10`: artifact ID `18332361222`
- `pip-audit-report-3.11.18`: artifact ID `18332176241`
- `detect-secrets-report`: artifact ID `18330744787`

---

## 3. SAST and static checks

- CI `sast` (run `52970322759` on `09dd56a`): Bandit high/high clean;
  detect-secrets `Secret scan clean (0 files with findings)` (empty `results`).
- Local checks (Python 3.10.7): `ruff check .` passed; compileall/py_compile
  passed; mypy incremental gate success; Bandit high-severity gate clean
  (unfiltered targeted scan retained only pre-existing Low B311/B110 in
  `data_collector.py`, no High/Medium findings).
- `git diff --check`: clean.
- No secrets or credentials exposed in code, docs, error responses, or logs;
  malformed database URL and readiness errors are sanitized.

---

## 4. Tests and audit reproduction

- Local full pytest (Python 3.10.7, CI-equivalent exclusions): **1031 passed,
  9 skipped, 8 warnings in 319.74 s**, exit 0.
- Local targeted B5/B6/requirements/hygiene suite: **145 passed in 12.16 s**
  (`test_market_data_contract.py` 28, `test_data_feed_resilience.py` 37,
  `test_ws_streamer.py` 14, `test_ml_validation_framework.py` 33,
  `test_requirements_parse.py` 24, `test_repository_hygiene.py` 9).
- Local real-history ML runner (`scripts/run_ml_validation.py`) exit 0 with
  manifest hash match; see `ML_VALIDATION_REPORT.md`.
- CI run `52970322759` on `09dd56a`: **12/12 jobs success**.
- CI `test (3.10)` / `test (3.11.18)`: **1031 passed, 6 skipped** each (4 / 39
  warnings).
- CI `smoke-api (3.10)` / `smoke-api (3.11.18)`: **33 passed, 2 skipped** each.
- CI `security (3.10)` / `security (3.11.18)`: dependency audit gate passed;
  artifacts uploaded.
- CI `migration-integration`: 53 migration unit + 1 encoded DB URL integration
  + 17 plain PostgreSQL integration + 5 genuine TimescaleDB integration tests
  passed.
- CI `docker`: healthcheck, non-root, PostgreSQL backend, outage fail-closed,
  recovery, Trivy audit, and built-image package checks passed; details are in
  `FINAL_VERIFICATION_REPORT.md`.

---

## 5. Residual risk and required decisions

1. **Debian OS unfixed advisories (HIGH):** 66 HIGH findings on Debian 13.8,
   all without a fixed package version at scan time (down from 90 findings
   including 2 CRITICAL on Debian 12.15). Required decision: documented risk
   acceptance/mitigation and implementation of the proposed base-image refresh
   cadence.
2. **Python no-fix/blocked advisories (HIGH):** `pillow 13.0.0` CVE-2026-137940
   (no patched release) on Python 3.11.18, plus 96 blocked advisories on Python
   3.10 (94 require Python >=3.11, 2 no-fix). Required decision: approve or
   revise the proposed Python support/security-refresh policy; do not suppress
   advisories.
3. **Container/remote verification gap (MEDIUM):** Docker/TimescaleDB/Trivy
   verification is remote CI only; local Docker/TimescaleDB is unavailable.
4. **Market data reliability evidence (HIGH):** mocked B5 coverage was expanded
   (connection-liveness, malformed frames, prolonged disconnect/backoff,
   reconnect/REST fallback, Yahoo breaker/token handling), but production
   soak/outage/latency/SLA evidence remains absent; see
   `MARKET_DATA_RELIABILITY_REPORT.md`.
5. **Real-history ML evidence (HIGH):** a reproducible real-history study was
   delivered, but OOS Brier skill is only 0.00066 with 99.2% of probabilities
   near 0.5; no production model approval exists and cost-aware OOS backtest is
   negative (mean -37.91%). See `ML_VALIDATION_REPORT.md`.
6. **Read-only rootfs (LOW):** intentionally not enabled due to runtime
   `/app/config.json` atomic settings updates; documented in compose.
7. **PR/release governance:** PR #21 remains draft and unmerged; no tag,
   release, deployment, or real-money trading enabled.

---

## 6. Verdict

Security remediation substantially improved the release posture and closed
B1/B2/B3/B7 with verified tests and CI evidence. B4 residual advisories were
reduced (base image Debian findings 90 -> 66 and 0 CRITICAL, Python package
findings 0) and a Python support/refresh policy is proposed, but the release is
**NOT READY FOR RELEASE** until maintainers formally approve or revise that
policy and explicitly accept or remediate the remaining unfixed OS/dependency
risks, and until the remaining production market-data and ML evidence gaps are
addressed.
