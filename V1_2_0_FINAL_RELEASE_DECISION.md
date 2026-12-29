# FinSight AI v1.2.0 — Final Release Decision

**Decision date:** 2026-12-29
**Final verdict:** **NOT READY FOR RELEASE**

> This is a documentation-reconciliation decision only. It does not modify application code, trading strategy/model logic, dependencies, Docker images, CI configuration, or `main`. Passing CI verifies the implemented software and tests; it does **not** prove trading profitability, live-trading readiness, exchange connectivity, or production ML performance.

---

## 1. Current branch, commit, and PR status

| Item | Value |
|:--|:--|
| Working branch | `v1.2.0-deps-ci-hardening` (pushed to `origin/v1.2.0-deps-ci-hardening`) |
| Branch HEAD at start of this reconciliation | `be4070af21a8f9f208a168db55ff0c7b5cbe005e` (`docs: add database migration verification report`) |
| Migration evidence code commit | `b43f4a20ab74886539f38e98e17e6c007baa75fd` |
| Documentation change | This reconciliation is a docs-only commit on top of `be4070a`; only release documentation files are modified |
| `main` / `origin/main` | `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c` (unchanged) |
| Draft PR | #21 — open, `draft: true`, `merged: false`, base `main`, head `be4070a` at audit time; **not merged** |
| Tags/releases/deployments | No `v1.2.0` tag, GitHub release, production deployment, or real-money trading enabled; latest published release remains `v1.1.0` |
| Working tree | Clean before documentation edits; `ROADMAP.md` matches `main` and was not modified |

Draft PR #21 remains open for maintainer review only. Merging, marking ready, tagging, or releasing requires separate explicit authorization.

---

## 2. Latest CI and verification evidence

### 2.1 Authoritative migration CI run

