# Configuration

FinSight AI is configured by `config.json`, with a small set of environment
variables for secrets and deployment-specific values. Real environment
variables always win over `.env`, which wins over `config.json`.

## Environment variables

| Variable | Required | Purpose | Default |
|:--|:--:|:--|:--|
| `FINSIGHT_SECRET_KEY` | Production | Flask session signing key | random per process |
| `FINAPI_TOKEN` | Networked deployments | Bearer token for `/api/*` | random per process |
| `DATABASE_URL` | No | PostgreSQL connection string (selects TimescaleDB when set) | unset |
| `DB_BACKEND` | No | `sqlite` or `timescaledb` | `sqlite` (`config.json`) |
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, `DB_SSLMODE` | No | Preferred structured PostgreSQL config; credentials are percent-encoded by `db_layer.py`. `DB_PASSWORD` is also required by `docker-compose.yml` | unset |
| `DB_REQUIRE_DATABASE` | No | `1` fails closed when PostgreSQL is unavailable | `0` |
| `DB_ALLOW_SQLITE_FALLBACK` | No | Local-dev-only SQLite fallback opt-in; ignored when `DB_REQUIRE_DATABASE=1` | `0` |
| `NEWSAPI_KEY` | No | NewsAPI.org provider | provider disabled |
| `LOG_LEVEL` | No | `DEBUG`, `INFO`, `WARNING`, `ERROR` | `INFO` |
| `FINAPI_PORT` | No | Dashboard listen port | `5000` |
| `FINSIGHT_V2` | No | `true` serves the v2 dashboard at `/` | `false` |

Copy `.env.example` to `.env`; `.env` is git-ignored and must never be
committed.

### API authentication

All `/api/*` routes require `Authorization: Bearer <FINAPI_TOKEN>` unless the
request is a same-origin browser request from the loopback dashboard. The
same-origin check compares the `Origin`/`Referer` host **exactly** against the
request host; look-alike hosts such as `http://localhost.evil.example` are
rejected. See `tests/unit/test_monitoring_auth.py`.

If `FINAPI_TOKEN` is not set, a random token is generated each start and the
dashboard works on localhost only. Set it before exposing the dashboard.

## `config.json`

The file is validated at load time by `config_schema.FinSightConfig` (Pydantic).
Invalid values produce a clear error instead of failing mid-run. Do not remove
`config.json`; `demo_config.json` is a smaller example.

### Approved universe

`crypto_spot_universe` is restricted to seven USDT pairs:

```text
BTCUSDT  SOLUSDT  XRPUSDT  SUIUSDT  DOTUSDT  ADAUSDT  XLMUSDT
```

Timeframes are `5m`, `15m`, `1h`, `4h`, `1d`. Any other value is rejected by
the schema validator.

### Key sections

| Section | Controls |
|:--|:--|
| `database` | `backend`, `database_url`, `db_path`, pool sizes |
| `crypto_spot_universe` | Pairs the monitor scans |
| `timeframes`, `default_timeframe`, `signal_timeframe` | Multi-timeframe analysis |
| `mtf_alignment_required`, `mtf_min_agreement` | Multi-timeframe confirmation |
| `min_confidence` | Minimum consensus confidence before paper execution |
| `data_source_priority` | Failover order: `binance`, `yahoo`, `alpha_vantage` |
| `meta_labeler` | Success probability threshold, walk-forward rounds |
| `win_definition` | How a trade is scored as a win |
| `risk_management` | Kelly fraction, risk per trade, stop/target |
| `circuit_breakers` | Daily-loss and consecutive-loss halts |
| `agent_auto_disable` | Disable underperforming agents |
| `agent_weights`, `pair_strategy_boosts` | Council weighting |
| `dynamic_exits` | Trailing-stop / time-stop settings |
| `monitoring` | Dashboard refresh and alert thresholds |
| `sentiment_providers`, `newsapi`, `finviz` | Sentiment sources |
| `initial_capital`, `max_position_size`, `max_drawdown`, `var_threshold` | Legacy top-level risk limits |

### Default risk values

```json
{
  "risk_management": {
    "kelly_fraction": 0.5,
    "max_risk_per_trade_pct": 0.02,
    "stop_loss": 0.03,
    "take_profit": 0.06
  },
  "circuit_breakers": {
    "consecutive_losses_halt": 5,
    "daily_loss_halt_pct": 0.03
  },
  "initial_capital": 100000.0,
  "max_position_size": 0.1,
  "max_drawdown": 0.15,
  "var_threshold": 0.05
}
```

These are conservative defaults, not recommendations. Changing them changes
simulated behaviour; document any change in a pull request.

## Demo mode

`demo_config.json` uses BTC/ETH, `1h`/`4h`, 50 000 capital and no credentials:

```bash
python main.py analyze --symbols BTCUSDT ETHUSDT --config demo_config.json
python monitoring_system/monitoring_api.py
```

## Precedence summary

1. CLI flags (`--symbols`, `--initial-capital`, `--model-type`, …)
2. Environment variables / `.env`
3. `config.json`
4. Code defaults in `config_schema.py`

Secrets are only read from the environment; they are never written back to
`config.json`.
