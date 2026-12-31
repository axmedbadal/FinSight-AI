"""Deterministic market-data fault-injection and recovery metrics (B5).

This module is a research/diagnostic harness only. It does not place orders,
change trading logic, or feed the production signal path. It drives the real
``BinanceWSStreamer`` and ``DataCollector`` code with:

* a virtual clock and simulated WebSocket transport (``simulated_mock_transport``)
  to exercise prolonged outages, malformed frames, stale/future frames, REST
  fallback and rate-limit retries deterministically; and
* an optional local loopback WebSocket server probe
  (``local_loopback_websocket_transport``) that exercises the real websockets
  transport stack against a simulated exchange endpoint on 127.0.0.1.

Neither mode is production exchange evidence, a soak test, or proof of vendor
SLA/latency. Every result carries an explicit evidence-mode label and
``production_evidence: false``.
"""

from __future__ import annotations

import asyncio
import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import ws_streamer
import data_collector as data_collector_module
import feed_health
from data_collector import DataCollector
from feed_health import FeedHealthManager
from signal_integrity_gate import SignalIntegrityGate
from ws_streamer import BinanceWSStreamer

SIMULATED_EVIDENCE_MODE = "simulated_mock_transport"
LOOPBACK_EVIDENCE_MODE = "local_loopback_websocket_transport"
PRODUCTION_EVIDENCE = False

_BASE_EPOCH = 1_800_000_000.0


class VirtualClock:
    """Monotonic simulated wall clock with an explicit sleep log."""

    def __init__(self, start: float = _BASE_EPOCH) -> None:
        self.now = float(start)
        self.sleeps: list[float] = []

    def time(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += float(seconds)

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(float(seconds))
        self.now += float(seconds)


class _TimeProxy:
    def __init__(self, clock: VirtualClock) -> None:
        self._clock = clock

    def time(self) -> float:
        return self._clock.time()

    def monotonic(self) -> float:
        return self._clock.time()


class _AsyncIOProxy:
    """Expose real asyncio attributes while routing sleep to the virtual clock."""

    def __init__(self, clock: VirtualClock, real: Any) -> None:
        self._clock = clock
        self._real = real

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)

    async def sleep(self, delay: float) -> None:
        await self._clock.sleep(delay)


class _RandomProxy:
    def uniform(self, a: float, b: float) -> float:
        # Deterministic jitter-free retry waits for reproducible metrics.
        return float(a)


class _FakeWS:
    def __init__(self, frames: Any) -> None:
        self._frames = frames

    async def __aenter__(self) -> _FakeWS:
        return self

    async def __aexit__(self, *exc: Any) -> bool:
        return False

    def __aiter__(self) -> Any:
        return self._frames


def _kline_payload_from_ms(open_ms: int, *, symbol: str = "SOLUSDT", timeframe: str = "5m") -> dict:
    return {
        "data": {
            "e": "kline",
            "E": open_ms,
            "s": symbol,
            "k": {
                "t": open_ms,
                "T": open_ms + 300_000,
                "s": symbol,
                "i": timeframe,
                "o": "100.0",
                "h": "101.0",
                "l": "99.0",
                "c": "100.5",
                "v": "12.5",
                "x": False,
            },
        }
    }


class _ProxyContext:
    """Temporarily route ws_streamer latency/time to a virtual clock."""

    def __init__(self, clock: VirtualClock) -> None:
        self._clock = clock
        self._saved: dict[str, Any] = {}

    def __enter__(self) -> None:
        self._saved = {
            "time": ws_streamer.time,
            "asyncio": ws_streamer.asyncio,
        }
        ws_streamer.time = _TimeProxy(self._clock)
        ws_streamer.asyncio = _AsyncIOProxy(self._clock, self._saved["asyncio"])

    def __exit__(self, *exc: Any) -> None:
        ws_streamer.time = self._saved["time"]
        ws_streamer.asyncio = self._saved["asyncio"]


