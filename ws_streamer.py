"""
Binance WebSocket streaming for 6-pair x 5-timeframe real-time OHLCV.

Replaces REST-based Binance polling with persistent WebSocket connections.
Manages 30 combined streams with auto-reconnect, rate-limit compliance,
and adaptive freshness guarantees.
"""

from __future__ import annotations

import asyncio
import csv
import json
import logging
import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import websockets

logger = logging.getLogger(__name__)

BINANCE_WS_BASE = "wss://stream.binance.com:9443/stream"

BINANCE_INTERVAL_MAP = {
    "5m": "5m",
    "15m": "15m",
    "1h": "1h",
    "4h": "4h",
    "1d": "1d",
}

FRESHNESS_LIMITS = {
    "5m": 120,
    "15m": 300,
    "1h": 1800,
    "4h": 3600,
    "1d": 86400,
}

# A kline's open timestamp can legitimately be as old as one full candle
# interval (e.g. an in-progress 4h candle). Reject older or far-future
# payloads instead of letting a replayed/stale frame appear LIVE.
TIMEFRAME_SECONDS = {
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "4h": 14400,
    "1d": 86400,
}
MAX_FUTURE_SKEW_SECONDS = 60
MALFORMED_DEGRADED_THRESHOLD = 3


def normalize_symbol(symbol: str) -> str:
    return symbol.replace("USDT", "usdt").lower()


def build_stream_name(symbol: str, timeframe: str) -> str:
    return f"{normalize_symbol(symbol)}@kline_{BINANCE_INTERVAL_MAP[timeframe]}"


def build_multi_stream_url(streams: list[str]) -> str:
    return f"{BINANCE_WS_BASE}?streams={'/'.join(streams)}"


def ohlcv_from_kline(kline: dict) -> dict | None:
    try:
        if not isinstance(kline, dict):
            return None
        k = kline["k"]
        if not isinstance(k, dict):
            return None
        open_ms = float(k["t"])
        open_s, high_s, low_s, close_s, volume_s = (
            k["o"],
            k["h"],
            k["l"],
            k["c"],
            k["v"],
        )
        open_f, high_f, low_f, close_f, volume_f = (
            float(open_s),
            float(high_s),
            float(low_s),
            float(close_s),
            float(volume_s),
        )
        values = (open_ms, open_f, high_f, low_f, close_f, volume_f)
        if not all(math.isfinite(v) for v in values):
            return None
        if open_ms <= 0 or min(open_f, high_f, low_f, close_f) <= 0:
            return None
        if volume_f < 0 or high_f < low_f:
            return None
        return {
            "timestamp": datetime.fromtimestamp(open_ms / 1000, tz=timezone.utc),
            "open": open_f,
            "high": high_f,
            "low": low_f,
            "close": close_f,
            "volume": volume_f,
            "symbol": str(k["s"]),
            "timeframe": str(k["i"]),
            "is_final": bool(k["x"]),
        }
    except (KeyError, ValueError, TypeError, OverflowError, OSError):
        return None


@dataclass
class StreamState:
    symbol: str
    timeframe: str
    latest_candle: dict | None = None
    last_update: float = 0.0
    reconnect_count: int = 0


