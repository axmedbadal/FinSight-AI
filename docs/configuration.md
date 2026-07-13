# Configuration Guide

Comprehensive guide for configuring the FinSight AI Trading System for different use cases and environments.

## 📋 Table of Contents

- [Configuration Overview](#-configuration-overview)
- [Basic Configuration](#-basic-configuration)
- [Advanced Settings](#-advanced-settings)
- [Environment Variables](#-environment-variables)
- [API Configuration](#-api-configuration)
- [Model Configuration](#-model-configuration)
- [Risk Management Settings](#-risk-management-settings)
- [Monitoring Configuration](#-monitoring-configuration)
- [Trading Parameters](#-trading-parameters)
- [Database Configuration](#-database-configuration)
- [Security Configuration](#-security-configuration)
- [Production Settings](#-production-settings)
- [Development Settings](#-development-settings)
- [Example Configurations](#-example-configurations)

## 🔧 Configuration Overview

### Configuration Methods

The FinSight AI system supports multiple configuration methods:

1. **JSON Configuration Files** - Primary configuration method
2. **Environment Variables** - For sensitive data and overrides
3. **Command Line Arguments** - For runtime overrides
4. **API Configuration** - For runtime API calls

### Configuration Precedence

Configuration values are resolved in this order (highest to lowest priority):
1. Command line arguments
2. Environment variables
3. JSON configuration file
4. Default values

### Configuration File Locations

- **Default**: `config.json` in project root
- **Custom**: `--config custom_config.json`
- **Environment**: `$FINSIKHT_AI_CONFIG`
- **User**: `~/.finsight_ai/config.json`

## 🏠 Basic Configuration

### Minimal Configuration

Create a basic `config.json`:

```json
{
    "operation_mode": "monitor",
    "symbols": ["AAPL", "GOOGL"],
    "initial_capital": 10000
}
```

### Standard Configuration Template

```json
{
    "operation_mode": "monitor",
    "symbols": ["BTCUSDT", "ETHUSDT", "AAPL", "GOOGL", "MSFT"],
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
        "prediction_horizon": 24
    },
    
    "monitoring": {
        "dashboard_port": 5000,
        "api_port": 8080,
        "refresh_interval": 30
    }
}
```

### Configuration Sections

#### Core Settings
- `operation_mode`: System operation mode
- `symbols`: Trading symbols list
- `timeframes`: Data timeframes
- `data_sources`: Data source selection

#### Trading Settings
- `initial_capital`: Starting capital
- `max_position_size`: Maximum position size
- `stop_loss`: Stop loss percentage
- `take_profit`: Take profit percentage
- `max_drawdown`: Maximum drawdown limit

#### Model Settings
- `type`: ML model type
- `sequence_length`: Input sequence length
- `prediction_horizon`: Forecast period
- `batch_size`: Training batch size
- `epochs`: Training epochs

#### Monitoring Settings
- `dashboard_port`: Web dashboard port
- `api_port`: API server port
- `refresh_interval`: Update frequency
- `alert_thresholds`: Alert configuration

## ⚙️ Advanced Settings

### Trading Configuration

```json
{
    "trading": {
        "initial_capital": 100000.0,
        "currency": "USD",
        
        "position_sizing": {
            "method": "kelly", // kelly, fixed_fraction, volatility_adjusted
            "max_position_size": 0.1,
            "min_position_size": 0.01,
            "kelly_fraction": 0.25
        },
        
        "risk_management": {
            "max_drawdown": 0.15,
            "max_single_position": 0.20,
            "max_sector_exposure": 0.30,
            "var_confidence": 0.95,
            "var_horizon_days": 1
        },
        
        "execution": {
            "slippage": 0.001,
            "commission": 0.0005,
            "market_hours_only": false,
            "allow_partial_fills": true
        },
        
        "stops_and_targets": {
            "stop_loss": 0.02,
            "take_profit": 0.06,
            "trailing_stop": true,
            "trailing_distance": 0.03,
            "time_stop_hours": 72
        }
    }
}
```

### Model Configuration

```json
{
    "model": {
        "type": "lstm",
        "architecture": {
            "layers": [
                {"type": "lstm", "units": 128, "return_sequences": true},
                {"type": "dropout", "rate": 0.2},
                {"type": "lstm", "units": 64},
                {"type": "dropout", "rate": 0.2},
                {"type": "dense", "units": 32, "activation": "relu"},
                {"type": "dense", "units": 1, "activation": "sigmoid"}
            ]
        },
        
        "training": {
            "sequence_length": 60,
            "prediction_horizon": 24,
            "batch_size": 32,
            "epochs": 100,
            "validation_split": 0.2,
            "early_stopping_patience": 10,
            "reduce_lr_patience": 5,
            "learning_rate": 0.001
        },
        
        "features": {
            "technical_indicators": [
                "sma", "ema", "rsi", "macd", "bollinger_bands",
                "stochastic", "williams_r", "cci", "atr"
            ],
            "price_features": ["returns", "log_returns", "volatility"],
            "volume_features": ["volume_sma", "volume_ratio", "money_flow"],
            "sentiment_features": ["news_sentiment", "social_sentiment"],
            "feature_scaling": "standard", // standard, minmax, robust
            "feature_selection": {
                "enabled": true,
                "method": "mutual_info", // mutual_info, chi2, f_classif
                "n_features": 50
            }
        },
        
        "validation": {
            "method": "time_series_cv", // time_series_cv, random_cv, expanding_window
            "n_splits": 5,
            "test_size": 0.2,
            "gap": 5
        },
        
        "hyperparameter_tuning": {
            "enabled": false,
            "method": "optuna", // optuna, grid_search, random_search
            "n_trials": 100,
            "search_space": {
                "units": [64, 128, 256],
                "dropout": [0.1, 0.2, 0.3, 0.4],
                "learning_rate": [0.0001, 0.001, 0.01],
                "batch_size": [16, 32, 64]
            }
        }
    }
}
```

### Data Collection Configuration

```json
{
    "data_collection": {
        "sources": {
            "binance": {
                "enabled": true,
                "api_key": "${BINANCE_API_KEY}",
                "api_secret": "${BINANCE_SECRET}",
                "base_url": "https://api.binance.com",
                "rate_limit": 1200, // requests per minute
                "timeout": 30,
                "retry_attempts": 3
            },
            "yahoo_finance": {
                "enabled": true,
                "timeout": 10,
                "retry_attempts": 3,
                "user_agent": "FinSight-AI/1.0"
            },
            "alpha_vantage": {
                "enabled": true,
                "api_key": "${ALPHA_VANTAGE_KEY}",
                "base_url": "https://www.alphavantage.co",
                "rate_limit": 5, // requests per minute (free tier)
                "timeout": 30
            },
            "news_api": {
                "enabled": true,
                "api_key": "${NEWSAPI_KEY}",
                "base_url": "https://newsapi.org/v2",
                "rate_limit": 1000, // requests per month
                "sources": ["bloomberg", "reuters", "marketwatch"],
                "language": "en"
            }
        },
        
        "collection": {
            "interval_seconds": 60,
            "max_history_days": 365,
            "retry_failed_requests": true,
            "cache_responses": true,
            "cache_duration_hours": 24,
            "parallel_requests": 5,
            "batch_size": 100
        },
        
        "validation": {
            "check_data_quality": true,
            "detect_outliers": true,
            "handle_missing_data": true,
            "interpolation_method": "linear",
            "outlier_threshold": 3.0
        }
    }
}
```

### Monitoring Configuration

```json
{
    "monitoring": {
        "dashboard": {
            "enabled": true,
            "port": 5000,
            "host": "localhost",
            "debug": false,
            "secret_key": "${FLASK_SECRET_KEY}",
            "ssl_enabled": false,
            "ssl_cert": "/path/to/cert.pem",
            "ssl_key": "/path/to/key.pem"
        },
        
        "api": {
            "enabled": true,
            "port": 8080,
            "rate_limit": {
                "enabled": true,
                "requests_per_minute": 60,
                "burst_size": 10
            },
            "authentication": {
                "enabled": false,
                "method": "jwt", // jwt, api_key, basic_auth
                "jwt_secret": "${JWT_SECRET}",
                "expiration_hours": 24
            }
        },
        
        "websocket": {
            "enabled": true,
            "port": 5001,
            "max_connections": 100,
            "ping_interval": 30
        },
        
        "alerts": {
            "enabled": true,
            "channels": {
                "email": {
                    "enabled": false,
                    "smtp_server": "smtp.gmail.com",
                    "smtp_port": 587,
                    "username": "${SMTP_USERNAME}",
                    "password": "${SMTP_PASSWORD}",
                    "use_tls": true
                },
                "slack": {
                    "enabled": false,
                    "webhook_url": "${SLACK_WEBHOOK}"
                },
                "webhook": {
                    "enabled": false,
                    "endpoints": [
                        {
                            "url": "${WEBHOOK_URL}",
                            "headers": {"Authorization": "Bearer ${WEBHOOK_TOKEN}"},
                            "events": ["trading", "risk", "system"]
                        }
                    ]
                }
            },
            
            "thresholds": {
                "system": {
                    "cpu_usage": 80,
                    "memory_usage": 85,
                    "disk_usage": 90
                },
                "performance": {
                    "max_drawdown": 0.10,
                    "min_sharpe_ratio": 1.0,
                    "max_volatility": 0.25,
                    "min_win_rate": 0.45
                },
                "risk": {
                    "max_portfolio_var": 0.05,
                    "max_position_concentration": 0.15,
                    "max_correlation": 0.80
                },
                "trading": {
                    "min_trades_per_day": 1,
                    "max_trades_per_day": 50,
                    "signal_accuracy_threshold": 0.60
                }
            }
        },
        
        "database": {
            "enabled": true,
            "type": "sqlite", // sqlite, postgresql, mysql
            "path": "./data/monitoring.db",
            "backup_enabled": true,
            "backup_interval_hours": 24,
            "retention_days": 90,
            "auto_cleanup": true
        }
    }
}
```

## 🌟 Environment Variables

### Required Environment Variables

```bash
# API Keys (Required)
export BINANCE_API_KEY="your_binance_api_key"
export BINANCE_SECRET="your_binance_secret"
export ALPHA_VANTAGE_KEY="your_alpha_vantage_key"
export NEWSAPI_KEY="your_newsapi_key"

# Optional API Keys
export FINNHUB_API_KEY="your_finnhub_key"
export IEX_CLOUD_API_KEY="your_iex_key"
export POLYGON_API_KEY="your_polygon_key"

# Database Configuration
export DATABASE_URL="sqlite:///./data/trading.db"
export REDIS_URL="redis://localhost:6379/0"

# Security
export FLASK_SECRET_KEY="your_secret_key"
export JWT_SECRET="your_jwt_secret"
export ENCRYPTION_KEY="your_encryption_key"

# SMTP Configuration
export SMTP_USERNAME="your_email@gmail.com"
export SMTP_PASSWORD="your_app_password"
export SMTP_SERVER="smtp.gmail.com"
export SMTP_PORT="587"

# Notification Services
export SLACK_WEBHOOK="https://hooks.slack.com/..."
export WEBHOOK_URL="https://your-webhook-url.com"
export WEBHOOK_TOKEN="your_webhook_token"

# Twilio (SMS)
export TWILIO_ACCOUNT_SID="your_twilio_sid"
export TWILIO_AUTH_TOKEN="your_twilio_token"
export TWILIO_PHONE_NUMBER="+1234567890"
```

### Environment Variable Configuration

Override JSON configuration with environment variables:

```bash
# Override operation mode
export FINSIKHT_AI_OPERATION_MODE="trade"

# Override symbols
export FINSIKHT_AI_SYMBOLS="AAPL,GOOGL,BTCUSDT"

# Override trading parameters
export FINSIKHT_AI_INITIAL_CAPITAL="50000"
export FINSIKHT_AI_MAX_POSITION_SIZE="0.05"
export FINSIKHT_AI_STOP_LOSS="0.015"

# Override model settings
export FINSIKHT_AI_MODEL_TYPE="gru"
export FINSIKHT_AI_SEQUENCE_LENGTH="30"
export FINSIKHT_AI_PREDICTION_HORIZON="12"

# Override monitoring
export FINSIKHT_AI_DASHBOARD_PORT="8080"
export FINSIKHT_AI_REFRESH_INTERVAL="15"

# Override logging
export FINSIKHT_AI_LOG_LEVEL="DEBUG"
export FINSIKHT_AI_LOG_FILE="./logs/trading.log"
```

### Environment File (.env)

Create a `.env` file in the project root:

```bash
# API Keys
BINANCE_API_KEY=your_binance_api_key
BINANCE_SECRET=your_binance_secret
ALPHA_VANTAGE_KEY=your_alpha_vantage_key
NEWSAPI_KEY=your_newsapi_key

# Trading Parameters
FINSIKHT_AI_OPERATION_MODE=monitor
FINSIKHT_AI_SYMBOLS=AAPL,GOOGL,BTCUSDT,ETHUSDT
FINSIKHT_AI_INITIAL_CAPITAL=100000
FINSIKHT_AI_MAX_POSITION_SIZE=0.1
FINSIKHT_AI_STOP_LOSS=0.02
FINSIKHT_AI_TAKE_PROFIT=0.06

# Model Settings
FINSIKHT_AI_MODEL_TYPE=lstm
FINSIKHT_AI_SEQUENCE_LENGTH=60
FINSIKHT_AI_PREDICTION_HORIZON=24

# Monitoring
FINSIKHT_AI_DASHBOARD_PORT=5000
FINSIKHT_AI_API_PORT=8080
FINSIKHT_AI_REFRESH_INTERVAL=30
FINSIKHT_AI_LOG_LEVEL=INFO

# Security
FLASK_SECRET_KEY=your_secret_key
JWT_SECRET=your_jwt_secret
ENCRYPTION_KEY=your_encryption_key

# Database
DATABASE_URL=sqlite:///./data/trading.db
REDIS_URL=redis://localhost:6379/0

# Notifications
SMTP_USERNAME=your_email@gmail.com
SMTP_PASSWORD=your_app_password
SLACK_WEBHOOK=https://hooks.slack.com/...
TWILIO_ACCOUNT_SID=your_twilio_sid
TWILIO_AUTH_TOKEN=your_twilio_token
```

## 🔑 API Configuration

### Binance API Setup

```json
{
    "binance": {
        "enabled": true,
        "api_key": "${BINANCE_API_KEY}",
        "api_secret": "${BINANCE_SECRET}",
        "base_url": "https://api.binance.com",
        "testnet": false, // true for testnet
        "rate_limit": {
            "requests_per_minute": 1200,
            "orders_per_second": 10,
            "weight_per_request": 1
        },
        "time_sync": true,
        "recv_window": 5000
    }
}
```

### Alpha Vantage Setup

```json
{
    "alpha_vantage": {
        "enabled": true,
        "api_key": "${ALPHA_VANTAGE_KEY}",
        "base_url": "https://www.alphavantage.co",
        "rate_limit": {
            "requests_per_day": 500, // free tier
            "requests_per_minute": 5
        },
        "timeout": 30,
        "retry_attempts": 3
    }
}
```

### News API Setup

```json
{
    "news_api": {
        "enabled": true,
        "api_key": "${NEWSAPI_KEY}",
        "base_url": "https://newsapi.org/v2",
        "sources": [
            "bloomberg",
            "reuters", 
            "marketwatch",
            "cnbc",
            "financial-times"
        ],
        "language": "en",
        "sort_by": "publishedAt",
        "page_size": 100
    }
}
```

### Finnhub Setup (Optional)

```json
{
    "finnhub": {
        "enabled": false,
        "api_key": "${FINNHUB_API_KEY}",
        "base_url": "https://finnhub.io/api/v1",
        "rate_limit": 60 // requests per minute
    }
}
```

## 🤖 Model Configuration

### LSTM Model Configuration

```json
{
    "lstm_model": {
        "type": "lstm",
        "architecture": {
            "input_shape": [60, 10], // sequence_length, n_features
            "layers": [
                {
                    "type": "LSTM",
                    "units": 128,
                    "return_sequences": true,
                    "dropout": 0.2,
                    "recurrent_dropout": 0.2
                },
                {
                    "type": "LSTM", 
                    "units": 64,
                    "dropout": 0.2,
                    "recurrent_dropout": 0.2
                },
                {
                    "type": "Dense",
                    "units": 32,
                    "activation": "relu"
                },
                {
                    "type": "Dense",
                    "units": 1,
                    "activation": "sigmoid"
                }
            ]
        },
        "compile": {
            "optimizer": {
                "type": "adam",
                "learning_rate": 0.001,
                "beta_1": 0.9,
                "beta_2": 0.999
            },
            "loss": "binary_crossentropy",
            "metrics": ["accuracy", "precision", "recall"]
        }
    }
}
```

### GRU Model Configuration

```json
{
    "gru_model": {
        "type": "gru",
        "architecture": {
            "layers": [
                {
                    "type": "GRU",
                    "units": 100,
                    "return_sequences": true,
                    "dropout": 0.3
                },
                {
                    "type": "Dropout",
                    "rate": 0.3
                },
                {
                    "type": "GRU",
                    "units": 50,
                    "dropout": 0.3
                },
                {
                    "type": "Dense",
                    "units": 25,
                    "activation": "relu"
                },
                {
                    "type": "Dropout",
                    "rate": 0.5
                },
                {
                    "type": "Dense",
                    "units": 1,
                    "activation": "sigmoid"
                }
            ]
        }
    }
}
```

### Attention Model Configuration

```json
{
    "attention_model": {
        "type": "attention",
        "architecture": {
            "encoder": {
                "type": "bidirectional",
                "units": 64,
                "layers": 2
            },
            "attention": {
                "type": "luong", // luong, bahdanau
                "units": 64
            },
            "decoder": {
                "type": "gru",
                "units": 64,
                "layers": 1
            }
        }
    }
}
```

### Model Training Configuration

```json
{
    "training": {
        "data_split": {
            "train": 0.7,
            "validation": 0.15,
            "test": 0.15
        },
        "cross_validation": {
            "method": "time_series",
            "n_splits": 5,
            "gap": 5
        },
        "callbacks": [
            {
                "type": "early_stopping",
                "monitor": "val_loss",
                "patience": 10,
                "restore_best_weights": true
            },
            {
                "type": "reduce_lr",
                "monitor": "val_loss",
                "factor": 0.5,
                "patience": 5,
                "min_lr": 0.00001
            },
            {
                "type": "model_checkpoint",
                "filepath": "./models/checkpoints/best_model.h5",
                "monitor": "val_accuracy",
                "save_best_only": true
            }
        ]
    }
}
```

## ⚠️ Risk Management Settings

### Portfolio Risk Management

```json
{
    "risk_management": {
        "position_sizing": {
            "method": "kelly", // fixed_fraction, kelly, volatility_adjusted
            "max_position_size": 0.10,
            "min_position_size": 0.01,
            "kelly_fraction": 0.25,
            "volatility_target": 0.15
        },
        
        "stop_losses": {
            "fixed_percent": 0.02,
            "atr_multiple": 2.0,
            "support_resistance": true,
            "trailing_stop": true,
            "trailing_distance": 0.03
        },
        
        "portfolio_limits": {
            "max_drawdown": 0.15,
            "max_single_position": 0.20,
            "max_sector_exposure": 0.30,
            "max_correlation": 0.80,
            "max_leverage": 2.0
        },
        
        "var_calculation": {
            "method": "historical", // historical, parametric, monte_carlo
            "confidence_level": 0.95,
            "horizon_days": 1,
            "window_size": 252
        },
        
        "stress_testing": {
            "enabled": true,
            "scenarios": [
                {
                    "name": "market_crash",
                    "equity_shock": -0.20,
                    "volatility_multiplier": 2.0
                },
                {
                    "name": "sector_rotation",
                    "tech_shock": -0.15,
                    "defensive_up": 0.10
                }
            ]
        }
    }
}
```

### Individual Position Limits

```json
{
    "position_limits": {
        "max_position_value": 50000,
        "max_position_percent": 0.15,
        "min_position_value": 1000,
        "correlation_limit": 0.70,
        "volatility_limit": 0.50,
        "liquidity_limit": 1000000
    }
}
```

### Sector and Geographic Limits

```json
{
    "exposure_limits": {
        "sectors": {
            "technology": 0.25,
            "financial": 0.20,
            "healthcare": 0.15,
            "energy": 0.15,
            "consumer": 0.15,
            "industrial": 0.10
        },
        "geographies": {
            "us": 0.60,
            "europe": 0.25,
            "asia": 0.10,
            "emerging": 0.05
        },
        "asset_classes": {
            "equities": 0.70,
            "crypto": 0.20,
            "bonds": 0.05,
            "commodities": 0.05
        }
    }
}
```

## 📊 Monitoring Configuration

### System Health Monitoring

```json
{
    "system_monitoring": {
        "components": {
            "data_collector": {
                "enabled": true,
                "check_interval": 60,
                "alert_on_failure": true,
                "max_failure_duration": 300
            },
            "ml_trainer": {
                "enabled": true,
                "check_interval": 300,
                "alert_on_failure": true,
                "model_refresh_hours": 24
            },
            "signal_generator": {
                "enabled": true,
                "check_interval": 30,
                "min_signals_per_hour": 1,
                "max_signals_per_hour": 10
            },
            "risk_manager": {
                "enabled": true,
                "check_interval": 120,
                "alert_on_limit_breach": true
            }
        },
        
        "health_checks": {
            "api_response_time": {
                "warning": 2000, // milliseconds
                "critical": 5000
            },
            "memory_usage": {
                "warning": 80, // percentage
                "critical": 90
            },
            "cpu_usage": {
                "warning": 70,
                "critical": 85
            },
            "disk_usage": {
                "warning": 80,
                "critical": 90
            }
        }
    }
}
```

### Performance Monitoring

```json
{
    "performance_monitoring": {
        "metrics": {
            "portfolio_return": {
                "enabled": true,
                "calculation_periods": ["daily", "weekly", "monthly"],
                "benchmark_comparison": true
            },
            "risk_metrics": {
                "enabled": true,
                "sharpe_ratio": true,
                "sortino_ratio": true,
                "max_drawdown": true,
                "calmar_ratio": true
            },
            "trading_metrics": {
                "enabled": true,
                "win_rate": true,
                "profit_factor": true,
                "average_trade": true,
                "trade_frequency": true
            }
        },
        
        "benchmarking": {
            "enabled": true,
            "benchmarks": ["SPY", "QQQ", "BITCOIN"],
            "comparison_periods": ["1M", "3M", "6M", "1Y"],
            "risk_adjustment": true
        }
    }
}
```

### Alert Configuration

```json
{
    "alerts": {
        "email": {
            "enabled": true,
            "smtp_server": "smtp.gmail.com",
            "smtp_port": 587,
            "username": "${SMTP_USERNAME}",
            "password": "${SMTP_PASSWORD}",
            "use_tls": true,
            "recipients": [
                "trader@company.com",
                "risk@company.com"
            ]
        },
        
        "slack": {
            "enabled": true,
            "webhook_url": "${SLACK_WEBHOOK}",
            "channels": {
                "trading": "#trading-signals",
                "alerts": "#alerts",
                "errors": "#system-errors"
            }
        },
        
        "webhook": {
            "enabled": false,
            "endpoints": [
                {
                    "url": "https://hooks.zapier.com/...",
                    "events": ["trading", "risk"],
                    "authentication": {
                        "type": "bearer",
                        "token": "${WEBHOOK_TOKEN}"
                    }
                }
            ]
        },
        
        "sms": {
            "enabled": false,
            "provider": "twilio",
            "account_sid": "${TWILIO_SID}",
            "auth_token": "${TWILIO_TOKEN}",
            "from_number": "${TWILIO_PHONE}",
            "to_numbers": ["+1234567890"]
        }
    }
}
```

## 💰 Trading Parameters

### Basic Trading Settings

```json
{
    "trading_parameters": {
        "capital": {
            "initial": 100000,
            "currency": "USD",
            "allow_leverage": true,
            "max_leverage": 2.0
        },
        
        "position_management": {
            "sizing_method": "fixed_fraction",
            "sizing_params": {
                "fixed_fraction": 0.02,
                "risk_per_trade": 0.01,
                "max_position_size": 0.10
            },
            "rebalancing": {
                "frequency": "daily", // hourly, daily, weekly
                "threshold": 0.05,
                "min_trade_size": 100
            }
        },
        
        "execution": {
            "order_types": ["market", "limit", "stop"],
            "slippage_allowance": 0.001,
            "commission_rate": 0.0005,
            "partial_fills": true,
            "time_in_force": "GTC", // GTC, IOC, FOK
            "expire_time_hours": 24
        },
        
        "timing": {
            "market_hours_only": false,
            "avoid_news_events": false,
            "avoid_low_liquidity": true,
            "min_volume_threshold": 1000000,
            "max_spread_percent": 0.5
        }
    }
}
```

### Advanced Trading Parameters

```json
{
    "advanced_trading": {
        "signal_filtering": {
            "min_signal_strength": 0.6,
            "min_confidence_score": 0.7,
            "signal_consensus": 2, // minimum number of models agreeing
            "reject_outlier_signals": true,
            "volatility_filter": {
                "enabled": true,
                "max_volatility": 0.50,
                "min_volatility": 0.05
            }
        },
        
        "risk_adjustments": {
            "volatility_scaling": true,
            "correlation_adjustment": true,
            "market_regime_detection": true,
            "dynamic_stop_loss": true,
            "position_sizing_by_volatility": true
        },
        
        "order_management": {
            "smart_routing": true,
            "iceberg_orders": false,
            "time_weighted_average": false,
            "volume_weighted_average": false,
            "implementation_shortfall": 0.001
        },
        
        "execution_algorithms": {
            "twap": {
                "enabled": false,
                "duration_hours": 2,
                "max_slice_percent": 10
            },
            "vwap": {
                "enabled": false,
                "deviation_tolerance": 0.02
            },
            "implementation_shortfall": {
                "enabled": false,
                "risk_aversion": 0.5,
                "cost_benchmark": "arrival_price"
            }
        }
    }
}
```

## 🗄️ Database Configuration

### SQLite Configuration

```json
{
    "database": {
        "sqlite": {
            "enabled": true,
            "path": "./data/trading.db",
            "timeout": 30,
            "check_same_thread": false,
            "isolation_level": null, // autocommit
            "backup": {
                "enabled": true,
                "interval_hours": 24,
                "retention_days": 30,
                "backup_path": "./backups/"
            }
        }
    }
}
```

### PostgreSQL Configuration

```json
{
    "database": {
        "postgresql": {
            "enabled": false,
            "host": "localhost",
            "port": 5432,
            "database": "finsight_ai",
            "username": "${DB_USERNAME}",
            "password": "${DB_PASSWORD}",
            "pool_size": 10,
            "max_overflow": 20,
            "pool_timeout": 30,
            "pool_recycle": 3600,
            "ssl_mode": "prefer"
        }
    }
}
```

### Redis Configuration

```json
{
    "redis": {
        "enabled": false,
        "host": "localhost",
        "port": 6379,
        "db": 0,
        "password": "${REDIS_PASSWORD}",
        "ssl": false,
        "connection_pool": {
            "max_connections": 10,
            "retry_on_timeout": true,
            "socket_keepalive": true,
            "socket_keepalive_options": {}
        }
    }
}
```

### Database Schema Configuration

```json
{
    "database_schema": {
        "version": "1.0",
        "migrations": {
            "enabled": true,
            "path": "./migrations/",
            "auto_migrate": true
        },
        "indexes": {
            "market_data": ["symbol", "timestamp"],
            "trades": ["symbol", "timestamp", "side"],
            "signals": ["symbol", "timestamp", "model"],
            "positions": ["symbol", "timestamp"]
        },
        "partitioning": {
            "enabled": false,
            "method": "range",
            "column": "timestamp",
            "interval": "month"
        }
    }
}
```

## 🔒 Security Configuration

### Authentication Configuration

```json
{
    "authentication": {
        "enabled": false,
        "method": "jwt", // jwt, api_key, oauth2, ldap
        
        "jwt": {
            "secret_key": "${JWT_SECRET}",
            "algorithm": "HS256",
            "expiration_hours": 24,
            "refresh_expiration_days": 7,
            "issuer": "finsight-ai"
        },
        
        "api_key": {
            "header_name": "X-API-Key",
            "key_rotation_days": 30,
            "max_requests_per_hour": 1000
        },
        
        "oauth2": {
            "enabled": false,
            "provider": "google",
            "client_id": "${OAUTH_CLIENT_ID}",
            "client_secret": "${OAUTH_CLIENT_SECRET}",
            "redirect_uri": "http://localhost:8080/oauth/callback"
        }
    }
}
```

### Authorization Configuration

```json
{
    "authorization": {
        "enabled": false,
        "rbac": {
            "enabled": true,
            "roles": [
                {
                    "name": "admin",
                    "permissions": ["read", "write", "delete", "manage"]
                },
                {
                    "name": "trader",
                    "permissions": ["read", "write"]
                },
                {
                    "name": "observer",
                    "permissions": ["read"]
                }
            ]
        },
        
        "permissions": {
            "api_access": {
                "admin": ["*"],
                "trader": ["/api/trading", "/api/monitoring"],
                "observer": ["/api/monitoring", "/api/reports"]
            },
            "data_access": {
                "admin": ["*"],
                "trader": ["current_positions", "trading_history"],
                "observer": ["aggregated_metrics", "reports"]
            }
        }
    }
}
```

### Encryption Configuration

```json
{
    "encryption": {
        "enabled": true,
        "algorithm": "AES-256-GCM",
        "key_derivation": "PBKDF2",
        "key_rotation_days": 90,
        "encrypt_fields": [
            "api_keys",
            "secrets",
            "personal_data",
            "trading_signals"
        ],
        "key_management": {
            "provider": "filesystem", // filesystem, hsm, aws_kms
            "key_file": "./keys/encryption.key",
            "backup_keys": "./keys/backup/"
        }
    }
}
```

### Network Security

```json
{
    "network_security": {
        "ssl": {
            "enabled": false,
            "cert_file": "/path/to/cert.pem",
            "key_file": "/path/to/key.pem",
            "ca_file": "/path/to/ca.pem",
            "verify_mode": "CERT_REQUIRED"
        },
        
        "cors": {
            "enabled": true,
            "origins": ["http://localhost:3000", "https://yourdomain.com"],
            "methods": ["GET", "POST", "PUT", "DELETE"],
            "headers": ["Content-Type", "Authorization"],
            "credentials": true
        },
        
        "rate_limiting": {
            "enabled": true,
            "requests_per_minute": 100,
            "requests_per_hour": 1000,
            "burst_size": 20,
            "whitelist": ["127.0.0.1", "::1"]
        },
        
        "ip_whitelist": {
            "enabled": false,
            "allowed_ips": [
                "192.168.1.0/24",
                "10.0.0.0/8"
            ],
            "deny_all": true
        }
    }
}
```

## 🏭 Production Settings

### Production Configuration

```json
{
    "production": {
        "environment": "production",
        "debug": false,
        "testing": false,
        
        "server": {
            "host": "0.0.0.0",
            "dashboard_port": 80,
            "api_port": 443,
            "workers": 4,
            "worker_class": "gevent",
            "max_requests": 1000,
            "max_requests_jitter": 50,
            "timeout": 30
        },
        
        "logging": {
            "level": "INFO",
            "format": "json",
            "file": "/var/log/finsight-ai/application.log",
            "max_file_size": "100MB",
            "backup_count": 5,
            "compress": true
        },
        
        "monitoring": {
            "health_check": {
                "enabled": true,
                "endpoint": "/health",
                "timeout": 5
            },
            "metrics": {
                "enabled": true,
                "endpoint": "/metrics",
                "format": "prometheus"
            }
        },
        
        "backup": {
            "enabled": true,
            "schedule": "0 2 * * *", // daily at 2 AM
            "retention_days": 30,
            "compression": true,
            "encryption": true,
            "s3_backup": {
                "enabled": false,
                "bucket": "finsight-ai-backups",
                "region": "us-east-1"
            }
        }
    }
}
```

### Scalability Configuration

```json
{
    "scalability": {
        "load_balancing": {
            "enabled": true,
            "algorithm": "round_robin", // round_robin, least_connections
            "health_checks": true,
            "sticky_sessions": false
        },
        
        "caching": {
            "enabled": true,
            "provider": "redis",
            "ttl_seconds": 3600,
            "cache_keys": [
                "market_data:*",
                "analysis_results:*",
                "signal_history:*"
            ]
        },
        
        "async_processing": {
            "enabled": true,
            "max_workers": 8,
            "queue_size": 1000,
            "task_timeout": 300
        },
        
        "database_scaling": {
            "read_replicas": 2,
            "connection_pooling": true,
            "query_optimization": true,
            "indexing_strategy": "automatic"
        }
    }
}
```

### Monitoring and Alerting

```json
{
    "production_monitoring": {
        "system_metrics": {
            "cpu": {"enabled": true, "interval": 30},
            "memory": {"enabled": true, "interval": 30},
            "disk": {"enabled": true, "interval": 60},
            "network": {"enabled": true, "interval": 30}
        },
        
        "application_metrics": {
            "response_time": {"enabled": true, "threshold": 2000},
            "error_rate": {"enabled": true, "threshold": 0.05},
            "throughput": {"enabled": true, "unit": "requests_per_second"},
            "availability": {"enabled": true, "sla": 0.999}
        },
        
        "business_metrics": {
            "trading_volume": {"enabled": true},
            "signal_accuracy": {"enabled": true},
            "portfolio_performance": {"enabled": true},
            "risk_metrics": {"enabled": true}
        }
    }
}
```

## 💻 Development Settings

### Development Configuration

```json
{
    "development": {
        "environment": "development",
        "debug": true,
        "testing": false,
        
        "server": {
            "host": "localhost",
            "dashboard_port": 5000,
            "api_port": 8080,
            "hot_reload": true,
            "auto_restart": true
        },
        
        "logging": {
            "level": "DEBUG",
            "format": "detailed",
            "file": "./logs/development.log",
            "console": true,
            "database": true
        },
        
        "features": {
            "mock_data": false,
            "debug_mode": true,
            "profiling": true,
            "test_endpoints": true
        }
    }
}
```

### Testing Configuration

```json
{
    "testing": {
        "environment": "test",
        "debug": false,
        "database": {
            "url": "sqlite:///:memory:",
            "reset_each_test": true
        },
        
        "mock_external_apis": true,
        "test_data": {
            "symbols": ["TEST1", "TEST2", "TEST3"],
            "timeframes": ["1h"],
            "historical_days": 30
        },
        
        "test_coverage": {
            "enabled": true,
            "minimum_coverage": 80,
            "excluded_files": ["*/tests/*", "*/migrations/*"]
        }
    }
}
```

### Debug Configuration

```json
{
    "debug": {
        "enabled": true,
        "sql_logging": true,
        "api_logging": true,
        "performance_profiling": true,
        "memory_profiling": false,
        "stack_traces": true,
        
        "debug_endpoints": {
            "/debug/sql": "SQL query logging",
            "/debug/profiler": "Performance profiler",
            "/debug/memory": "Memory usage",
            "/debug/config": "Current configuration"
        }
    }
}
```

## 📋 Example Configurations

### Conservative Stock Portfolio

```json
{
    "name": "Conservative Stock Portfolio",
    "description": "Low-risk stock portfolio for beginners",
    
    "operation_mode": "trade",
    "symbols": ["AAPL", "MSFT", "GOOGL", "JNJ", "PG"],
    "timeframes": ["1d"],
    
    "trading": {
        "initial_capital": 50000,
        "max_position_size": 0.05,
        "stop_loss": 0.01,
        "take_profit": 0.02,
        "max_drawdown": 0.08
    },
    
    "model": {
        "type": "gru",
        "sequence_length": 30,
        "prediction_horizon": 5
    },
    
    "risk_management": {
        "position_sizing": {
            "method": "fixed_fraction",
            "fixed_fraction": 0.02
        },
        "portfolio_limits": {
            "max_single_position": 0.05,
            "max_sector_exposure": 0.20
        }
    }
}
```

### Aggressive Crypto Trading

```json
{
    "name": "Aggressive Crypto Trading",
    "description": "High-risk cryptocurrency trading strategy",
    
    "operation_mode": "trade",
    "symbols": ["BTCUSDT", "ETHUSDT", "ADAUSDT", "SOLUSDT"],
    "timeframes": ["1h", "4h"],
    
    "trading": {
        "initial_capital": 100000,
        "max_position_size": 0.25,
        "stop_loss": 0.05,
        "take_profit": 0.20,
        "max_drawdown": 0.30
    },
    
    "model": {
        "type": "attention",
        "sequence_length": 120,
        "prediction_horizon": 48
    },
    
    "risk_management": {
        "position_sizing": {
            "method": "kelly",
            "kelly_fraction": 0.33
        },
        "portfolio_limits": {
            "max_single_position": 0.25,
            "max_correlation": 0.70,
            "max_leverage": 3.0
        }
    }
}
```

### Research & Development

```json
{
    "name": "Research & Development",
    "description": "Configuration for strategy research and model development",
    
    "operation_mode": "analyze",
    "symbols": ["SPY", "QQQ", "IWM", "AAPL", "TSLA", "NVDA"],
    "timeframes": ["5m", "15m", "1h", "4h", "1d"],
    
    "data_collection": {
        "max_history_days": 1095,
        "cache_responses": true,
        "parallel_requests": 10
    },
    
    "model": {
        "type": "lstm",
        "sequence_length": 240,
        "prediction_horizon": 24,
        "hyperparameter_tuning": {
            "enabled": true,
            "n_trials": 100
        }
    },
    
    "monitoring": {
        "refresh_interval": 10,
        "detailed_logging": true,
        "performance_profiling": true
    }
}
```

### Live Trading Configuration

```json
{
    "name": "Live Trading System",
    "description": "Production live trading configuration with enhanced security",
    
    "operation_mode": "trade",
    "symbols": ["AAPL", "GOOGL", "MSFT", "BTCUSDT"],
    "timeframes": ["1h", "1d"],
    
    "trading": {
        "initial_capital": 250000,
        "max_position_size": 0.15,
        "stop_loss": 0.02,
        "take_profit": 0.06,
        "max_drawdown": 0.12
    },
    
    "api_configuration": {
        "binance": {
            "testnet": false,
            "rate_limit": 1200,
            "time_sync": true
        },
        "brokers": {
            "interactive_brokers": {
                "enabled": true,
                "host": "localhost",
                "port": 7497,
                "client_id": 1
            }
        }
    },
    
    "security": {
        "encryption": {
            "enabled": true,
            "algorithm": "AES-256-GCM"
        },
        "authentication": {
            "enabled": true,
            "method": "jwt"
        },
        "network_security": {
            "ssl": {
                "enabled": true,
                "cert_file": "/etc/ssl/certs/finsight-ai.crt",
                "key_file": "/etc/ssl/private/finsight-ai.key"
            }
        }
    },
    
    "monitoring": {
        "alerts": {
            "email": {"enabled": true},
            "slack": {"enabled": true},
            "sms": {"enabled": true}
        },
        "backup": {
            "enabled": true,
            "schedule": "0 */6 * * *"
        }
    }
}
```

---

This configuration guide provides comprehensive coverage of all configuration options available in the FinSight AI Trading System. For specific implementation details, refer to the [API Documentation](api-documentation.md) or [Developer Guide](developer-guide.md).