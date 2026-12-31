# Docker and TimescaleDB Verification - v1.2.0

**Date:** 2026-12-30
**Branch:** `v1.2.0-deps-ci-hardening` (pushed to `origin/v1.2.0-deps-ci-hardening`)
**Verification commits:** `3678c21c1469b8f8addb4d90f303501e55417d4e` (implementation), `cb5c3ffda14de3179a5f3e08dcf3bc48c1e28dc4` (packaging/secret-scan fix), `cca88804e6fbc2d6854dc0f7a7a0b352f8dc8fa3` (runtime image cleanup), `8bbe2b0de91831d1e02e5f97b1b312c324dc4f79` (runtime pip removal and builder dependency check)
**`main` / `origin/main`:** `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c` (unchanged)
**Draft PR:** #21 open, draft, unmerged
**Overall result:** **CONTAINER HARDENING AND IMPLEMENTATION REMEDIATION VERIFIED IN REMOTE CI; NOT READY FOR RELEASE (B4/B5/B6 residual risks)**

Local environment limitation: Docker/Podman and a local TimescaleDB extension are
not available on the Windows workspace. All Docker image build, Compose runtime,
non-root, outage/recovery, Trivy image audit, and genuine TimescaleDB integration
evidence comes from GitHub Actions hosted runners (Ubuntu). Plain PostgreSQL
integration was additionally verified locally in earlier migration work against
an isolated temporary PostgreSQL 12.2 cluster; that evidence is retained in
`DATABASE_MIGRATION_VERIFICATION_REPORT.md`.

---

## 1. Container configuration reviewed

### `Dockerfile`

- Multi-stage build: `builder` and `production`, both pinned by digest to
  `python:3.11.15-slim-bookworm@sha256:d29f48a31a8b408ed19272ca1e7b10ebae13b240a27e862d3d4217c528e2e0c3`.
- Builder installs `gcc libpq-dev`, upgrades packages, creates `/opt/venv`,
  installs current packaging tools (`pip>=26.3.1`, `setuptools>=84.2.1`,
  `wheel>=0.48.0`), installs `requirements.txt`, and runs
  `/opt/venv/bin/pip check` (`No broken requirements found`, `8bbe2b0`).
- Runtime installs only `ca-certificates libgomp1 libpq5`, upgrades packages,
  and removes system `pip`/`setuptools`/`wheel`/`pkg_resources`/`_distutils_hack`,
  `ensurepip`, system `pip`/`easy_install` scripts and root caches
  (`cca8880`), then removes `pip` and its scripts from `/opt/venv`
  (`8bbe2b0`). The runtime never installs packages; `/opt/venv` retains
  patched `setuptools` 84.2.1 (vendored `jaraco_context` 6.1.0 and wheel
  0.46.3) and `wheel` 0.48.0; dependency consistency is checked in the builder.
- Creates `finsight` system group/user uid/gid `10001` with no login shell,
  owns `/app` data/model/log/output directories, copies `/opt/venv` and app files
  with `--chown=finsight:finsight`, and sets `USER 10001:10001`.
- `HEALTHCHECK` calls `http://127.0.0.1:5000/readyz` (readiness, not liveness),
  `EXPOSE 5000 5050`, `ENTRYPOINT ["python", "main.py"]`, `CMD ["monitor"]`.
- No build toolchain (`gcc`) ships in the runtime stage.

### `docker-compose.yml`

- Database service image pinned to
  `timescale/timescaledb:2.32.3-pg16@sha256:753531ae62fe50d3c9c0820b495521fac46652da6b6f21de634ab081114a8f7b`.
- App service builds target `production` as `finsight-ai:v1.2.0-local`,
  depends on healthy DB, uses structured `DB_HOST`/`DB_PORT`/`DB_USER`/`DB_NAME`
  and `DB_PASSWORD` env (no raw URL interpolation), sets
  `DB_BACKEND=timescaledb`, `DB_REQUIRE_DATABASE=1`,
  `DB_ALLOW_SQLITE_FALLBACK=0`.
- Security options: `cap_drop: ALL`, `no-new-privileges:true`, `init: true`,
  tmpfs `/tmp`, named data/model/log/output volumes, healthcheck against
  `/readyz`.
- Root filesystem is intentionally writable because `/api/settings` atomically
  rewrites `/app/config.json`; read-only rootfs was not enabled (documented
  compatibility exception). `.dockerignore` excludes VCS, caches, local
  databases, secrets/env files, and test artefacts.

---

## 2. Remote CI Docker verification evidence

