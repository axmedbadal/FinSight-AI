# API Documentation

Complete REST API and WebSocket API documentation for the FinSight AI Trading System.

## 📋 Table of Contents

- [API Overview](#-api-overview)
- [Authentication](#-authentication)
- [REST API Reference](#-rest-api-reference)
- [WebSocket API](#-websocket-api)
- [Data Formats](#-data-formats)
- [Error Handling](#-error-handling)
- [Rate Limiting](#-rate-limiting)
- [SDK Examples](#-sdk-examples)
- [Postman Collection](#-postman-collection)

## 🌐 API Overview

### Base URLs
- **Production**: `https://api.finsight-ai.com/v1`
- **Development**: `http://localhost:8080/v1`
- **WebSocket**: `wss://api.finsight-ai.com/ws/v1` (production)

### API Versioning
- Current version: `v1`
- Versioning strategy: URL path versioning
- Backward compatibility maintained for 6 months

### Response Format
All API responses follow a consistent JSON structure:

```json
{
    "success": true,
    "data": {...},
    "message": "Operation completed successfully",
    "timestamp": "2024-11-06T10:30:00Z",
    "request_id": "uuid-string"
}
```

### Error Response Format
```json
{
    "success": false,
    "error": {
        "code": "INVALID_SYMBOL",
        "message": "The specified symbol is not supported",
        "details": {
            "symbol": "INVALID",
            "supported_symbols": ["AAPL", "GOOGL", "BTCUSDT"]
        }
    },
    "timestamp": "2024-11-06T10:30:00Z",
    "request_id": "uuid-string"
}
```

## 🔐 Authentication

### API Key Authentication

#### Getting API Keys
1. Register at [finsight-ai.com](https://finsight-ai.com)
2. Navigate to API Keys section
3. Generate new API key with required permissions

#### Using API Keys
Include the API key in the `Authorization` header:

```bash
curl -H "Authorization: Bearer YOUR_API_KEY" \
     https://api.finsight-ai.com/v1/portfolios
```

```python
import requests

headers = {
    "Authorization": "Bearer YOUR_API_KEY",
    "Content-Type": "application/json"
}

response = requests.get(
    "https://api.finsight-ai.com/v1/portfolios",
    headers=headers
)
```

### JWT Token Authentication

#### Login Endpoint
```http
POST /v1/auth/login
Content-Type: application/json

{
    "username": "your_username",
    "password": "your_password"
}
```

#### Response
```json
{
    "success": true,
    "data": {
        "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
        "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
        "token_type": "Bearer",
        "expires_in": 3600
    }
}
```

#### Using JWT Tokens
```bash
curl -H "Authorization: Bearer YOUR_JWT_TOKEN" \
     https://api.finsight-ai.com/v1/portfolios
```

#### Token Refresh
```http
POST /v1/auth/refresh
Content-Type: application/json

{
    "refresh_token": "your_refresh_token"
}
```

### Permission Levels

| Permission | Description | Endpoints |
|------------|-------------|-----------|
| `read` | Read-only access | GET endpoints |
| `write` | Modify data | POST, PUT, DELETE endpoints |
| `trading` | Execute trades | Trading endpoints |
| `admin` | Full access | All endpoints including user management |

## 🔌 REST API Reference

### Portfolios

#### List Portfolios
```http
GET /v1/portfolios
```

**Query Parameters:**
- `limit` (integer): Number of portfolios to return (default: 50, max: 100)
- `offset` (integer): Offset for pagination (default: 0)
- `user_id` (integer): Filter by user ID

**Response:**
```json
{
    "success": true,
    "data": {
        "portfolios": [
            {
                "id": 1,
                "name": "Conservative Portfolio",
                "description": "Low-risk stock portfolio",
                "initial_capital": 100000.00,
                "current_value": 105500.25,
                "total_return": 0.055,
                "created_at": "2024-01-15T10:00:00Z",
                "user_id": 1
            }
        ],
        "pagination": {
            "total": 1,
            "limit": 50,
            "offset": 0,
            "has_more": false
        }
    }
}
```

#### Get Portfolio
```http
GET /v1/portfolios/{portfolio_id}
```

**Response:**
```json
{
    "success": true,
    "data": {
        "id": 1,
        "name": "Conservative Portfolio",
        "description": "Low-risk stock portfolio",
        "initial_capital": 100000.00,
        "current_value": 105500.25,
        "total_return": 0.055,
        "daily_return": 0.002,
        "weekly_return": 0.015,
        "monthly_return": 0.035,
        "ytd_return": 0.055,
        "sharpe_ratio": 1.25,
        "max_drawdown": 0.08,
        "volatility": 0.12,
        "win_rate": 0.65,
        "profit_factor": 1.8,
        "created_at": "2024-01-15T10:00:00Z",
        "updated_at": "2024-11-06T10:30:00Z",
        "user_id": 1,
        "positions": [...],
        "trades": [...]
    }
}
```

#### Create Portfolio
```http
POST /v1/portfolios
Content-Type: application/json

{
    "name": "My Trading Portfolio",
    "description": "Automated trading strategy",
    "initial_capital": 50000.00
}
```

#### Update Portfolio
```http
PUT /v1/portfolios/{portfolio_id}
Content-Type: application/json

{
    "name": "Updated Portfolio Name",
    "description": "Updated description"
}
```

#### Delete Portfolio
```http
DELETE /v1/portfolios/{portfolio_id}
```

### Positions

#### List Positions
```http
GET /v1/positions?portfolio_id={portfolio_id}&status=open
```

**Query Parameters:**
- `portfolio_id` (integer): Filter by portfolio ID
- `status` (string): Filter by status (`open`, `closed`, `all`)
- `symbol` (string): Filter by symbol
- `limit` (integer): Number of positions to return
- `offset` (integer): Offset for pagination

**Response:**
```json
{
    "success": true,
    "data": {
        "positions": [
            {
                "id": 1,
                "portfolio_id": 1,
                "symbol": "AAPL",
                "quantity": 100,
                "entry_price": 150.25,
                "current_price": 155.80,
                "market_value": 15580.00,
                "unrealized_pnl": 555.00,
                "unrealized_pnl_percent": 0.0369,
                "entry_time": "2024-11-01T14:30:00Z",
                "exit_time": null,
                "status": "open",
                "side": "long",
                "stop_loss": 145.00,
                "take_profit": 165.00
            }
        ],
        "summary": {
            "total_positions": 5,
            "total_value": 75000.00,
            "total_unrealized_pnl": 2500.00,
            "total_unrealized_pnl_percent": 0.034
        }
    }
}
```

#### Get Position
```http
GET /v1/positions/{position_id}
```

#### Create Position
```http
POST /v1/positions
Content-Type: application/json

{
    "portfolio_id": 1,
    "symbol": "AAPL",
    "quantity": 100,
    "entry_price": 150.25,
    "side": "long",
    "stop_loss": 145.00,
    "take_profit": 165.00
}
```

#### Close Position
```http
POST /v1/positions/{position_id}/close
Content-Type: application/json

{
    "exit_price": 155.80,
    "exit_time": "2024-11-06T15:45:00Z",
    "reason": "profit_target"
}
```

### Trades

#### List Trades
```http
GET /v1/trades?portfolio_id={portfolio_id}&symbol={symbol}&start_date={start_date}&end_date={end_date}
```

**Query Parameters:**
- `portfolio_id` (integer): Filter by portfolio
- `symbol` (string): Filter by symbol
- `side` (string): Filter by side (`buy`, `sell`)
- `start_date` (date): Start date filter (YYYY-MM-DD)
- `end_date` (date): End date filter (YYYY-MM-DD)
- `limit` (integer): Number of trades to return
- `offset` (integer): Offset for pagination

**Response:**
```json
{
    "success": true,
    "data": {
        "trades": [
            {
                "id": 1,
                "position_id": 1,
                "symbol": "AAPL",
                "side": "buy",
                "quantity": 100,
                "price": 150.25,
                "value": 15025.00,
                "commission": 5.25,
                "timestamp": "2024-11-01T14:30:00Z",
                "trade_type": "market"
            }
        ],
        "summary": {
            "total_trades": 25,
            "total_buy_value": 125000.00,
            "total_sell_value": 127500.00,
            "total_commission": 87.50,
            "realized_pnl": 2412.50
        }
    }
}
```

#### Get Trade
```http
GET /v1/trades/{trade_id}
```

#### Execute Trade (Simulation)
```http
POST /v1/trades
Content-Type: application/json

{
    "portfolio_id": 1,
    "symbol": "AAPL",
    "side": "buy",
    "quantity": 100,
    "order_type": "market",
    "price": 150.25,
    "time_in_force": "GTC",
    "notes": "Signal-based buy order"
}
```

### Signals

#### List Signals
```http
GET /v1/signals?symbol={symbol}&start_date={start_date}&end_date={end_date}&limit={limit}
```

**Response:**
```json
{
    "success": true,
    "data": {
        "signals": [
            {
                "id": "sig_123",
                "symbol": "AAPL",
                "timestamp": "2024-11-06T15:00:00Z",
                "signal_type": "buy",
                "strength": 0.85,
                "confidence": 0.92,
                "model_version": "lstm_v2.1",
                "price": 155.80,
                "features": {
                    "rsi": 65.2,
                    "macd": 1.25,
                    "bb_position": 0.7
                },
                "metadata": {
                    "volume": 2500000,
                    "volatility": 0.25
                }
            }
        ],
        "statistics": {
            "total_signals": 150,
            "buy_signals": 75,
            "sell_signals": 45,
            "hold_signals": 30,
            "accuracy": 0.68,
            "average_strength": 0.72
        }
    }
}
```

#### Generate Signal
```http
POST /v1/signals/generate
Content-Type: application/json

{
    "symbol": "AAPL",
    "timeframe": "1h",
    "model_type": "lstm",
    "features": ["all"]
}
```

#### Get Latest Signal
```http
GET /v1/signals/latest/{symbol}
```

**Response:**
```json
{
    "success": true,
    "data": {
        "signal": {
            "symbol": "AAPL",
            "timestamp": "2024-11-06T15:00:00Z",
            "signal_type": "buy",
            "strength": 0.85,
            "confidence": 0.92,
            "price": 155.80,
            "target_price": 165.00,
            "stop_loss": 145.00,
            "risk_reward_ratio": 2.0
        }
    }
}
```

### Market Data

#### Get Current Price
```http
GET /v1/market-data/{symbol}/price
```

**Response:**
```json
{
    "success": true,
    "data": {
        "symbol": "AAPL",
        "price": 155.80,
        "change": 2.30,
        "change_percent": 0.0150,
        "volume": 45234567,
        "timestamp": "2024-11-06T15:00:00Z",
        "source": "yahoo_finance"
    }
}
```

#### Get Historical Data
```http
GET /v1/market-data/{symbol}/history?timeframe={timeframe}&start_date={start_date}&end_date={end_date}
```

**Query Parameters:**
- `timeframe` (string): `1m`, `5m`, `15m`, `1h`, `4h`, `1d`
- `start_date` (date): Start date (YYYY-MM-DD)
- `end_date` (date): End date (YYYY-MM-DD)
- `limit` (integer): Maximum number of records

**Response:**
```json
{
    "success": true,
    "data": {
        "symbol": "AAPL",
        "timeframe": "1h",
        "data": [
            {
                "timestamp": "2024-11-06T14:00:00Z",
                "open": 154.50,
                "high": 156.20,
                "low": 154.25,
                "close": 155.80,
                "volume": 1250000
            }
        ],
        "metadata": {
            "total_records": 8760,
            "start_date": "2024-01-01",
            "end_date": "2024-11-06",
            "source": "yahoo_finance"
        }
    }
}
```

#### Get Quote
```http
GET /v1/market-data/{symbol}/quote
```

### Models

#### List Models
```http
GET /v1/models?symbol={symbol}
```

**Response:**
```json
{
    "success": true,
    "data": {
        "models": [
            {
                "name": "lstm_aapl_v2.1",
                "symbol": "AAPL",
                "type": "lstm",
                "version": "2.1",
                "status": "active",
                "accuracy": 0.68,
                "precision": 0.72,
                "recall": 0.65,
                "f1_score": 0.68,
                "training_date": "2024-11-01T10:00:00Z",
                "last_prediction": "2024-11-06T15:00:00Z",
                "performance_metrics": {
                    "sharpe_ratio": 1.25,
                    "max_drawdown": 0.08,
                    "win_rate": 0.65
                }
            }
        ]
    }
}
```

#### Get Model Performance
```http
GET /v1/models/{model_name}/performance
```

**Response:**
```json
{
    "success": true,
    "data": {
        "model_name": "lstm_aapl_v2.1",
        "training_metrics": {
            "accuracy": 0.68,
            "precision": 0.72,
            "recall": 0.65,
            "f1_score": 0.68,
            "loss": 0.45
        },
        "backtest_metrics": {
            "total_return": 0.125,
            "sharpe_ratio": 1.25,
            "max_drawdown": 0.08,
            "win_rate": 0.65,
            "profit_factor": 1.8,
            "total_trades": 250
        },
        "live_metrics": {
            "accuracy": 0.64,
            "total_signals": 1000,
            "last_updated": "2024-11-06T10:00:00Z"
        }
    }
}
```

#### Train Model
```http
POST /v1/models/{symbol}/train
Content-Type: application/json

{
    "model_type": "lstm",
    "parameters": {
        "sequence_length": 60,
        "epochs": 100,
        "batch_size": 32,
        "learning_rate": 0.001
    },
    "features": ["technical", "sentiment"],
    "validation_split": 0.2
}
```

### Analysis

#### Get Performance Analysis
```http
GET /v1/analysis/performance?portfolio_id={portfolio_id}&period={period}
```

**Query Parameters:**
- `period` (string): `1d`, `1w`, `1m`, `3m`, `6m`, `1y`, `all`

**Response:**
```json
{
    "success": true,
    "data": {
        "portfolio_id": 1,
        "period": "1m",
        "metrics": {
            "total_return": 0.035,
            "annualized_return": 0.42,
            "sharpe_ratio": 1.25,
            "sortino_ratio": 1.68,
            "max_drawdown": 0.08,
            "volatility": 0.12,
            "beta": 1.05,
            "alpha": 0.02
        },
        "returns": {
            "daily": [0.001, -0.002, 0.003, ...],
            "weekly": [0.005, -0.001, 0.008, ...],
            "monthly": [0.015, 0.025, -0.005, ...]
        },
        "benchmark_comparison": {
            "benchmark": "SPY",
            "outperformance": 0.015,
            "correlation": 0.85
        }
    }
}
```

#### Get Risk Analysis
```http
GET /v1/analysis/risk?portfolio_id={portfolio_id}
```

**Response:**
```json
{
    "success": true,
    "data": {
        "portfolio_id": 1,
        "var_analysis": {
            "1_day_var": 2500.00,
            "5_day_var": 5500.00,
            "confidence_level": 0.95,
            "method": "historical"
        },
        "position_risk": [
            {
                "symbol": "AAPL",
                "weight": 0.25,
                "var_contribution": 625.00,
                "correlation": 0.85
            }
        ],
        "sector_allocation": {
            "technology": 0.40,
            "healthcare": 0.25,
            "financial": 0.20,
            "consumer": 0.15
        },
        "risk_metrics": {
            "concentration_risk": 0.15,
            "correlation_risk": 0.72,
            "leverage_ratio": 1.0
        }
    }
}
```

#### Run Backtest
```http
POST /v1/analysis/backtest
Content-Type: application/json

{
    "portfolio_id": 1,
    "strategy": {
        "name": "Momentum Strategy",
        "parameters": {
            "lookback_period": 20,
            "entry_threshold": 0.02,
            "exit_threshold": 0.01
        }
    },
    "start_date": "2023-01-01",
    "end_date": "2024-11-06",
    "initial_capital": 100000.00,
    "commission": 0.0005,
    "slippage": 0.001
}
```

### Monitoring

#### System Health
```http
GET /v1/monitoring/health
```

**Response:**
```json
{
    "success": true,
    "data": {
        "status": "healthy",
        "timestamp": "2024-11-06T15:00:00Z",
        "components": {
            "database": {"status": "healthy", "response_time": 5},
            "ml_service": {"status": "healthy", "response_time": 45},
            "data_collector": {"status": "healthy", "response_time": 120},
            "signal_generator": {"status": "healthy", "response_time": 25}
        },
        "metrics": {
            "cpu_usage": 35.2,
            "memory_usage": 68.5,
            "disk_usage": 45.0,
            "network_latency": 12
        }
    }
}
```

#### System Metrics
```http
GET /v1/monitoring/metrics?type={type}&period={period}
```

**Query Parameters:**
- `type` (string): `system`, `performance`, `trading`
- `period` (string): `1h`, `24h`, `7d`, `30d`

**Response:**
```json
{
    "success": true,
    "data": {
        "type": "performance",
        "period": "24h",
        "metrics": [
            {
                "timestamp": "2024-11-06T15:00:00Z",
                "metric": "portfolio_return",
                "value": 0.0025,
                "unit": "percentage"
            }
        ]
    }
}
```

#### Active Alerts
```http
GET /v1/monitoring/alerts?status=active&severity=warning
```

**Response:**
```json
{
    "success": true,
    "data": {
        "alerts": [
            {
                "id": "alert_123",
                "title": "High Drawdown Detected",
                "description": "Portfolio drawdown exceeded 10% threshold",
                "severity": "warning",
                "category": "risk",
                "timestamp": "2024-11-06T14:30:00Z",
                "status": "active",
                "acknowledged": false
            }
        ],
        "summary": {
            "total_alerts": 5,
            "critical": 1,
            "warning": 3,
            "info": 1
        }
    }
}
```

## 🔗 WebSocket API

### Connection

#### WebSocket URL
- **Production**: `wss://api.finsight-ai.com/ws/v1`
- **Development**: `ws://localhost:8080/ws/v1`

#### Authentication
Connect with API key or JWT token:

```javascript
const ws = new WebSocket('wss://api.finsight-ai.com/ws/v1?token=YOUR_API_KEY');

// Or with JWT
const ws = new WebSocket('wss://api.finsight-ai.com/ws/v1?jwt=YOUR_JWT_TOKEN');
```

#### Connection Example
```javascript
class FinSightWS {
    constructor(apiKey) {
        this.apiKey = apiKey;
        this.ws = null;
        this.reconnectAttempts = 0;
        this.maxReconnectAttempts = 5;
    }
    
    connect() {
        this.ws = new WebSocket(`wss://api.finsight-ai.com/ws/v1?token=${this.apiKey}`);
        
        this.ws.onopen = () => {
            console.log('WebSocket connected');
            this.reconnectAttempts = 0;
        };
        
        this.ws.onmessage = (event) => {
            const message = JSON.parse(event.data);
            this.handleMessage(message);
        };
        
        this.ws.onclose = () => {
            console.log('WebSocket disconnected');
            this.attemptReconnect();
        };
        
        this.ws.onerror = (error) => {
            console.error('WebSocket error:', error);
        };
    }
    
    attemptReconnect() {
        if (this.reconnectAttempts < this.maxReconnectAttempts) {
            this.reconnectAttempts++;
            console.log(`Reconnecting... (${this.reconnectAttempts}/${this.maxReconnectAttempts})`);
            setTimeout(() => this.connect(), 5000 * this.reconnectAttempts);
        }
    }
}
```

### Message Format

#### Client to Server
```json
{
    "action": "subscribe",
    "channel": "market_data",
    "symbol": "AAPL",
    "timeframe": "1h"
}
```

#### Server to Client
```json
{
    "type": "market_data",
    "timestamp": "2024-11-06T15:00:00Z",
    "data": {
        "symbol": "AAPL",
        "price": 155.80,
        "change": 2.30,
        "volume": 45234567
    }
}
```

### Channels

#### Market Data Channel
```javascript
// Subscribe to real-time price updates
ws.send(JSON.stringify({
    "action": "subscribe",
    "channel": "market_data",
    "symbol": "AAPL",
    "timeframe": "1m"
}));

// Unsubscribe
ws.send(JSON.stringify({
    "action": "unsubscribe",
    "channel": "market_data",
    "symbol": "AAPL"
}));
```

**Messages:**
```json
{
    "type": "market_data",
    "timestamp": "2024-11-06T15:00:00Z",
    "data": {
        "symbol": "AAPL",
        "open": 154.50,
        "high": 156.20,
        "low": 154.25,
        "close": 155.80,
        "volume": 1250000
    }
}
```

#### Signals Channel
```javascript
// Subscribe to trading signals
ws.send(JSON.stringify({
    "action": "subscribe",
    "channel": "signals",
    "symbols": ["AAPL", "GOOGL", "BTCUSDT"]
}));
```

**Messages:**
```json
{
    "type": "signal",
    "timestamp": "2024-11-06T15:00:00Z",
    "data": {
        "symbol": "AAPL",
        "signal_type": "buy",
        "strength": 0.85,
        "confidence": 0.92,
        "price": 155.80,
        "model_version": "lstm_v2.1"
    }
}
```

#### Portfolio Updates Channel
```javascript
// Subscribe to portfolio updates
ws.send(JSON.stringify({
    "action": "subscribe",
    "channel": "portfolio_updates",
    "portfolio_id": 1
}));
```

**Messages:**
```json
{
    "type": "portfolio_update",
    "timestamp": "2024-11-06T15:00:00Z",
    "data": {
        "portfolio_id": 1,
        "total_value": 105500.25,
        "daily_return": 0.0025,
        "positions": [...],
        "alerts": [...]
    }
}
```

#### Alerts Channel
```javascript
// Subscribe to alerts
ws.send(JSON.stringify({
    "action": "subscribe",
    "channel": "alerts",
    "severity": ["warning", "critical"]
}));
```

**Messages:**
```json
{
    "type": "alert",
    "timestamp": "2024-11-06T14:30:00Z",
    "data": {
        "id": "alert_123",
        "title": "High Drawdown Detected",
        "description": "Portfolio drawdown exceeded 10% threshold",
        "severity": "warning",
        "category": "risk"
    }
}
```

#### System Status Channel
```javascript
// Subscribe to system status updates
ws.send(JSON.stringify({
    "action": "subscribe",
    "channel": "system_status"
}));
```

**Messages:**
```json
{
    "type": "system_status",
    "timestamp": "2024-11-06T15:00:00Z",
    "data": {
        "status": "healthy",
        "components": {
            "database": "healthy",
            "ml_service": "healthy",
            "data_collector": "healthy"
        },
        "metrics": {
            "cpu_usage": 35.2,
            "memory_usage": 68.5
        }
    }
}
```

### WebSocket Methods

#### Subscribe
```javascript
ws.send(JSON.stringify({
    "action": "subscribe",
    "channel": "market_data",
    "symbol": "AAPL"
}));
```

#### Unsubscribe
```javascript
ws.send(JSON.stringify({
    "action": "unsubscribe",
    "channel": "market_data",
    "symbol": "AAPL"
}));
```

#### Get Status
```javascript
ws.send(JSON.stringify({
    "action": "status"
}));
```

**Response:**
```json
{
    "type": "status",
    "data": {
        "subscriptions": ["market_data:AAPL", "signals:AAPL"],
        "connection_id": "conn_123",
        "connected_at": "2024-11-06T15:00:00Z"
    }
}
```

## 📊 Data Formats

### Price Data Format
```json
{
    "symbol": "AAPL",
    "timestamp": "2024-11-06T15:00:00Z",
    "open": 154.50,
    "high": 156.20,
    "low": 154.25,
    "close": 155.80,
    "volume": 45234567,
    "adjusted_close": 155.80,
    "source": "yahoo_finance"
}
```

### Signal Data Format
```json
{
    "id": "sig_123",
    "symbol": "AAPL",
    "timestamp": "2024-11-06T15:00:00Z",
    "signal_type": "buy",
    "strength": 0.85,
    "confidence": 0.92,
    "model_version": "lstm_v2.1",
    "features": {
        "rsi": 65.2,
        "macd": 1.25,
        "bb_position": 0.7,
        "volume_sma": 0.85
    },
    "price": 155.80,
    "target_price": 165.00,
    "stop_loss": 145.00,
    "risk_reward_ratio": 2.0,
    "metadata": {
        "volatility": 0.25,
        "trend": "bullish",
        "sentiment": 0.68
    }
}
```

### Position Data Format
```json
{
    "id": 1,
    "portfolio_id": 1,
    "symbol": "AAPL",
    "quantity": 100,
    "entry_price": 150.25,
    "current_price": 155.80,
    "market_value": 15580.00,
    "unrealized_pnl": 555.00,
    "unrealized_pnl_percent": 0.0369,
    "entry_time": "2024-11-01T14:30:00Z",
    "exit_time": null,
    "status": "open",
    "side": "long",
    "stop_loss": 145.00,
    "take_profit": 165.00,
    "commission_paid": 5.25
}
```

### Performance Metrics Format
```json
{
    "portfolio_id": 1,
    "period": "1m",
    "start_date": "2024-10-06",
    "end_date": "2024-11-06",
    "metrics": {
        "total_return": 0.035,
        "annualized_return": 0.42,
        "daily_volatility": 0.012,
        "sharpe_ratio": 1.25,
        "sortino_ratio": 1.68,
        "max_drawdown": 0.08,
        "calmar_ratio": 1.88,
        "beta": 1.05,
        "alpha": 0.02,
        "correlation": 0.85
    },
    "returns": {
        "daily": [0.001, -0.002, 0.003, -0.001, 0.002],
        "weekly": [0.005, 0.012, -0.008, 0.015],
        "monthly": [0.015, 0.025, -0.005, 0.035]
    },
    "benchmark": {
        "symbol": "SPY",
        "total_return": 0.020,
        "outperformance": 0.015
    }
}
```

## ⚠️ Error Handling

### HTTP Status Codes

| Code | Description | Usage |
|------|-------------|-------|
| 200 | OK | Successful GET, PUT requests |
| 201 | Created | Successful POST requests |
| 400 | Bad Request | Invalid request parameters |
| 401 | Unauthorized | Missing or invalid authentication |
| 403 | Forbidden | Insufficient permissions |
| 404 | Not Found | Resource not found |
| 429 | Too Many Requests | Rate limit exceeded |
| 500 | Internal Server Error | Server-side errors |

### Error Codes

| Code | Description | Example |
|------|-------------|---------|
| `INVALID_SYMBOL` | Symbol not supported | `{"symbol": "INVALID"}` |
| `INSUFFICIENT_CAPITAL` | Not enough capital | Portfolio balance too low |
| `INVALID_QUANTITY` | Invalid position size | Negative or zero quantity |
| `MARKET_CLOSED` | Market is closed | Trading outside hours |
| `RATE_LIMIT_EXCEEDED` | Too many requests | API rate limit reached |
| `MODEL_NOT_FOUND` | Model unavailable | Specified model not trained |
| `DATA_UNAVAILABLE` | Market data unavailable | Data source issues |
| `POSITION_NOT_FOUND` | Position ID invalid | Non-existent position |
| `PORTFOLIO_NOT_FOUND` | Portfolio ID invalid | Non-existent portfolio |
| `VALIDATION_ERROR` | Request validation failed | Invalid data format |

### Error Response Examples

#### Validation Error (400)
```json
{
    "success": false,
    "error": {
        "code": "VALIDATION_ERROR",
        "message": "Request validation failed",
        "details": {
            "field": "quantity",
            "value": -100,
            "constraint": "Must be positive"
        }
    }
}
```

#### Authentication Error (401)
```json
{
    "success": false,
    "error": {
        "code": "UNAUTHORIZED",
        "message": "Invalid or missing authentication token"
    }
}
```

#### Rate Limit Error (429)
```json
{
    "success": false,
    "error": {
        "code": "RATE_LIMIT_EXCEEDED",
        "message": "API rate limit exceeded",
        "details": {
            "limit": 1000,
            "window": "1h",
            "retry_after": 3600
        }
    }
}
```

## 🚦 Rate Limiting

### Rate Limits

| Endpoint Category | Limit | Window |
|-------------------|-------|--------|
| Authentication | 10 requests | 1 minute |
| Read Operations | 1000 requests | 1 hour |
| Write Operations | 100 requests | 1 hour |
| Trading Operations | 50 requests | 1 hour |
| Model Training | 5 requests | 1 day |
| WebSocket Connections | 10 connections | Per IP |

### Rate Limit Headers

All API responses include rate limit information:

```http
X-RateLimit-Limit: 1000
X-RateLimit-Remaining: 999
X-RateLimit-Reset: 1635782400
X-RateLimit-Window: 3600
```

### Rate Limit Handling

#### Check Rate Limits
```python
import requests

def check_rate_limit(response):
    limit = response.headers.get('X-RateLimit-Limit')
    remaining = response.headers.get('X-RateLimit-Remaining')
    reset = response.headers.get('X-RateLimit-Reset')
    
    print(f"Rate limit: {limit}, remaining: {remaining}, reset: {reset}")
    
    if int(remaining) < 100:
        print("Rate limit warning: Less than 100 requests remaining")

response = requests.get("https://api.finsight-ai.com/v1/portfolios")
check_rate_limit(response)
```

#### Handle Rate Limit Errors
```python
import time
import requests
from requests.adapters import HTTPAdapter
from requests.packages.urllib3.util.retry import Retry

class RateLimitHandler:
    def __init__(self):
        self.session = requests.Session()
        
        # Setup retry strategy
        retry_strategy = Retry(
            total=3,
            status_forcelist=[429, 500, 502, 503, 504],
            backoff_factor=1,
            allowed_methods=["HEAD", "GET", "OPTIONS", "POST", "PUT", "DELETE"]
        )
        
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
    
    def make_request(self, url, **kwargs):
        try:
            response = self.session.request(url, **kwargs)
            
            if response.status_code == 429:
                retry_after = int(response.headers.get('Retry-After', 60))
                print(f"Rate limited. Waiting {retry_after} seconds...")
                time.sleep(retry_after)
                return self.make_request(url, **kwargs)
                
            return response
            
        except requests.exceptions.RequestException as e:
            print(f"Request failed: {e}")
            raise

# Usage
handler = RateLimitHandler()
response = handler.make_request(
    "GET",
    "https://api.finsight-ai.com/v1/portfolios",
    headers={"Authorization": "Bearer YOUR_TOKEN"}
)
```

## 💻 SDK Examples

### Python SDK

```python
from finsight_ai import FinSightClient

# Initialize client
client = FinSightClient(api_key="YOUR_API_KEY")

# Get portfolios
portfolios = client.portfolios.list()
print(f"Found {len(portfolios)} portfolios")

# Create portfolio
portfolio = client.portfolios.create(
    name="My Trading Portfolio",
    description="Automated trading strategy",
    initial_capital=50000
)

# Get positions
positions = client.positions.list(portfolio_id=portfolio.id)
for position in positions:
    print(f"{position.symbol}: {position.quantity} shares")

# Generate signal
signal = client.signals.generate(
    symbol="AAPL",
    timeframe="1h",
    model_type="lstm"
)
print(f"Signal: {signal.signal_type} (confidence: {signal.confidence})")

# Get market data
price_data = client.market_data.get_price("AAPL")
print(f"AAPL price: ${price_data.price}")

# WebSocket subscription
def on_market_update(data):
    print(f"Price update: {data['symbol']} = ${data['price']}")

client.websocket.subscribe_market_data("AAPL", callback=on_market_update)
client.websocket.connect()
```

### JavaScript/Node.js SDK

```javascript
import { FinSightClient } from '@finsight-ai/sdk';

// Initialize client
const client = new FinSightClient({
    apiKey: 'YOUR_API_KEY'
});

// Get portfolios
const portfolios = await client.portfolios.list();
console.log(`Found ${portfolios.length} portfolios`);

// Create portfolio
const portfolio = await client.portfolios.create({
    name: 'My Trading Portfolio',
    description: 'Automated trading strategy',
    initial_capital: 50000
});

// Get positions
const positions = await client.positions.list({ portfolioId: portfolio.id });
positions.forEach(position => {
    console.log(`${position.symbol}: ${position.quantity} shares`);
});

// Generate signal
const signal = await client.signals.generate({
    symbol: 'AAPL',
    timeframe: '1h',
    modelType: 'lstm'
});
console.log(`Signal: ${signal.signalType} (confidence: ${signal.confidence})`);

// WebSocket connection
client.websocket.on('market_data', (data) => {
    console.log(`Price update: ${data.symbol} = $${data.price}`);
});

await client.websocket.subscribeMarketData('AAPL');
await client.websocket.connect();
```

### C# SDK

```csharp
using FinSightAI;

// Initialize client
var client = new FinSightClient("YOUR_API_KEY");

// Get portfolios
var portfolios = await client.Portfolios.ListAsync();
Console.WriteLine($"Found {portfolios.Count} portfolios");

// Create portfolio
var portfolio = await client.Portfolios.CreateAsync(new CreatePortfolioRequest
{
    Name = "My Trading Portfolio",
    Description = "Automated trading strategy",
    InitialCapital = 50000
});

// Get positions
var positions = await client.Positions.ListAsync(portfolio.Id);
foreach (var position in positions)
{
    Console.WriteLine($"{position.Symbol}: {position.Quantity} shares");
}

// Generate signal
var signal = await client.Signals.GenerateAsync(new SignalRequest
{
    Symbol = "AAPL",
    Timeframe = "1h",
    ModelType = "lstm"
});
Console.WriteLine($"Signal: {signal.SignalType} (confidence: {signal.Confidence})");

// WebSocket subscription
client.WebSocket.OnMarketData((data) =>
{
    Console.WriteLine($"Price update: {data.Symbol} = ${data.Price}");
});

await client.WebSocket.SubscribeMarketData("AAPL");
await client.WebSocket.ConnectAsync();
```

### Go SDK

```go
package main

import (
    "fmt"
    "github.com/finsight-ai/go-sdk"
)

func main() {
    // Initialize client
    client := finsight.NewClient("YOUR_API_KEY")
    
    // Get portfolios
    portfolios, err := client.Portfolios.List()
    if err != nil {
        panic(err)
    }
    fmt.Printf("Found %d portfolios\n", len(portfolios))
    
    // Create portfolio
    portfolio, err := client.Portfolios.Create(&finsight.CreatePortfolioRequest{
        Name: "My Trading Portfolio",
        Description: "Automated trading strategy",
        InitialCapital: 50000,
    })
    if err != nil {
        panic(err)
    }
    
    // Get positions
    positions, err := client.Positions.List(portfolio.ID)
    if err != nil {
        panic(err)
    }
    for _, position := range positions {
        fmt.Printf("%s: %f shares\n", position.Symbol, position.Quantity)
    }
    
    // Generate signal
    signal, err := client.Signals.Generate(&finsight.SignalRequest{
        Symbol: "AAPL",
        Timeframe: "1h",
        ModelType: "lstm",
    })
    if err != nil {
        panic(err)
    }
    fmt.Printf("Signal: %s (confidence: %f)\n", signal.SignalType, signal.Confidence)
    
    // WebSocket subscription
    client.WebSocket.OnMarketData(func(data finsight.MarketData) {
        fmt.Printf("Price update: %s = $%f\n", data.Symbol, data.Price)
    })
    
    err = client.WebSocket.SubscribeMarketData("AAPL")
    if err != nil {
        panic(err)
    }
    
    err = client.WebSocket.Connect()
    if err != nil {
        panic(err)
    }
}
```

## 📮 Postman Collection

### Import Collection
1. Download the Postman collection: [FinSight AI API.postman_collection.json](https://api.finsight-ai.com/postman/collection)
2. Import into Postman
3. Set environment variables:
   - `base_url`: `https://api.finsight-ai.com/v1`
   - `api_key`: Your API key
   - `jwt_token`: Your JWT token

### Environment Configuration
```json
{
    "name": "FinSight AI Environment",
    "values": [
        {
            "key": "base_url",
            "value": "https://api.finsight-ai.com/v1",
            "enabled": true
        },
        {
            "key": "api_key",
            "value": "YOUR_API_KEY",
            "enabled": true
        },
        {
            "key": "portfolio_id",
            "value": "1",
            "enabled": true
        }
    ]
}
```

### Pre-request Scripts
```javascript
// Add authentication header
if (pm.environment.get('api_key')) {
    pm.request.headers.add({
        key: 'Authorization',
        value: `Bearer ${pm.environment.get('api_key')}`
    });
}

// Add request ID
const requestId = crypto.randomUUID();
pm.request.headers.add({
    key: 'X-Request-ID',
    value: requestId
});
```

### Test Scripts
```javascript
// Check response status
pm.test("Status code is 200", function () {
    pm.response.to.have.status(200);
});

// Validate response structure
pm.test("Response has success field", function () {
    const jsonData = pm.response.json();
    pm.expect(jsonData).to.have.property('success');
});

// Check rate limit headers
pm.test("Rate limit headers present", function () {
    pm.expect(pm.response.headers.get('X-RateLimit-Limit')).to.exist;
    pm.expect(pm.response.headers.get('X-RateLimit-Remaining')).to.exist;
});

// Store response data
pm.test("Store portfolio ID", function () {
    const jsonData = pm.response.json();
    if (jsonData.success && jsonData.data.portfolio) {
        pm.environment.set('portfolio_id', jsonData.data.portfolio.id);
    }
});
```

---

This API documentation provides comprehensive coverage of all available endpoints, authentication methods, and integration examples. For the latest updates and additional endpoints, visit our [API documentation site](https://docs.finsight-ai.com/api).