"""Tests for ws_streamer.py — Binance WebSocket streaming."""

import time
from unittest.mock import AsyncMock, patch

import pytest

from ws_streamer import (
    BinanceWSStreamer,
    build_multi_stream_url,
    build_stream_name,
    normalize_symbol,
    ohlcv_from_kline,
)


class TestHelpers:
    def test_normalize_symbol(self):
        assert normalize_symbol("SOLUSDT") == "solusdt"
        assert normalize_symbol("XRPUSDT") == "xrpusdt"

    def test_build_stream_name(self):
        name = build_stream_name("SOLUSDT", "15m")
        assert "solusdt" in name
        assert "15m" in name

    def test_build_multi_stream_url(self):
        streams = ["solusdt@kline_15m", "xrpusdt@kline_1h"]
        url = build_multi_stream_url(streams)
        assert "stream?streams=" in url
        assert "solusdt@kline_15m" in url
        assert "xrpusdt@kline_1h" in url

    def test_ohlcv_from_kline_valid(self):
        kline = {
            "e": "kline",
            "E": 1718000000000,
            "s": "SOLUSDT",
            "k": {
                "t": 1718000000000,
                "T": 1718003600000,
                "s": "SOLUSDT",
                "i": "15m",
                "f": 100,
                "L": 200,
                "o": "100.0",
                "h": "101.0",
                "l": "99.0",
                "c": "100.5",
                "v": "5000.0",
                "n": 100,
                "x": True,
                "q": "502500",
            },
        }
        result = ohlcv_from_kline(kline)
        assert result is not None
        assert result["symbol"] == "SOLUSDT"
        assert result["timeframe"] == "15m"
        assert result["open"] == 100.0
        assert result["close"] == 100.5
        assert result["is_final"] is True

    def test_ohlcv_from_kline_invalid(self):
        assert ohlcv_from_kline({}) is None
        assert ohlcv_from_kline({"k": {}}) is None


class TestBinanceWSStreamer:
    def test_initialization(self):
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT", "XRPUSDT"],
            timeframes=["15m", "1h"],
        )
        assert len(streamer.stream_keys) == 4
        assert "SOLUSDT_15m" in streamer.stream_keys
        assert "XRPUSDT_1h" in streamer.stream_keys

    def test_get_candle_none_before_update(self):
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"], timeframes=["15m"]
        )
        assert streamer.get_candle("SOLUSDT", "15m") is None

    def test_get_candle_stale_returns_none(self):
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"], timeframes=["5m"]
        )
        key = "SOLUSDT_5m"
        streamer._streams[key].latest_candle = {"close": 100.0}
        streamer._streams[key].last_update = time.time() - 600
        assert streamer.get_candle("SOLUSDT", "5m") is None

    def test_get_candle_fresh(self):
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"], timeframes=["15m"]
        )
        key = "SOLUSDT_15m"
        candle = {"close": 100.0, "symbol": "SOLUSDT", "timeframe": "15m"}
        streamer._streams[key].latest_candle = candle
        streamer._streams[key].last_update = time.time()
        result = streamer.get_candle("SOLUSDT", "15m")
        assert result is not None
        assert result["close"] == 100.0

    def test_get_all_candles(self):
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"], timeframes=["15m", "1h"]
        )
        assert len(streamer.get_all_candles()) == 2

    def test_is_connected_initially_false(self):
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"], timeframes=["15m"]
        )
        assert streamer.is_connected is False

    @pytest.mark.asyncio
    async def test_start_stop(self):
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"], timeframes=["15m"]
        )
        with patch("websockets.connect", AsyncMock()) as mock_connect:
            mock_ws = AsyncMock()
            mock_ws.__aenter__.return_value = mock_ws
            mock_ws.__aiter__.return_value = iter([])
            mock_connect.return_value = mock_ws

            await streamer.start()
            assert streamer._running is True
            await streamer.stop()
            assert streamer._running is False

    def test_handle_message_updates_state(self):
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"], timeframes=["15m"]
        )
        now_ms = int(time.time() * 1000)
        msg = {
            "data": {
                "e": "kline",
                "E": now_ms,
                "s": "SOLUSDT",
                "k": {
                    "t": now_ms,
                    "T": now_ms + 900000,
                    "s": "SOLUSDT",
                    "i": "15m",
                    "o": "100.0",
                    "h": "101.0",
                    "l": "99.0",
                    "c": "100.5",
                    "v": "5000.0",
                    "x": False,
                    "n": 100,
                    "q": "502500",
                },
            }
        }
        streamer._handle_message(msg)
        candle = streamer.get_candle("SOLUSDT", "15m")
        assert candle is not None
        assert candle["close"] == 100.5

    def test_handle_message_unknown_symbol_ignored(self):
        streamer = BinanceWSStreamer(
            symbols=["SOLUSDT"], timeframes=["15m"]
        )
        now_ms = int(time.time() * 1000)
        msg = {
            "data": {
                "e": "kline",
                "E": now_ms,
                "s": "BTCUSDT",
                "k": {
                    "t": now_ms,
                    "T": now_ms + 900000,
                    "s": "BTCUSDT",
                    "i": "15m",
                    "o": "100.0",
                    "h": "101.0",
                    "l": "99.0",
                    "c": "100.5",
                    "v": "5000.0",
                    "x": False,
                },
            }
        }
        streamer._handle_message(msg)
        assert streamer.get_candle("SOLUSDT", "15m") is None
