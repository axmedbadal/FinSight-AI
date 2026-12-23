# Docker and TimescaleDB Verification - v1.2.0

**Date:** 2026-12-24 (local verification session; EAT timestamps)
**Branch:** `v1.2.0-deps-ci-hardening`
**Overall result:** **PARTIALLY VERIFIED - NOT RELEASE-READY**
- Docker build/runtime: **NOT RUN** (no Docker/Podman/Desktop/WSL distro available).
- TimescaleDB extension/hypertables: **NOT RUN** (no TimescaleDB extension locally; tested plain PostgreSQL 12.2 only).
- Plain PostgreSQL connectivity, schema initialization, async/sync access, fallback, and migration defects: verified locally against an isolated PostgreSQL 12.2 cluster.
- Container healthcheck runtime and compose stack startup: **NOT RUN**.

---

## 1. Environment

| Item | Result |
|:--|:--|
| `docker`, `podman`, `psql` in PATH | `docker`/`podman` absent; PostgreSQL 12.2 binaries exist under `C:\Program Files\PostgreSQL\12\bin` |
| Docker Desktop | Absent (`C:\Program Files\Docker\...` not present) |
| WSL | Installed stub only; `wsl -l -v` reports no installed distributions |
| Windows PostgreSQL service | `postgresql-x64-12` service listening on 5432 (md5 auth); used only for availability discovery, not for controlled tests |
| TimescaleDB extension files | None found under PostgreSQL 12 share/extension |
| Isolated test server | Temporary `initdb` cluster (`postgres` user, trust auth, UTF8) on `127.0.0.1:55432`, PostgreSQL 12.2, outside the repository; stopped before final report/commit |
| Python used for verification | Clean temp venvs Python 3.10.20 and 3.11.15 (outside repository) |

No claim is made about TimescaleDB-specific behavior from these plain PostgreSQL tests.

---

## 2. Dockerfile review

Current `Dockerfile` (changed this pass):

