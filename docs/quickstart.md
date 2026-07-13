# Quick Start Guide

Get up and running with FinSight AI in under 5 minutes!

## ⚡ 5-Minute Setup

### Step 1: Verify Installation (30 seconds)
```bash
# Check Python version
python --version
# Should show Python 3.10+

# Test basic functionality
python main.py --test
```

Expected output:
```
✅ Python version: 3.10.x
✅ All dependencies installed
✅ System health: OK
✅ Ready to start
```

### Step 2: Start Monitoring Mode (1 minute)
```bash
# Start the system in monitoring mode
python main.py --mode monitor
```

The system will:
- Initialize all components
- Start data collection
- Launch monitoring dashboard at http://localhost:5000
- Begin real-time analysis

### Step 3: Access the Dashboard (1 minute)
Open your web browser and navigate to:
- **Main Dashboard**: http://localhost:5000/dashboard
- **API Documentation**: http://localhost:5000/docs
- **System Status**: http://localhost:5000/status

### Step 4: Run Your First Backtest (2 minutes)
```bash
# Stop monitoring mode (Ctrl+C)
# Then run a quick backtest
python main.py --mode backtest --symbols AAPL --initial-capital 50000 --test
```

This will:
- Collect AAPL historical data
- Generate trading signals
- Run a simulated backtest
- Generate performance report

### Step 5: Check Results (30 seconds)
View the generated report:
```bash
# Check output directory
ls output/reports/

# Open the latest report
open output/reports/backtest_report_*.html  # macOS
# or
start output/reports/backtest_report_*.html  # Windows
# or
xdg-open output/reports/backtest_report_*.html  # Linux
```

## 🎮 Try Different Modes

### Data Collection Mode
```bash
# Collect data for multiple symbols
python main.py --mode collect --symbols BTCUSDT ETHUSDT AAPL GOOGL

# Collect with custom interval (30 seconds)
python main.py --mode collect --collection-interval 30
```

### Analysis Mode
```bash
# Analyze signals for specific symbols
python main.py --mode analyze --symbols AAPL --timeframes 1h 4h

# Analyze with custom model
python main.py --mode analyze --model-type gru
```

### Training Mode
```bash
# Train models for multiple symbols
python main.py --mode train --symbols AAPL GOOGL --model-type lstm

# Train with custom parameters
python main.py --mode train --sequence-length 30 --prediction-horizon 12
```

### Trading Simulation
```bash
# Run trading simulation
python main.py --mode trade --initial-capital 100000 --symbols AAPL BTCUSDT

# Dry run (no actual trading)
python main.py --mode trade --dry-run --symbols AAPL
```

## 📊 Understanding the Dashboard

### Main Dashboard Components

#### 1. System Status Panel
- **Status**: Running/Stopped
- **Uptime**: System running time
- **Mode**: Current operation mode
- **Components**: Health status of all modules

#### 2. Market Data Panel
- **Symbols**: Monitored symbols with prices
- **Data Quality**: Freshness and completeness
- **Last Update**: Timestamp of latest data

#### 3. Performance Metrics
- **Total Return**: Overall portfolio performance
- **Sharpe Ratio**: Risk-adjusted return
- **Maximum Drawdown**: Largest decline
- **Win Rate**: Percentage of profitable trades

#### 4. Risk Metrics
- **VaR**: Value at Risk (1-day, 5-day)
- **Position Exposure**: Current position sizes
- **Correlation**: Asset correlation matrix

#### 5. Alerts Panel
- **Active Alerts**: Current warnings/errors
- **Alert History**: Recent alert history
- **System Health**: Component status

## 🔧 Common Tasks

### Monitor Specific Symbols
```bash
# Monitor cryptocurrency symbols
python main.py --mode monitor --symbols BTCUSDT ETHUSDT

# Monitor stock symbols
python main.py --mode monitor --symbols AAPL GOOGL MSFT TSLA

# Monitor all at once
python main.py --mode monitor --symbols BTCUSDT ETHUSDT AAPL GOOGL
```

### Adjust Risk Parameters
```bash
# Conservative settings
python main.py --mode trade \
    --initial-capital 50000 \
    --max-position-size 0.05 \
    --stop-loss 0.015 \
    --take-profit 0.03

# Aggressive settings
python main.py --mode trade \
    --initial-capital 100000 \
    --max-position-size 0.20 \
    --stop-loss 0.03 \
    --take-profit 0.10
```

### Generate Reports
```bash
# Daily performance report
python main.py --mode analyze --generate-reports daily

# Custom report with specific metrics
python main.py --mode analyze --report-type performance --output-format html

# Signal analysis report
python main.py --mode analyze --report-type signals --symbols AAPL
```

### Check System Health
```bash
# Quick health check
python main.py --status

# Detailed system check
python monitoring_system/monitoring_manager.py --health-check

# Component status
curl http://localhost:5000/api/monitoring/system/health
```

## 📱 Mobile App Quick Start

### Setup (2 minutes)
```bash
cd monitoring_system/mobile_app
npm install

# Configure API endpoint
echo '{"api_endpoint": "http://localhost:5000"}' > app-config.json

# Start development server
npm start
```

### Features Available
- Real-time dashboard
- Performance metrics
- Alert notifications
- System status monitoring
- Trading signal alerts

## 🎯 First Trading Strategy

### Create a Simple Strategy
1. **Start with monitoring mode** to collect data
2. **Run analysis mode** to generate signals
3. **Use backtest mode** to validate strategy
4. **Test with trade mode** in simulation

