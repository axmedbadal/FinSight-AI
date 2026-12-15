# 14 — Deployment Audit

**Date:** 2026-12-13
**Status:** **BLOCKED** (local runtime) / **PASS** (CI image build)

---

## 1. Artifacts reviewed

| Artifact | Assessment |
|:--|:--|
| `Dockerfile` | Multi-stage `python:3.10-slim`, non-cached pip, health check, `main.py monitor` entrypoint | PASS (review) |
| `docker-compose.yml` | App + TimescaleDB, health-gated `depends_on`, bind mounts, required `DB_PASSWORD` | PASS (review) |
| `.dockerignore` | Present | PASS |
| `DEPLOYMENT.md` | Added in this pass: local, Docker, WSGI, env vars, verification | PASS |
| `.env.example` | Present | PASS |

## 2. What was actually verified

| Check | Result | Status |
|:--|:--|:--:|
| `docker compose build` in GitHub Actions | Success (CI `docker` job, main run `48748423004`) | PASS |
| Docker CLI on this machine | **Not installed** | BLOCKED |
| `docker compose up` locally | Not possible without CLI | BLOCKED |
| Compose config semantics | Reviewed: services, health checks, volume mounts | PASS (static) |
| App boot outside Docker (SQLite) | Started on ports 5077/5078, served dashboard/API | PASS |

## 3. Findings

### DEP-F1 — Docker runtime not verified locally (BLOCKED)
The image **builds in CI**, but this machine has no Docker engine, so
`docker compose up`, container health, volume permissions and TimescaleDB
connectivity were not exercised here. This is an environmental block, not a
known failure. Do not interpret "CI build passed" as "compose runtime passed".

### DEP-F2 — Development server in the default entrypoint (Medium)
`python main.py monitor` ultimately serves the dashboard with Werkzeug's
development server. It is fine for local use; production must use a WSGI server
(see `DEPLOYMENT.md` §4). Documented, not silently shipped as "production
ready".

### DEP-F3 — Health check and auth interaction (Low)
The Docker health check calls an API route without a bearer token. If
`FINAPI_TOKEN` is set, the loopback bypass is disabled and the health check will
receive `401` and mark the container unhealthy. `DEPLOYMENT.md` calls this out.

### DEP-F4 — Single-writer constraint (Medium)
SQLite plus a writer queue assumes one process. Scaling with multiple Gunicorn
workers would start duplicate schedulers and contend for the DB. Documented:
one writer process, scale reads separately, or move to PostgreSQL/TimescaleDB.

## 4. Deployment guidance added

`DEPLOYMENT.md` now covers:

- Python 3.10/3.11 requirements and install,
- local auth (`FINAPI_TOKEN`) and why loopback bypass is disabled when set,
- Docker Compose with a required `DB_PASSWORD`,
- production WSGI (Gunicorn) and reverse-proxy expectations,
- environment variable table,
- post-deploy verification commands,
- troubleshooting (`database is locked`, 401, DEGRADED feeds).

## 5. Conclusion

**BLOCKED** for local Docker runtime, **PASS** for image build and static
compose review. The missing verification is explicitly environmental; no
runtime success is claimed that was not observed.