async def run_prolonged_outage_scenario(
    *,
    outage_seconds: float = 900.0,
    initial_live_seconds: float = 10.0,
    reconnect_delay: float = 1.0,
    max_reconnect_delay: float = 60.0,
) -> dict[str, Any]:
    """Drop a LIVE WS feed for 15 virtual minutes and measure recovery."""
    clock = VirtualClock()
    start = clock.now
    drop_at = start + initial_live_seconds
    restored_at = drop_at + outage_seconds
    statuses: list[dict[str, Any]] = []
    attempts: list[float] = []
    accepted: list[float] = []
    state = {"initial_done": False, "recovery_done": False}

    def on_status(status: str, detail: str) -> None:
        statuses.append({"t": clock.now - start, "status": status, "detail": detail})

    def on_candle(candle: dict) -> None:
        accepted.append(clock.now - start)

    def fake_connect(url: str, **kwargs: Any) -> Any:
        attempts.append(clock.now - start)
        if not state["initial_done"]:
            state["initial_done"] = True

            async def initial_frames() -> Any:
                open_ms = int((clock.now - 1.0) * 1000)
                yield json.dumps(_kline_payload_from_ms(open_ms))
                # Simulate an abrupt transport drop after a healthy session.
                clock.now = drop_at
                raise ConnectionError("simulated transport drop")

            return _FakeWS(initial_frames())

        if clock.now < restored_at:
            raise ConnectionError("simulated prolonged network outage")
        state["recovery_done"] = True

        async def recovery_frames() -> Any:
            open_ms = int((clock.now - 1.0) * 1000)
            yield json.dumps(_kline_payload_from_ms(open_ms))
            streamer._running = False

        return _FakeWS(recovery_frames())

    streamer = BinanceWSStreamer(
        symbols=["SOLUSDT"],
        timeframes=["5m"],
        reconnect_delay=reconnect_delay,
        max_reconnect_delay=max_reconnect_delay,
        on_candle=on_candle,
        on_status=on_status,
    )

    with _ProxyContext(clock):
        original_connect = ws_streamer.websockets.connect
        ws_streamer.websockets.connect = fake_connect
        try:
            streamer._running = True
            await streamer._run()
        finally:
            ws_streamer.websockets.connect = original_connect

    drop_offset = drop_at - start
    restored_offset = restored_at - start
    live_events = [e for e in statuses if e["status"] == "LIVE"]
    live_before_drop = any(e["t"] < drop_offset for e in live_events)
    live_during_outage = [
        e for e in live_events if drop_offset <= e["t"] < restored_offset
    ]
    recovery_lives = [e for e in live_events if e["t"] >= restored_offset]
    first_live_after_restore = recovery_lives[0]["t"] if recovery_lives else None
    recovery_latency = (
        float(first_live_after_restore - restored_offset)
        if first_live_after_restore is not None
        else None
    )
    failed_attempts = [
        t for t in attempts if drop_offset < t < restored_offset
    ]
    recovered_candle = streamer.get_candle("SOLUSDT", "5m") is not None
    max_sleep = max(clock.sleeps) if clock.sleeps else 0.0
    capped = any(abs(s - max_reconnect_delay) < 1e-9 for s in clock.sleeps)

    checks = {
        "live_before_drop": live_before_drop,
        "degraded_on_drop": any(
            e["status"] == "DEGRADED"
            and "error:ConnectionError" in e["detail"]
            and abs(e["t"] - drop_offset) < 1e-6
            for e in statuses
        ),
        "no_live_during_outage": len(live_during_outage) == 0,
        "recovered_after_restore": first_live_after_restore is not None,
        "recovery_within_max_backoff": (
            recovery_latency is not None
            and -1e-9 <= recovery_latency <= max_reconnect_delay + 1e-9
        ),
        "backoff_capped": capped,
        "sleeps_never_exceed_cap": all(s <= max_reconnect_delay for s in clock.sleeps),
        "valid_candle_after_recovery": recovered_candle,
    }
    return {
        "evidence_mode": SIMULATED_EVIDENCE_MODE,
        "production_evidence": PRODUCTION_EVIDENCE,
        "outage_duration_configured_s": float(outage_seconds),
        "reconnect_delay_s": float(reconnect_delay),
        "max_reconnect_delay_s": float(max_reconnect_delay),
        "connect_attempts_total": len(attempts),
        "failed_connect_attempts_during_outage": len(failed_attempts),
        "sleep_backoff_sequence_s": list(clock.sleeps),
        "max_observed_backoff_s": float(max_sleep),
        "outage_to_recovery_s": (
            float(first_live_after_restore - drop_offset)
            if first_live_after_restore is not None
            else None
        ),
        "restore_to_recovery_latency_s": recovery_latency,
        "live_events_before_outage": sum(1 for e in live_events if e["t"] < drop_offset),
        "live_events_after_recovery": len(recovery_lives),
        "accepted_candles": len(accepted),
        "status_timeline": statuses,
        "checks": checks,
        "passed": all(checks.values()),
    }


