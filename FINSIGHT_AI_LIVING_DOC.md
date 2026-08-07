# FinSight AI Living Documentation

## Overview
FinSight AI is a comprehensive autonomous quantitative trading system based on a 15-agent "Council of Experts" utilizing a hierarchical consensus mechanism.

## Core Modules
1. **Data Collection (`data_collector.py`)**: Fetches data from Binance (primary for crypto) and Yahoo Finance. Includes fallback mechanisms.
2. **Feature Engineering (`feature_engineer.py`)**: 70+ technical indicators, momentum metrics, and volatility measurements.
3. **Council of Experts (`council_v2.py`)**: 15 agents voting across Technical, Execution, ML, and Sentiment committees.
4. **Signal Integrity Gate (`signal_integrity_gate.py`)**: Validates signals against meta-labeler confidence and regime safety.
5. **Machine Learning (`ml_trainer.py`, `heterogeneous_ensemble.py`)**: LSTM, XGBoost, and TabNet stacked ensemble.
6. **Execution & Risk (`order_executor.py`, `risk_manager.py`)**: VaR/CVaR risk management and Kelly criterion sizing.
7. **Adaptive Retraining (`adaptive_retraining.py`)**: Automatically monitors performance decay and initiates retraining.

## Operating Modes (`admin.py`)
- **`demo`**: Runs a quick end-to-end sandbox demonstration.
- **`collect`**: Triggers data collection pipeline.
- **`train`**: Triggers ML model training pipeline.
- **`analyze`**: Triggers market analysis and signal generation.
- **`monitor`**: Starts the continuous background monitoring service.
- **`status`**: Checks the status of the monitoring daemon.
- **`stop`**: Stops the monitoring daemon.

## Configuration
The single source of truth for configuration is `config.json`. 
*Note: Legacy `optimized_` and `_demo` files have been moved to the `archive/` directory to reduce technical debt.*
