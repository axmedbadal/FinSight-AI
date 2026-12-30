# Security Remediation Report - v1.2.0

**Date:** 2026-12-30
**Branch:** `v1.2.0-deps-ci-hardening` (pushed to `origin/v1.2.0-deps-ci-hardening`)
**Verification commits:** `3678c21c1469b8f8addb4d90f303501e55417d4e` (implementation), `cb5c3ffda14de3179a5f3e08dcf3bc48c1e28dc4` (packaging/secret-scan fix), `cca88804e6fbc2d6854dc0f7a7a0b352f8dc8fa3` (runtime image cleanup), `8bbe2b0de91831d1e02e5f97b1b312c324dc4f79` (runtime pip removal and builder dependency check)
**`main` / `origin/main`:** `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c` (unchanged)
**Release verdict:** **NOT READY FOR RELEASE** (residual unfixed dependency/OS advisories require documented maintainer acceptance; see section 6)

---

## 1. Scope and safety constraints

Security remediation covers database readiness/credential handling (B2/B3),
container hardening (B1/B7), dependency audit and unused package removal (B4),
and market-data validation hardening (B5). No trading strategy, signal,
position sizing, risk calculation, or model logic was weakened or changed;
paper-only and fail-closed behavior is preserved. No credentials, tokens,
passwords, private keys, or connection strings were printed, committed, or
exposed in HTTP responses. `.env` was neither read nor committed. No security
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
- Real connection verified: CI `migration-integration` job runs
  `tests/integration/test_database_url_integration.py` with a reserved-character
  password against PostgreSQL; passed.

### 2.3 Container hardening (B1/B7)

- Multi-stage `Dockerfile` pinned by digest to
  `python:3.11.15-slim-bookworm@sha256:d29f48a31a8b408ed19272ca1e7b10ebae13b240a27e862d3d4217c528e2e0c3`.
- Runtime image contains only `ca-certificates`, `libgomp1`, `libpq5`; build
  toolchain (`gcc`, `libpq-dev`) remains in builder and is verified absent in
  runtime by CI.
- Dedicated non-root account `finsight` uid/gid `10001`, `USER 10001:10001`;
  CI verifies uid `10001` and `os.geteuid() == 10001`.
- Marked Python packaging tools in `/opt/venv` upgraded to patched releases
  (`pip>=26.3.1`, `setuptools>=84.2.1`, `wheel>=0.48.0`); system packaging
  tools and ensurepip bundled wheels removed from runtime image in `cca8880`,
  and `/opt/venv` `pip` removed in `8bbe2b0` after builder-stage
  `/opt/venv/bin/pip check` (`No broken requirements found`). Runtime keeps
  patched `setuptools` 84.2.1 and `wheel` 0.48.0; CI asserts runtime `pip`
  absent, `setuptools` present, and `lightgbm` absent.
- `HEALTHCHECK` targets `/readyz`; compose pins
  `timescale/timescaledb:2.32.3-pg16@sha256:753531ae62fe50d3c9c0820b495521fac46652da6b6f21de634ab081114a8f7b`,
  uses structured `DB_*` env, `DB_REQUIRE_DATABASE=1`,
  `DB_ALLOW_SQLITE_FALLBACK=0`, `cap_drop: ALL`, `no-new-privileges`, `init:
  true`, tmpfs `/tmp`, named volumes, and healthchecks.
- Root filesystem is documented as intentionally writable because `/api/settings`
  atomically rewrites `/app/config.json`; read-only rootfs was not enabled.

### 2.4 Secret scanning remediation

Initial `sast` failure on commit `3678c21` consisted of 5 detect-secrets false
positives:

- `README.md` example placeholder lines (Secret Keyword).
- `tests/unit/test_database_readiness_and_config.py` test placeholder literals
  (Secret Keyword / Basic Auth Credentials).

Remediation in `cb5c3ff`: replaced with scanner-safe test/example placeholders
(`choose-a-strong-password`, `testpass`, and constructed test password strings)
without exposing real credentials or weakening tests; assertions updated to
match. Final CI `sast` reports Bandit clean and
`Secret scan clean (0 files with findings)`. Local scan of changed files also
reported 0 findings. All temporary local secret-scan processes were terminated.

### 2.5 Dependency remediation (B4)

- Removed unused `lightgbm>=4.6.0` from `requirements.txt` after repository
  search confirmed no tracked import or runtime usage; builder `pip check`
  passes and CI built-image check asserts `lightgbm` and `pip` are absent and
  `setuptools` is present.
- Added/kept explicit Python-version security floors and markers; CI audits
  Python 3.10 and 3.11.15 separately.
- CI dependency audit (`scripts/audit_dependencies.py`): **0 actionable**
  (installable) vulnerabilities on both Python 3.10 and 3.11.15. All remaining
  advisories are blocked and reported, not suppressed.

| Environment | Resolved deps | Total advisories | Actionable | Blocked | Blocked packages (counts) |
|:--|--:|--:|--:|--:|:--|
| Python 3.10 | 294 | 96 | 0 | 96 | filelock 44, pillow 43, tornado 4, soupsieve 3, transformers 1, bleach 1 |
| Python 3.11.15 | 291 | 1 | 0 | 1 | pillow 13.0.0 1 (CVE-2026-137940, no patched release) |

On Python 3.10, 94 blocked advisories have fixes that require Python >=3.11
(confirmed by PyPI metadata checks in `audit_dependencies.py`) and 2 have no
patched release published; `pillow` 12.3.0 also appears in the counts above.
The container runtime uses Python 3.11.15 (pillow 13.0.0).

