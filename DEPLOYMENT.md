# Deployment Guide

This guide covers running FinSight AI locally, in Docker, and on a server.
FinSight AI is a **paper-trading and research platform**. It does not place real
orders and requires no exchange trading keys.

---

## 1. Requirements

| Component | Minimum | Recommended |
|:--|:--|:--|
| Python | 3.10 | 3.11 |
| RAM | 4 GB | 8 GB+ |
| Disk | 2 GB | 10 GB+ (models + history) |
| OS | Windows / Linux / macOS | Linux for servers |
| Database | SQLite (default) | TimescaleDB/PostgreSQL 16 |

## 2. Local (no Docker)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # optional: fill keys
python main.py monitor      # monitoring + dashboard
```

The dashboard is served at `http://localhost:5000/dashboard` by default.
`FINAPI_PORT` changes the port; `DB_BACKEND=sqlite` forces SQLite.

### Local authentication

- If `FINAPI_TOKEN` is **not** set, the API generates an ephemeral token and
  allows same-origin loopback requests so the local dashboard works without a
  login. Suitable for a single-user laptop only.
- If `FINAPI_TOKEN` **is** set, every `/api/*` and `/admin/*` request requires
  `Authorization: Bearer <token>`, and the loopback bypass is disabled. Always
  set it before exposing the service on a network.

```bash
export FINAPI_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
python main.py monitor
```

## 3. Docker Compose (recommended for servers)

`docker-compose.yml` starts the app plus TimescaleDB:

```bash
export DB_PASSWORD='choose-a-strong-password'
docker compose build
docker compose up -d
```

- App: `http://localhost:5000`
- Database: `localhost:5432` (`finsight` database)
- Data, models and logs are bind-mounted from `./data`, `./models`, `./logs`.

The compose file **requires** `DB_PASSWORD`; it fails fast rather than starting a
database with a default password.

### Health check

The image health check calls `http://localhost:5000/healthz`, a minimal
unauthenticated liveness endpoint that returns `{"status": "ok"}` and exposes
no portfolio, signal or configuration data. It is deliberately outside the
authenticated `/api/` and `/admin/` route prefixes, so it continues to work
with `FINAPI_TOKEN` set. The legacy
`http://localhost:5000/api/monitoring/components/status` endpoint requires a
bearer token (or a same-origin loopback dashboard request) and should not be
used for container health checks.

**Important:** `/healthz` is a **liveness** probe only; it does not verify
PostgreSQL/TimescaleDB connectivity or schema readiness. `db_layer` falls back
to SQLite with a warning if PostgreSQL cannot be reached, so a container can
return `200` on `/healthz` while not actually using the configured database.
Compose waits for `finsight-db` via `pg_isready` before starting the app, but
that is not a guarantee the app's own connection succeeded. Use a separate
database readiness check for production orchestration (CI now asserts the app
backend after `/healthz`, but that step has not been executed locally).

## 4. Production notes

The Flask development server used by `monitoring_system/monitoring_api.py` is
**not** a production WSGI server. For a real deployment put it behind a
production server/reverse proxy, for example:

```bash
pip install gunicorn
gunicorn -w 2 -k gthread --threads 8 -b 0.0.0.0:5000 \
  monitoring_system.monitoring_api:app
```

Notes:

- Use **one** worker process for the paper engine/SQLite writer to avoid
  duplicate schedulers; scale the API read path separately if needed.
- Terminate TLS at the proxy.
- Set `FINAPI_TOKEN`, restrict `_ALLOWED_ORIGINS`, and add rate limiting at the
  proxy (the app has none).
- Socket.IO connections are origin-restricted but not token-authenticated yet
  (see `reports/10_SECURITY_AUDIT.md`, SEC-G1). Do not expose Socket.IO
  publicly until that is addressed.
- Back up `data/` and the database volume. `DataBackupManager` supports
  checksum-verified backup/restore (`tests/unit/test_backup_restore.py`).

## 5. Environment variables

| Variable | Purpose | Default |
|:--|:--|:--|
| `FINAPI_PORT` | Dashboard/API port | `5000` |
| `FINAPI_TOKEN` | Enables bearer-token auth | unset |
| `FINSIGHT_SECRET_KEY` | Flask session key | random per process |
| `DB_BACKEND` | `sqlite` or `timescaledb` | `sqlite` (`config.json`) |
| `DATABASE_URL` | PostgreSQL DSN (selects TimescaleDB when set) | unset |
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, `DB_SSLMODE` | Preferred structured PostgreSQL config; password is URL-encoded, never interpolated into a raw DSN | unset |
| `DB_REQUIRE_DATABASE` | `1` fails closed instead of falling back to SQLite | `0` |
| `DB_ALLOW_SQLITE_FALLBACK` | Local-dev-only fallback opt-in; ignored when `DB_REQUIRE_DATABASE=1` | `0` |
| `DB_PATH` | SQLite file path | `data/monitoring.db` |
| `LOG_LEVEL` | Logging verbosity | `INFO` |

See `.env.example` and `CONFIGURATION.md` for the full list.

## 6. Verification after deploy

```bash
curl -fsS http://localhost:5000/healthz      # liveness: process is up
curl -fsS http://localhost:5000/readyz       # readiness: configured DB answers SELECT 1 (503 otherwise)
curl -s http://localhost:5000/api/monitoring/components/status
curl -s -H "Authorization: Bearer $FINAPI_TOKEN" \
     http://localhost:5000/api/monitoring/summary
```

Then open `/dashboard` and confirm the nine tabs load.

## 7. Troubleshooting

| Symptom | Likely cause / fix |
|:--|:--|
| `database is locked` | Multiple processes writing SQLite; run one writer or use PostgreSQL |
| 401 on API | `FINAPI_TOKEN` set; send `Authorization: Bearer …` |
| `DEGRADED` feed status | WebSocket/live feeds not wired; see report 04 |
| Timescale connection errors / `/readyz` 503 | Check structured `DB_*` or `DATABASE_URL` configuration and that the DB is healthy; PostgreSQL mode is fail-closed and never silently falls back to SQLite |
| Slow cold start | Heavy ML imports; expected ~10 s |

More: `TROUBLESHOOTING.md`.
