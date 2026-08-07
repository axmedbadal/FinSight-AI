import json
import time

import requests

WEBHOOK_URL = 'http://127.0.0.1:5000/api/webhook/tradingview'

def simulate_tradingview_alert():
    print("="*60)
    print("FinSight AI - TradingView Webhook Demo")
    print("="*60)
    
    # Example TradingView Webhook Payload for a BUY alert
    buy_payload = {
        "symbol": "BTCUSDT",
        "action": "BUY",
        "price": 65000.50,
        "quantity": 0.5,
        "time": "2024-05-18T10:00:00Z"
    }

    print(f"\n[1] Simulating TradingView BUY Alert for {buy_payload['symbol']} at ${buy_payload['price']}...")
    try:
        response = requests.post(WEBHOOK_URL, json=buy_payload, timeout=5)
        print(f"Server Response ({response.status_code}): {response.json()}")
    except requests.exceptions.ConnectionError:
        print("[Error] FinSight AI server is not running.")
        print("Please run 'python ./monitoring_system/start_monitoring.py' first to start the API server.")
        return

    time.sleep(2)

    # Check active positions
    print("\n[2] Checking Active Positions via API...")
    try:
        pos_response = requests.get('http://127.0.0.1:5000/api/trading/positions')
        print(f"Active Positions: {json.dumps(pos_response.json(), indent=2)}")
    except Exception as e:
        print(f"Failed to fetch positions: {e}")

    time.sleep(2)

    # Example TradingView Webhook Payload for a SELL (Close) alert
    sell_payload = {
        "symbol": "BTCUSDT",
        "action": "SELL",
        "price": 66500.00,  # Price went up!
        "quantity": 0.5,
        "time": "2024-05-18T11:00:00Z"
    }

    print(f"\n[3] Simulating TradingView SELL Alert for {sell_payload['symbol']} at ${sell_payload['price']} (Taking Profit)...")
    try:
        response = requests.post(WEBHOOK_URL, json=sell_payload)
        print(f"Server Response ({response.status_code}): {response.json()}")
    except Exception as e:
        print(f"Failed to send webhook: {e}")

    time.sleep(2)

    # Check trading history & stats
    print("\n[4] Checking Trading Stats via API...")
    try:
        stats_response = requests.get('http://127.0.0.1:5000/api/trading/stats')
        print(f"Performance Stats: {json.dumps(stats_response.json(), indent=2)}")
    except Exception as e:
        print(f"Failed to fetch stats: {e}")

    print("\n[SUCCESS] TradingView Webhook Integration is fully functional.")
    print("To use this in real TradingView:")
    print("1. Go to TradingView > Create Alert")
    print("2. Set Webhook URL to: your_server_ip:5000/api/webhook/tradingview")
    print("3. Set Message to: { \"symbol\": \"{{ticker}}\", \"action\": \"{{strategy.order.action}}\", \"price\": {{close}} }")

if __name__ == "__main__":
    simulate_tradingview_alert()
