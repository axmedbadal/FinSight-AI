"""Optional live public market-data connectivity check (no credentials).

Skipped unless ``RUN_LIVE_MARKET_DATA_TESTS=1``. This is a connectivity probe,
not proof of production reliability: it performs one short public REST and
WebSocket interaction against Binance/Yahoo and reports failures as skips or
assertions for manual evidence collection. It never places orders.
"""

from __future__ import annotations

import asyncio
import json
import os
import time

import aiohttp
import pytest

pytestmark = pytest.mark.integration


def _live_enabled() -> bool:
    return os.environ.get("RUN_LIVE_MARKET_DATA_TESTS", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }


@pytest.mark.asyncio
async def test_binance_public_rest_klines_reachable() -> None:
    if not _live_enabled():
        pytest.skip("RUN_LIVE_MARKET_DATA_TESTS not enabled")

    timeout = aiohttp.ClientTimeout(total=15)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(
                "https://api.binance.com/api/v3/klines",
                params={"symbol": "BTCUSDT", "interval": "5m", "limit": 2},
            ) as response:
                if response.status in (451, 403):
                    pytest.skip(f"Binance REST unavailable from this network: HTTP {response.status}")
                assert response.status == 200
                payload = await response.json()
    except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
        pytest.skip(f"Binance REST unreachable: {type(exc).__name__}")

    assert isinstance(payload, list) and len(payload) == 2
    assert float(payload[-1][4]) > 0
    # Timestamps are milliseconds and should not be in the far future.
    assert int(payload[-1][0]) <= int(time.time() * 1000) + 60_000


@pytest.mark.asyncio
async def test_binance_public_ws_subscription_receives_kline() -> None:
    if not _live_enabled():
        pytest.skip("RUN_LIVE_MARKET_DATA_TESTS not enabled")

    import websockets

    url = "wss://stream.binance.com:9443/stream?streams=btcusdt@kline_1m"

    async def _recv_once() -> str:
        async with websockets.connect(url, ping_interval=20, ping_timeout=10) as ws:
            return await ws.recv()

    try:
        raw = await asyncio.wait_for(_recv_once(), timeout=20)
    except Exception as exc:  # network unavailability is reported as skip
        pytest.skip(f"Binance WebSocket unreachable: {type(exc).__name__}")

    msg = json.loads(raw)
    k = msg["data"]["k"]
    assert k["s"] == "BTCUSDT"
    assert k["i"] == "1m"
    assert float(k["c"]) > 0


@pytest.mark.asyncio
async def test_yahoo_public_chart_endpoint_reachable() -> None:
    if not _live_enabled():
        pytest.skip("RUN_LIVE_MARKET_DATA_TESTS not enabled")

    timeout = aiohttp.ClientTimeout(total=15)
    headers = {"User-Agent": "Mozilla/5.0 (compatible; FinSightAI/1.2 validation)"}
    try:
        async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
            async with session.get(
                "https://query1.finance.yahoo.com/v8/finance/chart/AAPL",
                params={"range": "5d", "interval": "1d"},
            ) as response:
                if response.status == 429:
                    pytest.skip("Yahoo Finance rate-limited this probe: HTTP 429")
                assert response.status == 200
                payload = await response.json()
    except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
        pytest.skip(f"Yahoo Finance unreachable: {type(exc).__name__}")

    result = payload["chart"]["result"][0]
    assert result["meta"]["symbol"] == "AAPL"
    assert result["timestamp"]