async def run_malformed_frame_scenario() -> dict[str, Any]:
    """Send three malformed frames, then a valid frame, on virtual time."""
    clock = VirtualClock()
    start = clock.now
    statuses: list[dict[str, Any]] = []
    accepted: list[float] = []

    def on_status(status: str, detail: str) -> None:
        statuses.append({"t": clock.now - start, "status": status, "detail": detail})

    def on_candle(candle: dict) -> None:
        accepted.append(clock.now - start)

    async def frames() -> Any:
        yield "not-json"
        clock.advance(1.0)
        yield json.dumps({"data": {"k": {"broken": True}}})
        clock.advance(1.0)
        yield "{still-not-json"
        clock.advance(1.0)
        yield json.dumps(_kline_payload_from_ms(int((clock.now - 1.0) * 1000)))
        streamer._running = False

    streamer = BinanceWSStreamer(
        symbols=["SOLUSDT"],
        timeframes=["5m"],
        on_candle=on_candle,
        on_status=on_status,
    )

    with _ProxyContext(clock):
        original_connect = ws_streamer.websockets.connect
        ws_streamer.websockets.connect = lambda url, **kw: _FakeWS(frames())
        try:
            streamer._running = True
            await streamer._connect_and_listen()
        finally:
            ws_streamer.websockets.connect = original_connect

    degraded = next(
        (e for e in statuses if e["status"] == "DEGRADED" and e["detail"] == "malformed_messages"),
        None,
    )
    live = next((e for e in statuses if e["status"] == "LIVE"), None)
    checks = {
        "degraded_after_malformed_burst": degraded is not None,
        "no_candle_before_valid_frame": (
            degraded is not None and len(accepted) == 1 and live is not None and live["t"] > degraded["t"]
        ),
        "live_restored_after_valid_frame": live is not None,
        "malformed_counter_reset": streamer._malformed_messages == 0,
        "accepted_one_valid_candle": len(accepted) == 1,
    }
    return {
        "evidence_mode": SIMULATED_EVIDENCE_MODE,
        "production_evidence": PRODUCTION_EVIDENCE,
        "malformed_frames_sent": 3,
        "time_to_degraded_after_first_bad_frame_s": (
            float(degraded["t"]) if degraded is not None else None
        ),
        "time_to_live_after_degraded_s": (
            float(live["t"] - degraded["t"])
            if live is not None and degraded is not None
            else None
        ),
        "accepted_candles": len(accepted),
        "status_timeline": statuses,
        "checks": checks,
        "passed": all(checks.values()),
    }


def run_stale_and_future_frame_scenario() -> dict[str, Any]:
    """Reject stale and far-future frames, then accept a fresh frame."""
    clock = VirtualClock()
    start = clock.now

    with _ProxyContext(clock):
        statuses: list[dict[str, Any]] = []
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"],
            timeframes=["5m"],
            on_status=lambda s, d: statuses.append(
                {"t": clock.now - start, "status": s, "detail": d}
            ),
        )
        stale_ms = int((clock.now - 3600.0) * 1000)
        future_ms = int((clock.now + 600.0) * 1000)
        streamer._handle_message(_kline_payload_from_ms(stale_ms))
        stale_rejected = streamer.get_candle("SOLUSDT", "5m") is None
        clock.advance(1.0)
        streamer._handle_message(_kline_payload_from_ms(future_ms))
        future_rejected = streamer.get_candle("SOLUSDT", "5m") is None
        clock.advance(1.0)
        streamer._handle_message(_kline_payload_from_ms(int((clock.now - 1.0) * 1000)))
        accepted_after = streamer.get_candle("SOLUSDT", "5m") is not None

    checks = {
        "stale_rejected": stale_rejected
        and any(e["detail"] == "stale_timestamp:SOLUSDT_5m" for e in statuses),
        "future_rejected": future_rejected
        and any(e["detail"] == "future_timestamp:SOLUSDT_5m" for e in statuses),
        "fresh_candle_accepted_after_invalid_frames": accepted_after,
        "degraded_signaled_for_invalid_frames": any(
            e["status"] == "DEGRADED" for e in statuses
        ),
    }
    return {
        "evidence_mode": SIMULATED_EVIDENCE_MODE,
        "production_evidence": PRODUCTION_EVIDENCE,
        "stale_frames_sent": 1,
        "future_frames_sent": 1,
        "invalid_frames_accepted": 0 if stale_rejected and future_rejected else 1,
        "recovery_to_valid_candle_s": 1.0,
        "status_timeline": statuses,
        "checks": checks,
        "passed": all(checks.values()),
    }


