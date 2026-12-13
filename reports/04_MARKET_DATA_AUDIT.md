# 04 — Market Data Audit

**Date:** 2026-12-13
**Status:** **PARTIAL**

---

## 1. Verified components

| Component | Evidence | Status |
|:--|:--|:--:|
| REST collection (Binance/Yahoo/Alpha Vantage) | `data_collector.py`, unit tests | PASS |
| Rate limiting | Token-bucket `RateLimiter` in `data_collector.py` | PASS |
| Retry / circuit breakers | `circuit_breakers.py`, provider manager | PASS |
| Feed health model | `feed_health.py` (LIVE/STALE/DEGRADED) | PASS |
| WebSocket streamer | `ws_streamer.py` + 13 unit tests | PASS (unit) |
| WebSocket wired into live loop | Not referenced by runtime path | **FAIL** |
| Historical candle persistence | `data/` CSVs + DB via collector | PASS |
| Live feed status in dashboard | `/api/market/*`; shown in UI | PASS |

## 2. Findings

### MD-F1 — `ws_streamer` is not wired into the live loop (High)
`BinanceWSStreamer` is implemented, tested for URL building, kline parsing,
staleness and connect/stop, and `get_candle` correctly returns `None` when a
candle is stale. But no runtime module starts it. `monitoring_manager` starts a
REST-polling `MarketDataStreamer` instead. So the UI may label data "live" while
it is polled.

**Decision:** not wired in this pass. Wiring requires:
- lifecycle ownership (start/stop with the app),
- reconnect/backoff policy under the monitoring loop,
- mapping stream errors into `FeedHealthManager`,
- a load test to confirm the dashboard database is not flooded.

It is scoped for v1.2.0 and stated plainly in the report set.

### MD-F2 — Feed health defaults to `DEGRADED` (Medium)
`FeedHealthManager` initialises every feed as `DEGRADED` and only upgrades it
when `update_feed` is called. Because the WS stream and whale/macro feeds are
not wired, the overall status stays `DEGRADED` in a default run. This is
*honest* (unknown ≠ healthy) but means the dashboard cannot show a green feed
without manual updates.

**Action:** retained by design — fail-safe rather than false-green. Documented
in the dashboard and deployment docs.

### MD-F3 — External API failure handling is graceful (Positive)
During live runs, CoinGecko's circuit breaker opened after repeated failures and
the system continued serving signals from cached/other providers. No unhandled
exception reached the API.

### MD-F4 — No data-quality gate on candle gaps (Medium)
`DataQualityMonitor` checks freshness, but there is no hard gate that refuses to
generate a signal from a candle series with large gaps. Tracked in report 19.

## 3. Live evidence

During the isolated dashboard run (`FINAPI_PORT=5077`, SQLite):
- `/api/market/data/{symbol}?timeframe=1h` returned 200 for all six symbols.
- `/api/market/mtf?symbol=BTCUSDT` returned 200.
- No market-data stack traces were logged.

## 4. Conclusion

**PARTIAL.** Collection, rate limiting and health modelling are solid and
tested. The real-time WebSocket path exists but is dormant, and default feed
health is deliberately conservative. Neither is hidden from the user.
