# Architecture Integration Report â€” v1.2.0

> **Status updated (2026-12-27):** This is the 2026-12-19 snapshot. Hardening commits `40df9f2`, `19e7570`, `b20d209` were pushed to `origin/v1.2.0-deps-ci-hardening`; draft PR #21 is open against `main` (`main` remains `3858115`); remote CI run `52031925650` completed **success** across all 11 jobs including Docker compose smoke. Release verdict remains **NOT READY FOR RELEASE**; see `V1_2_0_RELEASE_BLOCKER_REPORT.md` and `UPDATED_REMAINING_ISSUES.md`.

**Date:** 2026-12-19
**Branch:** `v1.2.0-engineering` (base `3858115`; code commits `ec6c4a1..87a7829`,
committed locally; not pushed/released)
**Scope:** ARCH-1 (live council v2 integration), DATA-1/DATA-2 integration in
runtime paths, and the interface contracts between data, council, gate, risk
and execution.

---

## 1. ARCH-1 â€” 15-agent council is the default live path

### Implementation

- `SignalGenerator` defaults `council_v2_enabled` to `True`
  (`signal_generator.py`). When enabled, it constructs a `CouncilOrchestrator`
  with the 15 agents and a `MetaLabeler`, and routes live signal generation
  through `_generate_signal_v2`.
- `_generate_signal_v2` computes multi-timeframe directions, builds the
  gate's market-data snapshot from the actual feature observation timestamp
  (not just wall-clock time), obtains the meta-labeler probability, and calls
  the council/gate.
- If the orchestrator is unavailable or initialisation failed, the path
  **fails closed** and returns a `HOLD` signal with confidence `0.0` and a
  `rejected_reason` in metadata. It never falls back to a BUY/SELL.
- The legacy 6-agent path is reachable only through the explicit
  `council_v2_enabled=false` opt-out, which logs a warning that the legacy
  path is running without the integrity gate.

### Meta-labeler contract

- `CouncilOrchestrator.evaluate` accepts an explicit per-call
  `meta_prob` (thread-safe for concurrent symbols/timeframes), with a sentinel
  distinguishing "not supplied" from explicit `None`.
- `SignalGenerator._predict_meta_probability` returns `None` unless the
  prediction reports `calibrated=True` and `model_version > 0`, with a finite
  probability. Uncalibrated, version-0 or missing models therefore reach the
  gate as no probability and are rejected (`meta_labeler`). Default trained
  state is not assumed.
- `CouncilOrchestrator` uses thread-local symbol/timeframe context, a lock
  around shared gate counters, and exposes per-agent attribution
  (`agent_signals`), cumulative `gate_stats`, `meta_prob` and `regime` on the
  returned `CouncilSignal`.

### Bug fixed during integration/typing review

`SignalIntegrityGate.validate`'s missing-required-attribute branch constructed
`SignalValidation` with non-existent fields (`results`, `reason`,
`timestamp`), which would have raised `TypeError` instead of rejecting. It now
returns `check_results=[CheckResult("null_attribute", False, reason)]` with
`rejected_by="null_attribute"`. Regression test added.

### Evidence

- `tests/unit/test_live_council_v2_integration.py` â€” default v2 path, fail
  closed on unavailable/uncalibrated meta-labeler, gate rejection, legacy
  opt-out, stale/gapped data rejection.
- `tests/unit/test_signal_integrity_gate.py`,
  `tests/test_meta_labeler_features.py`,
  `tests/unit/test_security_hardening.py` â€” combined run: **53 passed**.
- Full suite: **870 passed, 8 warnings in 382.43 s (0:06:22)**.

### Limits

- Tests use deterministic synthetic features with mocked data loading; no live
  exchange connectivity was exercised.
- The default `MetaLabeler` has no trained/calibrated production model in the
  repository, so the default live path intentionally returns `HOLD` until a
  calibrated model exists. This is a safety property, not a claim that live
  signals are ready.

---

## 2. DATA-1 / DATA-2 runtime integration

- `main.py` starts `DataCollector.start_ws_streamer` for crypto symbols in
  collection and trading runtime paths when `enable_ws_streamer` is true
  (default). Failures are non-fatal and REST polling continues.
- The monitor loop skips REST refresh for a symbol only when all configured
  timeframes have fresh WS data; otherwise it polls REST.
- `DataCollector.start_ws_streamer` wires `on_candle` and `on_status` into
  `BinanceWSStreamer`, persists a rolling `ws_live_{symbol}_{tf}.csv`
  (deduped by timestamp, last 500 rows), and returns a boolean so callers can
  log/continue with REST.
- `ws_streamer.is_connected` is updated through stream status; `_report_feed_health`
  updates `binance_ws` to `LIVE` only for a WS `LIVE`/candle event, and to
  `DEGRADED`/`STALE` for fallback/failure paths.

### Evidence

`tests/unit/test_data_feed_resilience.py` plus related feed tests; full suite
**870 passed, 8 warnings in 382.43 s (0:06:22)**.

---

## 3. Cross-cutting contracts

- Risk gate (`RiskManager.can_open_position`) fails closed on invalid state or
  breaker errors and is called only after signal/gate decisions; opposite-side
  close approvals are not blocked by the new concentration/circuit-breaker
  checks (RISK-2 clamp preserved in `PaperTradingEngine`).
- `main.py` no longer fabricates an approved mock `RiskCheck` when
  `RiskManager` is unavailable; it logs an error and refuses to execute.
- Dashboard/API auth wiring: REST requests add bearer token from URL/local
  storage when configured; Socket.IO connects with `{token}` auth when present;
  local same-origin loopback dashboard mode remains tokenless only when
  `FINAPI_TOKEN` is unset.
- Monitoring batched writes keep the existing `DatabaseWriterQueue` public
  `enqueue` contract and add `enqueue_many` / `DatabaseManager.insert_metrics`.

## 4. Open integration items

- Remote CI has not executed the updated workflow.
- Live feed/network integration, local Docker, and local PostgreSQL/TimescaleDB
  runtime verification are outstanding; see
  [`REMAINING_ISSUES.md`](REMAINING_ISSUES.md).