class BinanceWSStreamer:
    """
    Manages 30 Binance WebSocket streams (6 pairs x 5 timeframes).
    Auto-reconnects with exponential backoff. Provides callback-based
    and poll-based access to latest candle data.
    """

    def __init__(
        self,
        symbols: list[str],
        timeframes: list[str],
        csv_dir: str = "data/raw",
        reconnect_delay: float = 1.0,
        max_reconnect_delay: float = 60.0,
        on_candle: Callable | None = None,
        on_status: Callable[[str, str], None] | None = None,
    ):
        self.symbols = symbols
        self.timeframes = timeframes
        self.csv_dir = csv_dir
        self._reconnect_delay = reconnect_delay
        self._max_reconnect_delay = max_reconnect_delay
        self._on_candle = on_candle
        self._on_status = on_status

        self._streams: dict[str, StreamState] = {}
        for sym in symbols:
            for tf in timeframes:
                key = f"{sym}_{tf}"
                self._streams[key] = StreamState(symbol=sym, timeframe=tf)

        self._running = False
        self._ws = None
        self._task: asyncio.Task | None = None
        self._malformed_messages = 0
        self._received_valid_data_since_connect = False

    @property
    def stream_keys(self) -> list[str]:
        return list(self._streams.keys())

    def get_candle(self, symbol: str, timeframe: str) -> dict | None:
        key = f"{symbol}_{timeframe}"
        state = self._streams.get(key)
        if state is None:
            return None

        now = time.time()
        max_age = FRESHNESS_LIMITS.get(timeframe, 300)
        if now - state.last_update > max_age * 2:
            return None

        return state.latest_candle

    def get_all_candles(self) -> dict[str, dict | None]:
        return {key: self.get_candle(s, tf) for key, (s, tf) in
                [(k, (v.symbol, v.timeframe)) for k, v in self._streams.items()]}

    @property
    def is_connected(self) -> bool:
        return self._ws is not None and self._running

    async def start(self):
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._run())

    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        if self._ws:
            await self._ws.close()
            self._ws = None
        self._notify_status("DISCONNECTED", "stopped")

    def _notify_status(self, status: str, detail: str = "") -> None:
        if not self._on_status:
            return
        try:
            self._on_status(status, detail)
        except Exception:
            logger.exception("on_status callback failed for %s (%s)", status, detail)

    async def _run(self):
        delay = self._reconnect_delay
        while self._running:
            try:
                await self._connect_and_listen()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                # A connection that delivered verified data had a healthy
                # session; restart backoff at the base delay if it later drops
                # so a long outage after recovery does not jump to max delay.
                if self._received_valid_data_since_connect:
                    delay = self._reconnect_delay
                self._notify_status("DEGRADED", f"error:{type(exc).__name__}")
                logger.exception("WebSocket error, reconnecting in %.1fs", delay)
            else:
                if not self._running:
                    break
                # A clean server-side close is still a disconnect. Back off
                # before reconnecting so an accepting-but-closing endpoint
                # cannot spin the process in a tight loop.
                self._notify_status("DEGRADED", "closed")
                logger.warning("WebSocket closed, reconnecting in %.1fs", delay)
                delay = self._reconnect_delay

            await asyncio.sleep(delay)
            delay = min(delay * 2, self._max_reconnect_delay)

    async def _connect_and_listen(self):
        streams = []
        for sym in self.symbols:
            for tf in self.timeframes:
                streams.append(build_stream_name(sym, tf))

        url = build_multi_stream_url(streams)
        self._received_valid_data_since_connect = False
        async with websockets.connect(url, ping_interval=20, ping_timeout=10) as ws:
            self._ws = ws
            # A socket handshake is not proof of fresh market data. Stay
            # DEGRADED until the first valid, current kline is accepted.
            self._notify_status(
                "DEGRADED", f"connected_awaiting_data:streams={len(streams)}"
            )
            logger.info("Connected to Binance WebSocket: %d streams", len(streams))
            try:
                async for raw in ws:
                    if not self._running:
                        break
                    try:
                        msg = json.loads(raw)
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        self._record_malformed()
                        continue
                    self._handle_message(msg)
            finally:
                # The socket is no longer usable when the context exits or
                # raises; never report is_connected=True during reconnect
                # backoff, otherwise REST fallback would be suppressed.
                self._ws = None

    def _record_malformed(self) -> None:
        self._malformed_messages += 1
        if self._malformed_messages >= MALFORMED_DEGRADED_THRESHOLD:
            self._notify_status("DEGRADED", "malformed_messages")

    def _handle_message(self, msg: dict):
        data = msg.get("data", msg) if isinstance(msg, dict) else None
        candle = ohlcv_from_kline(data) if data is not None else None
        if candle is None:
            self._record_malformed()
            return

        symbol = candle["symbol"]
        timeframe = candle["timeframe"]
        key = f"{symbol}_{timeframe}"
        state = self._streams.get(key)
        if state is None:
            return

        now = time.time()
        interval = TIMEFRAME_SECONDS.get(timeframe)
        if interval is not None:
            age = now - candle["timestamp"].timestamp()
            if age > interval * 2:
                self._notify_status("DEGRADED", f"stale_timestamp:{key}")
                return
            if age < -MAX_FUTURE_SKEW_SECONDS:
                self._notify_status("DEGRADED", f"future_timestamp:{key}")
                return

        self._malformed_messages = 0
        state.latest_candle = candle
        state.last_update = now
        if not self._received_valid_data_since_connect:
            self._received_valid_data_since_connect = True
            self._notify_status("LIVE", f"streams={len(self._streams)}")

        if candle["is_final"]:
            self._save_candle_to_csv(candle)

        if self._on_candle:
            try:
                self._on_candle(candle)
            except Exception:
                logger.exception("on_candle callback failed for %s", key)

    def _save_candle_to_csv(self, candle: dict):
        ts = candle["timestamp"].strftime("%Y%m%d_%H%M%S")
        symbol = candle["symbol"]
        tf = candle["timeframe"]
        filename = f"{ts}_crypto_ws_{symbol}_{tf}.csv"
        filepath = Path(self.csv_dir) / filename

        try:
            filepath.parent.mkdir(parents=True, exist_ok=True)
            write_header = not filepath.exists()
            with open(filepath, "a", newline="") as f:
                writer = csv.writer(f)
                if write_header:
                    writer.writerow(["timestamp", "open", "high", "low", "close", "volume"])
                writer.writerow([
                    candle["timestamp"].isoformat(),
                    candle["open"],
                    candle["high"],
                    candle["low"],
                    candle["close"],
                    candle["volume"],
                ])
        except OSError:
            logger.exception("Failed to save candle CSV: %s", filename)
