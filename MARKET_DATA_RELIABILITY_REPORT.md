# Market Data Reliability Report - v1.2.0

**Date:** 2026-12-31
**Branch:** `v1.2.0-deps-ci-hardening` at code commit `09dd56afbd3e4fad86741fe41d5f9a1d5b4eb7a3`; main remains `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c`
**Scope:** B5 paper-only market-data validation (Binance/Yahoo connectivity, WebSocket parsing/lifecycle, stale/malformed data handling, reconnect/REST fallback, rate-limit token handling, signal fail-closed behavior).

> This report updates the 2026-12-30 version with additional isolated B5 fixes and
> deterministic mocked tests for connection-liveness reporting, malformed frames,
> prolonged disconnect/backoff behaviour, REST fallback after socket exit, and
> Yahoo circuit-breaker token accounting. No new live/soak probe was run in this
> pass. The earlier single optional live connectivity probe proves connectivity
> only and does **not** establish production feed reliability, latency, uptime,
> or live-trading readiness. No order execution was performed.

---

## 1. Existing fail-safe architecture retained

- **SIG-1:** live fetch failure returns no signal; no stale feature CSV fallback.
- **DATA-3:** pre-signal candle integrity gate rejects stale, future-dated, duplicate, out-of-order, insufficient, or gapped candles and fails closed to `HOLD`.
- **DATA-1/DATA-2:** WebSocket streaming with REST fallback; feed health does not report `LIVE` until verified fresh data arrives. REST success while WS is down reports `DEGRADED`; REST failure reports `STALE`.
- Yahoo Finance remains delayed/fallback data, not a live feed.
- No trading strategy, signal, position sizing, risk calculation, or production model logic was changed.

---

## 2. B5 hardening and tests

### 2.1 Production code hardening (`ws_streamer.py`, `data_collector.py`)

- **Connection liveness is data-driven:** a successful WebSocket handshake now
  reports `DEGRADED` with detail `connected_awaiting_data:streams=N`; `LIVE` is
  emitted only after the first valid, fresh kline is accepted for the connection.
  A connect-and-close endpoint can never be reported as `LIVE`.
- **Socket handle cleared on exit:** `_ws` is reset in `finally` when the socket
  context exits or errors, so `is_connected` is false during reconnect backoff.
  This prevents REST fallback from being suppressed while `_running` is still true.
- **Malformed frames counted consistently:** JSON decode errors (and
  `UnicodeDecodeError`) increment the same malformed-message counter as malformed
  payloads and reach `DEGRADED malformed_messages` at threshold 3; a valid candle
  resets the counter.
- **Backoff recovery:** if a session delivered valid data and later errors, the
  reconnect delay restarts at the configured base delay instead of staying near
  the maximum. Capped exponential backoff remains for prolonged failures.
- **Yahoo circuit breaker before token acquisition:** `DataCollector.make_request`
  checks `_yahoo_circuit_open()` before waiting on/consuming rate-limit tokens, so
  an open circuit does not burn limiter capacity. Token release on retry/error is
  preserved (including the per-source limiter token).
- Existing kline validation retained: finite numeric OHLCV, positive prices,
  non-negative volume, `high >= low`, valid interval timestamp; stale klines
  (`age > interval * 2`) and far-future timestamps (`> 60 s` skew) are rejected as
  `DEGRADED` and not emitted as valid candles.

### 2.2 Repeatable mocked contract tests

- `tests/unit/test_market_data_contract.py`: **28 tests** (was 23). New cases cover:
  malformed JSON frames counting toward `DEGRADED` and reset on a valid candle;
  prolonged capped exponential backoff (`1, 2, 4, 8, 16, 32, 60, 60` seconds)
  with no false `LIVE`; backoff reset after a healthy session; REST fallback
  status when the socket handle is cleared; handshake-awaiting-data status and
  `is_connected == False`; Yahoo circuit-open skipping rate-limit token waits.
  Existing cases cover parsing, malformed/NaN/negative/OHLC-inconsistent payload
  rejection, stale/future timestamp rejection, subscriptions, REST 429 retry and
  backoff, Yahoo breaker, REST fallback `DEGRADED`/`STALE`, signal gate rejecting
  stale/invalid data to `HOLD`, and invalid OHLCV row dropping.
