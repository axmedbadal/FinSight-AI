"""Data-feed resilience: reconnect backoff, staleness and duplicate bars.

All external I/O is mocked. The tests pin the behaviour that keeps a dropped
feed from either hot-looping the process or silently serving duplicated/stale
candles into the signal pipeline.
"""

from __future__ import annotations

import asyncio
import time
from unittest.mock import AsyncMock, patch

import pandas as pd
import pytest

from data_collector import DataCollector
from feed_health import FeedHealthManager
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
