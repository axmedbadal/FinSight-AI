# B5 Final Market-Data Reliability Report

**Date:** 2026-12-31
**Branch:** `v1.2.0-deps-ci-hardening` (code commit `975a5e611cd9d5d01c2afe313983cf6559032dc5`; `main` / `origin/main` unchanged at `3858115fd9a3b08a3ab2e5eb44c9a877dd1c157c`)
**Scope:** Final B5 investigation of market-data failure modes: prolonged disconnect, malformed frames, stale/future data, rate limits, REST fallback, WebSocket recovery, and measurable latency/recovery metrics, with explicit separation of mocked/simulated evidence from real-network/production evidence.
**B5 status:** **PARTIALLY RESOLVED - OPEN RESIDUAL RISK. Release remains NOT READY FOR RELEASE.**
**Safety constraints:** Paper-only; no order was placed; no real-money trading was enabled; no trading strategy, signal, sizing, risk calculation, or production model logic was changed; no production/exchange results were fabricated.

---

## 1. Root cause and gap addressed

Earlier B5 hardening (`09dd56a`) fixed concrete feed bugs and had 79 mocked
tests, but the remaining release risk was two-fold:

1. **No single measurable fault-injection suite** that quantified prolonged
   outage recovery latency, backoff caps, malformed-frame degradation time,
   stale/future rejection, REST fallback status/latency, and rate-limit retry
   timing against the real project feed classes.
2. **Evidence ambiguity:** mocked/virtual-clock results and the earlier single
   unauthenticated live connectivity probe could be misread as production feed
   reliability. No production soak, real outage/rate-limit drill, latency
   percentiles, uptime, or exchange SLA evidence exists.

This pass addresses (1) with a deterministic fault-injection harness and
explicit evidence labels, and closes any ambiguity around (2) by keeping
`production_evidence: false` / `real_network_evidence: false` on the simulated
results and clearly distinguishing the local loopback probe from production.

---

## 2. Retained fail-safe controls and existing tests

No production trading logic was changed. The existing controls remain:

- WebSocket `LIVE` is emitted only after a valid, fresh kline is accepted; a
  handshake without data reports `DEGRADED connected_awaiting_data`.
- `_ws` is cleared in `finally` on socket exit/error so reconnect backoff does
  not suppress REST fallback.
- Malformed JSON/Unicode or malformed payloads count toward
  `malformed_messages` (threshold 3 -> `DEGRADED`); a valid candle resets the
  counter.
- Stale klines (`age > interval * 2`) and future timestamps (> 60 s skew) are
  rejected as `DEGRADED`, never emitted as valid candles.
- Reconnect backoff is capped exponential (`1, 2, 4, 8, 16, 32, 60... s`) and
  resets after a healthy session; socket handle is clear during backoff.
- REST success while WS is down reports `DEGRADED rest_fallback:<age>`; REST
  failure reports `STALE rest_failed`; the feed never pretends to be `LIVE`.
- REST 429/5xx retries use bounded backoff; Yahoo circuit-open check happens
  before waiting for/consuming rate-limit tokens.
- Signal integrity gate fails closed to `HOLD` on stale/invalid market data;
  Yahoo Finance is delayed/fallback data, not a live execution feed.

Existing B5 tests retained (unchanged): `tests/unit/test_market_data_contract.py`
(28 tests), `tests/unit/test_ws_streamer.py` (14 tests), and
`tests/unit/test_data_feed_resilience.py` (37 tests) = **79 tests**.

---

## 3. New deterministic fault-injection and metrics harness

New files:

- `market_data_resilience.py` - simulated transport / virtual clock harness plus
  optional local loopback probe; drives the real `BinanceWSStreamer`,
  `DataCollector`, `FeedHealthManager`, and `SignalIntegrityGate` code paths.
- `scripts/run_market_data_resilience.py` - CLI runner; writes JSON with
  explicit evidence-mode labels; `--loopback` adds the local loopback probe.
- `tests/unit/test_market_data_resilience_metrics.py` - **3 tests** covering all
  simulated scenarios, deterministic metrics/backoff sequence, and loopback
  probe.

Evidence modes (explicit in JSON and reports):

