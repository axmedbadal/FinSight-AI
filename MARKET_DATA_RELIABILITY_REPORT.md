# Market Data Reliability Report â€” v1.2.0

> **Status updated (2026-12-27):** This is the 2026-12-19 snapshot. Hardening commits `40df9f2`, `19e7570`, `b20d209` were pushed to `origin/v1.2.0-deps-ci-hardening`; draft PR #21 is open against `main` (`main` remains `3858115`); remote CI run `52031925650` completed **success** across all 11 jobs including Docker compose smoke. Release verdict remains **NOT READY FOR RELEASE**; see `V1_2_0_RELEASE_BLOCKER_REPORT.md` and `UPDATED_REMAINING_ISSUES.md`.

**Date:** 2026-12-19
**Branch:** `v1.2.0-engineering` (code commits `ec6c4a1..87a7829`; committed
locally, not pushed/released)
**Scope:** DATA-1, DATA-2, DATA-3 and SIG-1.

---

## 1. Defects addressed

| ID | Before | After |
|:--|:--|:--|
| SIG-1 | A failed live feature fetch fell back to a stale cached feature CSV, which could still emit a signal | Stale fallback removed; live fetch failure returns `None` (no signal) |
| DATA-3 | Candle quality checks only warned | Hard pre-signal gate rejects stale, future-dated, duplicate, out-of-order, insufficient and gapped candles |
| DATA-1 | `ws_streamer` existed but runtime paths relied on REST polling | WebSocket streaming wired into collection/trading runtime with automatic REST fallback; fresh WS frames preferred |
| DATA-2 | Feed health could misrepresent unverified state | `binance_ws` starts fail-safe `DEGRADED` and only becomes `LIVE` on a WS event/candle; REST success while WS is down reports `DEGRADED`, REST failure reports `STALE` |

---

## 2. Candle integrity gate (DATA-3)

`SignalGenerator._check_candle_integrity` runs before live signal evaluation
and fails closed on any check error:

- Minimum bars (`data_quality.min_bars`, default 30).
- Known timeframe lookup.
- Timestamp column/index present, parseable, non-null, strictly increasing,
  no duplicates.
- Freshness: latest candle age â‰¤ `timeframe_seconds Ã—
  max_candle_age_multiplier` (default 2.0) + 60 s.
- Future-dated by more than one interval is rejected.
- Recent gap check: no interval > 1.5Ã— timeframe in the last 10 candles
  (`max_allowed_recent_gaps`, default 0).
- Historical gap fraction over the last 100 intervals must be â‰¤ 5%
  (`max_gap_fraction`, default 0.05).

The integrity gate also uses a 5-minute grace window for 5-minute candles
(`FreshnessCheck`) and the default 60-second grace elsewhere. Tests construct
fixtures anchored to the current clock so they remain deterministic; this is
test-level behavior, not evidence of live exchange freshness.

---

## 3. WebSocket + REST fallback (DATA-1 / DATA-2)

- `BinanceWSStreamer` accepts `on_status`, emits `LIVE` on connection,
  `DEGRADED` on errors/clean close, and `DISCONNECTED` on stop; clean closes
  still apply reconnect backoff (existing fix preserved).
- `DataCollector.start_ws_streamer` starts an existing streamer if needed or
  creates a new one with `on_candle`/`on_status`; failures mark the feed
  `DEGRADED` and return `False` so callers continue REST polling.
- `_handle_ws_candle` records freshness, marks `LIVE`, updates rolling
  `data/ws_live_{symbol}_{tf}.csv`, and calls the optional user callback.
- `_report_rest_outcome` reports `DEGRADED` for successful REST fallback and
  `STALE` for REST failure when WS is not live; it never reports REST as
  `LIVE`.
- `main.py` starts the WS streamer in collection/trading runtime; the monitor
  loop uses fresh WS candles across configured timeframes when available and
  otherwise polls REST.

---

## 4. Verification evidence

- `tests/unit/test_data_feed_resilience.py` â€” added coverage for WS lifecycle,
  status callbacks, rolling CSV/callback, REST fallback health transitions,
  feed health fail-safe defaults, candle integrity rejection paths (stale,
  gaps, ordering, duplicates) and removal of stale feature fallback.
- `tests/unit/test_live_council_v2_integration.py` â€” stale/gapped candle
  rejection in the live signal path.
- Targeted run: `test_data_feed_resilience.py` and related feed/risk tests
  passed in prior verification; full suite: **870 passed, 8 warnings in 382.43 s (0:06:22)**.
- Full suite baseline before changes: 759 passed, 4 skipped.

---

## 5. Limits and unverified behavior

- No live Binance WebSocket/REST integration test was run in this environment;
  no claim is made about real exchange latency, disconnects or rate limits.
- Yahoo Finance remains delayed/fallback data, not a live feed.
- Feed health is process-local and starts `DEGRADED`; it requires actual
  updates to turn `LIVE`.
- Gap/freshness thresholds are configurable heuristics; they can reject
  legitimate halted or illiquid markets by design (fail closed).
