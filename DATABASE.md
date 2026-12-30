# Database

FinSight AI stores monitoring metrics, alerts, signals, paper trades, equity
history and model metadata. It supports two backends behind one interface
(`db_layer.py`):

| Backend | Use case | Driver |
|:--|:--|:--|
| SQLite | Default, demo, local development, single host | `sqlite3` |
| TimescaleDB / PostgreSQL | Production dashboards, concurrent writers, retention | `asyncpg` (async) and `psycopg2` (sync) |

## SQLite (default)

- File: `data/monitoring.db` (configurable with `database.db_path`).
- WAL journal mode and `busy_timeout=5000` are set on every connection.
- Connections are cached per absolute path; `SELECT 1` health-checks a cached
  connection before reuse.
- The dashboard and CLI may open the same file concurrently; SQLite serialises
  writers. Keep the number of concurrent writers low.
- No server, no credentials, no migration step.

`config.json` ships with explicit `"backend": "sqlite"` for local use.
Supplying `DATABASE_URL` or structured `DB_*` variables selects TimescaleDB
even when `DB_BACKEND` is unset. In PostgreSQL/TimescaleDB mode an unreachable
database is fail-closed: the app raises a sanitized error and Docker reports
`/readyz` 503 instead of silently switching to SQLite. SQLite fallback requires
an explicit local-development opt-in (`DB_ALLOW_SQLITE_FALLBACK=1`) and is
disabled whenever `DB_REQUIRE_DATABASE=1`.

## TimescaleDB / PostgreSQL

1. Start a server (Docker Compose does this for you):

   ```bash
   DB_PASSWORD=choose-a-strong-password docker compose up -d finsight-db
   ```

2. Point the app at it. Preferred production configuration uses structured
   variables so reserved characters in the password are percent-encoded by
   `db_layer.py` (no raw URL interpolation):

   ```bash
   export DB_BACKEND=timescaledb
   export DB_HOST=localhost
   export DB_PORT=5432
   export DB_USER=postgres
   export DB_PASSWORD='choose-a-strong-password'
   export DB_NAME=finsight
   export DB_REQUIRE_DATABASE=1
   # optional: export DB_SSLMODE=require
   ```

   A full percent-encoded `DATABASE_URL` is still supported. Never paste an
   unencoded reserved character (`@`, `:`, `/`, `#`, `%`) into the URL; use
   percent-encoding or the structured variables above.

3. Start the app. `DatabaseManager.connect()` creates the pool and converts the
   tables in `HYPERTABLES` to hypertables when the TimescaleDB extension is
   available.

### Time-series tables

`db_layer.HYPERTABLES` lists the tables eligible for hypertable conversion:

```text
metrics, alerts, system_health, risk_metrics, model_performance,
signal_performance, paper_equity_history, data_gap_log, social_sentiment,
onchain_metrics, provider_health
```

### Migrating existing SQLite data

Migration is handled by the fail-closed `migration_core.py` engine through
`migrate_to_postgres.py` and `migrate_to_timescaledb.py`. It migrates rows in
configurable batches, verifies row counts and SHA-256 digests, is safe to
rerun (idempotent), and supports `--help`/dry-run modes. See
`DATABASE_MIGRATION_VERIFICATION_REPORT.md` for verification evidence against
plain PostgreSQL and genuine TimescaleDB. Take a backup before migrating
production data.

### Backups

SQLite:

```bash
# Safe while the app is running (uses SQLite's backup API via .backup)
sqlite3 data/monitoring.db ".backup 'data/monitoring-backup.db'"
```

TimescaleDB:

```bash
docker compose exec finsight-db pg_dump -U postgres -d finsight -Fc > finsight.dump
docker compose exec -T finsight-db pg_restore -U postgres -d finsight < finsight.dump
```

Store credentials only in `.env` or your secret manager. Never commit database
dumps or `.env`.

### Retention

Hypertables benefit from TimescaleDB retention policies, but no policy is
created automatically. Add one explicitly, for example:

```sql
SELECT add_retention_policy('metrics', INTERVAL '90 days');
SELECT add_retention_policy('system_health', INTERVAL '30 days');
```

Only add retention to tables whose history you do not need for audits.

## Schema initialization

The dashboard calls `_ensure_monitoring_schema()` at startup. It runs
`CREATE TABLE IF NOT EXISTS` for `metrics`, `alerts`, `signal_performance` and
`system_health`, translated for PostgreSQL with `pg_compatible_ddl()` when
needed. This is safe to run repeatedly and never deletes data.

## Troubleshooting

- **`database is locked`** — another writer holds the SQLite lock. Reduce
  concurrent writers or move to TimescaleDB.
- **`/readyz` returns 503 or `DatabaseUnavailableError`** — PostgreSQL mode is
  fail-closed; check structured `DB_*` / `DATABASE_URL` configuration, server
  health and that `psycopg2`/`asyncpg` are installed. Startup logs and readiness
  responses are sanitized and never include credentials or hostnames.
  If structured fields are incomplete, startup fails with a sanitized
  configuration error; fix the missing variable rather than enabling fallback
  in production.
- **Empty dashboard on a fresh clone** — expected: there is no data until
  `main.py collect`/`monitor` runs. The schema is created automatically.