| Label | What it actually tests | What it does NOT prove |
|:--|:--|:--|
| `simulated_mock_transport` | Real project feed streamer/collector/health/gate code against a scripted fake transport and virtual clock; deterministic fault injection | Not real network, not exchange behavior, not production reliability/latency/SLA, not a soak test |
| `local_loopback_websocket_transport` | Real `websockets` client/server stack over `127.0.0.1` with simulated exchange kline payloads; handshake/close/reconnect transport path | Not an exchange endpoint, not production network path, not vendor SLA/rate-limit evidence |
| Earlier optional live connectivity probe (2026-12-29, historical) | Public unauthenticated Binance REST/WS and Yahoo chart reachability; 3 passed in 12.60 s | Connectivity only; not rerun this pass; not soak/outage/rate-limit/latency/SLA evidence |
| Production exchange evidence | **NONE CLAIMED** | Requires approved production-like soak/fault injection not performed here |

Every simulated/loopback result sets `production_evidence: false`; the
simulated aggregate also sets `real_network_evidence: false` and carries a
disclaimer. No exchange results were fabricated.

---

## 4. Executed metrics (local Python 3.10.7, 2026-12-31)

Command:

```text
python scripts/run_market_data_resilience.py --loopback \
  --output <temp>/b5_metrics_test.json
```

Result: **5/5 deterministic simulated scenarios passed; loopback probe
passed.** All numbers below are from the generated JSON.

### 4.1 Simulated scenarios (`simulated_mock_transport`, `production_evidence: false`)

| Scenario | Measured result |
|:--|:--|
| **Prolonged WebSocket outage** | Configured outage **900 s** (15 virtual minutes); reconnect delay 1 s, cap 60 s. **21 connect attempts total; 19 failed attempts during outage**; backoff sequence `[1, 2, 4, 8, 16, 32, 60, 60, ...]` (max observed **60 s**, never above cap); **outage-to-recovery 903 s**; **restore-to-recovery latency 3.0 s**; LIVE events before outage 1 / after recovery 1; no LIVE events during outage; 2 accepted candles; backoff capped check and valid candle after recovery passed. |
| **Malformed frame burst** | **3 malformed frames** sent; `DEGRADED malformed_messages` reached **2.0 s after first bad frame**; **LIVE restored 1.0 s after degraded** on valid frame; accepted candles **1**; malformed counter reset to 0; no candle accepted before valid frame. |
| **Stale and future frames** | 1 stale frame and 1 far-future frame sent; **invalid frames accepted = 0**; `DEGRADED` signaled for stale (`stale_timestamp:SOLUSDT_5m`) and future (`future_timestamp:SOLUSDT_5m`); recovery to accepted fresh candle **1.0 s**. |
| **REST fallback and rate limits** | REST success while WS down -> **`DEGRADED`** (`rest_fallback`), latency recorded **150 ms**; REST failure -> **`STALE`** (`rest_failed`), latency recorded **480 ms**. REST HTTP sequence `429, 503, 200`: **3 requests**, deterministic waits **`[1.0, 2.0] s`**, total wait **3.0 s**, recovered on 200. Persistent 429: **2 requests**, waits `[1.0, 2.0] s`, total wait **3.0 s**, exhausted retries and returned `None` (fail-closed). |
| **Signal gate fail-closed** | Stale market data rejected by `freshness`; gate `passed: false`; **order placed: false**; `HOLD` required. |

Summary from the report: 5 scenarios, 5 passed, `all_passed: true`,
`max_observed_reconnect_backoff_s: 60.0`,
`prolonged_outage_recovery_latency_s: 3.0`,
`rest_fallback_latency_ms: 150`.

### 4.2 Local loopback probe (`local_loopback_websocket_transport`)

- Real `websockets` server and client on `127.0.0.1`; server rejects closes the
  first two connections, then sends a fresh simulated kline.
- **3 attachment attempts** (2 failed before success); **time to first LIVE =
  0.109 s on the initial run and 0.125 s on the final rerun** (local timing
  varies by ~16 ms); 1 LIVE event; handshake before data reported `DEGRADED`
  (not LIVE); returned within 5 s timeout. `production_evidence: false`,
  `real_network_evidence` not claimed.

### 4.3 Test evidence

- New B5 resilience metrics tests: **3 passed**.
- B5 targeted suite (new 3 + contract 28 + WS 14 + data-feed resilience 37):
  **82 tests** (run together with B6's 40 tests: **122 passed in 7.37 s** on
  the final rerun and 8.72 s on the earlier run, Python 3.10.7).
- Full local suite and authoritative remote CI results are recorded in
  `V1_2_0_FINAL_RELEASE_DECISION.md`.

---

## 5. Residual risk and missing production evidence

