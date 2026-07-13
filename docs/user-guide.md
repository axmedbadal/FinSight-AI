# User Guide

Comprehensive guide for using the FinSight AI Trading System effectively.

## 📚 Table of Contents

- [Getting Started](#-getting-started)
- [Operation Modes](#-operation-modes)
- [Command Line Interface](#-command-line-interface)
- [Web Dashboard](#-web-dashboard)
- [Mobile App](#-mobile-app)
- [Configuration](#-configuration)
- [Data Management](#-data-management)
- [Trading Operations](#-trading-operations)
- [Performance Monitoring](#-performance-monitoring)
- [Reporting](#-reporting)
- [Alert Management](#-alert-management)
- [Best Practices](#-best-practices)

## 🚀 Getting Started

### System Overview

The FinSight AI Trading System is designed for intelligent financial analysis and automated trading. It combines multiple AI models, real-time data sources, and comprehensive monitoring to provide trading insights and risk management.

### Key Components

1. **Main Orchestrator** (`main.py`) - Central coordination
2. **Data Collector** - Multi-source market data retrieval
3. **Feature Engineer** - Technical indicator generation
4. **ML Trainer** - Machine learning model training
5. **Signal Generator** - AI-powered trading signals
6. **Risk Manager** - Portfolio and position risk controls
7. **News Analyzer** - Sentiment analysis integration
8. **Monitoring System** - Real-time system health and alerts
9. **Backtester** - Historical strategy testing

### User Roles

#### Beginner Users
- Start with `monitor` mode for learning
- Use web dashboard for visualization
- Focus on `backtest` mode for strategy testing
- Gradually explore other operation modes

#### Intermediate Users
- Configure custom parameters
- Run `analyze` and `train` modes
- Set up custom alerts
- Use API endpoints for integration

#### Advanced Users
- Develop custom strategies
- Implement new ML models
- Integrate with external platforms
- Build extensions and plugins

## 🎛️ Operation Modes

### Monitor Mode (Recommended for Beginners)

**Purpose**: Real-time monitoring and data collection

**Use Cases**:
- Learning the system behavior
- Data collection for analysis
- System health monitoring
- Market observation

**Example**:
```bash
python main.py --mode monitor --symbols AAPL GOOGL
```

**What it does**:
- Collects real-time market data
- Monitors system components
- Updates dashboard in real-time
- Generates alerts for significant events

### Collect Mode

**Purpose**: Focused data collection

**Use Cases**:
- Building historical datasets
- Updating data cache
- Preparing for model training
- Bulk data retrieval

**Example**:
```bash
python main.py --mode collect --symbols BTCUSDT ETHUSDT --days 30
```

**Options**:
- `--days`: Number of days of historical data
- `--timeframes`: Data timeframes (1m, 5m, 1h, 1d)
- `--sources`: Data sources (binance, yahoo, alpha_vantage)

### Analyze Mode

**Purpose**: Market analysis and signal generation

**Use Cases**:
- Signal development
- Strategy research
- Market research
- Indicator testing

**Example**:
```bash
python main.py --mode analyze --symbols AAPL --model-type lstm
```

**What it does**:
- Loads processed market data
- Generates technical features
- Runs ML model predictions
- Creates trading signals
- Stores analysis results

### Train Mode

**Purpose**: Machine learning model training

**Use Cases**:
- Model development
- Strategy optimization
- Feature research
- Performance improvement

**Example**:
```bash
python main.py --mode train --symbols AAPL GOOGL --model-type attention --sequence-length 120
```

**Training Process**:
1. Loads historical data
2. Generates features
3. Splits data (train/validation/test)
4. Trains model
5. Evaluates performance
6. Saves model checkpoints

### Trade Mode

**Purpose**: Trading simulation (no real money)

**Use Cases**:
- Strategy testing
- Risk assessment
- Performance evaluation
- Demo trading

**Example**:
```bash
python main.py --mode trade --initial-capital 100000 --symbols AAPL BTCUSDT --dry-run
```

**Safety Features**:
- `--dry-run`: No actual trade execution
- Risk management controls
- Position size limits
- Stop-loss protection

### Backtest Mode

**Purpose**: Historical strategy testing

**Use Cases**:
- Strategy validation
- Performance analysis
- Risk assessment
- Historical simulation

**Example**:
```bash
python main.py --mode backtest --symbols AAPL --start-date 2024-01-01 --end-date 2024-11-01
```

**Outputs**:
- Performance metrics
- Trade history
- Risk analysis
- Visual charts
- Detailed reports

## 💻 Command Line Interface

### Basic Syntax

```bash
python main.py [OPTIONS]
```

### Common Options

| Option | Description | Example |
|--------|-------------|---------|
| `--mode` | Operation mode | `--mode monitor` |
| `--config` | Config file path | `--config custom.json` |
| `--symbols` | Trading symbols | `--symbols AAPL GOOGL` |
| `--timeframes` | Data timeframes | `--timeframes 1h 4h 1d` |
| `--initial-capital` | Starting capital | `--initial-capital 100000` |
| `--model-type` | ML model type | `--model-type lstm` |
| `--log-level` | Logging verbosity | `--log-level DEBUG` |
| `--verbose` | Enable verbose output | `--verbose` |

### Advanced Options

| Option | Description | Example |
|--------|-------------|---------|
| `--sequence-length` | Model input length | `--sequence-length 60` |
| `--prediction-horizon` | Forecast period | `--prediction-horizon 24` |
| `--max-position-size` | Position limit | `--max-position-size 0.1` |
| `--stop-loss` | Stop loss percentage | `--stop-loss 0.02` |
| `--take-profit` | Take profit percentage | `--take-profit 0.06` |
| `--monitoring-interval` | Update frequency | `--monitoring-interval 30` |
| `--collection-interval` | Data refresh rate | `--collection-interval 60` |

### Example Commands

#### Quick Monitoring
```bash
python main.py --mode monitor --symbols AAPL BTCUSDT
```

#### Detailed Analysis
```bash
python main.py --mode analyze \
    --symbols AAPL GOOGL TSLA \
    --timeframes 1h 4h \
    --model-type lstm \
    --sequence-length 120 \
    --log-level INFO
```

#### Conservative Trading
```bash
python main.py --mode trade \
    --initial-capital 50000 \
    --max-position-size 0.05 \
    --stop-loss 0.015 \
    --take-profit 0.03 \
    --dry-run
```

#### Research Backtest
```bash
python main.py --mode backtest \
    --symbols AAPL SPY QQQ \
    --start-date 2023-01-01 \
    --end-date 2024-11-01 \
    --model-type attention \
    --generate-reports
```

## 🌐 Web Dashboard

### Dashboard URL
Access the dashboard at: `http://localhost:5000/dashboard`

### Main Sections

#### 1. Overview Dashboard

**Key Metrics Display**:
- System status and uptime
- Current portfolio value
- Daily/weekly/monthly returns
- Number of active positions
- Data freshness indicators

**Performance Charts**:
- Equity curve
- Drawdown analysis
- Rolling returns
- Sharpe ratio trends
- Win rate evolution

#### 2. Market Data Tab

**Real-time Data Table**:
- Symbol, price, change %
- Volume and market cap
- Data source and freshness
- Last update timestamp

**Interactive Charts**:
- Candlestick charts with technical indicators
- Volume analysis
- Correlation matrices
- Sector performance

#### 3. Signals Tab

**Signal Dashboard**:
- Current signal strength
- Buy/sell/hold recommendations
- Signal accuracy metrics
- Historical signal performance

**Signal Analysis**:
- Signal distribution
- Signal timing analysis
- Model confidence scores
- False positive/negative rates

#### 4. Portfolio Tab

**Position Management**:
- Current positions
- Position sizes and weights
- P&L by position
- Risk exposure

**Portfolio Analytics**:
- Asset allocation
- Sector exposure
- Geographic distribution
- Risk metrics (VaR, Beta)

#### 5. Risk Management Tab

**Risk Metrics**:
- Value at Risk (1-day, 5-day)
- Maximum drawdown
- Volatility measures
- Correlation analysis

**Risk Alerts**:
- Threshold violations
- Concentration warnings
- Risk limit breaches
- Regulatory compliance

#### 6. System Health Tab

**Component Status**:
- Data collector health
- ML model status
- Database connectivity
- API response times

**Performance Monitoring**:
- CPU and memory usage
- Database performance
- Network latency
- Error rates

### Dashboard Controls

#### Time Range Selector
- Quick buttons: 1D, 1W, 1M, 3M, 1Y, ALL
- Custom date range picker
- Real-time updates toggle

#### Symbol Selector
- Multi-select dropdown
- Watchlist management
- Symbol search functionality
- Add/remove symbols

#### Export Options
- PDF reports
- CSV data export
- Chart image download
- API data access

#### Alert Configuration
- Threshold settings
- Notification preferences
- Alert history
- Acknowledgment management

## 📱 Mobile App

### Installation

**iOS**:
```bash
cd monitoring_system/mobile_app
npm install
npm run ios
```

**Android**:
```bash
cd monitoring_system/mobile_app
npm install
npm run android
```

### App Features

#### 1. Dashboard Screen
- Key metrics at a glance
- Quick action buttons
- Real-time price updates
- Alert notifications

#### 2. Charts Screen
- Interactive price charts
- Technical indicators
- Multiple timeframes
- Zoom and pan functionality

#### 3. Alerts Screen
- Active alerts list
- Alert details and history
- Acknowledge/resolve actions
- Custom alert creation

#### 4. Settings Screen
- API endpoint configuration
- Notification preferences
- Theme selection
- Data refresh intervals

#### 5. Portfolio Screen
- Current positions
- P&L summary
- Performance metrics
- Risk overview

### Mobile App Configuration

Edit `monitoring_system/mobile_app/app-config.json`:

```json
{
    "api_endpoint": "http://localhost:5000",
    "websocket_endpoint": "ws://localhost:5000/ws",
    "refresh_interval": 30,
    "notifications_enabled": true,
    "dark_theme": false,
    "default_symbols": ["AAPL", "GOOGL", "BTCUSDT"]
}
```

## ⚙️ Configuration

### Configuration File Structure

The system uses a JSON configuration file:

```json
{
    "operation_mode": "monitor",
    "symbols": ["BTCUSDT", "ETHUSDT", "AAPL", "GOOGL"],
    "timeframes": ["1h", "4h", "1d"],
    
    "trading": {
        "initial_capital": 100000.0,
        "max_position_size": 0.1,
        "stop_loss": 0.02,
        "take_profit": 0.06,
        "max_drawdown": 0.15
    },
    
    "model": {
        "type": "lstm",
        "sequence_length": 60,
        "prediction_horizon": 24,
        "batch_size": 32,
        "epochs": 100
    },
    
    "monitoring": {
        "dashboard_port": 5000,
        "api_port": 8080,
        "refresh_interval": 30,
        "alert_thresholds": {
            "max_drawdown": 0.10,
            "min_sharpe_ratio": 1.0,
            "max_volatility": 0.25
        }
    }
}
```

### Environment Variables

Alternative to configuration files:

```bash
export FINSIKHT_AI_MODE="monitor"
export FINSIKHT_AI_SYMBOLS="AAPL,GOOGL,BTCUSDT"
export FINSIKHT_AI_CAPITAL="100000"
export FINSIKHT_AI_MAX_POSITION="0.1"
```

### Configuration Examples

#### Conservative Portfolio
```json
{
    "operation_mode": "trade",
    "symbols": ["AAPL", "MSFT", "SPY"],
    "initial_capital": 50000,
    "trading": {
        "max_position_size": 0.05,
        "stop_loss": 0.01,
        "take_profit": 0.02,
        "max_drawdown": 0.08
    },
    "model": {
        "type": "gru",
        "sequence_length": 30,
        "prediction_horizon": 12
    }
}
```

#### Aggressive Crypto Trading
```json
{
    "operation_mode": "trade",
    "symbols": ["BTCUSDT", "ETHUSDT", "ADAUSDT"],
    "initial_capital": 100000,
    "trading": {
        "max_position_size": 0.20,
        "stop_loss": 0.05,
        "take_profit": 0.15,
        "max_drawdown": 0.25
    },
    "model": {
        "type": "attention",
        "sequence_length": 120,
        "prediction_horizon": 48
    }
}
```

#### Research Mode
```json
{
    "operation_mode": "analyze",
    "symbols": ["SPY", "QQQ", "IWM"],
    "timeframes": ["5m", "15m", "1h", "4h", "1d"],
    "model": {
        "type": "lstm",
        "sequence_length": 60,
        "batch_size": 64,
        "epochs": 200
    },
    "monitoring": {
        "refresh_interval": 10,
        "detailed_logging": true
    }
}
```

## 📊 Data Management

### Data Sources

#### 1. Binance API (Cryptocurrency)
- Real-time price data
- Historical OHLCV data
- Volume and market metrics
- 24/7 availability

#### 2. Yahoo Finance (Stocks)
- Stock prices and fundamentals
- Market data and news
- Economic indicators
- Free tier available

#### 3. Alpha Vantage (Market Data)
- High-quality market data
- Technical indicators
- Fundamental analysis
- API key required

#### 4. News APIs (Sentiment)
- NewsAPI.org
- Financial news sources
- Real-time updates
- Sentiment analysis

### Data Storage

#### Directory Structure
```
/workspace/data/
├── raw/                    # Raw market data
│   ├── AAPL_1h_2024-11-06.csv
│   ├── BTCUSDT_1d_2024-11-06.csv
│   └── ...
├── processed/              # Processed features
│   ├── features_AAPL_1h.csv
│   ├── sentiment_scores.csv
│   └── risk_metrics.json
├── monitoring/             # Monitoring database
│   ├── monitoring.db
│   ├── alerts.db
│   └── metrics.db
└── cache/                  # API response cache
    ├── binance_cache/
    ├── yahoo_cache/
    └── news_cache/
```

#### Database Schema

**Market Data Table**:
```sql
CREATE TABLE market_data (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    timestamp DATETIME NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume REAL NOT NULL,
    source TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

**Analysis Results Table**:
```sql
CREATE TABLE analysis_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    timestamp DATETIME NOT NULL,
    features TEXT,  -- JSON
    signals TEXT,   -- JSON
    predictions TEXT, -- JSON
    model_version TEXT,
    confidence REAL
);
```

### Data Quality

#### Validation Checks
- Missing data detection
- Outlier identification
- Data consistency verification
- Source reliability scoring

#### Data Freshness
- Real-time updates (1-minute intervals)
- Historical data completeness
- API response time monitoring
- Data latency tracking

#### Data Backup
- Automatic daily backups
- Compressed storage
- Cross-platform compatibility
- Recovery procedures

## 💰 Trading Operations

### Signal Generation

#### How It Works
1. **Data Collection**: Gather real-time market data
2. **Feature Engineering**: Generate 100+ technical indicators
3. **Model Prediction**: Run ML models for signal generation
4. **Risk Assessment**: Evaluate signal risk and size
5. **Trade Execution**: Simulate or execute trades

#### Signal Types
- **Buy Signal**: Positive momentum with risk assessment
- **Sell Signal**: Negative momentum or profit taking
- **Hold Signal**: Neutral or conflicting indicators
- **Strong Signal**: High confidence predictions
- **Weak Signal**: Lower confidence predictions

#### Signal Confidence Levels
- **High (>0.8)**: Strong conviction trades
- **Medium (0.5-0.8)**: Moderate confidence
- **Low (<0.5)**: Cautious trading

### Risk Management

#### Position Sizing
- **Fixed Fraction**: Fixed percentage of capital
- **Kelly Criterion**: Optimal position sizing
- **Volatility Adjusted**: Position size based on volatility
- **Risk Parity**: Equal risk contribution

#### Stop Loss Strategies
- **Fixed Percentage**: Percentage-based stops
- **Technical Stops**: Support/resistance levels
- **Volatility Stops**: ATR-based stops
- **Trailing Stops**: Dynamic stop levels

#### Take Profit Levels
- **Fixed Ratio**: Risk-reward ratios (e.g., 2:1)
- **Technical Targets**: Chart pattern objectives
- **Trailing Profits**: Dynamic profit taking
- **Time-Based**: Time-decay strategies

### Portfolio Management

#### Asset Allocation
- **Equal Weight**: Equal allocation across assets
- **Market Cap Weight**: Proportional to market cap
- **Risk Parity**: Equal risk contribution
- **Momentum Weighting**: Momentum-based allocation

#### Rebalancing
- **Periodic**: Monthly, quarterly rebalancing
- **Threshold**: Rebalance when allocation drifts
- **Volatility Target**: Maintain target volatility
- **Risk Budget**: Allocate based on risk budgets

## 📈 Performance Monitoring

### Key Metrics

#### Return Metrics
- **Total Return**: Overall portfolio performance
- **Annualized Return**: Year-over-year performance
- **Cumulative Return**: Rolling return periods
- **Alpha**: Risk-adjusted outperformance

#### Risk Metrics
- **Sharpe Ratio**: Risk-adjusted return measure
- **Sortino Ratio**: Downside risk adjustment
- **Maximum Drawdown**: Largest peak-to-trough decline
- **Value at Risk (VaR)**: Maximum expected loss

#### Trading Metrics
- **Win Rate**: Percentage of profitable trades
- **Profit Factor**: Gross profit / Gross loss
- **Average Trade**: Mean profit per trade
- **Trade Frequency**: Number of trades per period

### Performance Charts

#### Equity Curve
- Portfolio value over time
- Benchmark comparison
- Drawdown periods highlighted
- Performance attribution

#### Drawdown Analysis
- Peak-to-trough analysis
- Recovery periods
- Underwater curves
- Risk metrics evolution

#### Rolling Returns
- Time-based performance
- Moving averages
- Volatility measures
- Momentum indicators

### Benchmark Comparison

#### Available Benchmarks
- **S&P 500**: US large-cap stocks
- **NASDAQ 100**: Tech-heavy index
- **Bitcoin**: Cryptocurrency performance
- **Custom**: User-defined benchmarks

#### Attribution Analysis
- Sector attribution
- Geographic allocation
- Factor exposures
- Security selection

## 📊 Reporting

### Report Types

#### 1. Performance Reports
- **Daily**: End-of-day performance summary
- **Weekly**: Week-over-week analysis
- **Monthly**: Monthly performance review
- **Quarterly**: Quarterly business review
- **Annual**: Year-end performance summary

#### 2. Risk Reports
- **Risk Summary**: Overall risk metrics
- **Position Analysis**: Individual position risk
- **Concentration Risk**: Asset concentration
- **VaR Reports**: Value at Risk analysis
- **Stress Testing**: Scenario analysis

#### 3. Trading Reports
- **Trade History**: Complete trade log
- **Signal Analysis**: Signal performance
- **Model Performance**: ML model accuracy
- **Strategy Attribution**: Strategy contribution

#### 4. System Reports
- **System Health**: Component status
- **Data Quality**: Data integrity checks
- **Alert Summary**: Alert management
- **API Performance**: External API health

### Report Formats

#### HTML Reports
- Interactive charts and tables
- Responsive design
- Professional formatting
- Easy sharing and viewing

#### PDF Reports
- Print-friendly format
- Consistent formatting
- Archival quality
- Email distribution

#### CSV Data
- Raw data export
- Spreadsheet compatible
- Analysis ready
- Custom processing

#### JSON API
- Machine-readable format
- API integration
- Real-time data
- Custom applications

### Scheduled Reports

#### Automatic Generation
```bash
# Schedule daily reports
python main.py --schedule daily --time 18:00

# Weekly performance report
python main.py --schedule weekly --day friday --time 09:00

# Monthly risk report
python main.py --schedule monthly --day 1 --time 08:00
```

#### Email Distribution
```json
{
    "email_reports": {
        "daily_performance": {
            "enabled": true,
            "recipients": ["trader@company.com"],
            "time": "18:00"
        },
        "risk_alerts": {
            "enabled": true,
            "recipients": ["risk@company.com"],
            "immediate": true
        }
    }
}
```

## 🚨 Alert Management

### Alert Types

#### System Alerts
- **Component Failure**: System component errors
- **Data Issues**: Missing or invalid data
- **API Errors**: External API failures
- **Database Issues**: Database connectivity problems

#### Performance Alerts
- **High Drawdown**: Drawdown exceeds threshold
- **Low Sharpe Ratio**: Performance below target
- **Volatility Spikes**: Unusual volatility detected
- **Correlation Breakdowns**: Unexpected correlations

#### Trading Alerts
- **Signal Generated**: New trading signal
- **Trade Executed**: Trade completion notification
- **Stop Loss Triggered**: Stop loss activation
- **Take Profit Hit**: Profit taking events

#### Risk Alerts
- **Position Limit**: Position size exceeds limits
- **VaR Breach**: Risk exceeds VaR limits
- **Concentration Risk**: Asset concentration warning
- **Margin Calls**: Leverage limit warnings

### Notification Channels

#### Email Notifications
```json
{
    "email_notifications": {
        "enabled": true,
        "smtp_server": "smtp.gmail.com",
        "smtp_port": 587,
        "username": "alerts@finsight-ai.com",
        "recipients": ["trader@company.com", "risk@company.com"]
    }
}
```

#### Webhook Notifications
```json
{
    "webhook_notifications": {
        "enabled": true,
        "endpoints": [
            {
                "url": "https://hooks.slack.com/...",
                "events": ["trading", "risk", "system"]
            }
        ]
    }
}
```

#### SMS Notifications
```json
{
    "sms_notifications": {
        "enabled": true,
        "provider": "twilio",
        "account_sid": "your_account_sid",
        "auth_token": "your_auth_token",
        "phone_numbers": ["+1234567890"]
    }
}
```

#### Push Notifications (Mobile)
- Real-time mobile app notifications
- Custom notification sounds
- Badge notifications
- Deep linking to relevant screens

### Alert Configuration

#### Threshold Settings
```json
{
    "alert_thresholds": {
        "max_drawdown": {
            "warning": 0.05,
            "critical": 0.10,
            "notifications": ["email", "webhook"]
        },
        "sharpe_ratio": {
            "warning": 1.0,
            "critical": 0.5,
            "notifications": ["email"]
        },
        "position_concentration": {
            "warning": 0.15,
            "critical": 0.20,
            "notifications": ["email", "sms"]
        }
    }
}
```

#### Severity Levels
- **Info**: Informational messages
- **Warning**: Attention required
- **Critical**: Immediate action needed
- **Emergency**: System shutdown required

#### Alert Management
- **Acknowledgment**: Mark alerts as read
- **Resolution**: Close resolved alerts
- **Escalation**: Auto-escalate unacknowledged alerts
- **Snooze**: Temporary alert suppression

## ✅ Best Practices

### Security Practices

#### API Key Management
- Store API keys in environment variables
- Use read-only keys when possible
- Rotate keys regularly
- Monitor API usage and limits

#### Access Control
- Use strong passwords
- Enable two-factor authentication
- Restrict file permissions
- Regular security audits

#### Network Security
- Use HTTPS in production
- Implement firewalls
- VPN for remote access
- Regular security updates

### Performance Optimization

#### System Performance
- Monitor CPU and memory usage
- Optimize database queries
- Use caching where appropriate
- Regular performance profiling

#### Data Management
- Implement data archival
- Optimize storage usage
- Regular data cleanup
- Backup strategies

#### Model Performance
- Regular model retraining
- Monitor model drift
- A/B testing strategies
- Performance benchmarking

### Risk Management

#### Position Sizing
- Never risk more than 1-2% per trade
- Diversify across assets
- Use proper stop losses
- Monitor correlation risk

#### Portfolio Management
- Regular rebalancing
- Risk budgeting
- Stress testing
- Scenario analysis

#### Compliance
- Maintain trade logs
- Risk reporting
- Regulatory compliance
- Audit trails

### Operational Excellence

#### Monitoring
- 24/7 system monitoring
- Proactive alerting
- Performance tracking
- Issue escalation

#### Maintenance
- Regular system updates
- Database maintenance
- Log rotation and cleanup
- Backup verification

#### Documentation
- Keep configuration documented
- Document custom strategies
- Maintain runbooks
- Regular documentation updates

### Development Practices

#### Code Quality
- Follow PEP 8 style guide
- Write comprehensive tests
- Use version control
- Code reviews

#### Testing
- Unit testing for all modules
- Integration testing
- Performance testing
- Security testing

#### Deployment
- Staging environment testing
- Blue-green deployment
- Rollback procedures
- Monitoring post-deployment

---

This user guide provides comprehensive coverage of all aspects of the FinSight AI Trading System. For specific technical details, refer to the [Developer Guide](developer-guide.md) or [API Documentation](api-documentation.md).