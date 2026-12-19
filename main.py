#!/usr/bin/env python3
"""
FinSight AI Trading System - Main Entry Point
=============================================

A comprehensive trading system with real-time data collection, analysis, signal generation,
and portfolio management capabilities.

Operation Modes:
- collect: Data collection only
- analyze: Analysis and signal generation  
- trade: Full trading simulation
- monitor: Real-time monitoring mode
- backtest: Historical strategy testing
- train: Model training mode

Author: FinSight AI Team
Date: 2025-11-06
Version: 2.0.0
"""

import argparse
import asyncio
import json
import logging
import os
import signal
import sys
import threading
import time
import traceback
import warnings
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from db_layer import get_sync_connection as _db_get_sync_connection
from db_layer import pg_compatible_ddl as _pg_ddl

# Suppress warnings for cleaner output
warnings.filterwarnings('ignore')

# Configure logging
from logging_config import get_logger

# Import system components
try:
    from data_collector import DataCollector
except ImportError as e:
    print(f"Warning: DataCollector could not be imported: {e}")
    DataCollector = None

try:
    from feature_engineer import FeatureEngineer
except ImportError as e:
    print(f"Warning: FeatureEngineer could not be imported: {e}")
    FeatureEngineer = None

# The ML trainer (and its torch dependency) is imported lazily inside the
# orchestrator: it costs ~10s of startup time and is only needed for training.

try:
    from signal_generator import SignalGenerator
except ImportError as e:
    print(f"Warning: SignalGenerator could not be imported: {e}")
    SignalGenerator = None

try:
    from risk_manager import RiskManager
except ImportError as e:
    print(f"Warning: RiskManager could not be imported: {e}")
    RiskManager = None

try:
    from backtester import Backtester
except ImportError as e:
    print(f"Warning: Backtester could not be imported: {e}")
    Backtester = None

try:
    from news_analyzer import NewsAnalyzer
except ImportError as e:
    print(f"Warning: NewsAnalyzer could not be imported: {e}")
    NewsAnalyzer = None

try:
    from adaptive_retraining import AdaptiveRetrainingSystem as AdaptiveRetraining
    from adaptive_retraining import RetrainingConfig
except ImportError as e:
    print(f"Warning: AdaptiveRetraining could not be imported: {e}")
    AdaptiveRetraining = None
    RetrainingConfig = None


@dataclass
class SystemConfig:
    """System-wide configuration management"""
    
    # Operation settings
    operation_mode: str = "monitor"
    symbols: list[str] = None
    timeframes: list[str] = None
    crypto_spot_universe: list[str] = None
    default_timeframe: str = "15m"
    mtf_alignment_required: bool = True
    mtf_min_agreement: int = 2
    # Live OHLCV timeframe the council/signal generator scans (e.g. "5m")
    signal_timeframe: str = "5m"
    # Minimum consensus confidence required before a paper trade is executed (0.0-1.0)
    min_confidence: float = 0.5
    
    # Data collection settings
    data_sources: list[str] = None
    collection_interval: int = 60  # seconds
    max_history_days: int = 365
    
    # Model settings
    model_type: str = "lstm"
    sequence_length: int = 60
    prediction_horizon: int = 24
    # Training bounds (also used by smoke tests for a fast end-to-end train)
    num_epochs: int = 100
    ensemble_size: int = 5
    
    # Trading settings
    initial_capital: float = 100000.0
    max_position_size: float = 0.1  # 10% max per position
    stop_loss: float = 0.02  # 2% stop loss
    take_profit: float = 0.06  # 6% take profit
    
    # Risk management
    max_drawdown: float = 0.15  # 15% max drawdown
    var_threshold: float = 0.05  # 5% VaR threshold
    
    # Monitoring settings
    monitoring_interval: int = 30
    alert_thresholds: dict[str, float] = None
    
    # Performance settings
    max_workers: int = 4
    batch_size: int = 32
    cache_enabled: bool = True
    
    # API Settings
    newsapi_key: str = None
    
    # System Settings
    log_level: str = "INFO"
    max_concurrent_requests: int = 5
    retry_attempts: int = 3
    
    # Component Configs
    newsapi: dict[str, Any] = None
    finviz: dict[str, Any] = None
    processing: dict[str, Any] = None
    monitoring: dict[str, Any] = None

    sentiment_weight: float = 0.15
    use_calibrated_confidence: bool = True
    base_bps: float = 5.0
    impact_factor_bps_per_percent: float = 10.0
    sentiment_off: bool = False
    trace_signals: bool = False
    test_mode: bool = False
    dry_run: bool = False
    enable_yahoo_finance: bool = True
    # DATA-1: start Binance WebSocket streamer in runtime modes (REST remains
    # the automatic fallback whenever the stream is unavailable or stale).
    enable_ws_streamer: bool = True

    # Paths
    data_dir: str = "data"
    logs_dir: str = "logs"
    models_dir: str = "models"
    output_dir: str = "output"
    
    # v5.1 config blocks (dicts for backward compatibility)
    win_definition: dict[str, Any] = None
    meta_labeler: dict[str, Any] = None
    risk_management: dict[str, Any] = None
    circuit_breakers: dict[str, Any] = None
    agent_auto_disable: dict[str, Any] = None
    pair_strategy_boosts: dict[str, Any] = None
    dynamic_exits: dict[str, Any] = None
    
    def __post_init__(self):
        if self.symbols is None:
            self.symbols = ["BTCUSDT", "SOLUSDT", "XRPUSDT", "SUIUSDT", "DOTUSDT", "ADAUSDT", "XLMUSDT"]
        
        if self.crypto_spot_universe is None:
            self.crypto_spot_universe = ["BTCUSDT", "SOLUSDT", "XRPUSDT", "SUIUSDT", "DOTUSDT", "ADAUSDT", "XLMUSDT"]
        
        if self.timeframes is None:
            self.timeframes = ["5m", "15m", "1h", "4h", "1d"]
        
        if self.data_sources is None:
            self.data_sources = ["binance", "yahoo", "alpha_vantage"]
        
        if self.alert_thresholds is None:
            self.alert_thresholds = {
                "max_drawdown": 0.10,
                "min_sharpe_ratio": 1.0,
                "max_volatility": 0.25,
                "min_trades_per_day": 5
            }


