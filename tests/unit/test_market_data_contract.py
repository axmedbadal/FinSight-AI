"""B5 market-data contract tests: WS parsing, timing, fallback and rate limits.

All network I/O is mocked here. The optional live connectivity check lives in
``tests/integration/test_live_market_data_connectivity.py`` and only runs when
explicitly enabled.
"""

from __future__ import annotations

import asyncio
import json
import math
import time
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

import ws_streamer
from data_collector import DataCollector
from feed_health import FeedHealthManager
from signal_integrity_gate import SignalIntegrityGate
from ws_streamer import (
    BinanceWSStreamer,
    build_multi_stream_url,
    build_stream_name,
    ohlcv_from_kline,
)


def _kline_payload(
    *,
    symbol: str = "SOLUSDT",
    timeframe: str = "5m",
    open_ms: int | None = None,
    close: str = "100.5",
    is_final: bool = False,
    high: str = "101.0",
    low: str = "99.0",
    volume: str = "12.5",
) -> dict:
    if open_ms is None:
        open_ms = int(time.time() * 1000) - 1000
    return {
        "data": {
            "e": "kline",
            "E": open_ms,
            "s": symbol,
            "k": {
                "t": open_ms,
                "T": open_ms + 300000,
                "s": symbol,
                "i": timeframe,
                "o": "100.0",
                "h": high,
                "l": low,
                "c": close,
                "v": volume,
                "x": is_final,
            },
        }
    }


@pytest.mark.unit
class TestWsParsingAndValidation:
    @pytest.mark.parametrize(
        "payload",
        [
            None,
            {},
            {"k": {}},
            {"k": {"t": "bad", "o": "1", "h": "1", "l": "1", "c": "1", "v": "1", "s": "SOLUSDT", "i": "5m", "x": False}},
            {"k": {"t": 1, "o": "-1", "h": "1", "l": "1", "c": "1", "v": "1", "s": "SOLUSDT", "i": "5m", "x": False}},
            {"k": {"t": 1, "o": "1", "h": "1", "l": "1", "c": "0", "v": "1", "s": "SOLUSDT", "i": "5m", "x": False}},
            {"k": {"t": 1, "o": "1", "h": "1", "l": "1", "c": "nan", "v": "1", "s": "SOLUSDT", "i": "5m", "x": False}},
            {"k": {"t": 1, "o": "1", "h": "1", "l": "2", "c": "1", "v": "1", "s": "SOLUSDT", "i": "5m", "x": False}},
            {"k": {"t": 1, "o": "1", "h": "1", "l": "1", "c": "1", "v": "-1", "s": "SOLUSDT", "i": "5m", "x": False}},
            {"k": {"t": 1, "o": "1", "h": "1", "l": "1", "c": "1", "v": "inf", "s": "SOLUSDT", "i": "5m", "x": False}},
        ],
    )
    def test_malformed_klines_rejected(self, payload) -> None:
        assert ohlcv_from_kline(payload) is None

    def test_valid_kline_parses_timestamp_and_values(self) -> None:
        open_ms = 1_700_000_000_000
        candle = ohlcv_from_kline(_kline_payload(open_ms=open_ms)["data"])
        assert candle is not None
        assert candle["timestamp"] == datetime.fromtimestamp(open_ms / 1000, tz=timezone.utc)
        assert candle["open"] == 100.0
        assert candle["close"] == 100.5
        assert candle["volume"] == 12.5
        assert candle["is_final"] is False

    def test_consecutive_malformed_messages_mark_degraded(self) -> None:
        statuses: list[tuple[str, str]] = []
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"],
            timeframes=["5m"],
            on_status=lambda status, detail: statuses.append((status, detail)),
        )
        for _ in range(ws_streamer.MALFORMED_DEGRADED_THRESHOLD):
            streamer._handle_message({"data": {"k": {"broken": True}}})
        assert ("DEGRADED", "malformed_messages") in statuses
        assert streamer.get_candle("SOLUSDT", "5m") is None

        # A valid frame resets the counter.
        streamer._handle_message(_kline_payload())
        assert streamer._malformed_messages == 0
        assert streamer.get_candle("SOLUSDT", "5m") is not None

    def test_stale_kline_timestamp_rejected_and_marks_degraded(self) -> None:
        statuses: list[tuple[str, str]] = []
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"],
            timeframes=["5m"],
            on_status=lambda status, detail: statuses.append((status, detail)),
        )
        old_ms = int((time.time() - 3600) * 1000)
        streamer._handle_message(_kline_payload(open_ms=old_ms))
        assert ("DEGRADED", "stale_timestamp:SOLUSDT_5m") in statuses
        assert streamer.get_candle("SOLUSDT", "5m") is None

    def test_future_kline_timestamp_rejected_and_marks_degraded(self) -> None:
        statuses: list[tuple[str, str]] = []
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"],
            timeframes=["5m"],
            on_status=lambda status, detail: statuses.append((status, detail)),
        )
        future_ms = int((time.time() + 600) * 1000)
        streamer._handle_message(_kline_payload(open_ms=future_ms))
        assert ("DEGRADED", "future_timestamp:SOLUSDT_5m") in statuses
        assert streamer.get_candle("SOLUSDT", "5m") is None

    def test_in_progress_candle_within_interval_is_accepted(self) -> None:
        statuses: list[tuple[str, str]] = []
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"],
            timeframes=["4h"],
            on_status=lambda status, detail: statuses.append((status, detail)),
        )
        # A 4h candle opened nearly 4 hours ago is still valid.
        open_ms = int((time.time() - 4 * 3600 + 10) * 1000)
        streamer._handle_message(_kline_payload(open_ms=open_ms, timeframe="4h"))
        # The validated candle is accepted and promotes the feed to LIVE; no
        # stale/future rejection status is emitted.
        assert statuses == [("LIVE", "streams=1")]
        assert streamer.get_candle("SOLUSDT", "4h") is not None