Run `52819847738` ([run URL](https://github.com/axmedbadal/FinSight-AI/actions/runs/52819847738)),
head `8bbe2b0de91831d1e02e5f97b1b312c324dc4f79`, job
`docker` ID `163505379552` (workflow conclusion: **success**, 12/12 jobs):

| Step | Name | Conclusion |
|:--|:--|:--|
| 3 | Build images | success |
| 4 | Start stack and verify liveness + readiness | success |
| 5 | Verify container healthcheck reports healthy | success |
| 6 | Verify non-root runtime and minimal toolchain | success |
| 7 | Verify PostgreSQL backend connectivity | success |
| 8 | Verify DB outage is fail-closed and /readyz reports not ready | success |
| 9 | Verify recovery after PostgreSQL restart | success |
| 10 | Built-image vulnerability audit (OS + Python packages) | success |
| 11 | Fail on fixable HIGH/CRITICAL image findings | success |
| 12 | Verify Python packages in built image | success |
| 13 | Upload image audit report | success |
| 14 | Stop stack | success |

Key step outcomes (from job API/logs):

- **Build images:** `docker compose build` succeeded.
- **Start stack and verify liveness + readiness:** stack became live; both
  `GET /healthz` and `GET /readyz` returned HTTP 200.
- **Container healthcheck:** Docker `State.Health.Status` reached `healthy`
  using the `/readyz` healthcheck.
- **Non-root and minimal toolchain:** `id -u` and `os.geteuid()` both equal
  `10001`; `gcc` is not present; `db_layer.get_backend_name()` returns
  `timescaledb`.
- **PostgreSQL connectivity:** `SELECT 1` succeeded and `SELECT current_database()`
  returned the configured database; PostgreSQL/TimescaleDB backend verified.
- **DB outage fail-closed:** stopping `finsight-db` caused
  `db_layer.get_sync_connection()` to raise `DatabaseUnavailableError` (no
  SQLite fallback), `check_database_readiness()` returned `ready: False`,
  `/readyz` returned HTTP 503, `/healthz` remained HTTP 200, and Docker health
  transitioned to `unhealthy`.
- **Recovery:** restarting `finsight-db` returned `/readyz` to HTTP 200 and
  Docker health returned to `healthy`.
- **Built-image vulnerability audit:** full Trivy table uploaded as
  `trivy-image-audit` (artifact ID `18269718002`); Python packages **0
  HIGH/CRITICAL findings**; Debian 12.15 OS **90 unfixed HIGH/CRITICAL findings**
  (88 HIGH, 2 CRITICAL: `libsqlite3-0` CVE-2025-7458, `zlib1g` CVE-2023-45853;
  no fixed version available at scan time). Fixable HIGH/CRITICAL gate passed
  after `8bbe2b0`.
- **Built-image Python package check:** confirmed `lightgbm` absent, runtime
  `pip` absent, and `setuptools` 84.2.1 present. Builder log shows
  `/opt/venv/bin/pip check` -> `No broken requirements found.`

### Trivy fixable gate history

- Run `52740343989` (`3678c21`): fixable gate failed on 5 HIGH Python packaging
  findings (`jaraco.context 5.3.0`, `setuptools 70.3.0`, `wheel 0.45.1` across
  system/venv).
- Run `52745686833` (`cb5c3ff`): fixable gate failed on remaining system
  `setuptools 70.3.0` (CVE-2025-47273, fixed 78.1.1).
- Run `52748828935` (`cca8880`): system packaging tools/ensurepip removed; the
  fixable gate still failed on 1 HIGH because Trivy reported `setuptools
  70.3.0` from metadata vendored inside the remaining `/opt/venv` `pip`
  (`pip/_vendor/vendor.txt`), even though the vulnerable `setuptools` module was
  absent.
- Run `52819847738` (`8bbe2b0`): runtime `/opt/venv` `pip` removed after builder
  `pip check`; Python packages **0 HIGH/CRITICAL**, fixable gate passed. OS
  findings remain unfixed and are reported in full; not suppressed.

---

## 3. Migration and genuine TimescaleDB evidence

Remote CI run `52819847738` job `migration-integration` ID
`163502516777` (and baseline run `52504778296` on
`b43f4a20ab74886539f38e98e17e6c007baa75fd`):

- `migration unit tests`: **53 passed**.
- `encoded DATABASE_URL integration test`: **1 passed** (tests reserved-character
  credentials against PostgreSQL via structured env-built DSN).
- `plain PostgreSQL integration tests`: **17 passed** (against PostgreSQL 16
  service container).
- `genuine TimescaleDB integration tests`: **5 passed** against digest-pinned
  `timescale/timescaledb:2.32.3-pg16` service; verifies extension availability,
  six genuine hypertables, dimensions/chunks, dry-run/resume/conversion and
  fail-closed incompatible constraints.
- Baseline real-source rehearsal (unchanged): 15/15 tables, **19,769/19,769
  rows**, SHA-256 digests matched, idempotent rerun inserted 0 duplicates (see
  `DATABASE_MIGRATION_VERIFICATION_REPORT.md`).

---

## 4. Authentic limitations

- No local Docker/TimescaleDB execution was possible; all container claims
  rely on remote GitHub Actions evidence and artifacts.
- The TimescaleDB service image is digest-pinned to `2.32.3-pg16`; the
  database is used in a single-host Compose smoke configuration, not a
  production high-availability topology.
- The built image still has 90 unfixed Debian OS HIGH/CRITICAL findings and the
  Python 3.11 runtime has one no-fix `pillow` advisory. These are tracked in
  `SECURITY_REMEDIATION_REPORT.md` and require maintainer risk acceptance.
- Docker/Compose verification covers readiness, fail-closed outage, recovery,
  non-root, backend selection, and package/toolchain checks; it does not prove
  production throughput, latency, or live-trading readiness.
