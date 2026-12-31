"""Data-feed resilience: reconnect backoff, staleness and duplicate bars.

All external I/O is mocked. The tests pin the behaviour that keeps a dropped
feed from either hot-looping the process or silently serving duplicated/stale
candles into the signal pipeline.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pandas as pd
import pytest

from data_collector import DataCollector
from feed_health import FeedHealthManager
from main import SystemConfig, SystemOrchestrator
from ws_streamer import FRESHNESS_LIMITS, BinanceWSStreamer


@pytest.fixture()
def streamer() -> BinanceWSStreamer:
    return BinanceWSStreamer(
        symbols=["SOLUSDT"],
        timeframes=["5m"],
        reconnect_delay=1.0,
        max_reconnect_delay=4.0,
    )


class _RecordingSleep:
    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, delay: float) -> None:
        self.delays.append(delay)


@pytest.mark.unit
class TestReconnectBackoff:
    @pytest.mark.asyncio
    async def test_transport_errors_back_off_exponentially(
        self, streamer: BinanceWSStreamer, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        recorder = _RecordingSleep()
        monkeypatch.setattr(asyncio, "sleep", recorder)
        calls = 0

        async def flaky_connect() -> None:
            nonlocal calls
            calls += 1
            if calls < 3:
                raise ConnectionError("simulated socket reset")
            streamer._running = False

        streamer._connect_and_listen = flaky_connect  # type: ignore[method-assign]
        streamer._running = True

        await streamer._run()

        assert calls == 3
        assert recorder.delays == [1.0, 2.0]

    @pytest.mark.asyncio
    async def test_backoff_is_capped(
        self, streamer: BinanceWSStreamer, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        recorder = _RecordingSleep()
        monkeypatch.setattr(asyncio, "sleep", recorder)
        calls = 0

        async def always_fails() -> None:
            nonlocal calls
            calls += 1
            if calls == 5:
                streamer._running = False
                return
            raise TimeoutError("simulated timeout")

        streamer._connect_and_listen = always_fails  # type: ignore[method-assign]
        streamer._running = True

        await streamer._run()

        assert recorder.delays == [1.0, 2.0, 4.0, 4.0]

    @pytest.mark.asyncio
    async def test_clean_close_waits_before_reconnecting(
        self, streamer: BinanceWSStreamer, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A server that accepts then cleanly closes must not busy-loop."""
        recorder = _RecordingSleep()
        monkeypatch.setattr(asyncio, "sleep", recorder)
        calls = 0

        async def clean_close() -> None:
            nonlocal calls
            calls += 1
            if calls == 3:
                streamer._running = False

        streamer._connect_and_listen = clean_close  # type: ignore[method-assign]
        streamer._running = True

        await streamer._run()

        # Each clean close waits at the base delay instead of spinning.
        assert recorder.delays == [1.0, 1.0]

    @pytest.mark.asyncio
    async def test_stop_cancels_without_sleeping(
        self, streamer: BinanceWSStreamer, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        recorder = _RecordingSleep()
        monkeypatch.setattr(asyncio, "sleep", recorder)

        async def cancelled() -> None:
            raise asyncio.CancelledError

        streamer._connect_and_listen = cancelled  # type: ignore[method-assign]
        streamer._running = True

        await streamer._run()

        assert recorder.delays == []
        assert streamer._running is True  # stop() owns this flag

    @pytest.mark.asyncio
    async def test_start_stop_is_idempotent(self) -> None:
        streamer = BinanceWSStreamer(symbols=["SOLUSDT"], timeframes=["5m"])
        with patch("websockets.connect", AsyncMock()) as mock_connect:
            mock_ws = AsyncMock()
            mock_ws.__aenter__.return_value = mock_ws
            mock_ws.__aiter__.return_value = iter([])
            mock_connect.return_value = mock_ws

            await streamer.start()
            await streamer.start()  # second start must not spawn a second task
            await streamer.stop()

        assert streamer.is_connected is False


@pytest.mark.unit
class TestStaleCandleHandling:
    def test_stale_candle_is_not_served(self, streamer: BinanceWSStreamer) -> None:
        key = "SOLUSDT_5m"
        streamer._streams[key].latest_candle = {"close": 100.0}
        streamer._streams[key].last_update = (
            time.time() - FRESHNESS_LIMITS["5m"] * 2 - 1
        )

        assert streamer.get_candle("SOLUSDT", "5m") is None

    def test_candle_at_freshness_boundary_is_served(
        self, streamer: BinanceWSStreamer
    ) -> None:
        key = "SOLUSDT_5m"
        streamer._streams[key].latest_candle = {"close": 100.0}
        streamer._streams[key].last_update = (
            time.time() - FRESHNESS_LIMITS["5m"] * 2 + 5
        )

        assert streamer.get_candle("SOLUSDT", "5m") is not None

    def test_feed_health_exposes_stale_and_bypass(self) -> None:
        health = FeedHealthManager()
        health.update_feed("binance_ws", "LIVE")
        health.update_feed("liquidation_stream", "STALE")
        health.update_feed("whale_tracker", "LIVE")
        health.update_feed("macro_fred", "STALE")

        summary = health.get_all_statuses()
        bypass = health.get_bypass_summary()

        assert summary["overall"] == "STALE"
        assert bypass["liquidation_cluster"] == "SKIP"
        assert bypass["funding_convergence"] == "SKIP"
        assert bypass["ofi"] == "APPLY"


@pytest.mark.unit
class TestDuplicateBars:
    def _frame(self) -> pd.DataFrame:
        index = pd.to_datetime(
            [
                "2026-01-01T00:00:00Z",
                "2026-01-01T00:05:00Z",
                "2026-01-01T00:05:00Z",
                "2026-01-01T00:10:00Z",
            ]
        )
        return pd.DataFrame(
            {
                "open": [100.0, 101.0, 101.0, 102.0],
                "high": [101.0, 102.0, 102.5, 103.0],
                "low": [99.0, 100.0, 100.5, 101.0],
                "close": [100.5, 101.5, 102.2, 102.5],
                "volume": [10.0, 20.0, 99.0, 30.0],
            },
            index=index,
        )

    def test_duplicate_timestamps_keep_latest_revision(self) -> None:
        collector = DataCollector()

        cleaned = collector.validate_data(self._frame(), "reconnect_replay")

        assert len(cleaned) == 3
        assert not cleaned.index.duplicated().any()
        replay = cleaned.loc[pd.Timestamp("2026-01-01T00:05:00Z")]
        assert replay["close"] == pytest.approx(102.2)
        assert replay["volume"] == pytest.approx(99.0)

    def test_validation_does_not_mutate_caller_frame(self) -> None:
        collector = DataCollector()
        raw = self._frame()
        original = raw.copy(deep=True)

        collector.validate_data(raw, "overlap")

        pd.testing.assert_frame_equal(raw, original)

    def test_invalid_and_outlier_rows_are_removed(self) -> None:
        collector = DataCollector()
        frame = self._frame().drop_duplicates()
        frame.loc[frame.index[1], "close"] = 0.0
        frame.loc[frame.index[2], "close"] = frame.loc[frame.index[0], "close"] * 4

        cleaned = collector.validate_data(frame, "validation")

        assert (cleaned[["open", "high", "low", "close"]] > 0).all().all()
        assert len(cleaned) < len(frame)


class _FakeStreamer:
    """Minimal stand-in for ``BinanceWSStreamer`` in DataCollector tests."""

    def __init__(
        self,
        candle: dict | None = None,
        connected: bool = False,
        start_error: Exception | None = None,
    ) -> None:
        self._candle = candle
        self.is_connected = connected
        self._running = False
        self._start_error = start_error
        self.stopped = False

    async def start(self) -> None:
        if self._start_error is not None:
            raise self._start_error
        self._running = True

    async def stop(self) -> None:
        self.stopped = True
        self._running = False

    def get_candle(self, symbol: str, timeframe: str) -> dict | None:
        return self._candle


def _candle(
    symbol: str = "SOLUSDT",
    timeframe: str = "5m",
    close: float = 100.0,
) -> dict:
    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "timestamp": datetime(2026, 1, 1, tzinfo=timezone.utc),
        "open": 99.0,
        "high": 101.0,
        "low": 98.0,
        "close": close,
        "volume": 12.5,
        "is_final": True,
    }


