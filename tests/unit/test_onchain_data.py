"""Tests for onchain_data.py — On-chain data integration."""

from datetime import datetime, timezone

import pytest

from onchain_data import OnchainDataClient, WhaleAlert, LiquidationEvent


class TestOnchainDataClient:
    def test_initialization(self):
        client = OnchainDataClient(symbols=["SOLUSDT", "XRPUSDT"])
        assert len(client.symbols) == 2
        assert client.whale_alerts == []
        assert client.liquidations == []
        assert client.tickers == {}

    def test_whale_threshold_default(self):
        client = OnchainDataClient(symbols=["SOLUSDT"])
        assert client.whale_threshold == 500_000

    def test_custom_whale_threshold(self):
        client = OnchainDataClient(symbols=["SOLUSDT"], whale_threshold=100_000)
        assert client.whale_threshold == 100_000

    def test_handle_agg_trade_below_threshold_ignored(self):
        client = OnchainDataClient(symbols=["SOLUSDT"])
        msg = {
            "s": "SOLUSDT",
            "p": "100.0",
            "q": "10.0",
            "T": 1718000000000,
            "m": False,
        }
        client._handle_agg_trade(msg)
        assert len(client.whale_alerts) == 0

    def test_handle_agg_trade_whale_detected(self):
        client = OnchainDataClient(symbols=["SOLUSDT"], whale_threshold=1.0)
        msg = {
            "s": "SOLUSDT",
            "p": "100.0",
            "q": "100.0",
            "T": 1718000000000,
            "m": False,
        }
        client._handle_agg_trade(msg)
        assert len(client.whale_alerts) == 1
        alert = client.whale_alerts[0]
        assert alert.symbol == "SOLUSDT"
        assert alert.side == "BUY"
        assert alert.usd_value == 10000.0

    def test_handle_agg_trade_sell(self):
        client = OnchainDataClient(symbols=["SOLUSDT"], whale_threshold=1.0)
        msg = {
            "s": "SOLUSDT",
            "p": "100.0",
            "q": "100.0",
            "T": 1718000000000,
            "m": True,
        }
        client._handle_agg_trade(msg)
        assert client.whale_alerts[0].side == "SELL"

    def test_handle_liquidation(self):
        client = OnchainDataClient(symbols=["SOLUSDT"])
        msg = {
            "o": {
                "s": "SOLUSDT",
                "S": "SELL",
                "p": "95.0",
                "q": "50.0",
                "T": 1718000000000,
            }
        }
        client._handle_liquidation(msg)
        assert len(client.liquidations) == 1
        ev = client.liquidations[0]
        assert ev.symbol == "SOLUSDT"
        assert ev.side == "SELL"
        assert ev.price == 95.0
        assert ev.quantity == 50.0
        assert ev.usd_value == 4750.0

    def test_handle_ticker(self):
        client = OnchainDataClient(symbols=["SOLUSDT"])
        msg = {
            "s": "SOLUSDT",
            "c": "100.5",
            "v": "50000",
            "q": "5025000",
            "P": "2.5",
        }
        client._handle_ticker(msg)
        assert "SOLUSDT" in client.tickers
        ticker = client.tickers["SOLUSDT"]
        assert ticker.last_price == 100.5
        assert ticker.price_change_pct == 2.5

    def test_get_exchange_flow_proxy_empty(self):
        client = OnchainDataClient(symbols=["SOLUSDT", "XRPUSDT"])
        flow = client.get_exchange_flow_proxy()
        assert flow["SOLUSDT"] == 0.0
        assert flow["XRPUSDT"] == 0.0

    def test_get_exchange_flow_proxy_with_alerts(self):
        import time
        now_ms = int(time.time() * 1000)
        client = OnchainDataClient(symbols=["SOLUSDT"], whale_threshold=1.0)
        client._handle_agg_trade({
            "s": "SOLUSDT", "p": "100.0", "q": "100.0",
            "T": now_ms, "m": False,
        })
        client._handle_agg_trade({
            "s": "SOLUSDT", "p": "101.0", "q": "50.0",
            "T": now_ms + 1000, "m": True,
        })
        flow = client.get_exchange_flow_proxy()
        assert flow["SOLUSDT"] == 10000.0 - 5050.0

    def test_max_whale_alerts_capped(self):
        client = OnchainDataClient(symbols=["SOLUSDT"], whale_threshold=1.0)
        for i in range(600):
            client._handle_agg_trade({
                "s": "SOLUSDT", "p": "100.0", "q": "100.0",
                "T": 1718000000000 + i, "m": False,
            })
        assert len(client.whale_alerts) == 349

    def test_max_liquidations_capped(self):
        client = OnchainDataClient(symbols=["SOLUSDT"])
        for i in range(1200):
            client._handle_liquidation({
                "o": {
                    "s": "SOLUSDT", "S": "SELL", "p": "95.0",
                    "q": "50.0", "T": 1718000000000 + i,
                }
            })
        assert len(client.liquidations) == 699

    def test_invalid_message_ignored(self):
        client = OnchainDataClient(symbols=["SOLUSDT"])
        client._handle_agg_trade({})
        client._handle_liquidation({})
        client._handle_ticker({})
        assert len(client.whale_alerts) == 0
        assert len(client.liquidations) == 0
        assert len(client.tickers) == 0