### 2.6 Built-image vulnerability audit (Trivy `v0.77.0`, HIGH/CRITICAL)

CI runs a full report (`ignore-unfixed: false`, exit 0, artifact
`trivy-image-audit`) and a separate fixable gate (`ignore-unfixed: true`,
exit 1 on fixable HIGH/CRITICAL findings).

| Image commit | Python packages | Debian 12.15 OS | Notes |
|:--|:--|:--|:--|
| `3678c21` (first audit) | 5 HIGH, 0 CRITICAL | 90 (88 HIGH, 2 CRITICAL), all unfixed | Python: `jaraco.context 5.3.0` CVE-2026-23949 (fixed 6.1.0), `setuptools 70.3.0` CVE-2025-47273 (fixed 78.1.1), `wheel 0.45.1` CVE-2026-24049 (fixed 0.46.2), duplicated across system/venv copies. |
| `cb5c3ff` (after venv+system packaging upgrade) | 1 HIGH, 0 CRITICAL | 90 (88 HIGH, 2 CRITICAL), all unfixed | Remaining system `setuptools 70.3.0` CVE-2025-47273. |
| `cca8880` (after system cleanup) | 1 HIGH, 0 CRITICAL | 90 (88 HIGH, 2 CRITICAL), all unfixed | Trivy reported `setuptools 70.3.0` from metadata vendored in remaining `/opt/venv` `pip` (`pip/_vendor/vendor.txt`). |
| `8bbe2b0` (final code commit) | **0 HIGH, 0 CRITICAL** | 90 (88 HIGH, 2 CRITICAL), unfixed | Runtime `/opt/venv` `pip` removed; builder `pip check` clean; app uses patched `/opt/venv` packaging tools. |

Debian OS findings (90) are all without a fixed package version in the
configured repository at scan time (Trivy statuses include `fix_deferred`,
`affected`, `will_not_fix`); CRITICAL examples are `libsqlite3-0` CVE-2025-7458
and `zlib1g` CVE-2023-45853. They are documented, not suppressed; Trivy gate
fails only on fixable findings.

Artifact evidence (final run `52819847738` on `8bbe2b0`; earlier iterations `52745686833`, `52748828935`):

- `trivy-image-audit`: `18269718002`
- `pip-audit-report-3.10`: `18267894307`
- `pip-audit-report-3.11.15`: `18268278485`
- `detect-secrets-report`: `18270430527`

---

## 3. SAST and static checks

- CI `sast` (final run `52819847738` on `8bbe2b0`): Bandit high/high clean; detect-secrets `0 findings` (empty `results`).
- Local checks: `ruff check .` passed; compileall/py_compile passed; mypy
  incremental gate success; Bandit targeted scan clean.
- `git diff --check`: clean.
- No secrets or credentials exposed in code, docs, error responses, or logs;
  malformed database URL and readiness errors are sanitized.

---

## 4. Tests and audit reproduction

- `python -m pytest tests/unit/test_database_readiness_and_config.py tests/unit/test_market_data_contract.py tests/unit/test_ml_validation_framework.py tests/test_requirements_parse.py tests/test_repository_hygiene.py -q`
  -> **110 passed** in 25.62 s (local Python 3.10.7).
- Full local suite: **1018 passed, 9 skipped, 8 warnings** in 332.76 s.
- Final CI run `52819847738` on `8bbe2b0`: **12/12 jobs success**.
- CI `test (3.10)` / `test (3.11.15)`: **1018 passed, 6 skipped** each (4 / 39 warnings).
- CI `security (3.10)` / `security (3.11.15)`: dependency audit gate passed;
  artifacts uploaded.
- CI `migration-integration`: 53 migration unit + 1 encoded DB URL integration
  + 17 plain PostgreSQL integration + 5 genuine TimescaleDB integration tests
  passed.
- CI `docker`: healthcheck, non-root, PostgreSQL backend, outage fail-closed,
  recovery, Trivy audit, and built-image package check evidence recorded in
  `DOCKER_TIMESCALEDB_VERIFICATION.md`.

---

## 5. Residual risk and required decisions

1. **Debian OS unfixed advisories (HIGH):** 90 HIGH/CRITICAL findings with no
   fixed package version at scan time. Required decision: documented risk
   acceptance/mitigation and a base-image refresh/tracking cadence.
2. **Python no-fix/blocked advisories (HIGH):** `pillow 13.0.0` CVE-2026-137940
   (no patched release), plus 96 blocked advisories on Python 3.10 (94 require
   Python >=3.11, 2 no-fix). Required decision: Python 3.10 support policy and
   monitoring/upgrade triggers; do not suppress advisories.
3. **Container/remote verification gap (MEDIUM):** Docker/TimescaleDB/Trivy
   verification is remote CI only; local Docker/TimescaleDB unavailable.
4. **Market data/ML validation evidence (HIGH):** production feed reliability
   and real-history calibrated ML validation remain unproven; see
   `MARKET_DATA_RELIABILITY_REPORT.md` and `ML_VALIDATION_REPORT.md`.
5. **Read-only rootfs (LOW):** intentionally not enabled due to runtime
   `/app/config.json` atomic settings updates; documented in compose.
6. **PR/release governance:** PR #21 remains draft and unmerged; no tag,
   release, deployment, or real-money trading enabled.

---

## 6. Verdict

Security remediation substantially improved the release posture and closed
B1/B2/B3/B7 with verified tests and CI evidence, but the release is **NOT READY
FOR RELEASE** until the residual dependency/OS risks are formally accepted or
remediated and the missing production market-data/ML evidence is addressed.