### Example Workflow
```bash
# Step 1: Collect data for a week
python main.py --mode collect --symbols AAPL --days 7

# Step 2: Analyze and generate signals
python main.py --mode analyze --symbols AAPL

# Step 3: Train models
python main.py --mode train --symbols AAPL --model-type lstm

# Step 4: Run backtest
python main.py --mode backtest --symbols AAPL --start-date 2024-01-01 --end-date 2024-11-01

# Step 5: Start trading simulation
python main.py --mode trade --symbols AAPL --initial-capital 10000 --dry-run
```

## 📈 Sample Configurations

### Conservative Portfolio
```json
{
    "operation_mode": "monitor",
    "symbols": ["AAPL", "MSFT", "GOOGL"],
    "initial_capital": 50000,
    "max_position_size": 0.05,
    "stop_loss": 0.01,
    "take_profit": 0.02,
    "max_drawdown": 0.08
}
```

### Aggressive Crypto Trading
```json
{
    "operation_mode": "trade",
    "symbols": ["BTCUSDT", "ETHUSDT", "ADAUSDT"],
    "initial_capital": 100000,
    "max_position_size": 0.20,
    "stop_loss": 0.05,
    "take_profit": 0.15,
    "max_drawdown": 0.25
}
```

### Research & Analysis
```json
{
    "operation_mode": "analyze",
    "symbols": ["SPY", "QQQ", "AAPL", "TSLA", "NVDA"],
    "model_type": "attention",
    "sequence_length": 120,
    "prediction_horizon": 24
}
```

## 🔍 What's Happening Behind the Scenes

### Data Collection
```
📡 Data Sources:
├── Binance API (Crypto data)
├── Yahoo Finance (Stock data)
├── Alpha Vantage (Market data)
└── News APIs (Sentiment data)

🔄 Collection Process:
1. Fetch historical data (up to 365 days)
2. Process real-time updates every minute
3. Store in SQLite database
4. Apply data quality checks
```

### Analysis Pipeline
```
🧠 AI Analysis:
├── Feature Engineering (100+ indicators)
├── ML Model Inference (LSTM/GRU/Attention)
├── Signal Generation (Buy/Sell/Hold)
├── Risk Assessment (VaR, position sizing)
└── Trade Execution (simulation only)
```

### Monitoring System
```
📊 Real-time Monitoring:
├── System Health Tracking
├── Performance Metrics Calculation
├── Risk Monitoring & Alerts
├── Data Quality Assessment
└── Component Status Monitoring
```

## 🚨 Common First-Time Issues

### Issue: "Module not found" error
**Solution**: Ensure virtual environment is activated
```bash
source finsight_ai_env/bin/activate  # Linux/macOS
# or
finsight_ai_env\Scripts\activate     # Windows
```

### Issue: API connection errors
**Solution**: Check internet connection and API keys
```bash
# Test API connectivity
python -c "import requests; print('Internet OK')"
# Edit config.json with valid API keys
```

### Issue: Dashboard not accessible
**Solution**: Check if monitoring system is running
```bash
# Start monitoring system
python monitoring_system/start_monitoring.py
# Check if port 5000 is available
netstat -an | grep 5000
```

### Issue: High memory usage
**Solution**: Reduce batch size or symbols count
```bash
# Monitor fewer symbols
python main.py --mode monitor --symbols AAPL GOOGL

# Reduce batch size
python main.py --mode train --batch-size 16
```

## 🎓 Next Steps

### Learn More
- Read the [User Guide](user-guide.md) for detailed usage
- Explore [Configuration Guide](configuration.md) for advanced settings
- Check [Architecture Overview](architecture.md) for system design
- Review [API Documentation](api-documentation.md) for integrations

### Advanced Features
- **Custom Models**: Implement your own ML models
- **API Integration**: Connect external trading platforms
- **Alert System**: Set up custom notifications
- **Mobile App**: Deploy to iOS/Android

### Join the Community
- **Discord**: [Join our Discord server](https://discord.gg/finsight-ai)
- **Forum**: [Visit our community forum](https://forum.finsight-ai.com)
- **GitHub**: [Star the repository](https://github.com/finsight-ai/trading-system)

## 📞 Quick Help

### Emergency Commands
```bash
# Stop everything immediately
pkill -f "python main.py"

# Check system status
python main.py --status

# Restart monitoring
python main.py --mode monitor --restart
```

### Useful Shortcuts
- **Ctrl+C**: Graceful shutdown
- **Ctrl+Z**: Suspend process (use `fg` to resume)
- **Ctrl+D**: Exit shell

### Log Locations
- **System logs**: `/workspace/logs/system.log`
- **Data collection logs**: `/workspace/logs/data_collector.log`
- **ML training logs**: `/workspace/logs/ml_trainer.log`
- **Monitoring logs**: `/workspace/logs/monitoring_system.log`

---

## 🎉 You're Ready!

You now have a fully functional FinSight AI trading system running! The system is:

✅ **Collecting real-time market data**  
✅ **Running AI-powered analysis**  
✅ **Monitoring system health**  
✅ **Generating trading insights**  

**What would you like to try next?**
- Run a backtest on your favorite stock
- Set up custom alerts for market conditions
- Train models on different timeframes
- Explore the mobile app
- Connect to real trading APIs (when ready)

**Happy Trading! 🚀**