class _FakeResponse:
    def __init__(self, status: int, payload: dict[str, Any] | None = None) -> None:
        self.status = status
        self._payload = payload if payload is not None else {}

    async def json(self) -> dict[str, Any]:
        return self._payload


class _FakeRequestCM:
    def __init__(self, response: _FakeResponse) -> None:
        self._response = response

    async def __aenter__(self) -> _FakeResponse:
        return self._response

    async def __aexit__(self, *exc: Any) -> bool:
        return False


class _ScriptedSession:
    def __init__(self, statuses: list[int]) -> None:
        self._statuses = statuses
        self.get_calls = 0
        self.closed = False

    def get(self, *_args: Any, **_kwargs: Any) -> _FakeRequestCM:
        idx = min(self.get_calls, len(self._statuses) - 1)
        self.get_calls += 1
        return _FakeRequestCM(_FakeResponse(self._statuses[idx], {"ok": idx}))

    async def __aenter__(self) -> _ScriptedSession:
        return self

    async def __aexit__(self, *exc: Any) -> bool:
        return False


async def run_rest_fallback_and_rate_limit_scenario() -> dict[str, Any]:
    """Measure REST fallback status/latency and deterministic retry timing."""
    clock = VirtualClock()
    health = FeedHealthManager()
    original_get_health = feed_health.get_feed_health
    feed_health.get_feed_health = lambda: health
    try:
        with tempfile.TemporaryDirectory() as tmp:
            collector = DataCollector(
                data_dir=tmp, enable_yahoo_finance=False
            )
            streamer = BinanceWSStreamer(symbols=["SOLUSDT"], timeframes=["5m"])
            streamer._running = True
            streamer._ws = None
            collector._ws_streamer = streamer

            collector._report_rest_outcome(True, 0.150, "SOLUSDT", "5m")
            fallback_status = health.get_feed_status("binance_ws")
            fallback_active = collector.ws_rest_fallback_active
            collector._report_rest_outcome(False, 0.480, "SOLUSDT", "5m")
            failure_status = health.get_feed_status("binance_ws")
            failure_active = collector.ws_rest_fallback_active

            saved_asyncio = data_collector_module.asyncio
            saved_random = data_collector_module.random
            saved_time = data_collector_module.time
            data_collector_module.asyncio = _AsyncIOProxy(clock, asyncio)
            data_collector_module.random = _RandomProxy()
            data_collector_module.time = _TimeProxy(clock)
            try:
                session = _ScriptedSession([429, 503, 200])
                collector.session = session
                start = clock.now
                recovered = await collector.make_request(
                    "https://api.binance.com/api/v3/klines", retry_count=3
                )
                rate_limit_elapsed = clock.now - start
                rate_limit_requests = session.get_calls
                waits_after_429_503 = list(clock.sleeps)

                clock.sleeps.clear()
                persistent = _ScriptedSession([429, 429])
                collector.session = persistent
                start = clock.now
                exhausted = await collector.make_request(
                    "https://api.binance.com/api/v3/klines", retry_count=2
                )
                persistent_elapsed = clock.now - start
                persistent_requests = persistent.get_calls
                persistent_waits = list(clock.sleeps)
            finally:
                data_collector_module.asyncio = saved_asyncio
                data_collector_module.random = saved_random
                data_collector_module.time = saved_time
    finally:
        feed_health.get_feed_health = original_get_health

    checks = {
        "rest_fallback_reports_degraded": (
            fallback_status["status"] == "DEGRADED"
            and fallback_status["last_message"].startswith("rest_fallback:")
            and fallback_active is True
        ),
        "rest_fallback_latency_ms_recorded": fallback_status["latency_ms"] == 150,
        "rest_failure_reports_stale": (
            failure_status["status"] == "STALE"
            and failure_status["last_message"].startswith("rest_failed:")
            and failure_active is True
        ),
        "rest_failure_latency_ms_recorded": failure_status["latency_ms"] == 480,
        "retry_after_429_and_503_recovers": recovered == {"ok": 2}
        and rate_limit_requests == 3,
        "retry_waits_match_deterministic_backoff": waits_after_429_503 == [1.0, 2.0],
        "persistent_429_exhausts_retries": exhausted is None
        and persistent_requests == 2,
        "persistent_backoff_measured": persistent_waits == [1.0, 2.0],
    }
    return {
        "evidence_mode": SIMULATED_EVIDENCE_MODE,
        "production_evidence": PRODUCTION_EVIDENCE,
        "rest_fallback_status": fallback_status["status"],
        "rest_fallback_latency_ms": int(fallback_status["latency_ms"]),
        "rest_failure_status": failure_status["status"],
        "rest_failure_latency_ms": int(failure_status["latency_ms"]),
        "rate_limit_retry_sequence_http": [429, 503],
        "rate_limit_recovered_http_status": 200,
        "rate_limit_requests": rate_limit_requests,
        "rate_limit_waits_s": waits_after_429_503,
        "rate_limit_total_wait_s": float(rate_limit_elapsed),
        "persistent_429_requests": persistent_requests,
        "persistent_429_waits_s": persistent_waits,
        "persistent_429_total_wait_s": float(persistent_elapsed),
        "persistent_429_result": "exhausted_returns_none" if exhausted is None else "unexpected",
        "checks": checks,
        "passed": all(checks.values()),
    }


