# Docker and TimescaleDB Verification — v1.2.0

**Date:** 2026-12-29 reconciliation (original local verification session 2026-12-24; remote CI updated to run `52504778296`)
**Branch:** `v1.2.0-deps-ci-hardening` (pushed to `origin/v1.2.0-deps-ci-hardening`; draft PR #21 open against `main`, not merged; `main` and `origin/main` remain `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c`)
**Overall result:** **MIGRATION/TIMESCALEDB WORKSTREAM VERIFIED — REMOTE CI GREEN ACROSS ALL 12 JOBS — NOT READY FOR RELEASE (B1/B2/B3/B7 open)**

- **SQLite → PostgreSQL/TimescaleDB migration:** **completed and verified** — 53 unit tests, 17 plain PostgreSQL integration tests, **5 genuine TimescaleDB integration tests** (remote CI only), real-source **19,769/19,769 rows** verified, idempotent rerun 0 duplicates. Authoritative details: `DATABASE_MIGRATION_VERIFICATION_REPORT.md`.
- **Genuine TimescaleDB extension/hypertables:** **VERIFIED in remote CI only** — run `52504778296` job `migration-integration` (`162435482118`) verified extension availability, six genuine hypertables, dimensions/chunks, and fail-closed behavior against `timescale/timescaledb:latest-pg16`. **Not locally verified** (no local TimescaleDB extension/server).
- **Docker build/runtime smoke:** **verified in remote CI** — run `52504778296` job `docker` (`162438209437`) built the image, started compose, polled `/healthz`, asserted PostgreSQL backend connectivity, and tore down with `docker compose down -v`. **Not run locally** (no Docker/Podman/Desktop/WSL distro).
- **Dockerfile `HEALTHCHECK` runtime status and built-image audit:** **NOT verified** (open blocker B1).
- **Ready/liveness split and silent SQLite fallback:** **open blocker B2**.
- **Compose password URL encoding:** **open blocker B3**.
- **Non-root runtime and image pinning:** **open blocker B7**.
- **Plain PostgreSQL connectivity/schema/API/fallback:** verified locally against an isolated PostgreSQL 12.2 cluster.

See `V1_2_0_FINAL_RELEASE_DECISION.md` and `V1_2_0_RELEASE_BLOCKER_REPORT.md` for the current blocker classification.

---

## 1. Environment

| Item | Result |
|:--|:--|
| `docker`, `podman`, `psql` in PATH | `docker`/`podman` absent; PostgreSQL 12.2 binaries exist under `C:\Program Files\PostgreSQL\12\bin` |
| Docker Desktop | Absent (`C:\Program Files\Docker\...` not present) |
| WSL | Installed stub only; `wsl -l -v` reports no installed distributions |
| Windows PostgreSQL service | `postgresql-x64-12` service listening on 5432 (md5 auth); used only for availability discovery, not for controlled tests |
| TimescaleDB extension files | None found under PostgreSQL 12 share/extension |
| Isolated test server | Temporary `initdb` cluster (`postgres` user, trust auth, UTF8) on `127.0.0.1:55432`, PostgreSQL 12.2, outside the repository; stopped and dropped before final report/commit |
| Python used for local verification | Python 3.10.7 workspace runtime for migration/local suite; clean temp venvs Python 3.10.20 and 3.11.15 (outside repository) for earlier hardening checks |
| Remote CI environment | GitHub Actions `pull_request` run `52504778296` on `b43f4a2`: `docker` job on hosted Ubuntu runner pulled `python:3.11.15-slim` and `timescale/timescaledb:latest-pg16`, built the image, started compose, verified `/healthz` and PostgreSQL backend, and tore down with `down -v`; `migration-integration` job ran genuine TimescaleDB integration tests |

No TimescaleDB-specific runtime claim is made from the plain PostgreSQL 12.2 local tests; genuine TimescaleDB evidence comes only from remote CI.

---

## 2. Dockerfile review

Current `Dockerfile`:

```dockerfile
# Python 3.11.15 satisfies the patched dependency floors (Python 3.11.5+ is
# required for soupsieve 4.x). Python 3.10 remains supported for local use but
# cannot install several patched transitive releases.
FROM python:3.11.15-slim AS base
...
RUN apt-get update && apt-get install -y --no-install-recommends gcc libpq-dev ...
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
FROM base AS production
COPY . .
RUN mkdir -p data models logs output
EXPOSE 5000 5050
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:5000/healthz', timeout=3)" || exit 1
ENTRYPOINT ["python", "main.py"]
CMD ["monitor"]
```

Findings:

- Base `python:3.11.15-slim` gets patched `pillow`/`filelock`/`soupsieve` floors (Python 3.11.5+ required for SoupSieve 4.x). The image installs only `requirements.txt` (not `requirements-dev.txt`), so dev-only `tornado`/Jupyter are not in the runtime image. **Image build verified in remote CI run `52504778296`** (`docker` job `162438209437`); no Docker daemon locally.
- **Open B7:** `Dockerfile` has no `USER` (runtime defaults to root), uses mutable tag `python:3.11.15-slim` rather than a digest pin, and retains build tooling (`gcc`, `libpq-dev`) in the image.
- **Open B1:** Dockerfile `HEALTHCHECK` execution was not independently verified — CI polls `http://localhost:5000/healthz` externally with curl rather than asserting Docker container health status. No built-image `pip-audit`/image vulnerability scanner runs locally or in CI.
- **Open B2:** `HEALTHCHECK` probes `/healthz`, an unauthenticated liveness endpoint returning `{"status":"ok"}`. It does **not** check PostgreSQL/TimescaleDB connectivity or schema readiness. If PostgreSQL connection fails, `db_layer.get_sync_connection()` logs a warning, sets `_pg_fellback=True`, and serves from SQLite, so `/healthz` can still return 200 while the application is not on PostgreSQL.
- `.dockerignore` excludes `.git`, `.github`, `data/`, `logs/`, `output/`, `models/*.pkl`, `.env`, caches; no local `.env` secret is copied into the image.

---

## 3. docker-compose.yml review

- `finsight-db`: image `timescale/timescaledb:latest-pg16` (floating `latest` tag; **open B7**), port `5432:5432`, `POSTGRES_DB: finsight`, `POSTGRES_USER: postgres`, `POSTGRES_PASSWORD: ${DB_PASSWORD:?Set DB_PASSWORD env var}` (fails fast if unset), named volume `pgdata:/var/lib/postgresql/data`, `pg_isready -U postgres -d finsight` healthcheck (10s interval, 5s timeout, 5 retries).
- `finsight`: builds target `production`, exposes 5000/5050, `environment: DATABASE_URL: postgresql://postgres:${DB_PASSWORD:?Set DB_PASSWORD env var}@finsight-db:5432/finsight`, `PYTHONPATH=/app`, bind mounts `./data`, `./models`, `./logs`, `depends_on.finsight-db.condition: service_healthy`, `restart: unless-stopped`.
- Backend selection: compose does not set `DB_BACKEND`; the image copies repository `config.json` which has `database.backend = "timescaledb"` and `DATABASE_URL` comes from environment. If `config.json` changes or is absent, backend selection/fallback could silently become SQLite. The CI Docker step asserts `db_layer.get_backend_name() == "timescaledb"` after connecting; it passed in remote runs including `52504778296` (`PostgreSQL backend verified`).
- **Open B3:** `DATABASE_URL` interpolates `${DB_PASSWORD}` raw into a URL. Passwords containing URL-reserved characters (`@`, `:`, `/`, `#`, `%`, etc.) would produce an invalid connection URL. Remote CI only exercises `ci-test-password`. Use a URL-encoded password or a separately supplied full `DATABASE_URL` secret for production.
- **Open B2:** Compose healthcheck only proves the DB accepts `pg_isready`; it does not check extension availability, schema migration success, or application backend selection. In remote CI, `finsight-db` reached `Healthy` before `finsight` started.
- `docker compose config` was not run locally; `docker compose build`, `up -d`, `/healthz` polling, backend assertion, and `down -v` executed successfully in remote CI run `52504778296`.

---

## 4. Database initialization, migration, and health checks

### 4.1 Verified against isolated plain PostgreSQL 12.2 (local)

| Check | Result |
|:--|:--|
| Sync connection via `db_layer.get_sync_connection()` with `DB_BACKEND=timescaledb`, explicit temp `DATABASE_URL` | Returned `db_layer._Psycopg2Wrapper`; `_pg_fellback=False`; `get_backend_name()=="timescaledb"`; `SELECT 1` returned `(1,)`; server version `12.2`; database `finsight_test`. |
| Import-time monitoring schema init (`_ensure_monitoring_schema`) | Created 6 public tables: `alerts`, `metrics`, `model_performance`, `risk_metrics`, `signal_performance`, `system_health`. Backend stayed `timescaledb`. |
| Flask API on PG backend | `/healthz` returned 200 `{"status":"ok"}`; authenticated `/api/monitoring/summary` returned 200 with `{"success": true, ...}`. |
| Async `TimescaleDBBackend` | asyncpg pool connect/disconnect, `fetchone('SELECT 1') -> {'x': 1}`, create/insert/count on probe table worked. |
| Hypertable attempt on plain PG | `create_hypertable` failed with `function create_hypertable(unknown, unknown, if_not_exists => boolean) does not exist`; `TimescaleDBBackend._create_hypertables` caught each error at debug level; existing metrics remained ordinary table `relkind b'r'`. This is graceful degradation on plain PG only and does not substitute for genuine TimescaleDB validation. |
| SQLite fallback | Unreachable URL produced warning, `get_sync_connection()` returned `sqlite3.Connection`, `_pg_fellback=True`, `get_backend_name()=="sqlite"`, CRUD worked on temp SQLite file. This silent fallback is **open blocker B2**. |

### 4.2 SQLite migration tooling — completed and verified

The migration workstream replaced the legacy scripts with the fail-closed shared `migration_core.py` engine and thin `migrate_to_postgres.py` / `migrate_to_timescaledb.py` CLI wrappers. Full evidence is in **`DATABASE_MIGRATION_VERIFICATION_REPORT.md`** (primary reference; do not rely on older pre-replacement defect snapshots).

| Evidence | Result |
|:--|:--|
| Migration unit tests | **53 passed** (local Python 3.10.7). |
| Plain PostgreSQL integration tests | **17 passed** (371.40 s) against local temporary PostgreSQL 12.2. |
| Genuine TimescaleDB integration tests | **5 passed** — remote CI run `52504778296`, job `migration-integration` (`162435482118`). |
| Real-source rehearsal (`data/monitoring.db` → isolated temp PostgreSQL 12.2) | **15/15 tables**, **19,769/19,769 rows** migrated and verified; SHA-256 digests matched; verification `ok: true`; exit 0. |
| Idempotent rerun | **0 inserted**, **19,769 already present**, re-verified, no duplicates; exit 0. |
| Genuine hypertables (remote CI only) | **6 mandatory hypertables verified** — extension present, catalog entries, `timestamp` dimensions, chunks; excluded tables remained regular. |
| Failure behavior | Interrupted migration/resume, failed-batch atomic rollback, source-row conflict refusal, incompatible-schema fail-closed, and verification mismatch fail-closed are tested (see migration report for local vs remote scope). |

Honest limitation: genuine TimescaleDB behavior was verified **remotely in CI, not locally**. The local machine has plain PostgreSQL 12.2 only and no Docker or TimescaleDB extension.

### 4.3 Health checks

- `/healthz`: source review and Flask test-client runs on PG and SQLite returned 200 `{"status":"ok"}`. It is intentionally public/liveness-only; no DB query. It does not expose portfolio data.
- Compose DB healthcheck `pg_isready -U postgres -d finsight` runs in remote CI; in run `52504778296`, `finsight-db` reported healthy before `finsight` started.
- Dockerfile `HEALTHCHECK` execution itself has not been independently verified; remote CI polls `http://localhost:5000/healthz` with curl and observed the dashboard health response.
- **Open B2 recommendation:** add a separate readiness endpoint (e.g., database `SELECT 1` with timeout, reporting active backend) if container orchestration should fail on DB loss, and use it for CI/compose readiness while keeping `/healthz` lightweight. No new endpoint was added.

---

## 5. CI Docker job coverage (verified in remote CI run `52504778296`)

`.github/workflows/ci.yml` `docker` job (depends on lint/typecheck/compile/test/smoke-api):

1. `docker compose build` with `DB_PASSWORD=ci-test-password`.
2. `docker compose up -d`; polls `curl -fsS http://localhost:5000/healthz` up to 30 times x 2s; dumps logs on failure.
3. `Verify PostgreSQL backend connectivity`: `docker compose exec -T finsight python -c` imports `db_layer`, calls `get_sync_connection()`, asserts `get_backend_name() == 'timescaledb'`, executes `SELECT 1`.
4. `docker compose down -v` always, with `DB_PASSWORD=ci-test-password` supplied to the step so compose interpolation succeeds.

**Observed result (run `52504778296` on `b43f4a2`, 2026-12-29; job `docker` id `162438209437`, completed `success`):**

| Step | Result |
|:--|:--|
| `Build images` | success |
| `Start stack and verify dashboard health` | success |
| `Verify PostgreSQL backend connectivity` | success (`PostgreSQL backend verified`) |
| `Stop stack` | success (`docker compose down -v`) |
| Job overall | **success** |

Run `52504778296` completed **success across 12/12 jobs**, including `migration-integration` (plain PostgreSQL 16 and genuine TimescaleDB integration), `test (3.10)`, `test (3.11.15)`, `sast`, `security (3.10)`, `security (3.11.15)`, and `docker`.

Limitations: this job validates compose build/start, external liveness, primary PostgreSQL connectivity, and clean teardown. It does **not** assert Docker's `HEALTHCHECK` status (B1), run a built-image vulnerability/dependency audit (B1), prove the app cannot silently fall back to SQLite in production (B2), exercise reserved-character passwords (B3), or verify non-root/pinned images (B7). Genuine TimescaleDB hypertable behavior is covered separately by the `migration-integration` job, not by the `docker` job.

---

## 6. Required follow-up before release

1. **B1:** Assert Dockerfile `HEALTHCHECK` transitions the container to healthy in CI/runtime and run a built-image dependency/vulnerability audit against the exact release image; record results.
2. **B2:** Add and test a database readiness probe/backend assertion (e.g., `/readyz` with `SELECT 1` and active backend) and define fail-fast vs fallback policy so PostgreSQL failure cannot silently present as healthy; otherwise obtain explicit documented risk acceptance with operational safeguards.
3. **B3:** URL-encode `DB_PASSWORD` or accept a full `DATABASE_URL` secret; verify behavior with reserved URL characters.
4. **B7:** Run the container as non-root and pin Dockerfile base and TimescaleDB images (preferably digests); verify hardened image still passes build/compose/backend smoke.
5. **Migration production go/no-go:** migration tooling is complete and verified, but before production use still run `--dry-run` and a verified rehearsal against a production-like TimescaleDB target with backups, review exit codes/ledger, and confirm target schema compatibility. Remote CI evidence does not by itself authorize a production data migration.
6. **Scope limitations:** keep paper/research scope and fail-closed `HOLD` behavior unless live feed validation (B5) and real-history ML calibration (B6) are completed; do not claim live-trading readiness or profitability.
