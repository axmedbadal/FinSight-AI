"""
On-chain data integration for FinSight AI v5.1.

Monitors whale transactions, exchange flows, and liquidation data
via Binance WebSocket streams. Provides configurable alerting and
graceful fallback when streams are unavailable.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional

import websockets

logger = logging.getLogger(__name__)

BINANCE_WS_BASE = "wss://stream.binance.com:9443/ws"

WHALE_USDT_THRESHOLD = 500_000


@dataclass
class WhaleAlert:
    symbol: str
    side: str
    price: float
    quantity: float
    usd_value: float
    timestamp: datetime


@dataclass
class LiquidationEvent:
    symbol: str
    side: str
    price: float
    quantity: float
    usd_value: float
    timestamp: datetime


@dataclass
class Ticker24hr:
    symbol: str
    last_price: float
    volume: float
    quote_volume: float
    price_change_pct: float


class OnchainDataClient:
    """
    Monitors on-chain signals via Binance WebSocket:
      - !forceOrder@arr  (liquidation orders)
      - <symbol>@aggTrade (large/whale trades)
      - <symbol>@ticker   (24hr rolling stats for exchange flow proxy)
    """

    def __init__(
        self,
        symbols: List[str],
        whale_threshold: float = WHALE_USDT_THRESHOLD,
        on_whale: Optional[Callable] = None,
        on_liquidation: Optional[Callable] = None,
        reconnect_delay: float = 5.0,
        max_reconnect_delay: float = 120.0,
    ):
        self.symbols = symbols
        self.whale_threshold = whale_threshold
        self._on_whale = on_whale
        self._on_liquidation = on_liquidation
        self._reconnect_delay = reconnect_delay
        self._max_reconnect_delay = max_reconnect_delay

        self.whale_alerts: List[WhaleAlert] = []
        self.liquidations: List[LiquidationEvent] = []
        self.tickers: Dict[str, Ticker24hr] = {}

        self._running = False
        self._tasks: List[asyncio.Task] = []

    async def start(self):
        if self._running:
            return
        self._running = True
        self._tasks = [
            asyncio.create_task(self._stream_liquidations()),
            asyncio.create_task(self._stream_agg_trades()),
            asyncio.create_task(self._stream_tickers()),
        ]

    async def stop(self):
        self._running = False
        for t in self._tasks:
            t.cancel()
            try:
                await t
            except asyncio.CancelledError:
                pass
        self._tasks.clear()

    async def _stream_liquidations(self):
        """Subscribe to !forceOrder@arr for all symbols via combined stream."""
        streams = [f"{s.lower()}@forceOrder" for s in self.symbols]
        url = f"{BINANCE_WS_BASE}/{'/'.join(streams)}"
        await self._ws_loop(url, self._handle_liquidation)

    async def _stream_agg_trades(self):
        """Subscribe to aggregate trade streams for whale detection."""
        streams = [f"{s.lower()}@aggTrade" for s in self.symbols]
        url = f"{BINANCE_WS_BASE}/{'/'.join(streams)}"
        await self._ws_loop(url, self._handle_agg_trade)

    async def _stream_tickers(self):
        """Subscribe to 24hr ticker for exchange flow proxy."""
        streams = [f"{s.lower()}@ticker" for s in self.symbols]
        url = f"{BINANCE_WS_BASE}/{'/'.join(streams)}"
        await self._ws_loop(url, self._handle_ticker)

    async def _ws_loop(self, url: str, handler):
        delay = self._reconnect_delay
        while self._running:
            try:
                async with websockets.connect(url, ping_interval=20, ping_timeout=10) as ws:
                    delay = self._reconnect_delay
                    async for raw in ws:
                        if not self._running:
                            return
                        try:
                            msg = json.loads(raw)
                            handler(msg)
                        except json.JSONDecodeError:
                            continue
            except asyncio.CancelledError:
                break
            except Exception:
                logger.warning("On-chain stream disconnected, reconnecting in %.1fs", delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, self._max_reconnect_delay)

    def _handle_liquidation(self, msg: dict):
        try:
            o = msg.get("o", msg)
            ev = LiquidationEvent(
                symbol=o["s"],
                side=o["S"],
                price=float(o["p"]),
                quantity=float(o["q"]),
                usd_value=float(o["p"]) * float(o["q"]),
                timestamp=datetime.fromtimestamp(o["T"] / 1000, tz=timezone.utc),
            )
            self.liquidations.append(ev)
            if len(self.liquidations) > 1000:
                self.liquidations = self.liquidations[-500:]
            if self._on_liquidation:
                self._on_liquidation(ev)
        except (KeyError, ValueError, TypeError):
            pass

    def _handle_agg_trade(self, msg: dict):
        try:
            price = float(msg["p"])
            qty = float(msg["q"])
            usd_value = price * qty
            if usd_value >= self.whale_threshold:
                alert = WhaleAlert(
                    symbol=msg["s"],
                    side="BUY" if msg["m"] is False else "SELL",
                    price=price,
                    quantity=qty,
                    usd_value=usd_value,
                    timestamp=datetime.fromtimestamp(msg["T"] / 1000, tz=timezone.utc),
                )
                self.whale_alerts.append(alert)
                if len(self.whale_alerts) > 500:
                    self.whale_alerts = self.whale_alerts[-250:]
                if self._on_whale:
                    self._on_whale(alert)
        except (KeyError, ValueError, TypeError):
            pass

    def _handle_ticker(self, msg: dict):
        try:
            self.tickers[msg["s"]] = Ticker24hr(
                symbol=msg["s"],
                last_price=float(msg["c"]),
                volume=float(msg["v"]),
                quote_volume=float(msg["q"]),
                price_change_pct=float(msg["P"]),
            )
        except (KeyError, ValueError, TypeError):
            pass

    def get_exchange_flow_proxy(self) -> Dict[str, float]:
        """Returns net flow proxy per symbol based on recent whale activity."""
        if not self.whale_alerts:
            return {s: 0.0 for s in self.symbols}

        cutoff = time.time() - 3600
        flow: Dict[str, float] = {}
        for alert in self.whale_alerts:
            if alert.timestamp.timestamp() < cutoff:
                continue
            sym = alert.symbol
            sign = 1.0 if alert.side == "BUY" else -1.0
            flow[sym] = flow.get(sym, 0.0) + sign * alert.usd_value

        for s in self.symbols:
            flow.setdefault(s, 0.0)

        return flow