@pytest.mark.unit
class TestWsStatusCallbacks:
    """DATA-1: the streamer reports connection state to its owner."""

    @pytest.mark.asyncio
    async def test_connect_awaits_valid_data_and_stop_emits_disconnected(self) -> None:
        statuses: list[tuple[str, str]] = []
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"],
            timeframes=["5m"],
            on_status=lambda status, detail: statuses.append((status, detail)),
        )
        mock_ws = AsyncMock()
        mock_ws.__aenter__.return_value = mock_ws
        mock_ws.__aiter__.return_value = iter([])

        with patch("websockets.connect", lambda *_a, **_k: mock_ws):
            await streamer._connect_and_listen()

        await streamer.stop()

        # A socket handshake without valid data remains DEGRADED, never LIVE.
        assert statuses[0] == ("DEGRADED", "connected_awaiting_data:streams=1")
        assert all(status != "LIVE" for status, _ in statuses)
        assert statuses[-1] == ("DISCONNECTED", "stopped")

    @pytest.mark.asyncio
    async def test_transport_error_emits_degraded(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        statuses: list[tuple[str, str]] = []
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"],
            timeframes=["5m"],
            reconnect_delay=1.0,
            on_status=lambda status, detail: statuses.append((status, detail)),
        )

        async def no_sleep(_delay: float) -> None:
            return None

        monkeypatch.setattr(asyncio, "sleep", no_sleep)
        calls = 0

        async def flaky() -> None:
            nonlocal calls
            calls += 1
            if calls == 2:
                streamer._running = False
                return
            raise ConnectionError("simulated reset")

        streamer._connect_and_listen = flaky  # type: ignore[method-assign]
        streamer._running = True

        await streamer._run()

        assert ("DEGRADED", "error:ConnectionError") in statuses

    @pytest.mark.asyncio
    async def test_clean_close_emits_degraded(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        statuses: list[tuple[str, str]] = []
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"],
            timeframes=["5m"],
            reconnect_delay=1.0,
            on_status=lambda status, detail: statuses.append((status, detail)),
        )

        async def no_sleep(_delay: float) -> None:
            return None

        monkeypatch.setattr(asyncio, "sleep", no_sleep)
        calls = 0

        async def clean_close() -> None:
            nonlocal calls
            calls += 1
            if calls == 2:
                streamer._running = False

        streamer._connect_and_listen = clean_close  # type: ignore[method-assign]
        streamer._running = True

        await streamer._run()

        assert ("DEGRADED", "closed") in statuses

    def test_status_callback_errors_are_swallowed(self) -> None:
        def boom(_status: str, _detail: str) -> None:
            raise RuntimeError("callback failed")

        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"], timeframes=["5m"], on_status=boom
        )

        # Must not propagate into the reconnect loop.
        streamer._notify_status("LIVE", "streams=1")

    @pytest.mark.asyncio
    async def test_stop_clears_task_reference(self) -> None:
        streamer = BinanceWSStreamer(symbols=["SOLUSDT"], timeframes=["5m"])
        mock_ws = AsyncMock()
        mock_ws.__aenter__.return_value = mock_ws
        mock_ws.__aiter__.return_value = iter([])

        with patch("websockets.connect", lambda *_a, **_k: mock_ws):
            await streamer.start()
            await streamer.stop()

        assert streamer._task is None
        assert streamer._running is False


