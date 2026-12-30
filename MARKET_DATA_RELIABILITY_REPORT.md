# Market Data Reliability Report - v1.2.0

**Date:** 2026-12-30
**Branch:** `v1.2.0-deps-ci-hardening` at implementation commit `3678c21c1469b8f8addb4d90f303501e55417d4e`; verified with final code/CI commit `8bbe2b0de91831d1e02e5f97b1b312c324dc4f79` and CI run `52819847738`
**Scope:** B5 paper-only market-data validation (Binance/Yahoo connectivity, WebSocket parsing/lifecycle, stale/malformed data handling, REST fallback, signal fail-closed behavior).

> This report updates the 2026-12-19 snapshot, which stated that no live Binance/Yahoo connectivity or exchange integration test had been run. A single optional live connectivity probe has now been run; it proves connectivity only and does **not** establish production feed reliability, latency, uptime, or live-trading readiness. No order execution was performed.

---

## 1. Existing fail-safe architecture retained

- **SIG-1:** live fetch failure returns no signal; no stale feature CSV fallback.
- **DATA-3:** pre-signal candle integrity gate rejects stale, future-dated, duplicate, out-of-order, insufficient, or gapped candles and fails closed to `HOLD`.
- **DATA-1/DATA-2:** WebSocket streaming with REST fallback; feed health starts `DEGRADED` and only reports `LIVE` after verified fresh data. REST success while WS is down reports `DEGRADED`; REST failure reports `STALE`.
- Yahoo Finance remains delayed/fallback data, not a live feed.

---

## 2. B5 hardening and tests

### 2.1 Production code hardening (`ws_streamer.py`)

- Validates incoming kline payload values: finite numeric OHLCV, positive prices, volume >= 0, `high >= low`, valid interval timestamp.
- Rejects stale klines (`age > interval * 2`) and far-future timestamps (`> 60 s` future skew), marks feed `DEGRADED`, and does not emit the invalid candle as valid live data.
- Counts consecutive malformed messages and reports `DEGRADED` with `malformed_messages` at threshold 3 (`MALFORMED_DEGRADED_THRESHOLD`); a valid message resets the counter.
- Added `TIMEFRAME_SECONDS` and `MAX_FUTURE_SKEW_SECONDS` constants; existing reconnect/status lifecycle retained.

### 2.2 Repeatable mocked contract tests

- `tests/unit/test_market_data_contract.py`: **23 tests**. Covers WebSocket message parsing, malformed/NaN/negative/OHLC-inconsistent payload rejection, stale and future timestamp rejection, subscription payload construction, reconnect behavior, REST 429 retry/backoff, Yahoo circuit breaker, REST fallback `DEGRADED`/`STALE` status transitions, signal gate rejecting stale/invalid data (result: `HOLD`), and dropping invalid OHLCV rows.
- `tests/unit/test_ws_streamer.py`: **14 tests**, updated to use current-clock timestamps so stale checks do not create false failures; message/reconnect behavior remains covered.
- Targeted run of both files: **37 passed** in 0.70 s (earlier targeted verification); full local suite: **1018 passed, 9 skipped** in 332.76 s. Remote CI run `52819847738` on `8bbe2b0` (`test (3.10)` and `test (3.11.15)`) each reported **1018 passed, 6 skipped**.

### 2.3 Optional live connectivity probe

File: `tests/integration/test_live_market_data_connectivity.py`. It is skipped by default and runs only when `RUN_LIVE_MARKET_DATA_TESTS=1` is set. It only performs public, read-only, unauthenticated requests/connections and never places orders.

Command:

```text
RUN_LIVE_MARKET_DATA_TESTS=1 python -m pytest tests/integration/test_live_market_data_connectivity.py -q --tb=short -p no:cacheprovider
```

Actual local result on 2026-12-29: **3 passed in 12.60 s** on the local network:

1. Binance public REST klines endpoint reachable (no credentials).
2. Binance public WebSocket kline subscription connected, received an event, and parsed a kline.
3. Yahoo public chart endpoint reachable (delayed/fallback source).

These are connectivity probes only. The test does not assert production latency, long-run reconnection stability, exchange rate-limit behavior under load, or data vendor SLA. No live order execution or private exchange API was used.

---

## 3. Limitations and residual risk

- A single successful live connection is **not** proof of production reliability. Long-duration soak testing, real disconnect/rate-limit observation, multi-region network behavior, and exchange-side outage drills were not performed.
- The live test depends on external network availability and is therefore optional and not part of the required CI gate; CI runs the deterministic mocked contract tests.
- Yahoo Finance is delayed/fallback data, not a real-time execution feed.
- Feed health is process-local; stale/invalid data causes `DEGRADED`/`STALE` status and rejected signals (`HOLD`), but operators must still monitor health and avoid real-money use.
- No real-money trading or live order execution is enabled or claimed.

---

## 4. Status

| Item | Status |
|:--|:--|
| B5 mocked contract tests (WS parsing/subscriptions/reconnect, stale/future/malformed, REST retry/fallback, signal -> HOLD) | **DELIVERED / PASSING** |
| Optional unauthenticated live connectivity probe (Binance REST/WS, Yahoo chart) | **RUN LOCALLY: 3 passed (connectivity only)** |
| Production feed reliability/latency/SLA and live-trading readiness | **NOT PROVEN / NOT CLAIMED** |