@pytest.mark.unit
class TestWsSubscriptionsAndConnection:
    def _fake_ws(self, frames: list[str]):
        class FakeWS:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *exc):
                return False

            def __aiter__(self):
                self._iter = iter(frames)
                return self

            async def __anext__(self):
                try:
                    return next(self._iter)
                except StopIteration:
                    raise StopAsyncIteration

        return FakeWS()

    @pytest.mark.asyncio
    async def test_connection_url_contains_all_subscriptions(self, monkeypatch) -> None:
        captured: dict = {}
        frames = [
            json.dumps(_kline_payload(symbol="BTCUSDT", timeframe="5m")),
            json.dumps(_kline_payload(symbol="SOLUSDT", timeframe="1h")),
            "not-json",
            json.dumps({"data": {"k": {}}}),
        ]

        def fake_connect(url, **kwargs):
            captured["url"] = url
            captured["kwargs"] = kwargs
            return self._fake_ws(frames)

        monkeypatch.setattr(ws_streamer.websockets, "connect", fake_connect)
        statuses: list[tuple[str, str]] = []
        streamer = BinanceWSStreamer(
            symbols=["BTCUSDT", "SOLUSDT"],
            timeframes=["5m", "1h"],
            on_status=lambda s, d: statuses.append((s, d)),
        )
        streamer._running = True

        await streamer._connect_and_listen()

        expected_streams = [
            build_stream_name(sym, tf)
            for sym in ["BTCUSDT", "SOLUSDT"]
            for tf in ["5m", "1h"]
        ]
        assert captured["url"] == build_multi_stream_url(expected_streams)
        assert captured["url"].count("@kline_") == 4
        assert captured["kwargs"]["ping_interval"] == 20
        assert captured["kwargs"]["ping_timeout"] == 10
        # A handshake alone must not be reported as LIVE; LIVE requires fresh,
        # validated market data.
        assert statuses[0] == ("DEGRADED", "connected_awaiting_data:streams=4")
        assert ("LIVE", "streams=4") in statuses
        assert statuses.index(("LIVE", "streams=4")) > 0
        assert streamer.is_connected is False
        assert streamer.get_candle("BTCUSDT", "5m")["close"] == 100.5
        assert streamer.get_candle("SOLUSDT", "1h")["close"] == 100.5

    @pytest.mark.asyncio
    async def test_disconnect_marks_degraded_and_reconnects_with_same_streams(
        self, monkeypatch
    ) -> None:
        urls: list[str] = []
        statuses: list[tuple[str, str]] = []
        attempts = {"count": 0}

        class ImmediateCloseWS:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *exc):
                return False

            def __aiter__(self):
                return self

            async def __anext__(self):
                raise StopAsyncIteration

        def fake_connect(url, **_kwargs):
            urls.append(url)
            attempts["count"] += 1
            return ImmediateCloseWS()

        async def fake_sleep(_delay):
            if attempts["count"] >= 2:
                streamer._running = False

        monkeypatch.setattr(ws_streamer.websockets, "connect", fake_connect)
        monkeypatch.setattr(asyncio, "sleep", fake_sleep)
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"],
            timeframes=["5m"],
            reconnect_delay=1.0,
            on_status=lambda s, d: statuses.append((s, d)),
        )
        streamer._running = True
        await streamer._run()

        assert len(urls) == 2
        assert urls[0] == urls[1]
        assert ("DEGRADED", "closed") in statuses
        # Connections that close before delivering valid data never report LIVE.
        assert sum(1 for s, _ in statuses if s == "LIVE") == 0

    @pytest.mark.asyncio
    async def test_malformed_json_counts_toward_degraded_and_valid_resets(
        self, monkeypatch
    ) -> None:
        frames = [
            "not-json",
            "still-not-json",
            "{broken",
            json.dumps(_kline_payload(symbol="SOLUSDT", timeframe="5m")),
        ]

        class FakeWS:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *exc):
                return False

            def __aiter__(self):
                self._iter = iter(frames)
                return self

            async def __anext__(self):
                try:
                    return next(self._iter)
                except StopIteration:
                    raise StopAsyncIteration

        def fake_connect(url, **kwargs):
            return FakeWS()

        monkeypatch.setattr(ws_streamer.websockets, "connect", fake_connect)
        statuses: list[tuple[str, str]] = []
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"],
            timeframes=["5m"],
            on_status=lambda s, d: statuses.append((s, d)),
        )
        streamer._running = True
        await streamer._connect_and_listen()

        assert ("DEGRADED", "malformed_messages") in statuses
        assert ("LIVE", "streams=1") in statuses
        assert streamer._malformed_messages == 0
        assert streamer.get_candle("SOLUSDT", "5m") is not None

    @pytest.mark.asyncio
    async def test_prolonged_disconnect_uses_capped_exponential_backoff(
        self, monkeypatch
    ) -> None:
        sleeps: list[float] = []
        statuses: list[tuple[str, str]] = []

        def failing_connect(url, **kwargs):
            raise ConnectionError("network down")

        async def fake_sleep(delay):
            sleeps.append(delay)
            if len(sleeps) >= 8:
                streamer._running = False

        monkeypatch.setattr(ws_streamer.websockets, "connect", failing_connect)
        monkeypatch.setattr(asyncio, "sleep", fake_sleep)
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"],
            timeframes=["5m"],
            reconnect_delay=1.0,
            max_reconnect_delay=60.0,
            on_status=lambda s, d: statuses.append((s, d)),
        )
        streamer._running = True
        await streamer._run()

        assert sleeps == [1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 60.0, 60.0]
        assert all(status != "LIVE" for status, _ in statuses)
        assert ("DEGRADED", "error:ConnectionError") in statuses

    @pytest.mark.asyncio
    async def test_backoff_resets_after_healthy_session_then_error(
        self, monkeypatch
    ) -> None:
        frame = json.dumps(_kline_payload(symbol="SOLUSDT", timeframe="5m"))
        sleeps: list[float] = []
        connect_calls = {"count": 0}

        class HealthyThenErrorWS:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *exc):
                return False

            def __aiter__(self):
                return self

            async def __anext__(self):
                if not getattr(self, "_sent", False):
                    self._sent = True
                    return frame
                raise ConnectionError("dropped after healthy data")

        def fake_connect(url, **kwargs):
            connect_calls["count"] += 1
            if connect_calls["count"] <= 2:
                raise ConnectionError("initial outage")
            if connect_calls["count"] == 3:
                return HealthyThenErrorWS()
            raise ConnectionError("outage after recovery")

        async def fake_sleep(delay):
            sleeps.append(delay)
            if len(sleeps) >= 4:
                streamer._running = False

        monkeypatch.setattr(ws_streamer.websockets, "connect", fake_connect)
        monkeypatch.setattr(asyncio, "sleep", fake_sleep)
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"],
            timeframes=["5m"],
            reconnect_delay=1.0,
            max_reconnect_delay=60.0,
        )
        streamer._running = True
        await streamer._run()

        # 1, 2 for the initial failures; after the healthy session delivers a
        # valid candle the backoff resets to 1, then 2 for the next failure.
        assert sleeps == [1.0, 2.0, 1.0, 2.0]
        assert connect_calls["count"] == 4

    @pytest.mark.asyncio
    async def test_rest_fallback_status_after_socket_cleared(
        self, monkeypatch, tmp_path
    ) -> None:
        collector = DataCollector(data_dir=str(tmp_path), enable_yahoo_finance=False)
        events: list[dict] = []
        monkeypatch.setattr(
            DataCollector,
            "_report_feed_health",
            staticmethod(
                lambda name, status, last_message=None, latency_ms=0: events.append(
                    {"name": name, "status": status, "detail": last_message}
                )
            ),
        )
        streamer = BinanceWSStreamer(symbols=["SOLUSDT"], timeframes=["5m"])
        # _running remains True during reconnect backoff, but no socket is open.
        streamer._running = True
        streamer._ws = None
        collector._ws_streamer = streamer
        assert streamer.is_connected is False

        collector._report_rest_outcome(True, 0.05, "SOLUSDT", "5m")
        assert collector.ws_rest_fallback_active is True
        assert events[-1]["status"] == "DEGRADED"
        assert "rest_fallback" in events[-1]["detail"]


