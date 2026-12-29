# Updated Remaining Issues — v1.2.0 Release Reconciliation

**Last updated:** 2026-12-29 (documentation reconciliation; migration/CI evidence from 2026-12-29 session and earlier hardening runs)
**Branch:** `v1.2.0-deps-ci-hardening` (pushed to `origin/v1.2.0-deps-ci-hardening`; audit baseline HEAD `be4070af21a8f9f208a168db55ff0c7b5cbe005e`; migration evidence code commit `b43f4a20ab74886539f38e98e17e6c007baa75fd`; draft PR #21 open against `main`; `main` and `origin/main` remain `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c`)
**Release verdict:** **NOT READY FOR RELEASE**
**Authoritative current-state documents:**
- `V1_2_0_FINAL_RELEASE_DECISION.md`
- `V1_2_0_RELEASE_BLOCKER_REPORT.md`
- `DATABASE_MIGRATION_VERIFICATION_REPORT.md`
- `DOCKER_TIMESCALEDB_VERIFICATION.md`
- `SECURITY_REMEDIATION_REPORT.md`

> This document supersedes the 2026-12-27 issue snapshot. The SQLite-to-PostgreSQL/TimescaleDB migration is complete and verified; genuine TimescaleDB integration is verified in remote CI only. Release remains blocked by open security, container, readiness, live-feed, and production-ML items. No application code, trading strategy/model logic, dependencies, Docker images, CI configuration, `ROADMAP.md`, or `main` was modified in this reconciliation.

---

## 1. Release gates

| Gate | Status | Notes |
|:--|:--|:--|
| Migration implementation | **Completed and verified** | Fail-closed `migration_core.py` with thin CLI wrappers; see `DATABASE_MIGRATION_VERIFICATION_REPORT.md`. |
| Migration unit tests | **53 passed** | Local Python 3.10.7. |
| Plain PostgreSQL integration tests | **17 passed** | Local isolated temporary PostgreSQL 12.2; 371.40 s. |
| Genuine TimescaleDB integration tests | **5 passed — remote CI only** | Remote CI run `52504778296`, job `migration-integration` (`162435482118`), against `timescale/timescaledb:latest-pg16`. Not locally reproducible: no local TimescaleDB extension/server. |
| Real-source migration rehearsal (`data/monitoring.db`) | **Verified** | 15/15 tables, **19,769/19,769 rows**, SHA-256 digests matched against isolated temp PostgreSQL 12.2; idempotent rerun inserted **0** duplicates. |
| Genuine TimescaleDB hypertables | **6 verified — remote CI only** | Extension availability, catalog entries, `timestamp` dimensions, and chunks verified in CI; excluded tables remained regular. |
| Full local pytest (CI exclusions, Python 3.10.7) | **942 passed, 5 skipped, 8 warnings** in 505.07 s, exit 0 | CI runs the three excluded CLI smoke files via `smoke-api`. |
| Remote CI on authoritative migration commit | **Green: 12/12 jobs** | Run `52504778296` on `b43f4a2` completed **success** (updated 2026-12-29T11:04:45Z). Job list in §5. |
| Draft PR review | **Draft open / not merge-ready** | PR #21 targets `main`; `merged: false`, `draft: true`. Do not mark ready/merge without explicit maintainer authorization. `main` untouched. |
| Merge and tag `v1.2.0` / GitHub release | **Blocked** | Requires closure or explicit acceptance of B1–B7 and explicit authorization. No `v1.2.0` tag/release exists; latest published release remains `v1.1.0`. |
| Docker runtime smoke in remote CI | **Verified in run `52504778296`** | `docker` job (`162438209437`): build, compose start, `/healthz` poll, PostgreSQL backend assertion, `docker compose down -v` all successful. |
| Docker runtime smoke locally | **NOT RUN locally** | Docker/Podman/Desktop absent and no WSL distro locally. |
| Dockerfile `HEALTHCHECK` runtime status | **NOT independently verified** | CI polls `/healthz` externally rather than asserting Docker health status. **Open blocker B1.** |
| Built-image dependency/vulnerability audit | **NOT RUN** | No `pip-audit`/image scanner against the built image locally or in CI. **Open blocker B1.** |
| `/healthz` DB readiness and silent SQLite fallback | **Open risk (B2)** | `/healthz` is liveness-only (`{"status":"ok"}`, 200); PostgreSQL failure silently falls back to SQLite with `_pg_fellback=True` and backend reported as `sqlite`. No `/readyz`. |
| Compose `DATABASE_URL` password encoding | **Open risk (B3)** | Raw `${DB_PASSWORD}` interpolation into URL; reserved URL characters break the URL. CI only tests `ci-test-password`. |
| Residual dependency advisories (B4) | **Open risk** | Python 3.11.15 audit: 0 actionable, **2 no-fix advisories** (`pillow 13.0.0` CVE-2026-137940; `lightgbm 4.7.0` CVE-2026-92786). Python 3.10.20: 0 actionable, **96 blocked advisories**. No suppression added; `security` jobs pass the audit wrapper because no installable fix exists. Maintainer acceptance or remediation required. |
| Live exchange feed validation (B5) | **Open risk** | Mocked unit tests only; no live Binance/Yahoo connectivity, WebSocket lifecycle, latency, disconnect, or rate-limit validation. Fail-safe `DEGRADED` feed health and fail-closed `HOLD` path exist. |
| Production ML calibration / real-history validation (B6) | **Open risk** | Calibration/uncertainty mechanics and chronological split guards tested with synthetic fixtures only; no production-trained/calibrated model or real-history study. Uncalibrated meta-labeler output fails closed to `HOLD`. |
| Docker non-root runtime and image pinning (B7) | **Open risk** | No `USER` in `Dockerfile` (runs as root); base `python:3.11.15-slim` is a mutable tag, not digest-pinned; `timescale/timescaledb:latest-pg16` is floating; build tooling (`gcc`, `libpq-dev`) remains in image. |
| Social preview upload (OSS-1) | Not implemented | Manual GitHub Settings action pending. |
| Unrelated `ROADMAP.md` edit (B8) | **RESOLVED** | Working tree clean; `ROADMAP.md` line 1 is `# Roadmap`; `git diff main...HEAD -- ROADMAP.md` empty; the previously reported uncommitted edit is not present. Left untouched. |

**Release rule:** remote CI is green with 12/12 jobs and migration/TimescaleDB work is verified (TimescaleDB remotely only), but release requires resolution or explicit maintainer risk acceptance for B1–B7, review of `V1_2_0_FINAL_RELEASE_DECISION.md`, and explicit authorization to mark PR #21 ready, merge, tag, and release. `main` remains untouched.

---

## 2. Completed and verified workstreams

| Area | Change / result | Evidence |
|:--|:--|:--|
| SQLite → PostgreSQL/TimescaleDB migration tooling | Shared `migration_core.py`; argparse-safe CLIs with `--help`/`--dry-run`/`--batch-size`/`--verify`/`--verbose`; env-only credentials with secret redaction; transactional batched inserts; idempotency ledger; additive schema planning; verification with explicit exit codes; incompatible schema and changed-source fail-closed behavior. | `DATABASE_MIGRATION_VERIFICATION_REPORT.md`; commits `e9609fb`, `c7518af`, `cd9fc9f`, `c132df8`, `d90e8af`, `b43f4a2`. |
| Type/ID fidelity | Preserves IDs, timestamps, NULLs, Unicode, special characters, JSON metadata; handles `SERIAL`/`INTEGER`, `BOOLEAN`/`INTEGER`, `JSON`/`JSONB`, `TIMESTAMP`/`TIMESTAMPTZ`, `INTERVAL`/`TEXT`, composite PK/sequence, and `alerts.id` TEXT PK. | `DATABASE_MIGRATION_VERIFICATION_REPORT.md`. |
| Genuine TimescaleDB handling | Extension availability explicitly checked; only appropriate mandatory tables converted to hypertables; mandatory conversion failure or incompatible constraints fail closed; plain PostgreSQL distinguished from genuine TimescaleDB. | Remote CI run `52504778296` job `migration-integration`. |
| Migration CI coverage | `migration-integration` job runs migration unit tests, plain PostgreSQL 16 integration, and genuine TimescaleDB integration; `test (3.10)` / `test (3.11.15)` set `MIGRATION_REQUIRE_DATABASE=1` and `MIGRATION_REQUIRE_TIMESCALEDB=1`. | `.github/workflows/ci.yml`; run `52504778296`. |
| Python 3.11.15 / Docker hardening retained | SoupSieve fail-closed marker boundary, Python 3.11.15 base image, CI smoke/backend assertion, SAST/secret-scan fixes from prior hardening commits. | Earlier commits/reports; run `52504778296`. |
| Docker compose CI smoke | Build, compose start, external `/healthz` poll, PostgreSQL backend assertion, `docker compose down -v`. | Run `52504778296` job `docker` (`162438209437`). |
| Prior local clean-env hardening checks (2026-12-24/27) | Python 3.10.20 and 3.11.15: `pip check` clean, requirements tests 25 passed each, full suite 868 passed/1 skipped each, audits 0 actionable with 96 blocked (3.10.20) and 2 no-fix (3.11.15). | `SECURITY_REMEDIATION_REPORT.md`, `PYTHON_311_CI_VERIFICATION.md`. |
| Local verification of plain PostgreSQL path | Temp isolated PostgreSQL 12.2: sync/async wrappers, 6-table schema init, API `/healthz` 200, `/api/monitoring/summary` 200, SQLite fallback behavior. | `DOCKER_TIMESCALEDB_VERIFICATION.md` §3. |

Earlier v1.1.0 fixes and prior v1.2.0 code commits remain in baseline and passed the full suite.

---

## 3. Remaining blockers and open risks

| ID | Issue | Classification | Evidence / risk |
|:--|:--|:--|:--|
| B1 | Dockerfile healthcheck and built-image security audit | **OPEN** | CI verifies compose build/start/external `/healthz`/backend assertion/teardown, but does not assert Docker `HEALTHCHECK` status and does not run a built-image vulnerability or dependency audit. Local Docker unavailable. |
| B2 | Database readiness vs liveness and silent SQLite fallback | **OPEN** | `/healthz` is static 200 liveness; no `/readyz`; `db_layer` silently falls back to SQLite on PostgreSQL failure and reports backend `sqlite`. A container can be healthy while not on PostgreSQL. |
| B3 | Compose database URL password encoding | **OPEN** | `${DB_PASSWORD}` interpolated raw; reserved URL characters break `DATABASE_URL`; no full `DATABASE_URL` override path documented in compose. |
| B4 | Residual Python dependency advisories | **OPEN** | 2 no-fix advisories on 3.11.15 (Pillow CVE-2026-137940, LightGBM CVE-2026-92786); 96 blocked advisories on 3.10.20. CI security jobs exit 0 because wrapper treats no-fix/blocked as non-actionable; not zero advisories. No suppression. |
| B5 | Live exchange feed verification | **OPEN** | External I/O mocked in tests; no real Binance/Yahoo WebSocket/REST validation, latency/disconnect/rate-limit evidence. Yahoo remains delayed/fallback. |
| B6 | Production ML calibration / real historical validation | **OPEN** | Synthetic fixtures only; no real-history chronological calibration study; uncalibrated predictions fail closed to `HOLD`. No forecast-accuracy or profitability claim. |
| B7 | Non-root container and image pinning | **OPEN** | Dockerfile runs as root; base and TimescaleDB images tagged but not digest-pinned; CI actions use version tags; build tooling retained. |
| B8 | `ROADMAP.md` hygiene | **RESOLVED** | Clean working tree; file matches `main`; the previously reported uncommitted edit is not present. |

Closed/superseded items:

| Previously reported item | Current status | Evidence |
|:--|:--|:--|
| Migration scripts do not insert rows / silently skip tables / `--help` executes migration | **RESOLVED** | Replaced by fail-closed shared engine; 53 unit + 17 PostgreSQL + 5 TimescaleDB tests; real-source 19,769/19,769 rows migrated and verified. |
| Genuine TimescaleDB extension/hypertables unverified | **VERIFIED (remote CI only)** | Run `52504778296` job `migration-integration`: extension, six hypertables, dimensions/chunks, conversion/failure behavior. Not locally verified. |
| Remote CI status / job count understated as 11 | **VERIFIED** | Run `52504778296` completed success; API confirms **12** jobs, all successful. |

---

## 4. Residual security / architecture risks (unchanged and not accepted implicitly)

| ID | Issue | Notes / risk |
|:--|:--|:--|
| SEC-DEP | Python 3.10 public/networked deployment | 96 blocked advisories; patched filelock/pillow/soupsieve/tornado/transformers floors require newer Python; two no-fix advisories (one Pillow, one LightGBM). Use Python 3.11.5+ for hardened deployments; 3.10 is legacy/local floor. |
| SEC-NOFIX | No-fix Pillow CVE-2026-137940 and LightGBM CVE-2026-92786 | Pillow usage limited to trusted repo static preview script; no untrusted image ingestion found. LightGBM has no tracked Python import/usage; candidate for dependency pruning in a separate reviewed change. Advisories remain reported and require explicit acceptance or remediation. |
| SEC-SOUP | SoupSieve CSS-selector engine | App uses BeautifulSoup with `html.parser`; no `.select()`/`.select_one()` usage found, so selector engine appears unreachable; 3.11.5+ resolves 4.1.6 (0 advisories); Python 3.11.0–3.11.4 fail requirements resolution intentionally; 3.10 blocked. |
| SEC-FILELOCK | filelock on 3.10 | App uses `FileLock`; 44 advisories remain reported on 3.10. No exploitability proof claimed; use 3.11.5+. |
| SEC-TRANSFORMERS | transformers on 3.10 | Advisory affects `transformers serve`; app uses `pipeline()` only; 3.11 resolves 5.27.1; 3.10 remains blocked. |
| SEC-RATE | HTTP rate limiter | Single-process in-memory; token in `localStorage`; loopback tokenless mode intentional local tradeoff. Set `FINAPI_TOKEN` and use TLS reverse proxy for network exposure. |
| SEC-SAST | Medium/low Bandit findings | 60 medium / 210 low informational findings remain outside CI gate; no DAST/fuzzing. Treat model/backup pickle files and SQL identifiers as trusted inputs. Passing SAST/security gates does not mean zero vulnerabilities. |
| PERF-1 | Batching benchmark | Correctness verified; no controlled before/after timing benchmark. |
| ML-CAL | Production calibration | No production-trained/calibrated model or real-history validation; live default fails closed to `HOLD`. |
| LIVE-FEED | Live exchange feeds | No live Binance WebSocket/REST verification; Yahoo delayed fallback; feed gap behavior unverified. |
| DEP-MIG | Dependency pruning | Unused packages (e.g., `lightgbm`) still declared; separate reviewed change needed. |
| OSS-1 | Social preview | Manual GitHub Settings upload pending. |

Product limitations carried forward: paper trading only; no real orders or real-money path; backtest/paper output is not a profitability claim; empirical VaR/CVaR not worst-case; paper fills do not model order-book depth/queue/borrow; SQLite is single-host; legacy same-bar-close backtests not directly comparable to next-bar-open default without assumptions. Passing CI does not prove trading profitability or live-trading readiness.

---

## 5. Evidence snapshot

### 5.1 Remote CI run `52504778296` (code commit `b43f4a2`, `pull_request`)

- Status: **completed / success**; created `2026-12-29T10:51:08Z`, updated `2026-12-29T11:04:45Z`.
- Job count per GitHub Actions API: **12 / 12 successful**.

| Job | Job ID | Conclusion |
|:--|--:|:--|
| `compile` | `162435482617` | success |
| `docker` | `162438209437` | success |
| `lint` | `162435482697` | success |
| `migration-integration` | `162435482118` | success |
| `sast` | `162435482656` | success |
| `security (3.10)` | `162435482517` | success |
| `security (3.11.15)` | `162435482550` | success |
| `smoke-api (3.10)` | `162435482610` | success |
| `smoke-api (3.11.15)` | `162435482700` | success |
| `test (3.10)` | `162435482905` | success |
| `test (3.11.15)` | `162435482568` | success |
| `typecheck` | `162435482518` | success |

Key job notes:
- `migration-integration`: migration unit tests, plain PostgreSQL 16 integration, genuine TimescaleDB integration (`timescale/timescaledb:latest-pg16`) all successful.
- `test (3.10)` / `test (3.11.15)`: run with `MIGRATION_REQUIRE_DATABASE=1` and `MIGRATION_REQUIRE_TIMESCALEDB=1`.
- `docker`: build, compose start, external `/healthz` poll, PostgreSQL backend assertion, `down -v` teardown successful.
- `sast`: Bandit high/high and detect-secrets steps successful.
- `security`: audit wrapper exits 0 with advisories still reported (2 no-fix on 3.11.15; 96 blocked on 3.10); this is not zero advisories.

### 5.2 Earlier evidence retained

- Local migration verification (2026-12-29): 53 unit passed; 17 plain PostgreSQL integration passed (temporary PostgreSQL 12.2); full pytest **942 passed, 5 skipped, 8 warnings**; real-source rehearsal 15/15 tables, 19,769/19,769 rows; idempotent rerun 0 inserted.
- Earlier clean-env hardening checks (Python 3.10.20 / 3.11.15): 868 passed, 1 skipped each; requirements tests 25 passed each; audits 0 actionable, 96 blocked (3.10.20) / 2 no-fix (3.11.15).
- Earlier CI runs `52031925650` (code commit `b20d209`) and `52153083074` (docs commit `4ed2c76`) were green on the prior workflow; the current workflow adds `migration-integration`, bringing the total to 12 jobs, confirmed in run `52504778296`.

### 5.3 Honest limitations

- Genuine TimescaleDB behavior was verified **remotely in CI, not locally**; local evidence is plain PostgreSQL 12.2 only.
- Local Docker runtime is unavailable; Docker build/compose is verified remotely only.
- Dockerfile `HEALTHCHECK` status and built-image audit are not verified.
- No live exchange feed, real-money trading, production deployment, or production ML calibration study was performed.
- Temporary local PostgreSQL clusters/databases were isolated and dropped; no production database or local `finsight` database was targeted during migration verification; `data/monitoring.db` was read-only.
- Prior historical reports that understated the CI job count or claimed the migration/TimescaleDB work is unverified are superseded by this document and `DATABASE_MIGRATION_VERIFICATION_REPORT.md`.