def run_signal_gate_fail_closed_scenario() -> dict[str, Any]:
    """Confirm stale market data is rejected by the signal integrity gate."""
    gate = SignalIntegrityGate()
    signal = type(
        "Signal",
        (),
        {
            "volume": 100.0,
            "avg_volume": 40.0,
            "entry_price": 1000.0,
            "stop_loss_pct": 0.06,
            "timeframe": "15m",
            "tf_directions": {"15m": "up", "1h": "up", "4h": "up"},
            "agent_type": "TrendAgent",
            "confidence": 0.80,
            "confirmations": {
                "technical": {"confirmed": True},
                "onchain": {"confirmed": True},
            },
        },
    )()
    stale_md = type(
        "MarketData",
        (),
        {
            "timestamp": datetime.now(timezone.utc) - timedelta(hours=1),
            "atr": 50.0,
            "price": 1000.0,
        },
    )()
    result = gate.validate(signal, stale_md, "TRENDING_UP", meta_labeler_prob=0.9)
    checks = {
        "stale_market_data_rejected": result.passed is False,
        "rejection_reason_freshness": result.rejected_by == "freshness",
        "hold_required": result.passed is False,
    }
    return {
        "evidence_mode": SIMULATED_EVIDENCE_MODE,
        "production_evidence": PRODUCTION_EVIDENCE,
        "signal_gate_passed": bool(result.passed),
        "rejected_by": result.rejected_by,
        "order_placed": False,
        "checks": checks,
        "passed": all(checks.values()),
    }