class SystemOrchestrator:
    """Main system orchestrator for coordinating all components"""
    
    def __init__(self, config: SystemConfig):
        self.config = config
        self.logger = get_logger("FinSightAI")
        self.running = False
        self.tasks = []
        
        # Initialize components
        self.data_collector = None
        self.feature_engineer = None
        self.ml_trainer = None
        self.signal_generator = None
        self.risk_manager = None
        self.backtester = None
        self.news_analyzer = None
        self.adaptive_retraining = None
        
        # Performance tracking
        self.performance_metrics = {}
        self.start_time = None
        
        self.logger.info("SystemOrchestrator initialized")
    
    async def initialize(self):
        """Initialize all system components"""
        try:
            self.logger.info("Initializing FinSight AI Trading System...")
            if self.config.test_mode:
                self.logger.info("TEST MODE: Using minimal initialization")
            
            for directory in [self.config.data_dir, self.config.logs_dir, 
                            self.config.models_dir, self.config.output_dir]:
                Path(directory).mkdir(parents=True, exist_ok=True)
            
            # Initialize data collector
            if DataCollector is not None:
                self.logger.info("Initializing Data Collector...")
                self.data_collector = DataCollector(
                    data_dir=self.config.data_dir,
                    max_workers=self.config.max_workers,
                    enable_yahoo_finance=self.config.enable_yahoo_finance
                )
                # Data source health check (spec 2.1.A.5): probe Binance once at
                # startup and set the active data source flag (binance/yahoo).
                try:
                    source = await self.data_collector.check_data_source_health(timeout=5.0)
                    self.logger.info(f"Active data source: {source}")
                except Exception as e:  # pragma: no cover - defensive
                    self.logger.warning(f"Data source health check failed ({e!s}); "
                                        "assuming Yahoo fallback")
                    self.data_collector.data_source = "yahoo"
            else:
                self.logger.error("DataCollector is required but not available!")
                raise ImportError("DataCollector module is required")
            
            # Initialize feature engineer
            if FeatureEngineer is not None:
                self.logger.info("Initializing Feature Engineer...")
                self.feature_engineer = FeatureEngineer()
            else:
                self.logger.warning("FeatureEngineer not available, skipping initialization")
                self.feature_engineer = None
            
            # Initialize ML trainer. Import lazily: ml_trainer pulls in torch
            # (~10s) and is only required by collect/train workflows.
            try:
                from ml_trainer import ModelConfig
                from ml_trainer import ModelTrainer as MLTrainerCls
            except ImportError as e:
                MLTrainerCls = None
                self.logger.warning(f"MLTrainer not available: {e}")

            if MLTrainerCls is not None:
                self.logger.info("Initializing ML Trainer...")

                # Create ModelConfig from SystemConfig
                model_config = ModelConfig(
                    model_type=self.config.model_type,
                    sequence_length=self.config.sequence_length,
                    prediction_horizons=[self.config.prediction_horizon],  # Convert to list
                    batch_size=self.config.batch_size,
                    num_epochs=self.config.num_epochs,
                    ensemble_size=self.config.ensemble_size,
                )
                
                self.ml_trainer = MLTrainerCls(
                    config=model_config,
                    model_dir=self.config.models_dir
                )
            else:
                self.logger.warning("MLTrainer not available, skipping initialization")
                self.ml_trainer = None
            
            # Initialize signal generator
            if SignalGenerator is not None:
                self.logger.info("Initializing Signal Generator...")
                self.signal_generator = SignalGenerator(
                    config=asdict(self.config)
                )
            else:
                self.logger.warning("SignalGenerator not available, skipping initialization")
                self.signal_generator = None
            
            # Initialize risk manager
            if RiskManager is not None:
                self.logger.info("Initializing Risk Manager...")
                circuit_breaker = None
                try:
                    from circuit_breakers import CircuitBreaker
                    from config_schema import CircuitBreakerConfig
                    cb_overrides = dict(self.config.circuit_breakers or {})
                    valid_fields = set(CircuitBreakerConfig.model_fields.keys())
                    cb_cfg = CircuitBreakerConfig(
                        **{k: v for k, v in cb_overrides.items() if k in valid_fields}
                    )
                    circuit_breaker = CircuitBreaker(cb_cfg)
                except Exception as cb_err:
                    # Optional breaker wiring must not prevent risk manager
                    # startup, but log the degraded configuration clearly.
                    self.logger.warning(f"Circuit breaker not initialised: {cb_err}")
                self.risk_manager = RiskManager(
                    initial_capital=self.config.initial_capital,
                    max_position_size=self.config.max_position_size,
                    stop_loss=self.config.stop_loss,
                    take_profit=self.config.take_profit,
                    circuit_breaker=circuit_breaker,
                )
            else:
                self.logger.warning("RiskManager not available, skipping initialization")
                self.risk_manager = None
            
            # Initialize backtester
            if Backtester is not None:
                self.logger.info("Initializing Backtester...")
                try:
                    from backtester import BacktestConfig
                    backtest_config = BacktestConfig(initial_capital=self.config.initial_capital)
                    self.backtester = Backtester(config=backtest_config)
                except (ImportError, TypeError) as e:
                    # Fallback: try without config or with default
                    try:
                        self.backtester = Backtester()
                    except Exception:
                        self.logger.warning(f"Backtester initialization failed: {e}, skipping")
                        self.backtester = None
            else:
                self.logger.warning("Backtester not available, skipping initialization")
                self.backtester = None
            
            # Initialize news analyzer
            if NewsAnalyzer is not None:
                self.logger.info("Initializing News Analyzer...")
                self.news_analyzer = NewsAnalyzer(config={})
            else:
                self.logger.warning("NewsAnalyzer not available, skipping initialization")
                self.news_analyzer = None
            
            # Initialize adaptive retraining
            if AdaptiveRetraining is not None and RetrainingConfig is not None:
                self.logger.info("Initializing Adaptive Retraining...")
                try:
                    retraining_config = RetrainingConfig()
                    self.adaptive_retraining = AdaptiveRetraining(
                        config=retraining_config
                    )
                except Exception as e:
                     self.logger.warning(f"Failed to initialize AdaptiveRetraining: {e}")
                     self.adaptive_retraining = None
            else:
                self.logger.warning("AdaptiveRetraining not available, skipping initialization")
                self.adaptive_retraining = None
            
            self.logger.info("All components initialized successfully!")
            
        except Exception as e:
            self.logger.error(f"Error during initialization: {e}")
            self.logger.error(traceback.format_exc())
            raise
    
    async def _seed_data_if_missing(self, symbol: str):
        """Helper to check for missing raw data and feature files and seed them if necessary.

        Tries (in order):
        1. Existing raw CSVs on disk
        2. Live collection via the data collector (Binance for crypto, Yahoo for stocks)
        3. Synthetic price series so downstream analysis/backtests always have data
        """
        import pandas as pd
        data_dir = Path(self.config.data_dir)
        raw_dir = data_dir / "raw"
        features_dir = data_dir / "processed" / "features"

        raw_dir.mkdir(parents=True, exist_ok=True)
        features_dir.mkdir(parents=True, exist_ok=True)

        signal_tf = getattr(self.config, 'signal_timeframe', '5m')
        # Timeframes needed for MTF confirmation of a signal_tf signal
        self._mtf_confirm_tfs = ["15m", "1h", "4h"]
        raw_files = list(raw_dir.glob(f"*{symbol}_{signal_tf}_*.csv"))
        if not raw_files:
            raw_files = list(raw_dir.glob(f"*{symbol}_*.csv"))

        feature_files = list(features_dir.glob(f"features_{symbol}_*.csv"))

        if not raw_files:
            self.logger.info(f"No historical raw data found for {symbol}. Collecting history...")
            try:
                await self.data_collector.collect_symbol_data(
                    symbol=symbol,
                    timeframes=[signal_tf, *self._mtf_confirm_tfs],
                    days=self.config.max_history_days
                )
            except Exception as e:
                self.logger.error(f"Error seeding historical raw data for {symbol}: {e}")
            raw_files = list(raw_dir.glob(f"*{symbol}_{signal_tf}_*.csv"))
            if not raw_files:
                raw_files = list(raw_dir.glob(f"*{symbol}_*.csv"))

        if not raw_files:
            self.logger.warning(
                f"All collection methods failed for {symbol}. Generating synthetic series."
            )
            n = 100 if self.config.test_mode else 500
            try:
                import numpy as np
                base = 200.0 if 'USDT' not in symbol.upper() else 100.0
                dates = pd.date_range(end=datetime.now(), periods=n, freq='1H')
                np.random.seed(abs(hash(symbol)) % (2**31 - 1))
                closes = base * (1 + np.random.randn(n).cumsum() * 0.005)
                opens = closes + np.random.randn(n) * (base * 0.001)
                highs = np.maximum(opens, closes) + abs(np.random.randn(n)) * (base * 0.001)
                lows = np.minimum(opens, closes) - abs(np.random.randn(n)) * (base * 0.001)
                volumes = np.random.randint(1000, 10000, n)
                df = pd.DataFrame({
                    'timestamp': dates,
                    'open': opens, 'high': highs, 'low': lows,
                    'close': closes, 'volume': volumes
                })
                fname = f"{symbol}_{signal_tf}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_synthetic.csv"
                out = raw_dir / fname
                df.to_csv(out, index=False)
                raw_files = [out]
            except Exception as e:
                self.logger.error(f"Synthetic seed failed for {symbol}: {e}")

        # Seed features if missing or stale (older than the newest raw file)
        if raw_files:
            latest_raw_file = max(raw_files, key=lambda p: p.stat().st_mtime)
            stale_features = False
            if feature_files:
                latest_feature = max(feature_files, key=lambda p: p.stat().st_mtime)
                stale_features = latest_feature.stat().st_mtime < latest_raw_file.stat().st_mtime
            if not feature_files or stale_features:
                if stale_features:
                    self.logger.info(
                        f"Features stale for {symbol} (raw data newer). Rebuilding features on {signal_tf}..."
                    )
                else:
                    self.logger.info(f"No features file found for {symbol}. Pre-calculating features...")
                try:
                    data_raw = pd.read_csv(latest_raw_file)
                    if self.feature_engineer is not None and not data_raw.empty:
                        self.feature_engineer.process_dataset(data_raw, symbol=symbol, save_features=True)
                except Exception as e:
                    self.logger.error(f"Error seeding features for {symbol}: {e}")

    async def _start_ws_streaming(self) -> bool:
        """Start the Binance WebSocket streamer for crypto symbols (DATA-1).

        Failures are non-fatal: DataCollector continues REST polling and marks
        the ``binance_ws`` feed DEGRADED/STALE until a live candle arrives.
        """
        if not getattr(self.config, "enable_ws_streamer", True):
            self.logger.info("WebSocket streaming disabled by config; using REST polling")
            return False
        if self.data_collector is None:
            return False
        crypto_symbols = [
            s for s in self.config.symbols
            if "USDT" in s.upper() or s in getattr(self.data_collector, "crypto_symbols", [])
        ]
        if not crypto_symbols:
            return False
        try:
            started = await self.data_collector.start_ws_streamer(
                symbols=crypto_symbols,
                timeframes=list(self.config.timeframes),
            )
            if started:
                self.logger.info(
                    "WebSocket streamer active for %d crypto symbols; REST fallback ready",
                    len(crypto_symbols),
                )
            else:
                self.logger.warning(
                    "WebSocket streamer unavailable; continuing with REST polling"
                )
            return bool(started)
        except Exception as e:
            self.logger.warning(f"WebSocket startup failed ({e}); continuing with REST polling")
            return False

    async def collect_data(self):
        """Data collection operation"""
        self.logger.info("Starting data collection mode...")
        
        try:
            await self._start_ws_streaming()
            # Collect historical data
            for symbol in self.config.symbols:
                self.logger.info(f"Collecting data for {symbol}")
                await self.data_collector.collect_symbol_data(
                    symbol=symbol,
                    timeframes=self.config.timeframes,
                    days=self.config.max_history_days
                )
            
            # Collect real-time data
            # BUGFIX: previously this loop ran ONLY in "collect" mode, so in
            # monitor mode data was fetched once at startup and every signal
            # cycle afterwards re-scored the same stale CSVs (identical ML
            # calibrations repeated for 20+ hours). Monitor mode now refreshes
            # market data every collection_interval seconds as well.
            if self.config.operation_mode in ("collect", "monitor"):
                self.logger.info(
                    f"Starting periodic data refresh every {self.config.collection_interval}s..."
                )
                # In test mode run a single refresh pass instead of looping
                # forever, so `--mode collect --test` terminates cleanly.
                max_refreshes = 1 if self.config.test_mode else None
                refreshes = 0
                while self.running:
                    if max_refreshes is not None and refreshes >= max_refreshes:
                        self.logger.info("Test mode: stopping data collection after limited iterations")
                        break
                    refreshes += 1
                    await asyncio.sleep(self.config.collection_interval)
                    for symbol in self.config.symbols:
                        if not self.running:
                            break
                        # DATA-1: when the WebSocket stream is fresh for every
                        # configured timeframe, skip the REST refresh; otherwise
                        # fall back to REST polling for this symbol.
                        try:
                            ws_fresh = all(
                                self.data_collector.has_fresh_ws_data(symbol, tf)
                                for tf in self.config.timeframes
                            )
                        except Exception:
                            ws_fresh = False
                        if ws_fresh:
                            continue
                        try:
                            await self.data_collector.collect_symbol_data(
                                symbol=symbol,
                                timeframes=self.config.timeframes,
                                days=self.config.max_history_days
                            )
                        except Exception as refresh_err:
                            self.logger.warning(f"Data refresh failed for {symbol}: {refresh_err}")
            
        except Exception as e:
            self.logger.error(f"Error in data collection: {e}")
            self.logger.error(traceback.format_exc())
    
    async def analyze_data(self):
        """Analysis and signal generation operation"""
        self.logger.info("Starting analysis mode...")
        
        try:
            # Seed missing historical data
            for symbol in self.config.symbols:
                await self._seed_data_if_missing(symbol)

            # Load and process data
            for symbol in self.config.symbols:
                self.logger.info(f"Analyzing data for {symbol}")
                
                # Load raw data
                data = await self.data_collector.load_symbol_data(
                    symbol, 
                    timeframe="1h"
                )
                
                if data is not None and len(data) > 0:
                    # Generate features
                    features = None
                    if self.feature_engineer is not None:
                        features = self.feature_engineer.process_dataset(data, symbol=symbol, save_features=True)
                    
                    # Generate signals
                    signals = []
                    if self.signal_generator is not None:
                        signals = self.signal_generator.generate_signals(
                            [symbol]
                        )
                    
                    self.logger.info(f"Generated {len(signals)} signals for {symbol}")
                    
                    # Store results
                    await self._store_analysis_results(symbol, features, signals)
            
        except Exception as e:
            self.logger.error(f"Error in analysis: {e}")
            self.logger.error(traceback.format_exc())
    
    async def train_models(self):
        """Model training operation"""
        self.logger.info("Starting model training mode...")
        
        try:
            for symbol in self.config.symbols:
                self.logger.info(f"Training model for {symbol}")
                
                # Load processed data
                features_data = await self._load_processed_data(symbol)
                
                if features_data is not None and self.ml_trainer is not None:
                    # Process data with FeatureEngineer if available
                    if self.feature_engineer is not None:
                        self.logger.info(f"Generating features for {symbol}...")
                        features_data = self.feature_engineer.process_dataset(features_data, symbol=symbol, save_features=False)
                        self.logger.info(f"Generated {len(features_data.columns)} features")
                        
                        # Update ModelConfig with correct number of input features
                        # Exclude timestamp and target column from feature count
                        feature_cols = [col for col in features_data.columns if col not in ['timestamp', 'close']]
                        num_features = len(feature_cols)
                        self.ml_trainer.config.input_features = num_features
                        self.logger.info(f"Updated model config: input_features={num_features}")
                    
                    # Train ensemble model
                    # Note: train_ensemble is a synchronous method, so we need to run it in executor
                    import asyncio
                    loop = asyncio.get_event_loop()
                    model_results = await loop.run_in_executor(
                        None,
                        self.ml_trainer.train_ensemble,
                        features_data,
                        'close',  # target_col
                        None      # feature_cols (auto-detect)
                    )
                    
                    self.logger.info(f"Model training completed for {symbol}")
                    self.logger.info(f"Training metrics: {model_results.get('ensemble_performance', {})}")
                else:
                    if self.ml_trainer is None:
                        self.logger.warning(f"MLTrainer not available, skipping training for {symbol}")
            
            # Run adaptive retraining if enabled
            if self.adaptive_retraining:
                await self.adaptive_retraining.run_adaptive_training()
                
        except Exception as e:
            self.logger.error(f"Error in model training: {e}")
            self.logger.error(traceback.format_exc())
    
    async def run_trading_simulation(self):
        """Full trading simulation"""
        self.logger.info("Starting trading simulation...")
        
        try:
            self.logger.info("Starting trading simulation...")
            await self._start_ws_streaming()
            portfolio_value = self.config.initial_capital
            positions = {}
            trades = []
            
            for symbol in self.config.symbols:
                await self._seed_data_if_missing(symbol)
            
            max_iterations = 3 if self.config.test_mode else None
            iteration = 0
            while self.running:
                if max_iterations and iteration >= max_iterations:
                    self.logger.info("Test mode: stopping after limited iterations")
                    break
                iteration += 1
                for symbol in self.config.symbols:
                    # Get latest data
                    data = await self.data_collector.collect_latest_data(symbol)
                    
                    if data is not None and len(data) > 0:
                        data_dir = Path(self.config.data_dir)
                        raw_dir = data_dir / "raw"
                        
                        raw_files = list(raw_dir.glob(f"*{symbol}_1h_*.csv"))
                        if not raw_files:
                            raw_files = list(raw_dir.glob(f"*{symbol}_*.csv"))
                            
                        if not raw_files:
                            self.logger.info(f"No raw files found for {symbol}. Collecting history...")
                            await self.data_collector.collect_symbol_data(
                                symbol=symbol,
                                timeframes=["1h"],
                                days=self.config.max_history_days
                            )
                            raw_files = list(raw_dir.glob(f"*{symbol}_1h_*.csv"))
                            
                        if raw_files:
                            import pandas as pd
                            latest_raw_file = max(raw_files, key=lambda p: p.stat().st_mtime)
                            try:
                                data_raw = pd.read_csv(latest_raw_file)
                                # Convert timestamp column if it exists to align types
                                for col in ['timestamp', 'date']:
                                    if col in data_raw.columns and col in data.columns:
                                        data_raw[col] = pd.to_datetime(data_raw[col])
                                        data[col] = pd.to_datetime(data[col])
                                
                                # Combine and drop duplicates
                                subset_cols = ['timestamp'] if 'timestamp' in data_raw.columns else (['date'] if 'date' in data_raw.columns else None)
                                if subset_cols:
                                    combined = pd.concat([data_raw, data]).drop_duplicates(subset=subset_cols).sort_values(subset_cols)
                                else:
                                    combined = pd.concat([data_raw, data])
                                    
                                # Save back to the raw file
                                combined.to_csv(latest_raw_file, index=False)
                                self.logger.info(f"Updated raw data for {symbol}: now has {len(combined)} rows")
                                
                                # 2. Process and save new features
                                if self.feature_engineer is not None:
                                    self.logger.info(f"Generating updated features for {symbol}...")
                                    self.feature_engineer.process_dataset(combined, symbol=symbol, save_features=True)
                            except Exception as e:
                                self.logger.error(f"Error updating raw data and features for {symbol}: {e}")
                        
                        # Generate signals
                        signals = []
                        if self.signal_generator is not None:
                            signals = self.signal_generator.generate_signals(
                                [symbol]
                            )
                        
                        # Apply risk management
                        risk_check = None
                        if self.risk_manager is not None:
                            risk_check = self.risk_manager.check_risk(
                                signals, portfolio_value, positions
                            )
                        else:
                            # RISK fail-closed: absence of RiskManager is never
                            # treated as approval.
                            self.logger.error(
                                "RiskManager unavailable for %s — refusing to execute paper trade",
                                symbol,
                            )
                        
                        if risk_check and risk_check.approved:
                            # Execute trade via PaperTradingEngine
                            trade = await self._execute_paper_trade(
                                symbol, signals, risk_check
                            )
                            
                            if trade:
                                trades.append(trade)
                                portfolio_value = trade.get('portfolio_value', portfolio_value)
                    
                # Update performance metrics
                await self._update_performance_metrics(trades, portfolio_value)
                
                await asyncio.sleep(self.config.monitoring_interval)
            
        except Exception as e:
            self.logger.error(f"Error in trading simulation: {e}")
            self.logger.error(traceback.format_exc())
    
    async def monitor_system(self):
        """Real-time monitoring mode"""
        self.logger.info("Starting system monitoring...")
        
        try:
            # Seed missing data and features so the council cycle has something to work with
            for s in self.config.symbols:
                await self._seed_data_if_missing(s)
            
            while self.running:
                # Monitor system health
                health_status = await self._check_system_health()
                
                # Monitor performance
                performance_status = await self._check_performance_metrics()
                
                # Monitor data quality
                data_quality_status = await self._check_data_quality()
                
                # Monitor risk metrics
                risk_status = await self._check_risk_metrics()
                
                # Persist to canonical monitoring DB for dashboard consumption
                self._persist_monitoring_snapshot(health_status, performance_status, data_quality_status, risk_status)
                
                # Log status (only log every 5th cycle to reduce noise, or if there are issues)
                cycle_count = getattr(self, '_monitor_cycle', 0)
                self._monitor_cycle = cycle_count + 1
                
                # Always log if there are issues, otherwise log every 5 cycles
                should_log = (cycle_count % 5 == 0) or (health_status["status"] != "healthy")
                
                if should_log:
                    self.logger.info(f"System Health: {health_status}")
                    self.logger.info(f"Performance Status: {performance_status}")
                    self.logger.info(f"Data Quality: {data_quality_status}")
                    self.logger.info(f"Risk Status: {risk_status}")
                
                # Check alerts (always check, but only log if there are alerts)
                await self._check_alerts(health_status, performance_status, 
                                       data_quality_status, risk_status)
                
                # Auto-refresh stale sentiment data if news_analyzer is available
                if cycle_count % 3 == 0 and self.news_analyzer is not None:
                    try:
                        # Cooldown: don't retry more than once every 10 minutes
                        now = time.time()
                        last_attempt = getattr(self, '_last_sentiment_refresh', 0)
                        if now - last_attempt < 600:
                            pass  # skip — too soon since last attempt
                        else:
                            data_dir = Path(self.config.data_dir)
                            sentiment_files = list(data_dir.glob("processed/sentiment_scores_*.json"))
                            needs_refresh = True
                            if sentiment_files:
                                latest = max(sentiment_files, key=lambda p: p.stat().st_mtime)
                                age = now - latest.stat().st_mtime
                                needs_refresh = age > 3600  # 60 minutes
                            if needs_refresh:
                                self._last_sentiment_refresh = now
                                self.logger.info("Sentiment data is stale, triggering auto-refresh...")
                                await self.news_analyzer.run_analysis(save_to_file=True)
                                self.logger.info("Sentiment refresh completed")
                    except Exception as e:
                        self.logger.warning(f"Sentiment refresh failed (continuing): {e}")
                
                # Periodically run signal generation + paper trade execution
                if cycle_count % 5 == 0 and self.signal_generator is not None:
                    try:
                        from signal_generator import SignalType
                        loop = asyncio.get_event_loop()
                        signals = await loop.run_in_executor(
                            None, self.signal_generator.generate_signals, self.config.symbols
                        )
                        if signals:
                            active = [s for s in signals if s.signal_type in (SignalType.BUY, SignalType.SELL, SignalType.STRONG_BUY, SignalType.STRONG_SELL)]
                            self.logger.info(f"Generated {len(signals)} signals ({len(active)} actionable)")
                            if active:
                                await self._execute_monitor_trades(active)
                    except Exception as e:
                        self.logger.error(f"Signal generation failed: {e}")
                
                await asyncio.sleep(self.config.monitoring_interval)
                
        except Exception as e:
            self.logger.error(f"Error in monitoring: {e}")
            self.logger.error(traceback.format_exc())
    
    def _start_dashboard(self):
        """Start the web dashboard (Flask + SocketIO) in a background thread"""
        try:
            import sys
            project_root = str(Path.cwd())
            if project_root not in sys.path:
                sys.path.insert(0, project_root)
            from monitoring_system.monitoring_api import start_dashboard_only
            self.logger.info("Starting web dashboard on http://localhost:5000/dashboard")
            dash_thread = threading.Thread(target=start_dashboard_only, daemon=True)
            dash_thread.start()
            self.logger.info("Web dashboard thread started")
        except Exception as e:
            self.logger.warning(f"Could not start web dashboard: {e}")
    
    async def run_backtest(self):
        """Historical strategy testing"""
        self.logger.info("Starting backtest mode...")
        
        try:
            backtest_results = {}
            
            # Seed missing historical data
            for symbol in self.config.symbols:
                await self._seed_data_if_missing(symbol)

            for symbol in self.config.symbols:
                self.logger.info(f"Running backtest for {symbol}")
                
                # Load historical data
                historical_data = await self.data_collector.load_symbol_data(
                    symbol, timeframe="1h"
                )
                
                if historical_data is not None and self.backtester is not None:
                    # Run backtest - need to create a strategy first
                    try:
                        from backtester import AISignalStrategy
                        strategy = AISignalStrategy(symbol=symbol)
                        result = self.backtester.run_backtest(
                            data=historical_data,
                            strategy=strategy
                        )
                    except Exception as e:
                        self.logger.warning(f"Could not run backtest for {symbol}: {e}")
                        continue
                    
                    backtest_results[symbol] = result
                    
                    self.logger.info(f"Backtest completed for {symbol}")
                    self.logger.info(f"Results: {result}")
                else:
                    if self.backtester is None:
                        self.logger.warning(f"Backtester not available, skipping backtest for {symbol}")
            
            # Generate backtest report
            await self._generate_backtest_report(backtest_results)
            
        except Exception as e:
            self.logger.error(f"Error in backtesting: {e}")
            self.logger.error(traceback.format_exc())
    
    async def _fetch_binance_price(self, symbol: str) -> float:
        """Fetch latest Binance spot price without blocking the event loop."""
        import requests as _req

        def _get_price() -> float:
            ticker = _req.get(
                f"https://api.binance.com/api/v3/ticker/price?symbol={symbol.upper()}",
                timeout=5,
            ).json()
            return float(ticker.get('price', 0))

        return await asyncio.to_thread(_get_price)

    async def _execute_paper_trade(self, symbol, signals, risk_check):
        """Execute a paper trade via PaperTradingEngine with real slippage/commission"""
        try:
            from pathlib import Path
            db_path = str(Path(self.config.data_dir) / 'monitoring.db')
            
            # Import PaperTradingEngine
            import sys
            sys.path.insert(0, str(Path(__file__).resolve().parent / 'monitoring_system'))
            from execution_engine import PaperTradingEngine
            
            engine = PaperTradingEngine(db_path, portfolio_value=risk_check.recommended_size * 10)
            
            if not signals or len(signals) == 0:
                return None
            
            signal = signals[0]
            signal_type = signal.signal_type.value if hasattr(signal.signal_type, 'value') else str(signal.signal_type)
            
            # Get current price — prefer live Binance API, fall back to CSV
            price = 100.0  # fallback
            try:
                live = await self._fetch_binance_price(symbol)
                if live > 0:
                    price = live
            except Exception:
                pass
            if price <= 0 or price == 100.0:
                try:
                    import pandas as pd
                    data_dir = Path(self.config.data_dir) / 'raw'
                    raw_files = list(data_dir.glob(f"*{symbol}_*.csv"))
                    if raw_files:
                        latest = max(raw_files, key=lambda p: p.stat().st_mtime)
                        df = pd.read_csv(latest)
                        if 'close' in df.columns and len(df) > 0:
                            price = float(df['close'].iloc[-1])
                except Exception:
                    pass
            
            quantity = risk_check.recommended_size / max(price, 0.01)
            
            success = engine.execute_signal(
                symbol=symbol,
                signal_type=signal_type,
                price=price,
                quantity=quantity,
                confidence=float(signal.confidence) if hasattr(signal, 'confidence') else 0.5
            )
            
            if success:
                # Record equity snapshot
                engine.record_equity_snapshot()
                portfolio_stats = engine.get_portfolio_stats()
                
                self.logger.info(
                    f"Paper trade executed: {signal_type} {symbol} "
                    f"@ {price:.2f} x {quantity:.4f} (confidence: {signal.confidence:.2f})"
                )
                
                return {
                    "timestamp": datetime.now(),
                    "symbol": symbol,
                    "action": signal_type,
                    "price": price,
                    "quantity": quantity,
                    "confidence": float(signal.confidence) if hasattr(signal, 'confidence') else 0.5,
                    "portfolio_value": portfolio_stats.get('total_equity', risk_check.recommended_size * 10),
                    "risk_score": risk_check.risk_score
                }
            
            return None

        except Exception as e:
            self.logger.error(f"Error executing paper trade: {e}")
            return None

    def _compute_tf_directions(self, symbol: str) -> dict[str, str]:
        """Compute per-timeframe trend direction from the latest raw CSV for each TF.

        Direction is derived from a fast SMA vs slow SMA comparison. Missing or
        unreadable TF data is reported as "none" (fails MTF alignment fail-safe).
        """
        import pandas as pd
        data_dir = Path(self.config.data_dir) / 'raw'
        signal_tf = getattr(self.config, 'signal_timeframe', '5m')
        tfs = [signal_tf, *getattr(self, '_mtf_confirm_tfs', ["15m", "1h", "4h"])]
        directions: dict[str, str] = {}
        for tf in tfs:
            files = list(data_dir.glob(f"*{symbol}_{tf}_*.csv"))
            if not files:
                directions[tf] = "none"
                continue
            latest = max(files, key=lambda p: p.stat().st_mtime)
            try:
                df = pd.read_csv(latest)
                closes = df['close'].dropna()
                if len(closes) < 11:
                    directions[tf] = "flat"
                    continue
                fast = closes.tail(10).mean()
                slow = closes.tail(30).mean() if len(closes) >= 30 else closes.mean()
                if fast > slow * 1.001:
                    directions[tf] = "up"
                elif fast < slow * 0.999:
                    directions[tf] = "down"
                else:
                    directions[tf] = "flat"
            except Exception:
                directions[tf] = "none"
        return directions

    async def _execute_monitor_trades(self, signals):
        """Execute paper trades from monitor-mode signal generation."""
        try:
            from pathlib import Path
            db_path = str(Path(self.config.data_dir) / 'monitoring.db')
            import sys as _sys
            _sys.path.insert(0, str(Path(__file__).resolve().parent / 'monitoring_system'))
            from execution_engine import PaperTradingEngine

            engine = PaperTradingEngine(db_path, portfolio_value=100000.0)
            active_positions = engine.get_active_positions()
            held_symbols = {p['symbol'] for p in active_positions}

            # Enforce stop-loss / take-profit on all open positions BEFORE
            # evaluating any new signals. Previously the monitor loop opened
            # positions but never marked them to market, so a long could run
            # -7% past its 2% stop before an opposite signal closed it.
            for pos_symbol in sorted(held_symbols):
                try:
                    live_price = await self._fetch_binance_price(pos_symbol)
                    if live_price > 0:
                        engine.update_unrealized_pnl(pos_symbol, live_price)
                except Exception as e:
                    self.logger.debug(f"Stop refresh failed for {pos_symbol}: {e}")

            active_positions = engine.get_active_positions()
            held_symbols = {p['symbol'] for p in active_positions}

            trades_logged = 0
            for sig in signals:
                symbol = sig.symbol
                if symbol in held_symbols:
                    continue

                # Signal freshness gate: refuse to trade signals past their expiry.
                # A 5m signal generated this morning must not be actionable at night.
                try:
                    from datetime import datetime as _dt
                    _stype = getattr(sig, 'signal_type', None)
                    _stype_name = _stype.value if hasattr(_stype, 'value') else str(_stype)
                    meta = dict(getattr(sig, 'metadata', {}) or {})
                    expires_at = meta.get('expires_at')
                    if expires_at:
                        exp_dt = _dt.fromisoformat(str(expires_at))
                        if _dt.now() > exp_dt:
                            self.logger.info(
                                f"Skipping {_stype_name} {symbol}: signal expired at {expires_at}"
                            )
                            continue
                except Exception as e:
                    self.logger.debug(f"Expiry check skipped for {symbol}: {e}")

                price = 100.0
                # Prefer live Binance price; fall back to stale CSV only if API fails
                try:
                    live = await self._fetch_binance_price(symbol)
                    if live > 0:
                        price = live
                except Exception:
                    pass
                if price <= 0 or price == 100.0:
                    try:
                        data_dir = Path(self.config.data_dir) / 'raw'
                        raw_files = list(data_dir.glob(f"*{symbol}_*.csv"))
                        if raw_files:
                            import pandas as pd
                            latest = max(raw_files, key=lambda p: p.stat().st_mtime)
                            df = pd.read_csv(latest)
                            if 'close' in df.columns and len(df) > 0:
                                price = float(df['close'].iloc[-1])
                    except Exception:
                        pass

                if price <= 0:
                    continue

                # Position size: fixed 2% of portfolio value per trade, passed
                # as a FRACTION (0.02). Previously this was computed as
                # 0.02*PV/price in UNITS but executed with the default
                # quantity_unit='fraction', so the engine re-multiplied it by
                # PV/price — producing notional of 0.02*PV^2/price (oversized
                # positions, e.g. ~$3.3k instead of $2k on BTC).
                quantity = 0.02
                signal_type = sig.signal_type.value if hasattr(sig.signal_type, 'value') else str(sig.signal_type)
                confidence = float(sig.confidence) if hasattr(sig, 'confidence') else 0.5

                # High-confidence gate: only execute trades above the configured threshold
                min_conf = float(getattr(self.config, 'min_confidence', 0.5))
                if confidence < min_conf:
                    self.logger.info(
                        f"Skipping {signal_type} {symbol}: confidence {confidence:.2f} < min_confidence {min_conf}"
                    )
                    continue

                # Multi-timeframe alignment gate: 5m signal must align with 15m, 1h and 4h
                if getattr(self.config, 'mtf_alignment_required', True):
                    try:
                        from signal_integrity_gate import MTFAlignmentCheck
                        tf_directions = self._compute_tf_directions(symbol)
                        signal_tf = getattr(self.config, 'signal_timeframe', '5m')
                        mtf_result = MTFAlignmentCheck().check(signal_tf, tf_directions)
                        if not mtf_result.passed:
                            self.logger.info(
                                f"Skipping {signal_type} {symbol}: MTF gate {mtf_result.reason}"
                            )
                            continue
                    except Exception as e:
                        self.logger.warning(
                            f"MTF gate error for {symbol}, proceeding without MTF check: {e}"
                        )

                ok = engine.execute_signal(
                    symbol=symbol, signal_type=signal_type, price=price,
                    quantity=quantity, confidence=confidence,
                    signal_strength=getattr(sig, 'signal_strength', 0.0),
                    quantity_unit='fraction',
                )
                if ok:
                    trades_logged += 1
                    self.logger.info(f"Monitor trade: {signal_type} {symbol} @ {price:.4f} qty={quantity:.2f}")
                    # Mark the originating signal row as executed so the
                    # dashboard/forensics reflect reality (previously this
                    # UPDATE lived only in signal_generator._execute_paper_trades,
                    # which is disabled — so `executed` stayed 0 forever).
                    try:
                        sig_meta = getattr(sig, 'metadata', {}) or {}
                        sig_row_id = sig_meta.get('signal_row_id')
                        _conn2 = _db_get_sync_connection(str(Path(__file__).resolve().parent / 'data' / 'monitoring.db'))
                        _cur2 = _conn2.cursor()
                        if sig_row_id:
                            _cur2.execute("UPDATE signal_performance SET executed = ? WHERE id = ?", (True, sig_row_id))
                        else:
                            _cur2.execute(
                                "UPDATE signal_performance SET executed = ? WHERE id = ("
                                "  SELECT id FROM signal_performance WHERE symbol = ? AND signal_type = ?"
                                "  ORDER BY timestamp DESC LIMIT 1)",
                                (True, symbol, signal_type),
                            )
                        _conn2.commit()
                        _conn2.close()
                    except Exception as _e:
                        self.logger.debug(f"Could not mark signal executed for {symbol}: {_e}")

            if trades_logged:
                engine.record_equity_snapshot()
                self.logger.info(f"Executed {trades_logged} monitor trades, equity snapshot recorded")
        except Exception as e:
            self.logger.error(f"Monitor trade execution error: {e}")

    async def _execute_trade_simulation(self, symbol, signals, risk_check):
        """Execute a simulated trade"""
        try:
            # This would contain the actual trade execution logic
            # For simulation, we'll create a mock trade
            
            # Get signal strength safely
            signal_strength = 0.0
            if signals and len(signals) > 0:
                signal = signals[0]
                signal_strength = getattr(signal, 'signal_strength', 0.5) if hasattr(signal, 'signal_strength') else 0.5
            
            trade = {
                "timestamp": datetime.now(),
                "symbol": symbol,
                "signal": signals[0] if signals else None,
                "action": "buy" if signal_strength > 0.5 else "hold",
                "price": 100.0,  # Mock price
                "quantity": risk_check.recommended_size,
                "portfolio_value": 100000.0,  # Mock portfolio value
                "risk_score": risk_check.risk_score
            }
            
            return trade
            
        except Exception as e:
            self.logger.error(f"Error executing trade simulation: {e}")
            return None
    
    async def _check_system_health(self):
        """Check system health metrics"""
        health = {
            "status": "healthy",
            "components": {},
            "last_update": datetime.now()
        }
        
        # Required components (must be present)
        required_components = [
            ("data_collector", self.data_collector),
            ("risk_manager", self.risk_manager)
        ]
        
        # Optional components (can be missing)
        optional_components = [
            ("feature_engineer", self.feature_engineer),
            ("ml_trainer", self.ml_trainer),
            ("signal_generator", self.signal_generator),
        ]
        
        # Check required components
        for name, component in required_components:
            if component is not None:
                health["components"][name] = "ok"
            else:
                health["components"][name] = "error"
                health["status"] = "degraded"
        
        # Check optional components (don't mark as degraded if missing)
        for name, component in optional_components:
            if component is not None:
                health["components"][name] = "ok"
            else:
                health["components"][name] = "unavailable"
        
        return health
    
    async def _check_performance_metrics(self):
        """Check performance metrics.

        Previously read only the in-memory self.performance_metrics dict,
        which is populated by the backtester — never run in monitor mode — so
        the monitor logged total_trades=0 forever even while real paper trades
        existed. Now prefers the live paper-trading engine's stats and falls
        back to the in-memory dict if the engine can't be constructed.
        """
        fallback = {
            "total_trades": len(self.performance_metrics.get("trades", [])),
            "win_rate": self.performance_metrics.get("win_rate", 0.0),
            "total_return": self.performance_metrics.get("total_return", 0.0),
            "sharpe_ratio": self.performance_metrics.get("sharpe_ratio", 0.0),
            "max_drawdown": self.performance_metrics.get("max_drawdown", 0.0)
        }
        try:
            engine = getattr(self, '_paper_engine', None)
            if engine is None:
                import sys as _sys
                from pathlib import Path as _Path
                _sys.path.insert(0, str(_Path(__file__).resolve().parent / 'monitoring_system'))
                from execution_engine import PaperTradingEngine
                engine = PaperTradingEngine(
                    str(_Path(self.config.data_dir) / 'monitoring.db'),
                    portfolio_value=float(getattr(self.config, 'initial_capital', 100000.0) or 100000.0),
                )
                self._paper_engine = engine
            summary = engine.get_performance_summary()
            return {
                "total_trades": summary.get('total_trades', 0),
                "win_rate": summary.get('win_rate', 0.0),
                "total_return": summary.get('total_return', 0.0),
                "sharpe_ratio": summary.get('sharpe_ratio', 0.0),
                "max_drawdown": summary.get('max_drawdown', 0.0),
                "open_positions": summary.get('open_positions', 0),
            }
        except Exception as e:
            self.logger.debug(f"Paper engine stats unavailable, using fallback: {e}")
            return fallback
    
    async def _check_data_quality(self):
        """Check data quality metrics using real file ages."""
        import time
        from pathlib import Path

        data_dir = Path(self.config.data_dir)
        ages_minutes = []

        # Check raw data file freshness
        raw_dir = data_dir / "raw"
        if raw_dir.exists():
            raw_files = list(raw_dir.glob("*.csv"))
            if raw_files:
                latest = max(raw_files, key=lambda p: p.stat().st_mtime)
                ages_minutes.append((time.time() - latest.stat().st_mtime) / 60)

        # Check sentiment file freshness
        sentiment_files = list(data_dir.glob("processed/sentiment_scores_*.json"))
        if sentiment_files:
            latest = max(sentiment_files, key=lambda p: p.stat().st_mtime)
            ages_minutes.append((time.time() - latest.stat().st_mtime) / 60)

        max_age = max(ages_minutes) if ages_minutes else 0
        freshness = "ok" if max_age < 60 else "stale" if max_age < 360 else "critical"

        return {
            "latest_data_age_minutes": round(max_age, 1),
            "missing_values": 0,
            "outliers_detected": 0,
            "data_freshness": freshness
        }
    
    async def _check_risk_metrics(self):
        """Check risk management metrics"""
        return {
            "portfolio_var": self.performance_metrics.get("portfolio_var", 0.0),
            "concentration_risk": self.performance_metrics.get("concentration_risk", 0.0),
            "correlation_risk": self.performance_metrics.get("correlation_risk", 0.0),
            "risk_status": "within_limits"
        }
    
    async def _check_alerts(self, health, performance, data_quality, risk):
        """Check and send alerts if thresholds are exceeded"""
        alerts = []
        
        # Performance alerts
        if performance["total_return"] < -self.config.alert_thresholds["max_drawdown"]:
            alerts.append(f"High drawdown detected: {performance['total_return']:.2%}")
        
        # Health alerts - only alert on required component failures
        if health["status"] != "healthy":
            # Check if any required components are failing
            required_failures = [
                name for name, status in health["components"].items() 
                if status == "error" and name in ["data_collector", "risk_manager"]
            ]
            if required_failures:
                alerts.append(f"Critical system components failing: {required_failures}")
        
        # Risk alerts
        if risk["risk_status"] != "within_limits":
            alerts.append("Risk limits exceeded")
        
        if alerts:
            for alert in alerts:
                self.logger.warning(f"ALERT: {alert}")
    
    def _persist_monitoring_snapshot(self, health, performance, data_quality, risk):
        """Write current monitoring snapshot to data/monitoring.db for dashboard consumption."""
        db_path = str(Path(__file__).resolve().parent / 'data' / 'monitoring.db')
        try:
            conn = _db_get_sync_connection(db_path)
            cursor = conn.cursor()
            ts = datetime.now().isoformat()

            # NOTE: previously this dropped performance_metrics / data_quality /
            # model_performance on EVERY cycle when running on TimescaleDB,
            # permanently wiping their history every 30 seconds. CREATE TABLE
            # IF NOT EXISTS below is idempotent, so the DROPs are removed.

            # metrics table (read by _background_metric_push push loop).
            # Schema MUST match monitoring_manager.DatabaseManager.init_database
            # (which creates id + metadata columns) or insert_metric fails
            # silently inside the shared writer queue.
            cursor.execute(_pg_ddl('''CREATE TABLE IF NOT EXISTS metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                value TEXT,
                timestamp TEXT NOT NULL,
                metric_type TEXT,
                severity TEXT DEFAULT 'normal',
                metadata TEXT)'''))
            cursor.executemany('INSERT INTO metrics (name, value, timestamp, metric_type, severity) VALUES (?, ?, ?, ?, ?)', [
                ('system.status', str(health.get('status', 'unknown')), ts, 'system_health', 'normal'),
                ('performance.total_trades', str(performance.get('total_trades', 0)), ts, 'performance', 'normal'),
                ('performance.win_rate', str(performance.get('win_rate', 0.0)), ts, 'performance', 'normal'),
                ('performance.total_return', str(performance.get('total_return', 0.0)), ts, 'performance', 'normal'),
                ('performance.sharpe_ratio', str(performance.get('sharpe_ratio', 0.0)), ts, 'performance', 'normal'),
                ('performance.max_drawdown', str(performance.get('max_drawdown', 0.0)), ts, 'performance', 'normal'),
                ('data.age_minutes', str(data_quality.get('latest_data_age_minutes', 0)), ts, 'data_quality', 'normal'),
                ('data.missing_values', str(data_quality.get('missing_values', 0)), ts, 'data_quality', 'normal'),
                ('data.outliers', str(data_quality.get('outliers_detected', 0)), ts, 'data_quality', 'normal'),
                ('data.freshness', str(data_quality.get('data_freshness', 'ok')), ts, 'data_quality', 'normal'),
                ('risk.portfolio_var', str(risk.get('portfolio_var', 0.0)), ts, 'risk', 'normal'),
                ('risk.concentration', str(risk.get('concentration_risk', 0.0)), ts, 'risk', 'normal'),
                ('risk.correlation', str(risk.get('correlation_risk', 0.0)), ts, 'risk', 'normal'),
                ('risk.status', str(risk.get('risk_status', 'unknown')), ts, 'risk', 'normal'),
            ])

            # system_health table (read by _background_metric_push)
            cursor.execute(_pg_ddl('''CREATE TABLE IF NOT EXISTS system_health (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                component TEXT NOT NULL,
                status TEXT NOT NULL,
                timestamp DATETIME NOT NULL,
                response_time REAL,
                error_count INTEGER DEFAULT 0,
                metadata TEXT)'''))
            for name, status in health.get('components', {}).items():
                cursor.execute('INSERT INTO system_health (component, status, timestamp) VALUES (?, ?, ?)', (name, str(status), ts))
            cursor.execute('INSERT INTO system_health (component, status, timestamp) VALUES (?, ?, ?)', ('overall', str(health.get('status', 'unknown')), ts))

            # risk_metrics table (read by _background_metric_push)
            cursor.execute(_pg_ddl('''CREATE TABLE IF NOT EXISTS risk_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                portfolio_value REAL,
                var_1d REAL, var_5d REAL,
                sharpe_ratio REAL, max_drawdown REAL,
                beta REAL,
                timestamp DATETIME NOT NULL,
                positions TEXT, metadata TEXT)'''))
            cursor.execute('INSERT INTO risk_metrics (portfolio_value, timestamp) VALUES (?, ?)', (float(risk.get('portfolio_var', 0.0)), ts))

            # model_performance table (dashboard API endpoint)
            cursor.execute(_pg_ddl('''CREATE TABLE IF NOT EXISTS model_performance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                model_name TEXT NOT NULL,
                accuracy REAL,
                precision REAL,
                recall REAL,
                f1_score REAL,
                timestamp DATETIME NOT NULL,
                data_version TEXT,
                metadata TEXT)'''))

            # performance_metrics table (dashboard API endpoint)
            cursor.execute(_pg_ddl('''CREATE TABLE IF NOT EXISTS performance_metrics (
                metric_name TEXT, value TEXT, timestamp TEXT)'''))
            for k in ('total_trades', 'win_rate', 'total_return', 'sharpe_ratio', 'max_drawdown'):
                cursor.execute('INSERT INTO performance_metrics (metric_name, value, timestamp) VALUES (?, ?, ?)', (k, str(performance.get(k, 0.0)), ts))

            # data_quality table (dashboard API endpoint)
            cursor.execute(_pg_ddl('''CREATE TABLE IF NOT EXISTS data_quality (
                metric_name TEXT, value TEXT, timestamp TEXT)'''))
            for k in ('latest_data_age_minutes', 'missing_values', 'outliers_detected', 'data_freshness'):
                cursor.execute('INSERT INTO data_quality (metric_name, value, timestamp) VALUES (?, ?, ?)', (k, str(data_quality.get(k, '')), ts))

            conn.commit()
            conn.close()
        except Exception as e:
            self.logger.warning(f"Failed to persist monitoring snapshot: {e}")

    async def _store_analysis_results(self, symbol, features, signals):
        """Store analysis results to database/file"""
        try:
            results = {
                "symbol": symbol,
                "timestamp": datetime.now().isoformat(),
                "features": features.to_dict() if hasattr(features, 'to_dict') else str(features),
                "signals": [asdict(signal) for signal in signals]
            }
            
            # Store to file without blocking event loop
            output_file = Path(self.config.output_dir) / f"analysis_{symbol}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            await asyncio.to_thread(
                output_file.write_text,
                json.dumps(results, indent=2, default=str),
            )
                
        except Exception as e:
            self.logger.error(f"Error storing analysis results: {e}")
    
    async def _load_processed_data(self, symbol):
        """Load processed data for training from real feature files"""
        try:
            from pathlib import Path

            import pandas as pd

            data_dir = Path(self.config.data_dir)
            features_dir = data_dir / "processed" / "features"

            # Try to find feature files for this symbol
            if features_dir.exists():
                feature_files = list(features_dir.glob(f"features_{symbol}_*.csv"))
                if feature_files:
                    latest_file = max(feature_files, key=lambda p: p.stat().st_mtime)
                    self.logger.info(f"Loading features from {latest_file}")
                    return pd.read_csv(latest_file)

            # Fall back to raw data
            raw_dir = data_dir / "raw"
            if raw_dir.exists():
                raw_files = list(raw_dir.glob(f"*{symbol}_*.csv"))
                if raw_files:
                    latest_file = max(raw_files, key=lambda p: p.stat().st_mtime)
                    self.logger.info(f"Loading raw data from {latest_file}")
                    return pd.read_csv(latest_file)

            # Last resort: generate synthetic data for demonstration
            self.logger.warning(f"No data found for {symbol}, generating synthetic data")
            import numpy as np
            dates = pd.date_range(start='2024-01-01', end='2024-11-06', freq='H')
            data = pd.DataFrame({
                'timestamp': dates,
                'close': np.random.randn(len(dates)).cumsum() + 100,
                'volume': np.random.randint(1000, 10000, len(dates)),
                'open': np.random.randn(len(dates)).cumsum() + 100,
                'high': np.random.randn(len(dates)).cumsum() + 105,
                'low': np.random.randn(len(dates)).cumsum() + 95
            })
            return data
            
        except Exception as e:
            self.logger.error(f"Error loading processed data: {e}")
            return None
    
    async def _update_performance_metrics(self, trades, portfolio_value):
        """Update performance metrics"""
        if trades:
            self.performance_metrics["trades"] = trades
            self.performance_metrics["total_return"] = (portfolio_value - self.config.initial_capital) / self.config.initial_capital
            
            # Calculate win rate
            profitable_trades = len([t for t in trades if t.get("profit", 0) > 0])
            self.performance_metrics["win_rate"] = profitable_trades / len(trades) if trades else 0
    
    async def _generate_backtest_report(self, results):
        """Generate comprehensive backtest report"""
        try:
            report = {
                "timestamp": datetime.now().isoformat(),
                "backtest_results": {k: asdict(v) if hasattr(v, '__dict__') else v 
                                   for k, v in results.items()},
                "summary": {
                    "total_symbols": len(results),
                    "symbols_tested": list(results.keys()),
                    "overall_performance": "completed"
                }
            }
            
            # Save report without blocking event loop
            report_file = Path(self.config.output_dir) / f"backtest_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            await asyncio.to_thread(
                report_file.write_text,
                json.dumps(report, indent=2, default=str),
            )
            
            self.logger.info(f"Backtest report saved to {report_file}")
            
        except Exception as e:
            self.logger.error(f"Error generating backtest report: {e}")
    
    async def start(self):
        """Start the trading system"""
        try:
            self.running = True
            self.start_time = datetime.now()
            
            self.logger.info(f"Starting FinSight AI in {self.config.operation_mode} mode")
            if self.config.dry_run:
                self.logger.info("DRY RUN: No real trading operations will be executed")
            
            # Initialize components
            await self.initialize()
            
            # Run the appropriate operation mode
            if self.config.operation_mode == "collect":
                await self.collect_data()
            elif self.config.operation_mode == "analyze":
                await self.analyze_data()
            elif self.config.operation_mode == "train":
                await self.train_models()
            elif self.config.operation_mode == "trade":
                await self.run_trading_simulation()
            elif self.config.operation_mode == "monitor":
                # Start the web dashboard
                try:
                    self._start_dashboard()
                except Exception as e:
                    self.logger.warning(f"Could not start web dashboard: {e}")
                
                monitor_task = asyncio.create_task(self.monitor_system())
                self.tasks.append(monitor_task)
                
                collect_task = asyncio.create_task(self.collect_data())
                self.tasks.append(collect_task)
                
                await asyncio.gather(*self.tasks)
            elif self.config.operation_mode == "backtest":
                await self.run_backtest()
            else:
                self.logger.error(f"Unknown operation mode: {self.config.operation_mode}")
                
        except Exception as e:
            self.logger.error(f"Error starting system: {e}")
            self.logger.error(traceback.format_exc())
            raise
    
    async def stop(self):
        """Stop the trading system gracefully"""
        try:
            self.logger.info("Stopping FinSight AI system...")
            self.running = False
            
            # Cancel all running tasks
            for task in self.tasks:
                task.cancel()
            
            # Wait for tasks to complete
            if self.tasks:
                await asyncio.gather(*self.tasks, return_exceptions=True)
            
            # Cleanup components
            if self.data_collector:
                await self.data_collector.cleanup()
            
            # Calculate uptime
            if self.start_time:
                uptime = datetime.now() - self.start_time
                self.logger.info(f"System uptime: {uptime}")
            
            self.logger.info("FinSight AI system stopped successfully")
            
        except Exception as e:
            self.logger.error(f"Error stopping system: {e}")
            self.logger.error(traceback.format_exc())
    
    def get_status(self):
        """Get current system status"""
        return {
            "status": "running" if self.running else "stopped",
            "operation_mode": self.config.operation_mode,
            "start_time": self.start_time,
            "performance_metrics": self.performance_metrics,
            "config": asdict(self.config)
        }