**GitHub Actions run `52504778296`** ([run URL](https://github.com/axmedbadal/FinSight-AI/actions/runs/52504778296)):

- Head commit: `b43f4a20ab74886539f38e98e17e6c007baa75fd`
- Event: `pull_request`
- Created `2026-12-29T10:51:08Z`; completed `2026-12-29T11:04:45Z`
- Status: **completed / success**
- Actual job count: **12 / 12 successful** (independently confirmed against the GitHub Actions API)

| Job | Job ID | Conclusion |
|:--|--:|:--|
| `lint` | `162435482697` | success |
| `typecheck` | `162435482518` | success |
| `compile` | `162435482617` | success |
| `sast` | `162435482656` | success |
| `security (3.10)` | `162435482517` | success |
| `security (3.11.15)` | `162435482550` | success |
| `smoke-api (3.10)` | `162435482610` | success |
| `smoke-api (3.11.15)` | `162435482700` | success |
| `test (3.10)` | `162435482905` | success |
| `test (3.11.15)` | `162435482568` | success |
| `migration-integration` | `162435482118` | success |
| `docker` | `162438209437` | success |

Key job evidence:

- `migration-integration` ran migration unit tests, plain PostgreSQL 16 integration, and genuine TimescaleDB integration against `timescale/timescaledb:latest-pg16`; all steps succeeded.
- `test (3.10)` and `test (3.11.15)` ran with `MIGRATION_REQUIRE_DATABASE=1` and `MIGRATION_REQUIRE_TIMESCALEDB=1`.
- `docker` ran build, compose stack start, `/healthz` polling, PostgreSQL backend connectivity assertion, and `docker compose down -v` teardown.
- `sast` ran Bandit high/high and detect-secrets with both steps successful.

The baseline documentation commit `be4070af21a8f9f208a168db55ff0c7b5cbe005e` (`docs: add database migration verification report`) also completed **success** in remote CI run `52509975127` (updated `2026-12-29T11:35:48Z`) across **12/12 jobs**. That is a docs-only commit on top of the migration evidence commit; it does not change the migration test results above. The reconciliation commit that adds this decision document triggers a further CI run on the same 12-job workflow.

### 2.2 Migration verification (authoritative: `DATABASE_MIGRATION_VERIFICATION_REPORT.md`)

| Check | Result | Execution scope |
|:--|:--|:--|
| Migration unit tests | **53 passed** | Local Python 3.10.7 |
| Plain PostgreSQL integration tests | **17 passed** (371.40 s) | Local temporary PostgreSQL 12.2 |
| Genuine TimescaleDB integration tests | **5 passed** | Remote CI `timescale/timescaledb:latest-pg16` in run `52504778296` |
| Full repository pytest (CI exclusions) | **942 passed, 5 skipped, 8 warnings** (505.07 s), exit 0 | Local Python 3.10.7 |
| Real source rehearsal (`data/monitoring.db`) | **15/15 tables, 19,769/19,769 rows migrated and verified**, SHA-256 digests matched | Local temporary PostgreSQL 12.2 database |
| Idempotent rerun | **0 inserted, 19,769 already present**, all tables re-verified, no duplicates | Same temporary database |
| Genuine hypertables | **6 mandatory hypertables verified** with extension, catalog entries, `timestamp` dimensions, and chunks; excluded tables remained regular | Remote CI only |
| Failure behavior | Interrupted migration/resume, failed-batch atomic rollback, source-row conflict refusal, incompatible-schema fail-closed, and verification mismatch fail-closed tested | Local + remote CI as detailed in migration report |
| Static checks | Ruff clean; compile clean; Bandit high/high clean; migration-file secret scan 0 findings | Local; repeated in remote CI |

**Honest scope limitation:** genuine TimescaleDB behavior was verified **remotely in CI, not locally**. The local machine has plain PostgreSQL 12.2 only and no Docker or TimescaleDB extension. The three CI-excluded smoke scripts were not part of the local full-suite command; CI runs them through `smoke-api`.

Migration commit history: `e9609fb`, `c7518af`, `cd9fc9f`, `c132df8`, `d90e8af`, `b43f4a2` (see `DATABASE_MIGRATION_VERIFICATION_REPORT.md` §2). Earlier failed runs were caused by fixable test fixtures/assertions and CI test ordering, not remaining migration defects; details are recorded in that report.

---

## 3. Completed engineering work

- **Fail-closed SQLite → PostgreSQL/TimescaleDB migration tooling:** shared `migration_core.py` engine with thin CLI wrappers, argparse `--help`/`--dry-run`/`--batch-size`/`--verify`/`--verbose`, environment-only credentials, secret redaction, transactional batched inserts, idempotency ledger, additive schema planning, verification, and explicit exit codes.
- **Schema/type/ID fidelity:** preserves IDs/timestamps/NULLs/Unicode/special characters/JSON metadata; handles `SERIAL`/`INTEGER`, `BOOLEAN`/`INTEGER`, `JSON`/`JSONB`, `TIMESTAMP`/`TIMESTAMPTZ`, `INTERVAL`/`TEXT`, composite PK/sequence and `alerts.id` TEXT PK; refuses incompatible existing schemas without destructive changes; refuses changed-source overwrite.
- **Genuine TimescaleDB handling:** explicitly verifies extension availability, creates only appropriate mandatory hypertables, fails closed (exit 7) on mandatory hypertable failure or incompatible unique/PK constraints, and distinguishes plain PostgreSQL from genuine TimescaleDB.
- **Verification:** per-table counts, missing/extra/mismatched rows, duplicate IDs, NULL keys, ledger presence/mismatches, failed insertions, and canonical SHA-256 row digests; verification failure exits 10.
- **CI coverage:** added migration compile checks, `migration-integration` job with plain PostgreSQL 16 and genuine TimescaleDB services, and fail-closed migration environment requirements in the `test` matrix.
- **Prior v1.2.0 hardening retained:** authentication/rate limiting, SoupSieve fail-closed dependency boundary, Python 3.11.15 Docker base, CI Docker backend assertion/teardown fix, SAST/secret-scan hardening, and fail-closed paper-only trading behavior.
- **Migration evidence report:** `DATABASE_MIGRATION_VERIFICATION_REPORT.md` records commit/file manifest, fixed defects, exit codes, per-table real-source counts, and TimescaleDB evidence.

No application/trading/model code was changed in this reconciliation, and no dependency advisory was suppressed.

---

## 4. Remaining blockers — independent reassessment

| ID | Item | Classification | Independent evidence and rationale |
|:--|:--|:--|:--|
| **B1** | Dockerfile healthcheck and built-image security audit | **OPEN** | Remote CI run `52504778296` job `docker` (`162438209437`) built the image, started compose, observed `/healthz`, asserted the PostgreSQL backend, and tore down cleanly. However, CI polls `/healthz` externally rather than asserting Docker's container health status from the Dockerfile `HEALTHCHECK`; the `HEALTHCHECK` probes the liveness-only endpoint. No built-image `pip-audit`/image vulnerability scan runs in CI or locally. Local Docker is unavailable. |
| **B2** | Database readiness versus liveness and silent SQLite fallback | **OPEN** | `monitoring_system/monitoring_api.py` `healthz()` returns `{'status':'ok'}`, 200 unconditionally; there is no `/readyz`/readiness probe. `db_layer.get_sync_connection()` catches PostgreSQL connection/import errors, logs a warning, sets `_pg_fellback=True`, and returns SQLite; `get_backend_name()` then reports `sqlite`. Compose `pg_isready` and the CI backend assertion only verify the healthy path. A container can be `/healthz` healthy on SQLite. |
| **B3** | Database URL password encoding | **OPEN** | `docker-compose.yml` still constructs `DATABASE_URL` with raw interpolation: `postgresql://postgres:${DB_PASSWORD...}@finsight-db:5432/finsight`. Reserved URL characters (`@`, `:`, `/`, `#`, `%`, etc.) would break the URL; no URL-encoding or full `DATABASE_URL` override is implemented, and CI only exercises `ci-test-password`. |
| **B4** | Remaining Python dependency advisories (including Pillow and LightGBM) | **OPEN** | Requirements and the audit wrapper still report no-fix/blocked advisories; nothing is suppressed. Verified audits on 2026-12-27 record Python 3.11.15: 0 actionable, **2 no-fix advisories** (`pillow 13.0.0`, `CVE-2026-137940`; `lightgbm 4.7.0`, `CVE-2026-92786`). Python 3.10.20: 0 actionable, **96 blocked advisories** (`filelock` 44, `pillow` 43, `soupsieve` 3, `tornado` 4, `transformers` 1, `lightgbm` 1). CI `security` jobs in run `52504778296` succeeded because the wrapper exits 0 when no installable fix exists; success is **not** zero advisories. Maintainer risk acceptance or remediation (e.g., pruning unused `lightgbm`, monitoring Pillow, keeping 3.10 out of production) is still required. |
| **B5** | Live exchange feed verification | **OPEN** | Binance WS streamer/REST fallback and fail-safe `DEGRADED` feed health exist (`ws_streamer.py`, `data_collector.py`, `feed_health.py`) and unit tests cover mocked lifecycle/failure paths. `tests/unit/test_data_feed_resilience.py` explicitly mocks all external I/O; no live Binance/Yahoo connectivity, real WebSocket lifecycle, latency, disconnect, or rate-limit validation was executed. Yahoo remains delayed/fallback. The live path fails closed; no live-trading readiness or profitability claim is supported. |
| **B6** | Production ML calibration and real historical-data validation | **OPEN** | Calibration/uncertainty mechanics and chronological split guards are tested with synthetic fixtures (`ML_VALIDATION_REPORT.md`, `tests/unit/test_ml_uncertainty.py`). No production-trained/calibrated model or real-history calibration/walk-forward study was executed; uncalibrated meta-labeler output is rejected (`meta_labeler_uncalibrated` → `HOLD`). Do not claim production ML calibration, forecast accuracy, or profitability. |
| **B7** | Docker non-root execution and image pinning | **OPEN** | `Dockerfile` has no `USER` (runtime defaults to root), uses mutable tag `python:3.11.15-slim` (not digest-pinned), and keeps build tooling (`gcc`, `libpq-dev`) in the image. `docker-compose.yml` uses floating `timescale/timescaledb:latest-pg16` rather than a pinned tag/digest. CI actions use version tags rather than commit SHAs as well. |
| **B8** | Outstanding `ROADMAP.md` issue | **RESOLVED** | Working tree is clean (`git status --porcelain` empty); `git diff main...HEAD -- ROADMAP.md` is empty; current line 1 is `# Roadmap`; no branch commit touched `ROADMAP.md`. The previously reported uncommitted edit is not present. No `ROADMAP.md` changes were made during this reconciliation. |

### Superseded blockers now closed

| Previously reported issue | Current classification | Evidence |
|:--|:--|:--|
| SQLite migration scripts unsafe/incomplete (no rows, silent skips, `--help` unsafe, schema drift) | **RESOLVED** | Replaced by fail-closed `migration_core.py`; 53 unit + 17 PostgreSQL + 5 TimescaleDB tests passed; real-source 19,769/19,769 rows verified; exit codes documented in `DATABASE_MIGRATION_VERIFICATION_REPORT.md`. |
| Genuine TimescaleDB extension/hypertable integration unverified | **VERIFIED (remote CI only)** | Run `52504778296` job `migration-integration` (`162435482118`) verified extension, six genuine hypertables, dimensions/chunks, resume, conversion, and fail-closed constraints. Not locally verified. |
| Remote CI not green / job count understated as 12 vs 11 | **VERIFIED** | Run `52504778296` completed success with **12/12** jobs successful; job IDs listed in §2.1. |

---

## 5. Security risk assessment

- **Dependency risk:** unresolved advisories remain visible and unsuppressed. Python 3.11.15 has two no-fix advisories (Pillow, LightGBM); Python 3.10 has 96 blocked advisories. Code-level exposure is reduced by usage review (Pillow only for repository-owned preview assets; no tracked LightGBM import/use) and by making Python 3.11.5+ the hardened runtime, but this is risk reduction, not elimination. Residual risk requires maintainer acceptance or dependency remediation. Python 3.11.0–3.11.4 intentionally fails requirements resolution rather than selecting vulnerable SoupSieve.
- **Container/runtime risk:** built image has not been independently vulnerability-audited; container runs as root; base/TimescaleDB images are tagged, not digest-pinned; healthcheck proves only process liveness. Compose password interpolation is not safe for arbitrary secrets.
- **Availability/data risk:** PostgreSQL failure silently degrades to local SQLite rather than surfacing unready status; production operators could unknowingly write to a different backend. Migration is additive/fail-closed and refuses destructive repair; operators must plan backups/maintenance windows and resolve incompatible existing schemas or changed source rows manually.
- **Application security controls retained:** fail-closed signal gate, paper-only execution, sanitized inputs, authentication/rate limiting tests, SAST (Bandit high/high), secret scanning, and no real-money order path enabled. Broader Bandit medium/low findings, single-process in-memory rate limiting, localStorage dashboard token, and lack of DAST/fuzzing remain documented residual risks.
- **No new claims:** passing SAST/security jobs means the configured gates passed; it does not mean zero vulnerabilities or zero advisories. No finding was suppressed to obtain green CI.

---

## 6. Production deployment limitations

- Do **not** deploy v1.2.0 to real-money trading; the project explicitly excludes real-money trading/exchange order placement, and live feeds are unverified. Paper/research mode only.
- Do not claim profitability, forecast accuracy, or calibrated production ML performance; backtest/paper results are not guarantees, and uncalibrated models fail closed to `HOLD`.
- Genuine TimescaleDB behavior is evidenced only by remote CI against `timescale/timescaledb:latest-pg16`; local validation is plain PostgreSQL 12.2. Production should pin image digests and re-run real TimescaleDB validation in its target environment.
- Before migrating production data: take backups, run `--dry-run`, use isolated staging first, expect fail-closed exits on incompatible schemas/changed rows, and review the additive `_finsight_migration_ledger` table. No production database was touched in this work.
- Database readiness must be handled operationally until B2 is closed: monitor backend logs/state and assert PostgreSQL connectivity rather than trusting `/healthz` alone. Avoid reserved-character passwords in compose until B3 is fixed.
- Docker image hardening (non-root, image audit, digest pinning) and dependency advisory acceptance remain release gates.
- The deployed application requires Python 3.11.5+ for the hardened dependency set; Python 3.10 remains a legacy/local compatibility floor with blocked advisories.

---

## 7. Exact conditions required before release

The verdict can change to READY only when **all** of the following are satisfied and documented with fresh evidence:

1. **B4 — Advisories:** either remediate Pillow/LightGBM no-fix exposure and the Python 3.10 blocked set as applicable, or record explicit maintainer risk acceptance with scope/mitigations; never suppress advisories to make the audit green. Keep CI security jobs green without hiding the reported advisory set.
2. **B1 — Container verification:** assert the Dockerfile `HEALTHCHECK` actually transitions the container to healthy in CI/runtime, and run a built-image dependency/vulnerability audit (e.g., `pip-audit` or image scanner) against the exact release image, recording results.
3. **B2 — Readiness/fallback:** add and test a database readiness probe/backend assertion (e.g., `/readyz` with `SELECT 1` and active backend) and define fail-fast versus fallback policy so a PostgreSQL failure cannot silently present as a healthy production service. If liveness-only `/healthz` plus fallback is retained deliberately, obtain explicit documented risk acceptance with operational safeguards.
4. **B3 — Credential encoding:** URL-encode `DB_PASSWORD` or accept a full `DATABASE_URL` secret, and verify connection behavior with reserved URL characters.
5. **B7 — Container hardening:** run as a non-root user and pin Dockerfile base and TimescaleDB images (preferably digests); verify the hardened image still passes build/compose/backend smoke.
6. **B5/B6 — Live/ML scope:** either complete read-only/paper live-feed validation and chronological real-history ML training/calibration validation, or explicitly scope v1.2.0 to paper/research use with fail-closed `HOLD` behavior and document that live trading, live feed reliability, and calibrated production ML are unsupported/disabled. Never claim live-trading readiness without the former.
7. **Migration operational go/no-go (production use):** run `--dry-run` and a verified rehearsal against a production-like TimescaleDB target with backups, review exit codes/ledger, and confirm target schema compatibility. CI evidence remains required but does not by itself authorize production migration.
8. **Final CI and authorization:** keep all 12 CI jobs green on the release commit (including `migration-integration`, both Python test jobs, SAST, security, and Docker); complete maintainer review of this report and the migration report; obtain explicit authorization to mark PR #21 ready, merge to `main`, tag `v1.2.0`, and publish a release. Until then, `main` stays untouched and PR #21 remains draft/unmerged.

---

## 8. Final verdict

**NOT READY FOR RELEASE.**

The database migration workstream and genuine TimescaleDB integration are now implemented and verified (with TimescaleDB verified remotely, not locally), remote CI is green with **12/12 jobs**, and the `ROADMAP.md` hygiene issue is resolved. However, seven genuinely outstanding blockers remain open (B1–B7): Docker healthcheck/image-audit gaps, liveness-only health with silent SQLite fallback, unsafe compose password interpolation, residual dependency advisories, unverified live feeds, unvalidated production ML calibration, and container non-root/image pinning. Merge, tag, release, deployment, and real-money trading are not authorized.
