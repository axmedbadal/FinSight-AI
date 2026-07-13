# TradingView Webhook Integration Guide

## Overview
FinSight AI now includes a fully functional TradingView Webhook integration that allows you to execute trades in demo mode (Paper Trading Engine) based on your real TradingView alerts. 

## Configuration Steps

### 1. Start the System in Monitor Mode
Before receiving alerts, ensure your FinSight AI server is running:
```powershell
python ./monitoring_system/start_monitoring.py
```
*(Your server will listen on port 5000 by default)*

### 2. Configure TradingView Alert
Go to your TradingView chart and follow these steps to connect your strategy to FinSight AI:

1. Click on **Alerts** (Alt+A) -> **Create Alert**.
2. Go to the **Notifications** tab.
3. Check **Webhook URL** and enter your server's accessible IP and port:
   `http://<YOUR_SERVER_IP>:5000/api/webhook/tradingview`
4. Go to the **Settings** tab.
5. In the **Message** box, paste the following JSON payload exactly:

```json
{
  "symbol": "{{ticker}}",
  "action": "{{strategy.order.action}}",
  "price": {{close}},
  "quantity": 0.1
}
```

### 3. Verify Execution
Every time the TradingView alert fires:
- FinSight AI will receive the POST request.
- The `PaperTradingEngine` will open or close the simulated position at the requested price.
- The Dashboard UI will automatically reflect the executed trade via WebSocket (`trade_executed` event).
- You can review your equity curve and history under the **Monitoring Dashboard**.

## Testing the Integration locally
If you want to simulate a TradingView signal without actually using TradingView, you can run the built-in demo script:

```powershell
python tradingview_webhook_demo.py
```
This script acts exactly like TradingView, pushing a simulated `BUY` and `SELL` signal to verify the end-to-end execution pipeline.
