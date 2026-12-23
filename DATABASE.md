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

`config.json` ships with `"backend": "timescaledb"` so operators can switch by
setting `DATABASE_URL`. **With no `DATABASE_URL`, the manager falls back to
SQLite automatically** (covered by `tests/unit/test_db_layer_config.py`).

## TimescaleDB / PostgreSQL

1. Start a server (Docker Compose does this for you):

   ```bash
   DB_PASSWORD=choose-a-strong-password docker compose up -d finsight-db
   ```

2. Point the app at it:

   ```bash
   export DB_BACKEND=timescaledb
   export DATABASE_URL=postgresql://postgres:choose-a-strong-password@localhost:5432/finsight
   ```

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

> **Not production-ready as of 2026-12-24 validation.** Controlled tests
> against plain PostgreSQL 12.2 found:
> - `migrate_to_timescaledb.py` creates schema, attempts hypertable creation,
>   reads row counts and runs a benchmark, but **does not insert SQLite rows**
>   despite its docstring. Target `alerts`/`signal_performance` stayed empty and
>   the script still exited 0. Hypertable creation fails with warnings when the
>   TimescaleDB extension is absent.
> - `migrate_to_postgres.py` silently `SKIP`s tables whose SQLite types do not
>   match its own schema (`alerts` TEXT id into SERIAL, `signal_performance`
>   integer `executed` into boolean), still exits 0 and prints `COMPLETE`.
>   Its target schema also differs from the application's `alerts.id TEXT`
>   schema.
> - Neither script supports CLI flags (`--help` executes migration/benchmark).
>
> Do not rely on either script for production data migration until they are
> fixed and tested against the real TimescaleDB image and a backup/restore
> rehearsal. The two legacy scripts are:

```bash
# TimescaleDB schema + benchmark (does NOT migrate rows in current code)
python migrate_to_timescaledb.py

# PostgreSQL migration (currently skips incompatible tables)
python migrate_to_postgres.py
```

The scripts use `CREATE TABLE IF NOT EXISTS` and do not drop tables. They are
additive: existing rows in the target are left alone. Review the scripts before
running them against production data, and take a backup first.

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
- **`TimescaleDB connection failed, falling back to SQLite`** — check
  `DATABASE_URL`, the server health, and that `psycopg2`/`asyncpg` installed.
- **Empty dashboard on a fresh clone** — expected: there is no data until
  `main.py collect`/`monitor` runs. The schema is created automatically.
