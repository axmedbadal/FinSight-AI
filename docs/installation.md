# Installation Guide

## 📋 System Requirements

### Minimum Requirements
- **Operating System**: Linux, macOS, or Windows 10+
- **Python**: 3.10 or higher
- **RAM**: 4GB minimum, 8GB+ recommended
- **Storage**: 2GB free space for installation and data
- **Network**: Broadband internet connection for data APIs

### Recommended Specifications
- **RAM**: 16GB or higher for ML model training
- **CPU**: Multi-core processor (4+ cores)
- **Storage**: SSD with 10GB+ free space
- **GPU**: NVIDIA GPU with CUDA support (optional, for faster training)

## 🐍 Python Environment Setup

### 1. Install Python 3.10+

#### Ubuntu/Debian
```bash
sudo apt update
sudo apt install python3.10 python3.10-venv python3.10-dev
```

#### macOS (using Homebrew)
```bash
brew install python@3.10
```

#### Windows
Download and install from [python.org](https://python.org/downloads/)

### 2. Create Virtual Environment

```bash
# Create virtual environment
python3.10 -m venv finsight_ai_env

# Activate virtual environment
# Linux/macOS:
source finsight_ai_env/bin/activate

# Windows:
finsight_ai_env\Scripts\activate
```

### 3. Upgrade pip
```bash
pip install --upgrade pip setuptools wheel
```

## 📦 Installation Methods

### Method 1: Standard Installation

1. **Clone the repository**:
   ```bash
   git clone https://github.com/finsight-ai/trading-system.git
   cd trading-system
   ```

2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Install optional dependencies**:
   ```bash
   # For GPU support (NVIDIA CUDA required)
   pip install tensorflow-gpu
   
   # For development
   pip install -r requirements-dev.txt
   
   # For mobile app development
   cd monitoring_system/mobile_app
   npm install
   ```

### Method 2: Docker Installation

1. **Build Docker image**:
   ```bash
   docker build -t finsight-ai .
   ```

2. **Run container**:
   ```bash
   docker run -p 5000:5000 -v $(pwd)/data:/workspace/data finsight-ai
   ```

### Method 3: Development Installation

For developers who want to contribute:

```bash
# Clone repository
git clone https://github.com/finsight-ai/trading-system.git
cd trading-system

# Create development virtual environment
python3.10 -m venv dev_env
source dev_env/bin/activate

# Install development dependencies
pip install -e .[dev]

# Install pre-commit hooks
pre-commit install
```

## ⚙️ Configuration

### 1. Configuration File

Create a configuration file:

```bash
cp config.json.example config.json
```

Edit `config.json` with your settings:

```json
{
    "operation_mode": "monitor",
    "symbols": ["BTCUSDT", "ETHUSDT", "AAPL", "GOOGL"],
    "initial_capital": 100000.0,
    "max_position_size": 0.1,
    "stop_loss": 0.02,
    "take_profit": 0.06,
    "model_type": "lstm",
    
    "api_keys": {
        "binance_api_key": "your_binance_api_key",
        "binance_secret": "your_binance_secret",
        "alpha_vantage_key": "your_alpha_vantage_key",
        "newsapi_key": "your_newsapi_key"
    },
    
    "monitoring": {
        "dashboard_port": 5000,
        "api_port": 8080
    }
}
```

### 2. Environment Variables (Alternative)

Create a `.env` file:

```bash
# API Keys
BINANCE_API_KEY=your_binance_api_key
BINANCE_SECRET=your_binance_secret
ALPHA_VANTAGE_KEY=your_alpha_vantage_key
NEWSAPI_KEY=your_newsapi_key

# Configuration
FINSIKHT_AI_ENV=development
FINSIKHT_AI_LOG_LEVEL=INFO
FINSIKHT_AI_DATA_DIR=/path/to/data
```

### 3. API Key Setup

#### Binance API (for cryptocurrency data)
1. Create account at [binance.com](https://binance.com)
2. Go to API Management section
3. Create new API key with read permissions
4. Add API key and secret to configuration

#### Alpha Vantage (for stock data)
1. Sign up at [alphavantage.co](https://alphavantage.co)
2. Get free API key
3. Add key to configuration

#### NewsAPI (for news sentiment)
1. Register at [newsapi.org](https://newsapi.org)
2. Get free API key (1000 requests/month)
3. Add key to configuration

## 🗂️ Directory Structure

After installation, the system creates this directory structure:

```
/workspace/
├── data/                    # Data storage
│   ├── raw/                # Raw market data
│   ├── processed/          # Processed features
│   └── monitoring/         # Monitoring database
├── logs/                   # Log files
├── models/                 # Trained ML models
│   ├── cache/             # Downloaded models
│   ├── checkpoints/       # Training checkpoints
│   └── versions/          # Model versions
├── output/                 # Reports and outputs
│   ├── reports/           # Generated reports
│   └── charts/            # Performance charts
├── config/                # Configuration files
├── browser/               # Browser extension
└── finsight_ai/          # Core AI modules
```

## 🧪 Verification

### 1. Test Installation

```bash
# Test basic functionality
python main.py --test

# Test data collection
python main.py --mode collect --symbols AAPL --dry-run

# Test monitoring system
python monitoring_system/start_monitoring.py --test
```

### 2. Check System Status

```bash
# View system status
python main.py --status

# Check component health
curl http://localhost:5000/api/monitoring/system/health
```

### 3. Verify Dependencies

```bash
# Check installed packages
pip list

# Test ML model imports
python -c "import tensorflow as tf; print(f'TensorFlow version: {tf.__version__}')"

# Test data access
python -c "import yfinance as yf; print('Yahoo Finance OK')"
```

## 🔧 Troubleshooting Installation

### Common Issues

#### Python Version Issues
```bash
# Check Python version
python --version

# Should show Python 3.10.x
# If not, ensure you're using the correct Python
which python
python3.10 -m pip install -r requirements.txt
```

#### Permission Errors (Linux/macOS)
```bash
# Fix pip permissions
python -m pip install --user -r requirements.txt

# Or use sudo (not recommended)
sudo pip install -r requirements.txt
```

#### Memory Issues During Installation
```bash
# Install with less memory usage
pip install --no-cache-dir -r requirements.txt

# Install packages individually if needed
pip install numpy pandas matplotlib
pip install tensorflow scikit-learn
```

#### Network Issues
```bash
# Use different index
pip install -r requirements.txt -i https://pypi.python.org/simple/

# Or use conda for problematic packages
conda install numpy pandas matplotlib
pip install tensorflow scikit-learn
```

### Package-Specific Issues

#### TensorFlow Installation
```bash
# For CPU only
pip install tensorflow

# For GPU support (requires CUDA)
pip install tensorflow-gpu

# Verify installation
python -c "import tensorflow as tf; print(tf.config.list_physical_devices('GPU'))"
```

#### Plotly/Visualization Issues
```bash
# Install system dependencies (Ubuntu)
sudo apt-get install python3-tk

# Or use conda
conda install -c conda-forge plotly
```

#### Database Issues
```bash
# Install SQLite development headers (Ubuntu)
sudo apt-get install libsqlite3-dev

# Or use pip (should work automatically)
pip install sqlite3
```

## 🚀 First Run

### 1. Initialize Database
```bash
python -c "from monitoring_system.monitoring_manager import init_database; init_database()"
```

### 2. Start Monitoring System
```bash
python monitoring_system/start_monitoring.py
```

### 3. Access Dashboard
- Web Interface: http://localhost:5000
- API Documentation: http://localhost:5000/docs

### 4. Run Quick Test
```bash
# Run a simple backtest
python main.py --mode backtest --symbols AAPL --test
```

## 📱 Mobile App Setup

### Prerequisites
- Node.js 14+
- npm or yarn
- React Native development environment

### Installation
```bash
cd monitoring_system/mobile_app
npm install

# For iOS development
npm run ios

# For Android development
npm run android
```

### Configuration
Edit `app-config.json`:
```json
{
    "api_endpoint": "http://localhost:5000",
    "websocket_endpoint": "ws://localhost:5000/ws",
    "refresh_interval": 30
}
```

## 🔒 Security Setup

### 1. Secure Configuration
- Never commit API keys to version control
- Use environment variables for sensitive data
- Restrict API key permissions (read-only when possible)
- Enable 2FA on exchange accounts

### 2. Firewall Configuration
```bash
# Allow specific ports only
sudo ufw allow 5000  # Web dashboard
sudo ufw allow 8080  # API server
sudo ufw deny 80
sudo ufw deny 443
```

### 3. SSL/HTTPS (Production)
```bash
# Install SSL certificate
sudo apt-get install certbot python3-certbot-nginx

# Generate certificate
sudo certbot --nginx -d yourdomain.com
```

## 🐳 Docker Production Setup

### 1. Create Dockerfile
```dockerfile
FROM python:3.10-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
EXPOSE 5000 8080

CMD ["python", "main.py", "--mode", "monitor"]
```

### 2. Docker Compose
```yaml
version: '3.8'
services:
  finsight-ai:
    build: .
    ports:
      - "5000:5000"
      - "8080:8080"
    volumes:
      - ./data:/app/data
      - ./logs:/app/logs
    environment:
      - FINSIKHT_AI_ENV=production
    restart: unless-stopped
```

### 3. Run with Docker Compose
```bash
docker-compose up -d
```

## 🔄 Updates and Maintenance

### Updating the System
```bash
# Pull latest changes
git pull origin main

# Update dependencies
pip install -r requirements.txt --upgrade

# Migrate database if needed
python -m alembic upgrade head
```

### Regular Maintenance
```bash
# Clean old log files
find logs/ -name "*.log" -mtime +30 -delete

# Update data cache
python scripts/update_data_cache.py

# Backup configuration
cp config.json config.json.backup
```

## 📞 Getting Help

### Documentation
- Complete documentation: `/docs` directory
- API documentation: http://localhost:5000/docs
- Community forum: [forum.finsight-ai.com](https://forum.finsight-ai.com)

### Support Channels
- GitHub Issues: [Report bugs](https://github.com/finsight-ai/trading-system/issues)
- Discord: [Join community](https://discord.gg/finsight-ai)
- Email: support@finsight-ai.com

### Logging and Debugging
```bash
# Enable debug logging
python main.py --mode monitor --log-level DEBUG

# View logs
tail -f logs/system.log

# Check specific component logs
tail -f logs/data_collector.log
```

---

This installation guide covers all aspects of setting up the FinSight AI Trading System. For specific configuration options, see the [Configuration Guide](configuration.md). For usage instructions, see the [User Guide](user-guide.md).