@pytest.fixture()
def health_events(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    events: list[dict] = []

    def fake_report(
        name: str,
        status: str,
        last_message: str | None = None,
        latency_ms: int = 0,
    ) -> None:
        events.append(
            {
                "name": name,
                "status": status,
                "last_message": last_message,
                "latency_ms": latency_ms,
            }
        )

    monkeypatch.setattr(DataCollector, "_report_feed_health", staticmethod(fake_report))
    return events


@pytest.fixture()
def collector(tmp_path) -> DataCollector:
    return DataCollector(data_dir=str(tmp_path))


@pytest.mark.unit
class TestDataCollectorWsHealth:
    """DATA-1/DATA-2: WS lifecycle drives feed health and REST fallback."""

    def test_ws_live_clears_fallback(self, collector, health_events) -> None:
        collector.ws_rest_fallback_active = True

        collector._handle_ws_status("LIVE", "streams=2")

        assert collector.ws_rest_fallback_active is False
        assert health_events[-1]["name"] == "binance_ws"
        assert health_events[-1]["status"] == "LIVE"

    def test_ws_degraded_sets_fallback(self, collector, health_events) -> None:
        collector._handle_ws_status("DEGRADED", "error:ConnectionError")

        assert collector.ws_rest_fallback_active is True
        assert health_events[-1]["status"] == "DEGRADED"
        assert "error:ConnectionError" in health_events[-1]["last_message"]

    def test_ws_candle_updates_health_persists_and_notifies(
        self, collector, health_events
    ) -> None:
        seen: list[dict] = []
        collector._ws_user_callback = seen.append

        collector._handle_ws_candle(_candle())

        path = collector.data_dir / "ws_live_SOLUSDT_5m.csv"
        assert path.exists()
        stored = pd.read_csv(path)
        assert len(stored) == 1
        assert collector.ws_rest_fallback_active is False
        assert health_events[-1]["status"] == "LIVE"
        assert seen == [_candle()]

        # A revision of the same candle replaces the previous row.
        collector._handle_ws_candle(_candle(close=101.5))
        stored = pd.read_csv(path)
        assert len(stored) == 1
        assert stored.iloc[-1]["close"] == pytest.approx(101.5)

    def test_rest_success_without_ws_is_degraded(
        self, collector, health_events
    ) -> None:
        collector._report_rest_outcome(True, 0.05, "SOLUSDT", "1h")

        assert collector.ws_rest_fallback_active is True
        assert health_events[-1]["status"] == "DEGRADED"
        assert health_events[-1]["latency_ms"] == 50
        assert "rest_fallback" in health_events[-1]["last_message"]

    def test_rest_failure_is_stale(self, collector, health_events) -> None:
        collector._report_rest_outcome(False, 0.25, "SOLUSDT", "1h")

        assert collector.ws_rest_fallback_active is True
        assert health_events[-1]["status"] == "STALE"
        assert health_events[-1]["latency_ms"] == 250
        assert "rest_failed" in health_events[-1]["last_message"]

    def test_rest_outcome_ignored_while_ws_live(
        self, collector, health_events
    ) -> None:
        collector._ws_streamer = _FakeStreamer(connected=True)
        collector.ws_rest_fallback_active = True

        collector._report_rest_outcome(True, 0.05, "SOLUSDT", "1h")

        assert collector.ws_rest_fallback_active is False
        assert health_events == []

    def test_get_live_ws_data_and_freshness(self, collector) -> None:
        assert collector.get_live_ws_data("SOLUSDT", "1h") is None
        assert collector.has_fresh_ws_data("SOLUSDT", "1h") is False

        collector._ws_streamer = _FakeStreamer(candle=_candle("SOLUSDT", "1h"))
        frame = collector.get_live_ws_data("SOLUSDT", "1h")

        assert frame is not None
        assert len(frame) == 1
        assert frame.iloc[0]["close"] == pytest.approx(100.0)
        assert collector.has_fresh_ws_data("SOLUSDT", "1h") is True

    @pytest.mark.asyncio
    async def test_start_ws_streamer_constructor_failure_falls_back(
        self, collector, health_events, monkeypatch
    ) -> None:
        class FailingStreamer:
            def __init__(self, **_kwargs) -> None:
                raise RuntimeError("no websockets")

        monkeypatch.setattr("ws_streamer.BinanceWSStreamer", FailingStreamer)

        started = await collector.start_ws_streamer(
            symbols=["SOLUSDT"], timeframes=["1h"]
        )

        assert started is False
        assert collector._ws_streamer is None
        assert collector.ws_rest_fallback_active is True
        assert health_events[-1]["status"] == "DEGRADED"

    @pytest.mark.asyncio
    async def test_start_ws_streamer_success_wires_callbacks(
        self, collector, monkeypatch
    ) -> None:
        created: dict = {}

        class FakeStreamer:
            def __init__(self, **kwargs) -> None:
                created.update(kwargs)
                self._running = False

            async def start(self) -> None:
                self._running = True

        monkeypatch.setattr("ws_streamer.BinanceWSStreamer", FakeStreamer)

        started = await collector.start_ws_streamer(
            symbols=["SOLUSDT"], timeframes=["1h"]
        )

        assert started is True
        assert isinstance(collector._ws_streamer, FakeStreamer)
        assert created["symbols"] == ["SOLUSDT"]
        assert created["timeframes"] == ["1h"]
        assert callable(created["on_candle"])
        assert callable(created["on_status"])

    @pytest.mark.asyncio
    async def test_start_ws_streamer_provided_start_failure(
        self, collector, health_events
    ) -> None:
        collector._ws_streamer = _FakeStreamer(
            start_error=RuntimeError("cannot connect")
        )

        started = await collector.start_ws_streamer(
            symbols=["SOLUSDT"], timeframes=["1h"]
        )

        assert started is False
        assert collector.ws_rest_fallback_active is True
        assert health_events[-1]["status"] == "DEGRADED"

    @pytest.mark.asyncio
    async def test_cleanup_stops_streamer_and_marks_degraded(
        self, collector, health_events, monkeypatch
    ) -> None:
        streamer = _FakeStreamer()
        collector._ws_streamer = streamer
        monkeypatch.setattr(collector, "close_session", AsyncMock())

        await collector.cleanup()

        assert streamer.stopped is True
        assert health_events[-1]["status"] == "DEGRADED"
        assert health_events[-1]["last_message"] == "streamer_stopped"

    @pytest.mark.asyncio
    async def test_collect_latest_data_prefers_fresh_ws(
        self, collector, monkeypatch
    ) -> None:
        collector._ws_streamer = _FakeStreamer(candle=_candle("SOLUSDT", "1h"))
        ticker = AsyncMock(return_value={"price": "1.0"})
        klines = AsyncMock(return_value=pd.DataFrame({"close": [1.0]}))
        monkeypatch.setattr(collector, "fetch_binance_ticker", ticker)
        monkeypatch.setattr(collector, "fetch_binance_klines", klines)

        result = await collector.collect_latest_data("SOLUSDT")

        assert result is not None
        assert result.iloc[0]["close"] == pytest.approx(100.0)
        ticker.assert_not_awaited()
        klines.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_collect_latest_data_rest_fallback_marks_degraded(
        self, collector, health_events, monkeypatch
    ) -> None:
        collector._ws_streamer = _FakeStreamer(candle=None)
        rest = pd.DataFrame({"close": [99.0]})
        monkeypatch.setattr(
            collector, "fetch_binance_ticker", AsyncMock(return_value={"price": "99"})
        )
        monkeypatch.setattr(
            collector, "fetch_binance_klines", AsyncMock(return_value=rest)
        )

        result = await collector.collect_latest_data("SOLUSDT")

        assert result is rest
        assert collector.ws_rest_fallback_active is True
        assert health_events[-1]["status"] == "DEGRADED"

    @pytest.mark.asyncio
    async def test_collect_latest_data_rest_failure_marks_stale(
        self, collector, health_events, monkeypatch
    ) -> None:
        collector._ws_streamer = _FakeStreamer(candle=None)
        quotes = pd.DataFrame({"close": [98.0]})
        monkeypatch.setattr(
            collector, "fetch_binance_ticker", AsyncMock(return_value=None)
        )
        monkeypatch.setattr(
            collector, "fetch_yahoo_quote", AsyncMock(return_value=quotes)
        )

        result = await collector.collect_latest_data("SOLUSDT")

        assert result is quotes
        assert collector.ws_rest_fallback_active is True
        assert health_events[-1]["status"] == "STALE"


@pytest.mark.unit
class TestSystemOrchestratorWsStartup:
    """DATA-1: runtime modes start the streamer for crypto symbols only."""

    def _orchestrator(self, **overrides) -> SystemOrchestrator:
        settings: dict = {"symbols": ["BTCUSDT"], "timeframes": ["1h"]}
        settings.update(overrides)
        config = SystemConfig(**settings)
        return SystemOrchestrator(config)

    @pytest.mark.asyncio
    async def test_disabled_by_config_returns_false(self) -> None:
        orchestrator = self._orchestrator(enable_ws_streamer=False)
        orchestrator.data_collector = _FakeStreamer()

        assert await orchestrator._start_ws_streaming() is False

    @pytest.mark.asyncio
    async def test_missing_collector_returns_false(self) -> None:
        orchestrator = self._orchestrator()
        orchestrator.data_collector = None

        assert await orchestrator._start_ws_streaming() is False

    @pytest.mark.asyncio
    async def test_starts_only_crypto_symbols(self) -> None:
        orchestrator = self._orchestrator(symbols=["BTCUSDT", "AAPL"])
        calls: dict = {}

        class FakeCollector:
            crypto_symbols = ["BTCUSDT"]

            async def start_ws_streamer(self, symbols=None, timeframes=None):
                calls["symbols"] = symbols
                calls["timeframes"] = timeframes
                return True

        orchestrator.data_collector = FakeCollector()

        assert await orchestrator._start_ws_streaming() is True
        assert calls["symbols"] == ["BTCUSDT"]
        assert calls["timeframes"] == ["1h"]

    @pytest.mark.asyncio
    async def test_no_crypto_symbols_returns_false(self) -> None:
        orchestrator = self._orchestrator(symbols=["AAPL"])

        class FakeCollector:
            crypto_symbols = []

            async def start_ws_streamer(self, **_kwargs):
                raise AssertionError("must not be called")

        orchestrator.data_collector = FakeCollector()

        assert await orchestrator._start_ws_streaming() is False

    @pytest.mark.asyncio
    async def test_start_failure_returns_false(self) -> None:
        orchestrator = self._orchestrator()

        class FakeCollector:
            crypto_symbols = ["BTCUSDT"]

            async def start_ws_streamer(self, **_kwargs):
                raise RuntimeError("ws unavailable")

        orchestrator.data_collector = FakeCollector()

        assert await orchestrator._start_ws_streaming() is False

    @pytest.mark.asyncio
    async def test_start_returning_false_propagates(self) -> None:
        orchestrator = self._orchestrator()

        class FakeCollector:
            crypto_symbols = ["BTCUSDT"]

            async def start_ws_streamer(self, **_kwargs):
                return False

        orchestrator.data_collector = FakeCollector()

        assert await orchestrator._start_ws_streaming() is False

    @pytest.mark.asyncio
    async def test_simulation_refuses_without_risk_manager(
        self, tmp_path, monkeypatch, caplog
    ) -> None:
        config = SystemConfig(
            symbols=["BTCUSDT"],
            timeframes=["1h"],
            test_mode=True,
            monitoring_interval=0,
            data_dir=str(tmp_path),
            initial_capital=100_000.0,
        )
        orchestrator = SystemOrchestrator(config)
        raw_dir = tmp_path / "raw"
        raw_dir.mkdir()
        pd.DataFrame(
            [
                {
                    "timestamp": "2026-01-01T00:00:00Z",
                    "open": 99.0,
                    "high": 101.0,
                    "low": 98.0,
                    "close": 100.0,
                    "volume": 10.0,
                }
            ]
        ).to_csv(raw_dir / "BTCUSDT_1h_20260101.csv", index=False)
        latest = pd.DataFrame(
            [
                {
                    "timestamp": "2026-01-01T01:00:00Z",
                    "open": 100.0,
                    "high": 102.0,
                    "low": 99.0,
                    "close": 101.0,
                    "volume": 11.0,
                }
            ]
        )

        class FakeCollector:
            async def collect_latest_data(self, _symbol):
                return latest

            async def collect_symbol_data(self, **_kwargs):
                raise AssertionError("history must not be re-fetched")

        orchestrator.data_collector = FakeCollector()
        orchestrator.feature_engineer = None
        orchestrator.signal_generator = SimpleNamespace(
            generate_signals=lambda _symbols: []
        )
        orchestrator.risk_manager = None
        orchestrator.running = True

        monkeypatch.setattr(
            orchestrator, "_start_ws_streaming", AsyncMock(return_value=False)
        )
        monkeypatch.setattr(orchestrator, "_seed_data_if_missing", AsyncMock())
        execute = AsyncMock()
        monkeypatch.setattr(orchestrator, "_execute_paper_trade", execute)
        monkeypatch.setattr(
            orchestrator, "_update_performance_metrics", AsyncMock()
        )

        with caplog.at_level(logging.ERROR):
            await orchestrator.run_trading_simulation()

        execute.assert_not_awaited()
        assert "refusing to execute paper trade" in caplog.text
