# Troubleshooting

## Installation

**`pip install` fails building PyTorch / no matching distribution**
Use a supported Python (3.10–3.12) and a 64-bit interpreter. On Linux without
wheels, install build tools. On Windows, prefer the official CPython installer.

**`torch` is huge / install is slow**
PyTorch is the largest dependency. If you only need the dashboard and heuristic
signals, install `requirements.txt` without the ML extras in a separate
environment, or use the Docker image.

**Python 3.10 audit reports unfixed Pillow/soupsieve/filelock/tornado**
Those patched releases require Python ≥3.11. This is documented in
`REMAINING_ISSUES.md`; it is not an install failure. Upgrade to 3.11+ to get the
fixes.

## Startup

**`ModuleNotFoundError: No module named 'finsight_ai'`**
Run commands from the repository root, or run `python scripts/import_smoke.py`
to see which import failed. `main.py` and the dashboard add the project root to
`sys.path`, but a custom script may not.

**Startup takes ~10 seconds**
`signal_generator` imports pandas/sklearn/ccxt. The heaviest dependency,
`ml_trainer`/torch, is imported lazily and only when training or calibration
loads. This is expected.

**Dashboard starts but API returns 401**
Set `FINAPI_TOKEN` and send `Authorization: Bearer <token>`, or open the
dashboard from `http://localhost:5000` (same-origin loopback is allowed).
Look-alike origins are rejected by design.

**`Address already in use` on port 5000**
Another process is using the port. Set `FINAPI_PORT=5100` (or stop the other
process). Update the browser URL accordingly.

## Data

**No market data / empty dashboard on a fresh clone**
Expected. Run `python main.py collect` or `python main.py monitor` first. The
schema is created automatically but contains no rows.

**Binance requests fail (HTTP 451/403 or timeouts)**
Binance may be geo-blocked. The collector falls back to Yahoo Finance when
`enable_yahoo_finance` is true. Check the log for `Active data source`.

**Stale data / signals rejected**
The integrity gate rejects stale candles. Check `feed_health.py` and the
dashboard's system-health view; ensure the machine clock is correct.

**Yahoo data looks delayed**
Yahoo is a historical/delayed fallback, not a live feed. The dashboard must not
present it as real-time. Use Binance WebSocket for live candles.

## Database

**`database is locked` (SQLite)**
Reduce concurrent writers, or move to TimescaleDB. WAL and a 5 s busy timeout
are already enabled.

**TimescaleDB connection fails**
Verify `DATABASE_URL`, that the server is healthy, and that `asyncpg` and
`psycopg2-binary` are installed. With an empty `DATABASE_URL` the app falls back
to SQLite by design.

**Wrong/empty data after switching backends**
Run `migrate_to_timescaledb.py` or `migrate_to_postgres.py` after taking a
backup. Migrations are additive and do not drop tables, but they do not merge
conflicting rows.

## Tests

**One or two ML tests are slow**
The ensemble/shap tests train small models. They are bounded (few epochs,
small hidden size) but still take tens of seconds on a slow CPU. Use
`--timeout=180` locally; CI uses 120 s per test.

**Smoke tests hang**
`tests/test_*_smoke.py` spawn full CLI subprocesses and may hit the network.
They are excluded from `make test` and run separately with `make test-smoke`.

**`ruff` reports unused imports after an edit**
Run `ruff check . --fix` for safe fixes, then re-run the tests.

## Docker

**`DB_PASSWORD` required**
Compose interpolates `${DB_PASSWORD:?...}`. Export it before
`docker compose up`.

**Healthcheck fails**
The dashboard must be listening on `:5000`. Check
`docker compose logs finsight` and that the app started without an import error.

## Security

**I found a secret in a log or report**
Do not paste it in an issue. Rotate the credential, then report privately per
`SECURITY.md`.

**I need to expose the dashboard publicly**
Set `FINSIGHT_SECRET_KEY` and `FINAPI_TOKEN`, put it behind a TLS reverse proxy,
and restrict network access. The app is designed for localhost/research use.