def load_config(config_file: str) -> SystemConfig:
    """Load configuration from JSON file with Pydantic validation (fail-fast)."""
    try:
        if not os.path.exists(config_file):
            print(f"Config file {config_file} not found, using defaults")
            return SystemConfig()

        with open(config_file, 'r') as f:
            config_data = json.load(f)

        # Pydantic validation (fail-fast on invalid config)
        from config_schema import load_and_validate_config
        load_and_validate_config(config_file)

        # Filter to SystemConfig fields for backward compatibility
        import inspect
        sig = inspect.signature(SystemConfig)
        filtered_data = {k: v for k, v in config_data.items() if k in sig.parameters}
        return SystemConfig(**filtered_data)

    except Exception as e:
        print(f"CRITICAL: Config validation failed: {e}")
        print("Fix config.json and restart. Using defaults is NOT safe.")
        raise  # fail-fast — do NOT silently continue with defaults


def setup_signal_handlers(orchestrator: SystemOrchestrator):
    """Setup signal handlers for graceful shutdown"""
    def signal_handler(signum, frame):
        print(f"\nReceived signal {signum}, shutting down gracefully...")
        # Flush state before shutdown.
        # NOTE: previously this checked hasattr(orchestrator, 'monitor') —
        # no such attribute exists (it's 'monitor_system'), so the whole block
        # was dead. It also imported MonitoringManager, which doesn't exist in
        # monitoring_manager.py. Rewritten against the real attributes/APIs.
        try:
            if orchestrator.running:
                from monitoring_system.execution_engine import PaperTradingEngine
                engine = PaperTradingEngine(
                    str(Path(__file__).resolve().parent / 'data' / 'monitoring.db')
                )
                # Final PnL update for all open positions at last known price
                positions = engine.get_active_positions()
                for pos in positions:
                    try:
                        engine.update_unrealized_pnl(pos['symbol'], pos.get('current_price') or pos.get('entry_price') or 0)
                    except Exception:
                        pass
                # Final equity snapshot
                engine.record_equity_snapshot()
                print("Shutdown flush: positions marked to market, equity snapshot recorded")
        except Exception as e:
            print(f"Shutdown flush error: {e}")
        orchestrator.running = False
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)