class _FakeResponse:
    def __init__(self, status: int, payload: dict | None = None) -> None:
        self.status = status
        self._payload = payload if payload is not None else {}

    async def json(self):
        return self._payload


class _FakeRequestCM:
    def __init__(self, response: _FakeResponse) -> None:
        self._response = response

    async def __aenter__(self):
        return self._response

    async def __aexit__(self, *exc):
        return False


def _fake_session(statuses: list[int]):
    class FakeSession:
        def __init__(self) -> None:
            self.get_calls = 0
            self.closed = False

        def get(self, *_args, **_kwargs):
            idx = min(self.get_calls, len(statuses) - 1)
            self.get_calls += 1
            return _FakeRequestCM(_FakeResponse(statuses[idx], {"ok": idx}))

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

    return FakeSession()


@pytest.mark.unit
class TestRestFallbackAndRateLimits:
    @pytest.mark.asyncio
    async def test_429_retries_then_succeeds(self, monkeypatch, tmp_path) -> None:
        collector = DataCollector(data_dir=str(tmp_path), enable_yahoo_finance=False)
        session = _fake_session([429, 429, 200])
        sleeps: list[float] = []

        async def fake_sleep(delay):
            sleeps.append(delay)

        collector.session = session
        monkeypatch.setattr("data_collector.asyncio.sleep", fake_sleep)

        result = await collector.make_request(
            "https://api.binance.com/api/v3/klines", retry_count=3
        )

        assert result == {"ok": 2}
        assert session.get_calls == 3
        assert len(sleeps) == 2

    @pytest.mark.asyncio
    async def test_persistent_429_returns_none_after_retries(
        self, monkeypatch, tmp_path
    ) -> None:
        collector = DataCollector(data_dir=str(tmp_path), enable_yahoo_finance=False)
        session = _fake_session([429, 429])
        sleeps: list[float] = []

        async def fake_sleep(delay):
            sleeps.append(delay)

        collector.session = session
        monkeypatch.setattr("data_collector.asyncio.sleep", fake_sleep)

        result = await collector.make_request(
            "https://api.binance.com/api/v3/klines", retry_count=2
        )
        assert result is None
        assert session.get_calls == 2
        assert len(sleeps) == 2

    @pytest.mark.asyncio
    async def test_yahoo_repeated_429_opens_circuit_breaker(
        self, monkeypatch, tmp_path
    ) -> None:
        collector = DataCollector(data_dir=str(tmp_path))
        session = _fake_session([429])
        sleeps: list[float] = []

        async def fake_sleep(delay):
            sleeps.append(delay)

        collector.session = session
        monkeypatch.setattr("data_collector.asyncio.sleep", fake_sleep)

        yahoo_url = "https://query1.finance.yahoo.com/v7/finance/quote"
        first = await collector.make_request(yahoo_url, retry_count=1)
        assert first is None
        assert collector._yahoo_circuit_open() is True

        # While the circuit is open the request must not touch the network.
        second = await collector.make_request(yahoo_url, retry_count=3)
        assert second is None
        assert session.get_calls == 1

    @pytest.mark.asyncio
    async def test_yahoo_circuit_open_skips_rate_limit_tokens(self, tmp_path) -> None:
        collector = DataCollector(data_dir=str(tmp_path))
        collector._yahoo_trip_circuit()

        async def fail_wait():
            raise AssertionError("rate limiter must not be consumed when circuit is open")

        collector.rate_limiter.wait = fail_wait  # type: ignore[method-assign]
        collector._yahoo_rate_limiter.wait = fail_wait  # type: ignore[method-assign]
        result = await collector.make_request(
            "https://query1.finance.yahoo.com/v7/finance/quote", retry_count=3
        )
        assert result is None

    @pytest.mark.asyncio
    async def test_rest_failure_marks_stale_and_signal_gate_rejects_stale(
        self, monkeypatch, tmp_path
    ) -> None:
        collector = DataCollector(data_dir=str(tmp_path), enable_yahoo_finance=False)
        health = FeedHealthManager()
        monkeypatch.setattr(
            "data_collector.get_feed_health", lambda: health, raising=False
        )
        # DataCollector imports get_feed_health lazily inside _report_feed_health.
        import feed_health

        monkeypatch.setattr(feed_health, "get_feed_health", lambda: health)

        collector._report_rest_outcome(False, 0.5, "SOLUSDT", "5m")
        assert health.get_all_statuses()["feeds"]["binance_ws"]["status"] == "STALE"

        # Stale / future-dated market data is rejected by the integrity gate
        # so the strategy emits HOLD rather than acting on bad data.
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
        assert result.passed is False
        assert result.rejected_by == "freshness"

    @pytest.mark.asyncio
    async def test_rest_fallback_after_ws_failure_is_degraded(
        self, monkeypatch, tmp_path
    ) -> None:
        collector = DataCollector(data_dir=str(tmp_path), enable_yahoo_finance=False)
        events: list[dict] = []
        monkeypatch.setattr(
            DataCollector,
            "_report_feed_health",
            staticmethod(
                lambda name, status, last_message=None, latency_ms=0: events.append(
                    {"name": name, "status": status, "detail": last_message}
                )
            ),
        )
        # Simulate a WS disconnect, then a REST poll succeeding.
        collector._handle_ws_status("DEGRADED", "error:ConnectionError")
        assert events[-1]["status"] == "DEGRADED"
        collector._report_rest_outcome(True, 0.05, "SOLUSDT", "5m")
        assert collector.ws_rest_fallback_active is True
        assert events[-1]["status"] == "DEGRADED"
        assert "rest_fallback" in events[-1]["detail"]

    def test_invalid_ohlcv_rows_are_dropped_before_signal_use(self, tmp_path) -> None:
        collector = DataCollector(data_dir=str(tmp_path))
        frame = pd.DataFrame(
            {
                "open": [100.0, -5.0, 101.0],
                "high": [101.0, 1.0, 102.0],
                "low": [99.0, -6.0, 100.0],
                "close": [100.5, 500.0, 101.5],
                "volume": [10.0, 10.0, 10.0],
            },
            index=pd.to_datetime(
                [
                    "2026-01-01T00:00:00Z",
                    "2026-01-01T00:05:00Z",
                    "2026-01-01T00:10:00Z",
                ]
            ),
        )
        cleaned = collector.validate_data(frame, "contract_test")
        assert len(cleaned) == 2
        assert all(math.isfinite(float(v)) for v in cleaned["close"])
        assert (cleaned[["open", "high", "low", "close"]] > 0).all().all()