- `tests/unit/test_ws_streamer.py`: **14 tests**, using current-clock timestamps so
  stale checks do not create false failures.
- `tests/unit/test_data_feed_resilience.py`: status-callback test updated so a
  connect-without-data emits `DEGRADED (connected_awaiting_data)` and then
  `DISCONNECTED (stopped)`, never `LIVE`.
- Targeted local run of B5/B6/requirements/hygiene files: **145 passed in 12.16 s**
  (Python 3.10.7). Full local suite (CI-equivalent exclusions): **1031 passed,
  9 skipped, 8 warnings in 319.74 s**, exit 0.
- Remote CI run `52970322759` on code commit `09dd56ab` completed **12/12 jobs
  success**; `test (3.10)` and `test (3.11.18)` each passed **1031 tests
  (6 skipped)**, and `docker`/migration/market-data gate jobs passed. Details
  are recorded in `FINAL_VERIFICATION_REPORT.md`.

### 2.3 Optional live connectivity probe (historical evidence)

File: `tests/integration/test_live_market_data_connectivity.py`. It is skipped by default and runs only when `RUN_LIVE_MARKET_DATA_TESTS=1` is set. It only performs public, read-only, unauthenticated requests/connections and never places orders.

Earlier local result on 2026-12-29: **3 passed in 12.60 s**:

1. Binance public REST klines endpoint reachable (no credentials).
2. Binance public WebSocket kline subscription connected, received an event, and parsed a kline.
3. Yahoo public chart endpoint reachable (delayed/fallback source).

No new live probe or soak run was performed for this update. These are
connectivity probes only; the test does not assert production latency, long-run
reconnection stability under real outages, exchange rate-limit behavior under
load, or vendor SLA.

---

## 3. Limitations and residual risk

- Deterministic mocked tests now cover malformed data, stale/future rejection,
  prolonged disconnect/backoff, reconnect recovery, REST fallback status, and
  Yahoo circuit-breaker token handling, but they are simulations, not proof of
  production feed reliability.
- A single successful live connection (2026-12-29) is **not** proof of production
  reliability. Long-duration soak testing, real disconnect/rate-limit observation,
  multi-region network behavior, latency percentiles, and exchange-side outage
  drills were not performed.
- The live test depends on external network availability and remains optional,
  not part of the required CI gate; CI runs the deterministic mocked contract tests.
- Yahoo Finance is delayed/fallback data, not a real-time execution feed.
- Feed health is process-local; stale/invalid data causes `DEGRADED`/`STALE` status
  and rejected signals (`HOLD`), but operators must still monitor health and avoid
  real-money use.
- No real-money trading or live order execution is enabled or claimed.

---

## 4. Status

| Item | Status |
|:--|:--|
| B5 mocked contract tests (WS parsing/validation, malformed frames, connection-liveness, subscriptions, prolonged disconnect/backoff, reconnect/REST fallback, Yahoo circuit/rate-limit, signal -> HOLD) | **DELIVERED / PASSING (28 contract + 14 WS + 37 data-feed resilience tests; 145 targeted six-file suite passed; CI run 52970322759 12/12 success)** |
| Optional unauthenticated live connectivity probe (Binance REST/WS, Yahoo chart) | **EARLIER LOCAL RUN (2026-12-29): 3 passed (connectivity only; not rerun this pass)** |
| Production feed reliability/latency/SLA, soak/outage drills, live-trading readiness | **NOT PROVEN / NOT CLAIMED** |

**B5 status:** **PARTIALLY RESOLVED - OPEN RESIDUAL RISK.** Controls and
deterministic tests are strengthened, but production reliability evidence and
maintainer acceptance of the remaining validation gap are still required.