```dockerfile
# Python 3.11.9 satisfies the patched dependency floors (Python 3.11.5+ is
# required for soupsieve 4.x). Python 3.10 remains supported for local use but
# cannot install several patched transitive releases.
FROM python:3.11.9-slim AS base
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

- Base changed from `python:3.10-slim` to `python:3.11.9-slim` so the image gets patched `pillow`/`filelock`/`soupsieve` versions (Python 3.11.5+ required for SoupSieve 4.x). Image installs only `requirements.txt` (not `requirements-dev.txt`), so dev-only `tornado`/Jupyter are not in the runtime image.
- Runtime image is not verified to build; no Docker daemon locally. `Dockerfile` has no non-root `USER` and uses `gcc`/`libpq-dev` in the same base layer; neither was changed in this pass (hardening backlog, not a new regression).
- `HEALTHCHECK` only probes `/healthz`, which is an unauthenticated liveness endpoint returning `{"status":"ok"}`. It does **not** check PostgreSQL/TimescaleDB connectivity or schema readiness. If PostgreSQL connection fails, `db_layer.get_sync_connection()` logs a warning, sets `_pg_fellback=True`, and serves from SQLite, so `/healthz` can still be 200 while the app is not on PostgreSQL.
- `.dockerignore` excludes `.git`, `.github`, `data/`, `logs/`, `output/`, `models/*.pkl`, `.env`, caches; no local `.env` secret is copied into the image. Good.

---

## 3. docker-compose.yml review

- `finsight-db`: image `timescale/timescaledb:latest-pg16` (floating `latest` tag; reproducibility risk), port `5432:5432`, `POSTGRES_DB: finsight`, `POSTGRES_USER: postgres`, `POSTGRES_PASSWORD: ${DB_PASSWORD:?Set DB_PASSWORD env var}` (fails fast if unset), named volume `pgdata:/var/lib/postgresql/data`, `pg_isready -U postgres -d finsight` healthcheck (10s interval, 5s timeout, 5 retries).
- `finsight`: builds target `production`, exposes 5000/5050, `environment: DATABASE_URL: postgresql://postgres:${DB_PASSWORD:?Set DB_PASSWORD env var}@finsight-db:5432/finsight`, `PYTHONPATH=/app`, bind mounts `./data`, `./models`, `./logs`, `depends_on.finsight-db.condition: service_healthy`, `restart: unless-stopped`.
- Backend selection: compose does not set `DB_BACKEND`; the image copies repository `config.json` which has `database.backend = "timescaledb"` and `DATABASE_URL` comes from environment. If `config.json` changes or is absent, backend selection/fallback could silently become SQLite. The new CI Docker step asserts `db_layer.get_backend_name() == "timescaledb"` after connecting; it has not executed.
- `DATABASE_URL` interpolates `${DB_PASSWORD}` raw into a URL. Passwords containing URL-reserved characters (`@`, `:`, `/`, `#`, `%`, etc.) would produce an invalid connection URL. Use URL-encoded password or a separately supplied full `DATABASE_URL` secret for production.
- Compose healthcheck only proves the DB accepts `pg_isready`; it does not check extension availability or schema migration success.
- `docker compose config` / build / up / down could not be run locally.

---

## 4. Database initialization and migration review

### 4.1 Verified against isolated plain PostgreSQL 12.2

| Check | Result |
|:--|:--|
| Sync connection via `db_layer.get_sync_connection()` with `DB_BACKEND=timescaledb`, explicit temp `DATABASE_URL` | Returned `db_layer._Psycopg2Wrapper`; `_pg_fellback=False`; `get_backend_name()=="timescaledb"`; `SELECT 1` returned `(1,)`; server version `12.2`; database `finsight_test`. |
| Import-time monitoring schema init (`_ensure_monitoring_schema`) | Created 6 public tables: `alerts`, `metrics`, `model_performance`, `risk_metrics`, `signal_performance`, `system_health`. Backend stayed `timescaledb`. |
| Flask API on PG backend | `/healthz` returned 200 `{"status":"ok"}`; authenticated `/api/monitoring/summary` returned 200 with `{"success": true, ...}`. |
| Async `TimescaleDBBackend` | asyncpg pool connect/disconnect, `fetchone('SELECT 1') -> {'x': 1}`, create/insert/count on probe table worked. |
| Hypertable attempt on plain PG | `create_hypertable` failed with `function create_hypertable(unknown, unknown, if_not_exists => boolean) does not exist`; `TimescaleDBBackend._create_hypertables` caught each error at debug level; existing metrics remained ordinary table `relkind b'r'`. Scripts logged warnings per table. This is graceful degradation on plain PG, but does not validate TimescaleDB. |
| SQLite fallback | Unreachable URL produced warning, `get_sync_connection()` returned `sqlite3.Connection`, `_pg_fellback=True`, `get_backend_name()=="sqlite"`, CRUD worked on temp SQLite file. |
| Existing test `test_empty_database_url_falls_back_to_sqlite` | In full suite (868 passed, 1 skipped on both Python versions). |

### 4.2 Migration script validation (blocking defects)

Controlled synthetic test: temp working directory with `data/monitoring.db` containing 1 row each in `metrics`, `alerts` (TEXT id `sample_alert_1`), and `signal_performance` (integer `executed=0`), run against isolated temp PostgreSQL 12.2 databases with explicit `DATABASE_URL` override and `DB_BACKEND=timescaledb`.

**`migrate_to_timescaledb.py`**

- Created 11 target tables; `create_hypertable` warnings for each (plain PG without extension).
- Logged reading 1 row each from `metrics`, `alerts`, `signal_performance`.
- Logged `Migrating 1 rows to metrics...` then only comments/no inserts in code (`# In a real migration, we'd insert all rows here`).
- Exit code 0; target counts after run: `metrics=100` (100 benchmark rows), `alerts=0`, `signal_performance=0`.
- Conclusion: **does not migrate SQLite rows** despite module docstring "Migrates all data"; returns success. Not production-ready.
- `main()` has no `argparse`; invoking `--help` executes the migration/benchmark path.

**`migrate_to_postgres.py`**

- Created 13 tables; source row migration output:
  - `metrics`: 1 row -> OK migrated.
  - `alerts`: 1 row -> `SKIP (invalid input syntax for type integer: "sample_alert_1" ...)` because script schema uses `id SERIAL` while app SQLite uses `id TEXT`.
  - `signal_performance`: 1 row -> `SKIP (column "executed" is of type boolean but expression is of type integer ...)`.
  - Total rows migrated: 1; verification counts `alerts=0`, `signal_performance=0`; exit code 0 and prints `POSTGRESQL MIGRATION: COMPLETE`.
- Benchmark: `Successful: 99`, `Failed: 1`, `Zero locks: False` in synthetic run; script still exit 0.
- Target schema conflicts with application `_MONITORING_SCHEMA` (e.g., `alerts.id` TEXT in app vs SERIAL in migration script), so migrated database schema can diverge from fresh app schema. Not production-ready.
- Also no `argparse`; `--help` executes migration/benchmark.

**Disclosure:** During initial discovery, running `migrate_to_timescaledb.py --help` and `migrate_to_postgres.py --help` executed both scripts because they lack argument parsing, using the shell environment's existing local PostgreSQL 12 service configuration and touching the developer's local `finsight` database. No repository source file was modified by that invocation; the generated ignored `timescaledb_benchmark_results.json` was deleted. Subsequent controlled evidence used the isolated temp PostgreSQL cluster described above. This reinforces the need to fix the scripts' CLI safety.

### 4.3 Health checks

- `/healthz`: source review and Flask test-client runs on PG and SQLite returned 200 `{"status":"ok"}`. It is intentionally public/liveness-only; no DB query. It does not expose portfolio data.
- Compose DB healthcheck `pg_isready -U postgres -d finsight` has not run in Docker. Local temp PG `pg_isready` worked.
- Dockerfile `HEALTHCHECK` has not run in a container.
- Recommended: add a separate readiness endpoint (e.g., database `SELECT 1` with timeout, reporting backend) if container orchestration should fail on DB loss, and use it in for CI/compose readiness while keeping `/healthz` lightweight. No new endpoint was added in this pass.

---

## 5. CI Docker job coverage (configured, NOT RUN)

`.github/workflows/ci.yml` `docker` job (depends on lint/typecheck/compile/test/smoke-api):

1. `docker compose build` with `DB_PASSWORD=ci-test-password`.
2. `docker compose up -d`; polls `curl -fsS http://localhost:5000/healthz` up to 30 times x 2s; dumps logs on failure.
3. New step `Verify PostgreSQL backend connectivity`: `docker compose exec -T finsight python -c` imports `db_layer`, calls `get_sync_connection()`, asserts `get_backend_name() == 'timescaledb'`, executes `SELECT 1`. This would catch silent SQLite fallback if the app is misconfigured.
4. `docker compose down -v` always.

Limitations: this still does not confirm a real hypertable (`create_hypertable` errors are swallowed) or migration script correctness; it only validates compose build/start, liveness, and primary PostgreSQL connectivity. Remote CI has not run.

---

## 6. Required follow-up

1. Run `docker compose build`, `up -d`, `/healthz`, backend assertion, and `down -v` on a Docker-capable host or remote CI; verify image-level `pip-audit` (Python 3.11.9 image should report the 2 no-fix advisories only).
2. Validate TimescaleDB extension on `timescale/timescaledb:latest-pg16`: `CREATE EXTENSION IF NOT EXISTS timescaledb`, `create_hypertable` succeeds, schema/queries work; prefer pinning image tag/digest; consider failing or warning visibly when hypertable creation fails.
3. Fix/replace migration scripts (real row inserts with conflict handling and type mapping; fail non-zero on skipped/failed tables; safe CLI); align schema with `_MONITORING_SCHEMA`; validate against real TimescaleDB and backups.
4. Add readiness check for DB if required by deployment, and URL-encode password interpolation or pass full `DATABASE_URL`.