async def main():
    """Main application entry point"""
    parser = argparse.ArgumentParser(
        description="FinSight AI Trading System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Operation Modes:
  collect    Collect market data only
  analyze    Run analysis and signal generation
  trade      Run full trading simulation
  monitor    Start real-time monitoring mode
  backtest   Run historical strategy testing
  train      Train machine learning models

Examples:
  python main.py --mode monitor --symbols BTCUSDT ETHUSDT
  python main.py --mode collect --config config.json
  python main.py --mode backtest --symbols AAPL GOOGL
  python main.py --mode trade --initial-capital 50000
        """
    )
    
    # Mode selection
    # Supports BOTH styles: `python main.py --mode monitor` and
    # `python main.py monitor` (positional). The positional form is what the
    # README documents, so it must work.
    parser.add_argument(
        'mode_positional',
        nargs='?',
        choices=['collect', 'analyze', 'trade', 'monitor', 'backtest', 'train', None],
        metavar='mode',
        help='Operation mode (positional form, e.g. `python main.py monitor`)'
    )
    parser.add_argument(
        '--mode',
        dest='mode_flag',
        choices=['collect', 'analyze', 'trade', 'monitor', 'backtest', 'train'],
        help='Operation mode (flag form)'
    )
    
    # Configuration
    parser.add_argument(
        '--config',
        default='config.json',
        help='Configuration file path (default: config.json)'
    )
    
    # Symbols and data
    parser.add_argument(
        '--symbols',
        nargs='+',
        help='Symbols to trade/analyze (e.g., BTCUSDT ETHUSDT AAPL)'
    )
    
    parser.add_argument(
        '--timeframes',
        nargs='+',
        default=['5m', '15m', '1h', '4h', '1d'],
        help='Timeframes to use (default: 5m 15m 1h 4h 1d)'
    )
    
    # Trading parameters
    parser.add_argument(
        '--initial-capital',
        type=float,
        default=100000.0,
        help='Initial trading capital (default: 100000)'
    )
    
    parser.add_argument(
        '--max-position-size',
        type=float,
        default=0.1,
        help='Maximum position size as fraction of capital (default: 0.1)'
    )
    
    # Model parameters
    parser.add_argument(
        '--model-type',
        choices=['lstm', 'gru', 'bilstm', 'attention'],
        default='lstm',
        help='ML model type (default: lstm)'
    )
    
    parser.add_argument(
        '--sequence-length',
        type=int,
        default=60,
        help='Sequence length for models (default: 60)'
    )

    parser.add_argument(
        '--epochs',
        type=int,
        default=100,
        help='Maximum training epochs per model (default: 100)'
    )

    parser.add_argument(
        '--ensemble-size',
        type=int,
        default=5,
        help='Number of models in the ensemble (default: 5)'
    )
    
    # System parameters
    parser.add_argument(
        '--monitoring-interval',
        type=int,
        default=30,
        help='Monitoring interval in seconds (default: 30)'
    )
    
    parser.add_argument(
        '--collection-interval',
        type=int,
        default=60,
        help='Data collection interval in seconds (default: 60)'
    )
    
    parser.add_argument(
        '--max-workers',
        type=int,
        default=4,
        help='Maximum worker threads (default: 4)'
    )
    
    # Debug and logging
    parser.add_argument(
        '--log-level',
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        default='INFO',
        help='Logging level (default: INFO)'
    )
    
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Enable verbose logging'
    )
    
    # Testing flags
    parser.add_argument(
        '--test',
        action='store_true',
        help='Run in test mode with minimal operations'
    )
    
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Dry run mode - no actual trading operations'
    )
    
    parser.add_argument(
        '--sentiment-off',
        action='store_true',
        help='Bypass sentiment input'
    )
    
    parser.add_argument(
        '--trace-signals',
        action='store_true',
        help='Enable tracing of signal component scores to logs/signal_trace.log'
    )
    
    parser.add_argument(
        '--disable-yahoo-finance',
        action='store_true',
        help='Disable Yahoo Finance data collection entirely'
    )
    
    args = parser.parse_args()

    # Reconcile the two mode argument styles (positional wins on conflict).
    if args.mode_positional and args.mode_flag and args.mode_positional != args.mode_flag:
        parser.error(f"Conflicting modes: positional '{args.mode_positional}' vs --mode '{args.mode_flag}'")
    mode = args.mode_positional or args.mode_flag or 'monitor'
    args.mode = mode
    
    # Load configuration
    print("Loading configuration...")
    config = load_config(args.config)
    
    # Override config with command line arguments
    config.operation_mode = args.mode
    
    if args.symbols:
        # Support comma-separated symbols as a single argument
        expanded = []
        for s in args.symbols:
            expanded.extend([x.strip() for x in s.split(',') if x.strip()])
        config.symbols = expanded
    
    config.timeframes = args.timeframes
    config.initial_capital = args.initial_capital
    config.max_position_size = args.max_position_size
    config.model_type = args.model_type
    config.sequence_length = args.sequence_length
    config.num_epochs = args.epochs
    config.ensemble_size = args.ensemble_size
    if args.test:
        # Test mode must be quick and bounded. Unless the caller explicitly
        # chose smaller values, cap training to a single short model.
        if args.epochs == 100:
            config.num_epochs = 2
        if args.ensemble_size == 5:
            config.ensemble_size = 1
    config.monitoring_interval = args.monitoring_interval
    config.collection_interval = args.collection_interval
    config.max_workers = args.max_workers
    config.sentiment_off = args.sentiment_off
    config.trace_signals = args.trace_signals
    config.test_mode = args.test
    config.dry_run = args.dry_run
    if args.disable_yahoo_finance:
        config.enable_yahoo_finance = False
    
    # Setup logging
    config.log_level = args.log_level
    getattr(logging, config.log_level)
    if args.verbose:
        config.log_level = 'DEBUG'
    
    # Print startup information
    print("\n" + "="*60)
    print("FinSight AI Trading System")
    print("="*60)
    print(f"Operation Mode: {config.operation_mode}")
    print(f"Symbols: {', '.join(config.symbols)}")
    print(f"Timeframes: {', '.join(config.timeframes)}")
    print(f"Initial Capital: ${config.initial_capital:,.2f}")
    print(f"Model Type: {config.model_type}")
    print(f"Log Level: {args.log_level}")
    print(f"Test Mode: {args.test}")
    print(f"Dry Run: {args.dry_run}")
    print("="*60 + "\n")
    
    # Create and start system orchestrator
    orchestrator = SystemOrchestrator(config)
    
    # Setup signal handlers
    setup_signal_handlers(orchestrator)
    
    try:
        # Start the system
        await orchestrator.start()
        
    except KeyboardInterrupt:
        print("\nReceived keyboard interrupt, shutting down...")
    except Exception as e:
        print(f"Fatal error: {e}")
        print(traceback.format_exc())
    finally:
        # Graceful shutdown
        await orchestrator.stop()
        print("FinSight AI system shutdown complete.")


if __name__ == "__main__":
    try:
        # Run the async main function
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nApplication interrupted by user")
    except Exception as e:
        print(f"Fatal error: {e}")
        print(traceback.format_exc())
        sys.exit(1)