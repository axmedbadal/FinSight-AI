# API Reference

The dashboard API is a Flask app in `monitoring_system/monitoring_api.py`.
Responses are JSON unless noted. All routes are under `/api/` and require
authentication, except same-origin loopback browser requests.

## Authentication

```http
Authorization: Bearer <FINAPI_TOKEN>
```

- Set `FINAPI_TOKEN` in the environment for any non-local deployment.
- Without it, a random per-process token is generated and logged once.
- Same-origin requests from `http://localhost:<port>` / `http://127.0.0.1:<port>`
  are allowed without a token. The origin host is compared exactly.
- `401` is returned for missing or invalid credentials.

Error shape:

```json
{ "error": "Missing authorization" }
```

## Monitoring

| Method | Path | Purpose |
|:--|:--|:--|
| GET | `/api/monitoring/summary` | High-level system summary |
| GET | `/api/monitoring/metrics?type=&name=&hours=&limit=` | Metric history |
| GET | `/api/monitoring/alerts?severity=&resolved=&unresolved=&limit=` | Alerts |
| POST | `/api/monitoring/alerts/<id>/acknowledge` | Acknowledge an alert |
| POST | `/api/monitoring/alerts/<id>/resolve` | Resolve an alert |
| GET | `/api/monitoring/signals?limit=&symbol=&timeframe=&regime=` | Signal history |
| GET | `/api/monitoring/rejected-signals` (alias `rejected_signals`) | Rejections with reasons |
| GET | `/api/monitoring/council-state` | Council/agent state |
| GET | `/api/monitoring/diversity` | Ensemble diversity / herding |
| GET | `/api/monitoring/system-health` | Component health |
| GET | `/api/monitoring/performance` | System performance metrics |
| GET | `/api/monitoring/risk` | Risk dashboard data |
| GET | `/api/monitoring/signal-analytics` | Signal analytics |
| GET | `/api/monitoring/config` | Read monitoring config |
| POST | `/api/monitoring/config` | Update monitoring config |
| GET | `/api/monitoring/components/status` | Component status map |
| GET | `/api/monitoring/export/data` | CSV export |
| GET | `/api/monitoring/system-health` | Health/readiness signal |

## Market data

| Method | Path | Params |
|:--|:--|:--|
| GET | `/api/market/data/<symbol>` | `timeframe`, `limit` |
| GET | `/api/market/insights/<symbol>` | `hours` |
| GET | `/api/market/mtf` | `symbols`, `timeframe` |

Yahoo Finance data is a delayed fallback; responses do not claim to be live
exchange data.

## Trading (paper)

| Method | Path | Purpose |
|:--|:--|:--|
| GET | `/api/trading/positions` | Open paper positions |
| GET | `/api/trading/history?limit=` | Closed trades |
| GET | `/api/trading/stats` | Aggregate stats |
| POST | `/api/trading/refresh-prices` | Refresh marks from the market feed |
| GET | `/api/trading/winrate` | Win rate |
| GET | `/api/trading/profit_factor` | Profit factor |
| GET | `/api/trading/journal` | Trade journal |
| GET | `/api/trading/explain?symbol=` | Explain a position/trade |

### Realized PnL and `pnl_percent`

`paper_trades.realized_pnl` is the net cash result of each leg. The opening
leg records `-entry_commission`; the closing leg records the price gain/loss
minus the exit commission. Summing both legs therefore gives the net result
after **both** commissions.

`trade_performance.pnl_percent` is the **net-realized return on entry
notional**, not a gross price move:

```text
pnl_percent = realized_pnl / entry_notional
entry_notional = entry_price * quantity
realized_pnl = gross_price_pnl - exit_commission
```

The entry commission is stored on the opening leg, so `pnl_percent` plus the
opening-leg commission reproduces the full round-trip result. This applies to
both exit paths (opposite signal and stop-loss/take-profit/max-hold). Older
pre-v1.1.0 rows may have been written with a gross formula and should not be
mixed with current results without noting the difference.

### Webhook (paper only)

`POST /api/webhook/tradingview`

```json
{ "symbol": "BTCUSDT", "action": "BUY", "price": 50000, "quantity": 0.1 }
```

Executes a **simulated** fill through the paper engine. It never contacts an
exchange. Requires a bearer token for non-loopback clients.

## Backtesting

`POST /api/backtest/run` accepts JSON with strategy and data parameters and
returns metrics. It is synchronous and can take seconds; use a modest date
range.

## Signals and models

| Method | Path | Purpose |
|:--|:--|:--|
| GET | `/api/signals/<ref>/genealogy` | Signal decision ancestry |
| GET | `/api/signals/<ref>/explain` | Human-readable explanation |
| GET | `/api/models/walk_forward_status` | Walk-forward stability |
| GET | `/api/models/probation` | Models in probation |
| GET | `/api/models/ensemble/status` | Ensemble status/weights |

## Validation and system

| Method | Path | Purpose |
|:--|:--|:--|
| GET | `/api/validation/pending` | Pending manual validations |
| POST | `/api/validation/record` | Record a validation |
| GET | `/api/validation/divergence` | Divergence report |
| GET | `/api/validation/drift-summary` | Drift summary |
| GET | `/api/system/slippage-model` | Slippage model state |
| POST | `/api/system/slippage-model` | Update slippage model |
| POST | `/api/system/slippage-retrain` | Retrain slippage model |
| GET | `/api/system/feed-health` | Data feed health |

## Portfolio, macro, reports, theme

| Method | Path | Purpose |
|:--|:--|:--|
| GET | `/api/portfolio/frontier` | Efficient frontier |
| GET | `/api/macro/summary` | Macro sentiment |
| GET | `/api/reports/list` | Available reports |
| GET | `/api/reports/file/<path>` | Serve a report file (path-confined) |
| GET | `/api/theme/css`, `/api/theme/json`, `/api/theme/rn` | Theme tokens |
| POST | `/api/voice/insight` | Voice insight text |
| GET/POST | `/api/settings` | Dashboard settings |

## Pages

| Path | Purpose |
|:--|:--|
| `/` | Landing page |
| `/dashboard` | Main dashboard |
| `/v2` | Optional v2 dashboard (`FINSIGHT_V2=true`) |
| `/admin/swap-dashboard` | Swap dashboard variant |

## Socket.IO events

The server emits:

- `metric` — `{ name, value, timestamp, metric_type, severity, metadata }`
- `alert` — `{ id, title, description, severity, category, timestamp }`
- `trade_executed` — paper trade notification

High-frequency market-data metrics are throttled to one push per second per
symbol.

## Limits

- Request body limit: 1 MB.
- CORS is restricted to loopback origins.
- Static assets are cached for one year; API responses should not be cached by
  intermediaries.