1. **No real-network soak or fault injection.** The 15-minute outage is
   virtual-clock simulation, not a real network outage. No multi-hour/multi-day
   soak, real disconnect storm, exchange-side outage, or rate-limit-under-load
   drill was performed.
2. **No production latency/recovery distribution or SLA.** Virtual-clock
   latencies (e.g., 3 s restore-to-recovery, 150 ms REST fallback) are harness
   measurements, not observed network percentiles. The 0.109-0.125 s loopback
   number is local loopback transport only, not exchange latency.
3. **No vendor production evidence.** No claim is made about Binance/Yahoo
   uptime, throttling behavior under load, multi-region network behavior, or
   vendor SLA. Loopback uses simulated exchange payloads.
4. **Earlier live probe is connectivity-only and stale for this pass.** The
   2026-12-29 probe (3 passed in 12.60 s) was public read-only connectivity and
   not rerun; the live test remains optional and not a required CI gate.
5. **Operational monitoring / runbook approval absent.** Feed health is
   process-local; `DEGRADED`/`STALE`/`HOLD` behavior is verified, but there is
   no approved production alerting/on-call/SLA sign-off or maintainer acceptance
   of the residual validation gap.
6. **No real-money trading.** The project remains paper-only; no live order
   execution is enabled or claimed.

---

## 6. Exact closure actions

1. **Approve and run a production-like market-data validation plan** (must
   remain read-only/public or paper/testnet; no real orders, no fabricated
   results):
   - define measurable targets (e.g., recovery time after reconnect, stale-data
     detection time, max backoff, REST fallback latency percentiles, rate-limit
     retry success/exhaustion behavior, no false `LIVE` during outage);
   - run a sustained soak (e.g., multi-hour/multi-day) against a monitored
     public endpoint and/or controlled fault-injecting proxy, including real
     disconnects, malformed/stale frames, 429/5xx sequences, prolonged outage
     and recovery, and simultaneous WebSocket/REST fallback;
   - record environment, timestamps, raw metrics/latency percentiles, and
     pass/fail against the predefined targets; repeat if vendor/network
     conditions change.
2. **Operationalize monitoring/alerting:** document feed health states
   (`LIVE`/`DEGRADED`/`STALE`), alert thresholds, expected provider fallback
   behavior (Yahoo delayed fallback is not an execution feed), and escalation
   runbook; assign ownership.
3. **Keep fail-closed controls:** stale/invalid/absent data must continue to
   force `HOLD`/no order; do not relax validation, backoff caps, or health
   gating to make tests pass.
4. **Maintainer decision if production soak is not performed before release:**
   record an explicit, time-bound risk acceptance for the residual market-data
   reliability gap (specifically: mocked/loopback evidence only; no production
   SLA/soak evidence), with compensating controls (paper-only mode, monitoring,
   no real-money execution). This report does not accept that risk on behalf of
   maintainers.
5. **CI:** keep deterministic B5 tests in the required CI gate; keep the live
   connectivity test optional and never represent it as a soak/SLA test.

---

## 7. Status table and verdict

| Item | Status | Evidence |
|:--|:--|:--|
| Fail-safe feed hardening (LIVE only after valid data, socket clear for REST fallback, malformed counting, backoff reset/cap, stale/future rejection, circuit-before-token) | **DELIVERED / RETAINED** | Existing code and 79 tests from `09dd56a`; targeted suite passing |
| Deterministic fault-injection harness + measurable latency/recovery metrics + explicit mocked labels | **DELIVERED** | `market_data_resilience.py`, `scripts/run_market_data_resilience.py`, 3 new tests; 5/5 simulated scenarios + loopback probe passed; 122 targeted tests passed |
| Real-network soak/fault-injection, latency percentiles, vendor SLA/uptime | **NOT PERFORMED / NOT CLAIMED** | Only virtual-clock mocks + local loopback (simulated payloads); earlier connectivity-only probe not rerun |
| Production monitoring/SLA sign-off or maintainer risk acceptance | **OPEN** | No approved production soak plan/acceptance recorded |
| Release readiness | **NOT READY FOR RELEASE** | B5 residual risk open |

**B5 final verdict:** **PARTIALLY RESOLVED - OPEN RESIDUAL RISK.** The project
has substantially stronger deterministic and measurable resilience coverage and
preserves fail-closed paper-only behavior, but production feed reliability
cannot be claimed from mocked/virtual-clock or local loopback evidence. Release
remains **NOT READY FOR RELEASE** until the closure actions in section 6 are
completed or explicitly accepted by maintainers.