async def run_loopback_ws_recovery_probe(
    *,
    reconnect_delay: float = 0.02,
    max_reconnect_delay: float = 0.2,
    timeout_s: float = 5.0,
) -> dict[str, Any]:
    """Exercise the real websockets stack against a local loopback endpoint.

    The server rejects (closes without data) the first two connections, then
    sends a fresh simulated kline. This is local loopback transport evidence
    with simulated exchange payloads, not exchange/production evidence.
    """
    import time as wall_time

    import websockets

    attempts: list[float] = []
    statuses: list[dict[str, Any]] = []
    started = wall_time.monotonic()
    ready = asyncio.Event()

    async def handler(ws: Any, *_args: Any) -> None:
        attempts.append(wall_time.monotonic() - started)
        if len(attempts) <= 2:
            await ws.close()
            return
        now_ms = int(wall_time.time() * 1000) - 500
        await ws.send(json.dumps(_kline_payload_from_ms(now_ms)))
        # Let the client process the frame and emit LIVE before closing.
        await asyncio.sleep(0.05)
        if sum(1 for s in statuses if s["status"] == "LIVE") >= 1:
            ready.set()
        await ws.close()

    server = await websockets.serve(handler, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    old_base = ws_streamer.BINANCE_WS_BASE
    ws_streamer.BINANCE_WS_BASE = f"ws://127.0.0.1:{port}"
    streamer = BinanceWSStreamer(
        symbols=["SOLUSDT"],
        timeframes=["5m"],
        reconnect_delay=reconnect_delay,
        max_reconnect_delay=max_reconnect_delay,
        on_status=lambda s, d: statuses.append(
            {"t": wall_time.monotonic() - started, "status": s, "detail": d}
        ),
    )
    try:
        await streamer.start()
        try:
            await asyncio.wait_for(ready.wait(), timeout=timeout_s)
        finally:
            await streamer.stop()
    finally:
        ws_streamer.BINANCE_WS_BASE = old_base
        server.close()
        await server.wait_closed()

    live_events = [s for s in statuses if s["status"] == "LIVE"]
    first_live_t = live_events[0]["t"] if live_events else None
    checks = {
        "reconnected_after_failed_attachments": len(attempts) >= 3,
        "live_after_validation": first_live_t is not None,
        "handshake_not_reported_live": any(
            s["status"] == "DEGRADED" and "connected_awaiting_data" in s["detail"]
            for s in statuses
        ),
        "returned_within_timeout": first_live_t is not None and first_live_t < timeout_s,
    }
    return {
        "evidence_mode": LOOPBACK_EVIDENCE_MODE,
        "production_evidence": PRODUCTION_EVIDENCE,
        "transport": "websockets_server_and_client_on_127.0.0.1",
        "exchange_messages": "simulated_kline_payloads",
        "attachment_attempts": len(attempts),
        "failed_attachments_before_success": max(0, min(2, len(attempts) - 1)),
        "time_to_first_live_s": float(first_live_t) if first_live_t is not None else None,
        "attempt_times_s": attempts,
        "live_events": len(live_events),
        "status_timeline": statuses,
        "checks": checks,
        "passed": all(checks.values()),
    }


def run_all_scenarios() -> dict[str, Any]:
    """Run every deterministic scenario and return a JSON-serialisable report."""
    scenarios = {
        "prolonged_ws_outage": asyncio.run(run_prolonged_outage_scenario()),
        "malformed_frame_burst": asyncio.run(run_malformed_frame_scenario()),
        "stale_and_future_frames": run_stale_and_future_frame_scenario(),
        "rest_fallback_and_rate_limit": asyncio.run(
            run_rest_fallback_and_rate_limit_scenario()
        ),
        "signal_gate_fail_closed": run_signal_gate_fail_closed_scenario(),
    }
    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "evidence_mode": SIMULATED_EVIDENCE_MODE,
        "production_evidence": PRODUCTION_EVIDENCE,
        "real_network_evidence": False,
        "disclaimer": (
            "Mocked/virtual-clock deterministic fault injection against project "
            "feed code. Not production exchange evidence, not a soak test, and "
            "not proof of SLA/latency."
        ),
        "scenarios": scenarios,
        "summary": {
            "scenario_count": len(scenarios),
            "passed_scenarios": sum(1 for s in scenarios.values() if s["passed"]),
            "all_passed": all(s["passed"] for s in scenarios.values()),
            "max_observed_reconnect_backoff_s": scenarios["prolonged_ws_outage"][
                "max_observed_backoff_s"
            ],
            "prolonged_outage_recovery_latency_s": scenarios["prolonged_ws_outage"][
                "restore_to_recovery_latency_s"
            ],
            "rest_fallback_latency_ms": scenarios["rest_fallback_and_rate_limit"][
                "rest_fallback_latency_ms"
            ],
        },
    }


def write_report(path: str | Path, report: dict[str, Any]) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return out
