#!/usr/bin/env python3
"""
Trading Signal Generator
=======================

A sophisticated trading signal generation system that combines technical indicators,
sentiment analysis, and machine learning predictions to generate actionable trading signals.

Features:
- Multi-source signal combination (technical, sentiment, ML)
- Signal strength and confidence scoring
- Market regime detection
- Risk filtering and validation
- Real-time signal generation
- Comprehensive logging and monitoring

Author: FinSight AI Trading System
Date: 2025-11-06
Version: 1.0.0
"""

import json
import logging
import warnings
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

_HERE = Path(__file__).resolve().parent
import threading
import time
import traceback
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from types import SimpleNamespace

# Configure warnings
warnings.filterwarnings('ignore')

# Configure logging
from logging_config import get_logger, setup_logging

# Import local modules
try:
    from correlation_manager import CorrelationManager
    from feature_engineer import FeatureEngineer
    from finsight_ai.agents.analysis_agent import AnalysisAgent
    from finsight_ai.agents.base_agent import AgentSignalType
    from finsight_ai.agents.consensus_manager import ConsensusManager
    from finsight_ai.agents.mean_reversion_agent import MeanReversionAgent
    from finsight_ai.agents.prediction_agent import PredictionAgent
    from finsight_ai.agents.recommendation_agent import RecommendationAgent

    # Phase 5: Council of Experts
    from finsight_ai.agents.trend_agent import TrendAgent
    from finsight_ai.agents.volatility_agent import VolatilityAgent
    from finsight_ai.core.cache import FeatureCache
    from news_analyzer import NewsAnalyzer
    from regime_detector import MarketRegime, RegimeDetector
    from whale_tracker import WhaleTracker
except ImportError as e:
    logging.warning(f"Could not import local modules: {e}")

# Third-party imports
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score
from sklearn.preprocessing import StandardScaler

try:
    import ccxt
except ImportError:
    ccxt = None


class SignalType(Enum):
    """Enumeration for signal types."""
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"
    STRONG_BUY = "STRONG_BUY"
    STRONG_SELL = "STRONG_SELL"


class MarketRegime(Enum):
    """Enumeration for market regimes."""
    TRENDING_UP = "TRENDING_UP"
    TRENDING_DOWN = "TRENDING_DOWN"
    SIDEWAYS = "SIDEWAYS"
    VOLATILE = "VOLATILE"
    UNKNOWN = "UNKNOWN"


class SignalStrength(Enum):
    """Enumeration for signal strengths."""
    WEAK = 1
    MODERATE = 2
    STRONG = 3
    VERY_STRONG = 4


@dataclass
class TradingSignal:
    """Data class for trading signals."""
    symbol: str
    signal_type: SignalType
    signal_strength: SignalStrength
    confidence: float
    timestamp: datetime
    timeframe: str
    price_target: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    position_size: float | None = None
    metadata: dict | None = None
    rationale: str | None = None


@dataclass
class SignalMetadata:
    """Metadata for signal generation."""
    technical_score: float
    sentiment_score: float
    ml_score: float
    volatility: float
    volume_ratio: float
    market_regime: MarketRegime
    signal_combinations: dict[str, float]
    generation_time: float
    data_quality_score: float


@dataclass
class _CacheEntry:
    """Wrapper that pairs a cached signal with its insertion time so TTL checks work."""
    signal: Any
    cache_timestamp: float


@dataclass
class _MarketSnapshot:
    """Minimal market-data view consumed by SignalIntegrityGate."""
    timestamp: datetime
    atr: float
    price: float


class SignalGenerator:
    """
    Sophisticated trading signal generator that combines multiple data sources
    and applies advanced validation and filtering techniques.
    """
    
    def __init__(self, 
                 data_dir: str = "data",
                 cache_dir: str = "models/cache",
                 logs_dir: str = "logs",
                 config: dict | None = None):
        """
        Initialize the signal generator.
        
        Args:
            data_dir: Directory for data storage
            cache_dir: Directory for caching intermediate results
            logs_dir: Directory for logging
            config: Configuration dictionary
        """
        self.data_dir = Path(data_dir)
        self.cache_dir = Path(cache_dir)
        self.logs_dir = Path(logs_dir)
        # Merge default config with provided config. Nested blocks must be
        # deep-merged: a shallow update would let the default risk_filters
        # (min_confidence=0.2) silently override the operator's configured
        # gate, which lives at the top level of SystemConfig/config.json.
        self.config = self._build_config(config)
        
        # Setup directories
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        
        # Setup logging
        # Setup logging
        setup_logging(str(self.logs_dir))
        self.logger = get_logger('signal_generator')
        
        # Initialize components
        self._init_components()
        
        # Signal storage and caching
        self.signal_history = deque(maxlen=1000)
        self.computation_cache: dict[str, _CacheEntry] = {}
        self.lock = threading.Lock()
        
        # Performance metrics
        self.performance_stats = defaultdict(list)
        self.consecutive_no_trade_cycles = 0
        
        self.logger.info("Signal Generator initialized successfully")
    
    def _build_config(self, config: dict | None) -> dict:
        """Deep-merge user config over defaults and normalize the risk gate.

        ``SystemConfig``/``config.json`` expose the execution gate as a
        top-level ``min_confidence``. Mirror it into the nested risk filter so
        ``_validate_signal`` enforces the configured value instead of the
        built-in default. An explicit ``risk_filters.min_confidence`` always
        wins.
        """
        merged = self._default_config()
        if config:
            self._deep_update(merged, config)
            if (
                'min_confidence' in config
                and 'min_confidence' not in config.get('risk_filters', {})
            ):
                merged['risk_filters']['min_confidence'] = float(config['min_confidence'])
        return merged

    @staticmethod
    def _deep_update(base: dict, override: dict) -> None:
        """Recursively merge ``override`` into ``base`` in place."""
        for key, value in override.items():
            if isinstance(value, dict) and isinstance(base.get(key), dict):
                SignalGenerator._deep_update(base[key], value)
            else:
                base[key] = value

    def _default_config(self) -> dict:
        """Return default configuration."""
        return {
            'signal_weights': {
                'technical': 0.4,
                'sentiment': 0.3,
                'ml': 0.3
            },
            'confidence_thresholds': {
                'weak': 0.3,
                'moderate': 0.6,
                'strong': 0.8
            },
            'risk_filters': {
                'min_confidence': 0.2,
                'max_volatility': 0.25,
                'min_volume_ratio': 0.7,
                'min_data_quality': 0.7
            },
            'position_sizing': {
                'base_size': 0.02,  # 2% base position
                'confidence_multiplier': True,
                'volatility_adjustment': True,
                'kelly_fraction': 0.5,  # Half-Kelly for safety
                'max_position_size': 0.1, # Cap at 10%
                'win_loss_ratio': 1.5  # Estimated average W/L
            },
            'signal_timeframe': '5m',   # Default OHLCV timeframe for live feature computation
            # v1.2.0 (ARCH-1): default live path is the 15-agent
            # CouncilOrchestrator behind the mandatory SignalIntegrityGate.
            # Set false only for explicit legacy 6-agent rollback/testing.
            'council_v2_enabled': True,
            'data_quality': {
                'min_bars': 30,
                'max_candle_age_multiplier': 2.0,
                'max_gap_fraction': 0.05,
                'max_allowed_recent_gaps': 0,
            },
            'caching': {
                'enabled': True,
                'ttl_seconds': 300,  # 5 minutes
                'max_size': 1000
            }
        }
    
    def _init_components(self):
        """Initialize signal generation components."""
        try:
            # Initialize technical analysis components
            self.feature_engineer = FeatureEngineer()

            # Phase 3.1: hybrid feature cache (in-memory + disk)
            self.feature_cache = FeatureCache(cache_dir="data/cache/features")
            
            # Initialize sentiment: new provider abstraction layer (v5.1 Section 4)
            # LunarCrush + Santiment + CryptoPanic with automatic failover.
            # Falls back to legacy NewsAnalyzer if no provider keys configured.
            try:
                from sentiment_providers import ProviderManager
                self.provider_manager = ProviderManager(self.config)
                if self.provider_manager._providers:
                    self.logger.info(f"Sentiment providers active: {list(self.provider_manager._providers.keys())}")
                else:
                    self.provider_manager = None
            except Exception as e:
                self.logger.debug(f"Provider manager init skipped: {e}")
                self.provider_manager = None

            # Legacy sentiment analyzer (kept as fallback when no provider keys)
            self.news_analyzer = NewsAnalyzer(self.config)
            
            # Initialize Phase 4 Intelligence components
            self.regime_detector = RegimeDetector(data_dir=str(self.data_dir))
            self.correlation_manager = CorrelationManager(data_dir=str(self.data_dir))
            self.whale_tracker = WhaleTracker(data_dir=str(self.data_dir))
            
            # Initialize ML components
            self.ml_model = None
            self.scaler = StandardScaler()
            self.model_trained = False
            # Lazy import: ml_trainer pulls in torch (~7s) and is only needed
            # when a calibration artefact is loaded.
            try:
                from ml_trainer import ModelCalibrator
            except ImportError:  # pragma: no cover - optional heavy dependency
                ModelCalibrator = None
            if ModelCalibrator is not None:
                self.calibrator = ModelCalibrator.load(
                    str(self.data_dir / "models" / "calibration.pkl")
                )
            
            # Phase 5: Initialize Council of Experts
            self.agents = [
                TrendAgent(config=self.config),
                MeanReversionAgent(config=self.config),
                VolatilityAgent(config=self.config),
                # SeasonalityAgent removed: fires BUY/SELL unconditionally based on day-of-week
                # regardless of price action (100% BUY on Saturdays, 100% SELL on Wednesdays)
                # SeasonalityAgent(config=self.config),
                # PairsTradingAgent removed: never fires for BTCUSDT (no configured pairs),
                # and requires CSV file access + SIDEWAYS regime to activate
                # PairsTradingAgent(config=self.config),
                PredictionAgent(config=self.config),
                RecommendationAgent(config=self.config),
                AnalysisAgent(config=self.config),
            ]
            self.consensus_manager = ConsensusManager(self.agents, config=self.config)

            # v1.2.0 ARCH-1: live 15-agent council + mandatory integrity gate.
            # Initialised independently so a failure here fails closed in the
            # signal path instead of aborting system startup.
            self.meta_labeler = None
            self.council_v2 = None
            self._council_v2_init_error: str | None = None
            if self.config.get('council_v2_enabled', True):
                try:
                    from council_v2 import CouncilOrchestrator
                    from meta_labeler import MetaLabeler
                    from signal_integrity_gate import MTF_RULES

                    signal_tf = self.config.get('signal_timeframe', '5m')
                    confirm_tfs = list(
                        MTF_RULES.get(signal_tf, {}).get('confirm_tfs', [])
                    )
                    self.meta_labeler = MetaLabeler(
                        model_dir=str(self.data_dir / 'models')
                    )
                    self.council_v2 = CouncilOrchestrator(
                        symbols=[],
                        timeframes=[signal_tf, *confirm_tfs],
                        meta_labeler_fn=None,
                    )
                    self.logger.info(
                        "Council v2 initialised: 15 agents, SignalIntegrityGate mandatory"
                    )
                except Exception as e:
                    self._council_v2_init_error = f"{type(e).__name__}: {e}"
                    self.logger.error(
                        f"Council v2 initialization failed (live signals will fail closed): {e}"
                    )
                    self.council_v2 = None
            else:
                self.logger.warning(
                    "council_v2_enabled=false — using legacy 6-agent council (no integrity gate)"
                )

            # Setup signal combination weights
            self.signal_weights = self.config['signal_weights']
            
            self.logger.info("All components and Council of Experts initialized successfully")
            
        except Exception as e:
            self.logger.error(f"Error initializing components: {e}")
            raise
    
    # Staleness threshold for sentiment data (60 minutes in seconds)
    SENTIMENT_STALE_THRESHOLD = 3600

    def _load_sentiment_data(self, symbol: str, 
                           timestamp: datetime | None = None) -> dict[str, float]:
        """
        Load sentiment data for a symbol.
        
        Tries the new premium provider abstraction layer first
        (LunarCrush/Santiment/CryptoPanic). Falls back to legacy
        sentiment_scores_*.json files if no providers are configured.
        
        Args:
            symbol: Trading symbol
            timestamp: Specific timestamp (optional)
            
        Returns:
            Dictionary with sentiment scores
        """
        try:
            # Try new provider abstraction layer first (v5.1 Section 4)
            if hasattr(self, 'provider_manager') and self.provider_manager:
                try:
                    import asyncio
                    loop = asyncio.new_event_loop()
                    try:
                        # Bound total provider wait so stalled external feeds
                        # cannot exceed the 30s per-symbol worker timeout.
                        result = loop.run_until_complete(
                            asyncio.wait_for(
                                self.provider_manager.fetch_all(symbol),
                                timeout=12.0,
                            )
                        )
                    finally:
                        loop.close()

                    sentiment = {
                        'overall_sentiment': 0.0,
                        'news_sentiment': 0.0,
                        'social_sentiment': 0.0,
                        'sentiment_strength': 0.5,
                        'confidence': 0.5,
                    }

                    if result.get('social_sentiment'):
                        s = result['social_sentiment']
                        sentiment['social_sentiment'] = s.sentiment_score
                        sentiment['overall_sentiment'] = s.sentiment_score
                        sentiment['sentiment_strength'] = min(1.0, s.social_volume / 10000.0) if s.social_volume else 0.5
                        sentiment['confidence'] = 0.8

                    if result.get('news'):
                        articles = result['news']
                        if articles:
                            avg_sent = sum(a.sentiment_score for a in articles) / len(articles)
                            sentiment['news_sentiment'] = avg_sent
                            sentiment['overall_sentiment'] = (
                                0.4 * sentiment['overall_sentiment'] +
                                0.6 * avg_sent
                            )

                    self.logger.debug(f"Sentiment from providers for {symbol}: {sentiment}")
                    return sentiment
                except Exception as e:
                    self.logger.debug(f"Provider sentiment fetch failed, falling back: {e}")

            # Legacy: load from sentiment_scores_*.json files
            sentiment_files = list(self.data_dir.glob("processed/sentiment_scores_*.json"))
            
            if not sentiment_files:
                # If no files, try to trigger a quick analysis if analyzer exists
                if hasattr(self, 'news_analyzer') and self.news_analyzer:
                    self.logger.info(f"Triggering on-demand sentiment analysis for {symbol}")
                    # In a real system, we'd await an async analysis here. 
                    # For now, we'll return default but log the need.
                
                self.logger.warning(f"No sentiment data found for {symbol}")
                return self._get_default_sentiment()
            
            # Load the most recent sentiment data
            latest_file = max(sentiment_files, key=lambda x: x.stat().st_mtime)
            
            # If file is older than the threshold, mark it stale
            file_age = time.time() - latest_file.stat().st_mtime
            if file_age > self.SENTIMENT_STALE_THRESHOLD:
                self.logger.info(f"Sentiment data for {symbol} is stale ({file_age/60:.1f}m old) -- refresh will be attempted on next monitor cycle")
            
            with open(latest_file, 'r') as f:
                sentiment_data = json.load(f)
            
            # Extract symbol-specific sentiment
            symbol_sentiment = sentiment_data.get(symbol, {})
            
            if not symbol_sentiment:
                return self._get_default_sentiment()

            return {
                'overall_sentiment': symbol_sentiment.get('overall_sentiment', 0.0),
                'news_sentiment': symbol_sentiment.get('news_sentiment', 0.0),
                'social_sentiment': symbol_sentiment.get('social_sentiment', 0.0),
                'sentiment_strength': symbol_sentiment.get('sentiment_strength', 0.0),
                'confidence': symbol_sentiment.get('confidence', 0.5)
            }
            
        except Exception as e:
            self.logger.error(f"Error loading sentiment data for {symbol}: {e}")
            return self._get_default_sentiment()
    
    def _get_default_sentiment(self) -> dict[str, float]:
        """Return default sentiment scores."""
        return {
            'overall_sentiment': 0.0,
            'news_sentiment': 0.0,
            'social_sentiment': 0.0,
            'sentiment_strength': 0.0,
            'confidence': 0.5
        }
    
    def _load_technical_features(self, symbol: str, 
                               timeframe: str = '5m') -> pd.DataFrame | None:
        """
        Load technical features for a symbol.
        Falls back to live Binance data + on-the-fly computation if CSV not found.
        
        Args:
            symbol: Stock symbol
            timeframe: Data timeframe
            
        Returns:
            DataFrame with technical features
        """
        try:
            # Phase 3.1: prefer the hybrid in-memory/disk FeatureCache.
            if self.feature_cache is not None:
                cached = self.feature_cache.get(symbol, timeframe)
                if cached is not None and not cached.empty:
                    return cached

            # Look for feature files
            feature_files = list(self.data_dir.glob(f"processed/features/features_{symbol}_*.csv"))
            
            if feature_files:
                latest_file = max(feature_files, key=lambda x: x.stat().st_mtime)
                # Staleness guard: a 5m signal computed from features built
                # hours ago is worthless — the monitor previously re-scored
                # the same frozen features for an entire day because nothing
                # checked file age. Older than 15 minutes -> fetch live.
                try:
                    age_min = (time.time() - latest_file.stat().st_mtime) / 60.0
                except OSError:
                    age_min = 0.0
                if age_min <= 15.0:
                    features_df = pd.read_csv(latest_file)
                else:
                    self.logger.info(
                        f"Feature file for {symbol} is {age_min:.0f} min old, fetching live data..."
                    )
                    features_df = self._fetch_and_compute_features(symbol, timeframe)
                    if features_df is None:
                        # SIG-1 (v1.2.0): fail closed. Previously a stale file
                        # was used as fallback and could still emit a signal.
                        self.logger.warning(
                            f"Live fetch failed for {symbol} and cached feature file is "
                            f"{age_min:.0f} min old — refusing stale features"
                        )
                        return None
            else:
                self.logger.info(f"No cached features for {symbol}, fetching live data...")
                features_df = self._fetch_and_compute_features(symbol, timeframe)
                if features_df is None:
                    self.logger.warning(f"No technical features found for {symbol}")
                    return None

            if self.feature_cache is not None and features_df is not None:
                self.feature_cache.set(symbol, timeframe, features_df)
            
            # Ensure datetime index
            if 'timestamp' in features_df.columns:
                features_df['timestamp'] = pd.to_datetime(features_df['timestamp'])
                features_df.set_index('timestamp', inplace=True)
            
            return features_df
            
        except Exception as e:
            self.logger.error(f"Error loading technical features for {symbol}: {e}")
            return None

    # ─── Data-integrity helpers (v1.2.0 DATA-3 / SIG-1) ───

    TIMEFRAME_SECONDS: dict[str, int] = {
        "1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800,
        "1h": 3600, "2h": 7200, "4h": 14400, "6h": 21600, "12h": 43200,
        "1d": 86400, "3d": 259200, "1w": 604800,
    }

    TIMEFRAME_EXPIRY_SECONDS: dict[str, int] = {
        "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400,
    }

    META_FEATURE_COLUMNS: tuple[str, ...] = (
        "funding_rate", "open_interest_delta", "cross_exchange_basis",
        "fear_greed_velocity", "macro_sentiment_score", "liquidation_imbalance",
        "whale_net_flow", "volume_anomaly", "volatility_regime", "session_overlap",
        "funding_premium", "social_volume_delta", "options_skew",
        "correlation_to_btc", "time_since_last_major_move", "order_book_imbalance",
    )

    def _timeframe_seconds(self, timeframe: str) -> int:
        return self.TIMEFRAME_SECONDS.get(str(timeframe), 0)

    @staticmethod
    def _extract_candle_times(features_df: pd.DataFrame) -> pd.Series:
        """Return candle timestamps as tz-aware UTC, from column or index."""
        if features_df is None or features_df.empty:
            return pd.Series(dtype="datetime64[ns, UTC]")
        if "timestamp" in features_df.columns:
            raw = features_df["timestamp"]
        elif isinstance(features_df.index, pd.DatetimeIndex):
            raw = pd.Series(features_df.index.to_numpy(), index=range(len(features_df)))
        else:
            return pd.Series(dtype="datetime64[ns, UTC]")
        try:
            parsed = pd.to_datetime(raw, utc=True, errors="coerce")
        except Exception:
            return pd.Series(dtype="datetime64[ns, UTC]")
        return pd.Series(pd.Series(parsed).to_numpy(), dtype="datetime64[ns, UTC]")

    def _check_candle_integrity(
        self, features_df: pd.DataFrame | None, timeframe: str
    ) -> tuple[bool, str, datetime | None]:
        """Hard gate on candle freshness, ordering and gaps (DATA-3).

        Fails closed: returns ``(False, reason, latest_ts)`` on any violation.
        """
        try:
            if features_df is None or features_df.empty:
                return False, "no_features", None
            cfg = self.config.get("data_quality", {}) or {}
            min_bars = int(cfg.get("min_bars", 30))
            if len(features_df) < min_bars:
                return False, f"insufficient_bars:{len(features_df)}<{min_bars}", None
            tf_secs = self._timeframe_seconds(timeframe)
            if tf_secs <= 0:
                return False, f"unknown_timeframe:{timeframe}", None

            times = self._extract_candle_times(features_df)
            if times.empty:
                return False, "missing_timestamps", None
            if times.isna().any():
                return False, "invalid_timestamps", None
            if not times.is_monotonic_increasing:
                return False, "non_monotonic_timestamps", None
            if bool(times.duplicated().any()):
                return False, "duplicate_timestamps", None

            now = datetime.now(timezone.utc)
            latest = times.iloc[-1].to_pydatetime()
            age_secs = (now - latest).total_seconds()
            max_age = tf_secs * float(cfg.get("max_candle_age_multiplier", 2.0)) + 60.0
            if age_secs > max_age:
                return False, f"stale_candles:{age_secs:.0f}s>{max_age:.0f}s", latest
            if age_secs < -tf_secs:
                return False, "future_dated_candles", latest

            diffs = times.diff().dropna().dt.total_seconds()
            if len(diffs) > 0:
                max_recent_gaps = int(cfg.get("max_allowed_recent_gaps", 0))
                recent_gaps = int((diffs.tail(10) > tf_secs * 1.5).sum())
                if recent_gaps > max_recent_gaps:
                    return False, f"candle_gap_recent:{recent_gaps}", latest
                tail = diffs.tail(100)
                missing = float((tail / tf_secs - 1).clip(lower=0).round().sum())
                gap_fraction = missing / max(len(tail) + missing, 1.0)
                max_gap_fraction = float(cfg.get("max_gap_fraction", 0.05))
                if gap_fraction > max_gap_fraction:
                    return False, (
                        f"candle_gaps:{gap_fraction:.2%}>{max_gap_fraction:.0%}"
                    ), latest
            return True, "", latest
        except Exception as e:
            return False, f"integrity_error:{type(e).__name__}: {e}", None

    @staticmethod
    def _direction_from_close(close: pd.Series) -> str:
        """SMA(10) vs SMA(30) direction, same rule as main._compute_tf_directions."""
        try:
            closes = pd.Series(close).dropna()
            if len(closes) == 0:
                return "none"
            if len(closes) < 11:
                return "flat"
            fast = float(closes.tail(10).mean())
            slow = float(closes.tail(30).mean()) if len(closes) >= 30 else float(closes.mean())
            if fast > slow * 1.001:
                return "up"
            if fast < slow * 0.999:
                return "down"
            return "flat"
        except Exception:
            return "none"

    def _compute_tf_directions(
        self, symbol: str, signal_tf: str, primary_features: pd.DataFrame
    ) -> dict[str, str]:
        """Compute primary + confirmation timeframe directions for the gate."""
        directions: dict[str, str] = {}
        if primary_features is not None and "close" in primary_features.columns:
            directions[signal_tf] = self._direction_from_close(primary_features["close"])
        else:
            directions[signal_tf] = "none"

        try:
            from signal_integrity_gate import MTF_RULES
            confirm_tfs = list(MTF_RULES.get(signal_tf, {}).get("confirm_tfs", []))
        except Exception:
            confirm_tfs = []

        for tf in confirm_tfs:
            if tf == signal_tf:
                continue
            try:
                tf_df = self._load_technical_features(symbol, tf)
            except Exception:
                tf_df = None
            if tf_df is None or tf_df.empty or "close" not in tf_df.columns:
                directions[tf] = "none"
            else:
                directions[tf] = self._direction_from_close(tf_df["close"])
        return directions

    def _build_meta_features(self, features_df: pd.DataFrame) -> dict[str, float]:
        out: dict[str, float] = {}
        if features_df is None or features_df.empty:
            return {col: 0.0 for col in self.META_FEATURE_COLUMNS}
        row = features_df.iloc[-1]
        for col in self.META_FEATURE_COLUMNS:
            val = 0.0
            if col in features_df.columns:
                try:
                    raw = float(row[col])
                    val = raw if np.isfinite(raw) else 0.0
                except (TypeError, ValueError):
                    val = 0.0
            out[col] = val
        return out

    def _predict_meta_probability(
        self, features_df: pd.DataFrame
    ) -> tuple[float | None, str]:
        """Return calibrated meta-label probability or ``None`` (fail closed)."""
        if getattr(self, "meta_labeler", None) is None:
            return None, "meta_labeler_unavailable"
        try:
            result = self.meta_labeler.predict(self._build_meta_features(features_df))
        except Exception as e:
            self.logger.warning(f"Meta-labeler prediction error: {e}")
            return None, "meta_labeler_error"
        calibrated = bool(getattr(result, "calibrated", False))
        version = int(getattr(result, "model_version", 0) or 0)
        if not calibrated or version <= 0:
            return None, "meta_labeler_uncalibrated"
        try:
            prob = float(result.probability)
        except (TypeError, ValueError):
            return None, "meta_labeler_invalid"
        if not np.isfinite(prob):
            return None, "meta_labeler_invalid"
        return min(max(prob, 0.0), 1.0), "calibrated"

    @staticmethod
    def _compute_atr(features_df: pd.DataFrame) -> float:
        try:
            if any(c not in features_df.columns for c in ("high", "low", "close")):
                return 0.0
            high = features_df["high"].astype(float)
            low = features_df["low"].astype(float)
            close = features_df["close"].astype(float)
            tr = pd.concat(
                [high - low, (high - close.shift(1)).abs(), (low - close.shift(1)).abs()],
                axis=1,
            ).max(axis=1)
            atr = tr.rolling(14).mean()
            val = float(atr.iloc[-1]) if not atr.empty else 0.0
            return val if np.isfinite(val) and val > 0 else 0.0
        except Exception:
            return 0.0

    def _write_signal_trace(
        self, symbol: str, timestamp: datetime, ml_score: float,
        confidence: float, sentiment_score: float, combined_score: float,
        consensus_type: Any, is_valid: bool, reason: str,
    ) -> None:
        if not self.config.get("trace_signals", False):
            return
        try:
            trace_file = self.logs_dir / "signal_trace.log"
            trace_record = {
                "timestamp": timestamp.isoformat() if hasattr(timestamp, "isoformat") else str(timestamp),
                "symbol": symbol,
                "ml_score": float(ml_score) if ml_score is not None else 0.0,
                "calibrated_confidence": float(confidence) if confidence is not None else 0.0,
                "sentiment_score": float(sentiment_score) if sentiment_score is not None else 0.0,
                "combined_score": float(combined_score),
                "consensus_type": str(getattr(consensus_type, "value", consensus_type)),
                "is_valid": bool(is_valid),
                "reason": str(reason) if reason else "",
            }
            with open(trace_file, "a") as f:
                f.write(json.dumps(trace_record) + "\n")
        except Exception as e:
            self.logger.error(f"Error writing signal trace: {e}")

    def _fetch_and_compute_features(self, symbol: str, timeframe: str = '5m') -> pd.DataFrame | None:
        """Fetch OHLCV from Binance and compute technical features on-the-fly."""
        try:
            import ccxt
            exchange = ccxt.binance({'options': {'defaultType': 'spot'}})
            ohlcv = exchange.fetch_ohlcv(symbol.replace('USDT', '/USDT'), timeframe, limit=200)
            if not ohlcv or len(ohlcv) < 50:
                self.logger.warning(f"Insufficient OHLCV data for {symbol}: {len(ohlcv) if ohlcv else 0} rows")
                return None

            df = pd.DataFrame(ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')

            if hasattr(self, 'feature_engineer') and self.feature_engineer is not None:
                # Use the full feature pipeline so the feature set matches the
                # 115-feature set the heterogeneous ensemble was trained on.
                features_df = self.feature_engineer.process_dataset(
                    df, symbol=symbol, target_column=None, save_features=False
                )
            else:
                features_df = df.copy()

            self.logger.info(f"Computed features live for {symbol} ({timeframe}): {features_df.shape}")
            return features_df

        except Exception as e:
            self.logger.error(f"Live feature computation failed for {symbol}: {e}")
            return None
    
    def _calculate_technical_score(self, features_df: pd.DataFrame) -> tuple[float, dict[str, float]]:
        """
        Calculate technical analysis score from features.
        
        Args:
            features_df: DataFrame with technical features
            
        Returns:
            Tuple of (overall_score, individual_scores)
        """
        if features_df is None or features_df.empty:
            return 0.0, {}
        
        scores = {}
        
        try:
            # RSI Score
            if 'rsi' in features_df.columns:
                rsi = features_df['rsi'].iloc[-1]
                if pd.notna(rsi):
                    # RSI: oversold (< 30) and overbought (> 70) conditions
                    if rsi < 30:
                        scores['rsi'] = 1.0  # Strong buy signal
                    elif rsi > 70:
                        scores['rsi'] = -1.0  # Strong sell signal
                    else:
                        scores['rsi'] = (50 - rsi) / 20  # Normalized score
            
            # MACD Score
            # NOTE: finsight_ai/core/indicators.py computes MACD columns named
            # `macd` and `signal` (NOT `macd_signal`). The old lookup for
            # `macd_signal` never matched, so the MACD component was silently
            # absent from every technical score. Accept both spellings.
            macd_sig_col = next((c for c in ('macd_signal', 'signal', 'macd_sig')
                                 if c in features_df.columns), None)
            if 'macd' in features_df.columns and macd_sig_col:
                macd = features_df['macd'].iloc[-1]
                macd_signal = features_df[macd_sig_col].iloc[-1]
                if pd.notna(macd) and pd.notna(macd_signal):
                    # Scale by price so tanh(10*diff) is meaningful for both
                    # BTC-scale and penny-scale assets.
                    ref = max(abs(float(features_df['close'].iloc[-1])), 1e-9)
                    macd_diff = (macd - macd_signal) / ref
                    scores['macd'] = np.tanh(macd_diff * 10)  # Normalize and bound
            
            # Moving Average Score
            # NOTE: feature_engineer produces `sma_20` / `ema_50` style columns,
            # NOT `ma_*`. The old filter matched nothing, so 2 of 5 technical
            # components were dead. Accept both prefixes.
            ma_columns = [col for col in features_df.columns
                          if col.startswith(('ma_', 'sma_', 'ema_'))]
            if ma_columns:
                # Compare price with moving averages
                price_col = features_df['close'].iloc[-1] if 'close' in features_df.columns else None
                if price_col is not None:
                    ma_scores = []
                    for ma_col in ma_columns[-3:]:  # Use last 3 MAs
                        if ma_col in features_df.columns:
                            ma_value = features_df[ma_col].iloc[-1]
                            if pd.notna(ma_value) and ma_value > 0:
                                ma_scores.append((price_col - ma_value) / ma_value)
                    
                    if ma_scores:
                        scores['ma'] = np.tanh(np.mean(ma_scores) * 50)  # Smooth bound
            
            # Bollinger Bands Score
            if 'bb_upper' in features_df.columns and 'bb_lower' in features_df.columns:
                price_col = features_df['close'].iloc[-1] if 'close' in features_df.columns else None
                if price_col is not None:
                    bb_upper = features_df['bb_upper'].iloc[-1]
                    bb_lower = features_df['bb_lower'].iloc[-1]
                    if pd.notna(bb_upper) and pd.notna(bb_lower):
                        bb_range = bb_upper - bb_lower
                        if bb_range > 1e-6:
                            bb_position = (price_col - bb_lower) / bb_range
                            scores['bollinger'] = np.tanh((bb_position - 0.5) * 4)  # Smooth bound
                        else:
                            scores['bollinger'] = 0.0
            
            # Volume Analysis
            if 'volume' in features_df.columns and 'volume_sma' in features_df.columns:
                volume = features_df['volume'].iloc[-1]
                volume_sma = features_df['volume_sma'].iloc[-1]
                if pd.notna(volume) and pd.notna(volume_sma) and volume_sma > 0:
                    volume_ratio = volume / volume_sma
                    scores['volume'] = np.tanh(volume_ratio - 1)  # Smooth bound around 1
            
            # Calculate overall technical score
            if scores:
                technical_score = np.mean(list(scores.values()))
                technical_score = np.clip(technical_score, -1, 1)  # Ensure bounds
            else:
                technical_score = 0.0
            
            return technical_score, scores
            
        except Exception as e:
            self.logger.error(f"Error calculating technical score: {e}")
            return 0.0, {}
    
    def _calculate_technical_score_vectorized(self, features_df: pd.DataFrame) -> pd.Series:
        """
        Fully vectorized technical score across the whole series (Phase 3.3).

        Returns a pd.Series (indexed like ``features_df``) of overall technical
        scores in [-1, 1] for every bar, avoiding per-bar scalar loops.
        Semantically identical to calling ``_calculate_technical_score`` on each
        row, so it is safe for signal generation across a full window.
        """
        if features_df is None or features_df.empty:
            return pd.Series(dtype=float)

        with np.errstate(invalid="ignore", divide="ignore"):
            score_cols = {}

            if 'rsi' in features_df.columns:
                rsi = features_df['rsi']
                score_cols['rsi'] = np.where(
                    rsi < 30, 1.0,
                    np.where(rsi > 70, -1.0, (50 - rsi) / 20.0),
                )

            macd_sig_col = next((c for c in ('macd_signal', 'signal', 'macd_sig')
                                 if c in features_df.columns), None)
            if 'macd' in features_df.columns and macd_sig_col:
                ref = features_df['close'].abs().clip(lower=1e-9) if 'close' in features_df.columns else 1.0
                macd_diff = (features_df['macd'] - features_df[macd_sig_col]) / ref
                score_cols['macd'] = np.tanh(macd_diff * 10)

            ma_columns = [col for col in features_df.columns
                          if col.startswith(('ma_', 'sma_', 'ema_'))][-3:]
            if ma_columns and 'close' in features_df.columns:
                ma_values = features_df[ma_columns]
                price = features_df['close']
                with np.errstate(invalid="ignore", divide="ignore"):
                    ma_pct = ma_values.rdiv(price, axis=0) - 1.0
                ma_mean = ma_pct.mean(axis=1)
                score_cols['ma'] = np.tanh(ma_mean * 50)

            if {'bb_upper', 'bb_lower', 'close'}.issubset(features_df.columns):
                bb_range = features_df['bb_upper'] - features_df['bb_lower']
                with np.errstate(invalid="ignore", divide="ignore"):
                    bb_position = (features_df['close'] - features_df['bb_lower']) / bb_range
                score_cols['bollinger'] = np.tanh((bb_position - 0.5) * 4)

            if {'volume', 'volume_sma'}.issubset(features_df.columns):
                with np.errstate(invalid="ignore", divide="ignore"):
                    volume_ratio = features_df['volume'] / features_df['volume_sma']
                score_cols['volume'] = np.tanh(volume_ratio - 1)

        if not score_cols:
            return pd.Series(0.0, index=features_df.index)

        stacked = pd.DataFrame(score_cols, index=features_df.index)
        overall = stacked.mean(axis=1).clip(-1, 1)
        return overall.fillna(0.0)
    
    def _calculate_sentiment_score(self, sentiment_data: dict[str, float], symbol: str | None = None) -> float:
        """
        Calculate sentiment score, including whale activity.
        """
        try:
            # Weighted combination of sentiment components
            overall = sentiment_data.get('overall_sentiment', 0.0)
            news = sentiment_data.get('news_sentiment', 0.0)
            social = sentiment_data.get('social_sentiment', 0.0)
            strength = sentiment_data.get('sentiment_strength', 0.0)
            confidence = sentiment_data.get('confidence', 0.5)
            
            # Combine sentiment scores with weights
            combined_sentiment = (0.4 * overall + 0.3 * news + 0.3 * social)
            
            # Phase 4: Incorporate Whale Tracker Score
            whale_score = 0.0
            if symbol and hasattr(self, 'whale_tracker'):
                whale_score = self.whale_tracker.calculate_smart_money_score(symbol)
                # Boost/dampen sentiment based on whale activity (20% weight)
                combined_sentiment = (0.8 * combined_sentiment) + (0.2 * whale_score)
            
            # Adjust by sentiment strength and confidence
            adjusted_sentiment = combined_sentiment * strength * confidence
            
            # Ensure bounds
            return np.clip(adjusted_sentiment, -1, 1)
            
        except Exception as e:
            self.logger.error(f"Error calculating sentiment score: {e}")
            return 0.0
    
    def _calculate_ml_score(self, features_df: pd.DataFrame) -> float:
        """
        Calculate ML model prediction score using the heterogeneous ensemble.

        Tries to use the trained HeterogeneousEnsemble (LSTM + XGBoost + TabNet
        + Ridge meta-learner) first. Falls back to the heuristic score if the
        ensemble is not trained or unavailable.

        Args:
            features_df: DataFrame with features

        Returns:
            ML prediction score (-1 to 1)
        """
        if features_df is None or features_df.empty:
            return 0.0

        # Try the heterogeneous ensemble first
        try:
            if not hasattr(self, '_het_ensemble'):
                self._het_ensemble = None
                # Try to load a saved ensemble
                import os
                import pickle
                model_dir = os.path.join(os.path.dirname(__file__), "models")
                if os.path.isdir(model_dir):
                    for fname in sorted(os.listdir(model_dir), reverse=True):
                        if fname.startswith("ensemble_v") and fname.endswith(".pkl"):
                            path = os.path.join(model_dir, fname)
                            try:
                                with open(path, "rb") as f:
                                    data = pickle.load(f)
                                from heterogeneous_ensemble import HeterogeneousEnsemble
                                ens = HeterogeneousEnsemble(model_dir=model_dir)
                                ens._version = data.get("version", 0)
                                ens._base_learners = data.get("base_learners", {})
                                ens._meta_learner = data.get("meta_learner")
                                ens._meta_weights = data.get("meta_weights", {})
                                ens._calibration_residuals = data.get("calibration_residuals", np.array([]))
                                ens._trained = True
                                self._het_ensemble = ens
                                self.logger.info(f"Loaded heterogeneous ensemble v{ens._version}")
                                break
                            except Exception:
                                continue

            if self._het_ensemble is not None and self._het_ensemble._trained:
                # Prepare features for the ensemble
                feature_cols = [c for c in features_df.columns if c not in ('symbol', 'timestamp', 'date')]
                values = features_df[feature_cols].tail(10).values  # last 10 rows as sequence
                # Guard: skip ensemble prediction if feature count doesn't match training
                lstm = self._het_ensemble._base_learners.get('LSTM')
                if lstm and hasattr(lstm, 'scaler') and lstm.scaler is not None:
                    expected = lstm.scaler.mean_.shape[0]
                    if values.shape[-1] != expected:
                        self.logger.warning("Feature count mismatch: got %d, expected %d — falling back to heuristic", values.shape[-1], expected)
                        raise ValueError("Feature count mismatch")
                if values.ndim == 2:
                    values = values[np.newaxis, ...]  # add batch dimension
                values = values.astype(np.float32)
                # Replace NaN/inf with 0
                values = np.nan_to_num(values, nan=0.0, posinf=0.0, neginf=0.0)
                pred = self._het_ensemble.predict(values)
                # Normalize to [-1, 1] range
                score = float(np.tanh(pred.point_prediction))
                return np.clip(score, -1, 1)

        except Exception as e:
            self.logger.debug(f"Heterogeneous ensemble prediction failed, using heuristic: {e}")

        # Fallback: heuristic ML-like scoring based on feature patterns
        try:
            ml_score = 0.0
            feature_count = 0

            momentum_features = ['rsi', 'macd', 'ma_20', 'ma_50']
            for feature in momentum_features:
                if feature in features_df.columns:
                    value = features_df[feature].iloc[-1]
                    if pd.notna(value):
                        if feature == 'rsi':
                            ml_score += (50 - value) / 50
                        elif feature.startswith('ma') and len(features_df) >= 2:
                            prev_value = features_df[feature].iloc[-2]
                            if pd.notna(prev_value) and abs(prev_value) > 1e-6:
                                trend = (value - prev_value) / prev_value
                                ml_score += np.tanh(trend * 20)
                        feature_count += 1

            if feature_count > 0:
                ml_score = ml_score / feature_count

            return np.clip(ml_score, -1, 1)

        except Exception as e:
            self.logger.error(f"Error calculating ML score: {e}")
            return 0.0
    
    def _detect_market_regime(self, features_df: pd.DataFrame) -> MarketRegime:
        """
        Detect current market regime using HMM.
        """
        if features_df is None or len(features_df) < 20:
            return MarketRegime.UNKNOWN
        
        try:
            # Use the new HMM-based regime detector
            if hasattr(self, 'regime_detector') and self.regime_detector:
                # Ensure the model is trained
                # In a real system, training would be a separate step, but for integration:
                if self.regime_detector.model is None:
                    self.regime_detector.train(features_df)
                
                return self.regime_detector.detect_regime(features_df)
            
            # Fallback to simple logic if detector fails
            prices = features_df['close']
            returns = prices.pct_change().dropna()
            
            recent_returns = returns.tail(10)
            trend_strength = np.mean(recent_returns)
            volatility = np.std(returns.tail(20))
            
            if volatility > np.percentile(returns.tail(50).abs(), 75):
                return MarketRegime.VOLATILE
            elif trend_strength > 0.01:
                return MarketRegime.TRENDING_UP
            elif trend_strength < -0.01:
                return MarketRegime.TRENDING_DOWN
            else:
                return MarketRegime.SIDEWAYS
                
        except Exception as e:
            self.logger.error(f"Error detecting market regime: {e}")
            return MarketRegime.UNKNOWN
    
    def _apply_signal_combination(self, technical_score: float, 
                                sentiment_score: float, 
                                ml_score: float,
                                weights: dict[str, float]) -> dict[str, float]:
        """
        Combine individual scores using weighted approach.
        
        Args:
            technical_score: Technical analysis score
            sentiment_score: Sentiment analysis score
            ml_score: ML model score
            weights: Weight configuration
            
        Returns:
            Dictionary with combined scores
        """
        try:
            # Weighted combination
            combined_score = (
                weights['technical'] * technical_score +
                weights['sentiment'] * sentiment_score +
                weights['ml'] * ml_score
            )
            
            # Individual contributions
            contributions = {
                'technical_contrib': weights['technical'] * technical_score,
                'sentiment_contrib': weights['sentiment'] * sentiment_score,
                'ml_contrib': weights['ml'] * ml_score,
                'combined_score': combined_score,
                'agreement_level': self._calculate_agreement_level(
                    technical_score, sentiment_score, ml_score
                )
            }
            
            return contributions
            
        except Exception as e:
            self.logger.error(f"Error in signal combination: {e}")
            return {'combined_score': 0.0, 'agreement_level': 0.0}
    
    def _calculate_agreement_level(self, technical: float, 
                                 sentiment: float, 
                                 ml: float) -> float:
        """
        Calculate agreement level between different signal sources.
        
        Args:
            technical: Technical score
            sentiment: Sentiment score
            ml: ML score
            
        Returns:
            Agreement level (0 to 1)
        """
        try:
            scores = [technical, sentiment, ml]
            
            # Calculate pairwise correlations
            agreements = []
            for i in range(len(scores)):
                for j in range(i + 1, len(scores)):
                    # Calculate agreement (same direction)
                    if scores[i] * scores[j] > 0:  # Same sign
                        agreements.append(abs(scores[i] * scores[j]))
                    else:  # Different signs
                        agreements.append(0)
            
            if agreements:
                return np.mean(agreements)
            else:
                return 0.0
                
        except Exception as e:
            self.logger.error(f"Error calculating agreement level: {e}")
            return 0.0
    
    def _validate_signal(self, signal: TradingSignal, 
                        features_df: pd.DataFrame) -> tuple[bool, str]:
        """
        Validate generated signal against risk filters.
        
        Args:
            signal: Trading signal to validate
            features_df: Feature DataFrame for additional validation
            
        Returns:
            Tuple of (is_valid, reason)
        """
        try:
            # Confidence check
            min_conf = self.config.get('risk_filters', {}).get('min_confidence', 0.2)
            if signal.confidence < min_conf:
                return False, f"Confidence {signal.confidence:.3f} below min {min_conf}"
            
            # Volatility check
            max_vol = self.config['risk_filters']['max_volatility']
            if features_df is not None and 'close' in features_df.columns:
                prices = features_df['close'].tail(20)
                volatility = prices.pct_change().std()
                
                if volatility > max_vol:
                    return False, f"Volatility {volatility:.3f} exceeds max {max_vol}"
            
            # Volume check (use raw ratio, not the z-score normalized column)
            min_vol_ratio = self.config['risk_filters']['min_volume_ratio']
            if features_df is not None and 'volume' in features_df.columns:
                vol = features_df['volume'].tail(5).mean()
                vol_avg = features_df['volume'].tail(20).mean()
                volume_ratio = vol / vol_avg if vol_avg > 0 else 1.0
                if volume_ratio < min_vol_ratio:
                    return False, f"Volume ratio {volume_ratio:.3f} below min {min_vol_ratio}"
            
            # Data quality check (simplified)
            if features_df is None or len(features_df) < 10:
                return False, "Insufficient data quality"
            
            return True, "Signal validation passed"
            
        except Exception as e:
            self.logger.error(f"Error validating signal: {e}")
            return False, f"Validation error: {e!s}"
    
    def _calculate_signal_strength(self, combined_score: float, 
                                 confidence: float) -> SignalStrength:
        """
        Calculate signal strength based on score and confidence.
        
        Args:
            combined_score: Combined signal score
            confidence: Signal confidence
            
        Returns:
            SignalStrength enum value
        """
        # Use absolute score magnitude for strength determination
        score_magnitude = abs(combined_score)
        
        # Combine score magnitude with confidence
        strength_score = score_magnitude * confidence
        
        if strength_score >= 0.8:
            return SignalStrength.VERY_STRONG
        elif strength_score >= 0.6:
            return SignalStrength.STRONG
        elif strength_score >= 0.4:
            return SignalStrength.MODERATE
        else:
            return SignalStrength.WEAK
    
    def _determine_signal_type(self, combined_score: float) -> SignalType:
        """
        Determine signal type based on combined score.
        Increased thresholds to prevent whipsawing in sideways markets.
        """
        if combined_score >= 0.6:
            return SignalType.STRONG_BUY
        elif combined_score >= 0.3:
            return SignalType.BUY
        elif combined_score <= -0.6:
            return SignalType.STRONG_SELL
        elif combined_score <= -0.3:
            return SignalType.SELL
        else:
            return SignalType.HOLD
    
    def _calculate_position_size(self, confidence: float, 
                               volatility: float | None = None,
                               signal_strength: SignalStrength | None = None) -> float:
        """
        Calculate recommended position size using Kelly Criterion.
        
        Args:
            confidence: Signal confidence (0 to 1)
            volatility: Market volatility (optional)
            signal_strength: SignalStrength enum for strength-based sizing tier
            
        Returns:
            Position size as fraction of portfolio (0 to 1)
        """
        try:
            # Kelly Criterion Parameters
            # f* = (p*b - q) / b
            # p = probability of win (we use confidence as a proxy)
            # b = win/loss ratio (from config)
            # q = probability of loss (1 - p)
            
            p = confidence
            b = self.config['position_sizing'].get('win_loss_ratio', 1.5)
            q = 1.0 - p
            
            # Calculate Raw Kelly Fraction
            if b > 0:
                kelly_f = (p * b - q) / b
            else:
                kelly_f = 0
                
            # Apply Half-Kelly (or other fraction) for conservative management
            kelly_fraction = self.config['position_sizing'].get('kelly_fraction', 0.5)
            position_size = max(0, kelly_f * kelly_fraction)
            
            # Volatility adjustment (Optional but recommended)
            if (self.config['position_sizing'].get('volatility_adjustment') and 
                volatility is not None and volatility > 0):
                # Scale down as volatility increases
                # We use a normalization where 2% volatility (0.02) is "neutral"
                volatility_scalar = 0.02 / volatility
                position_size *= min(1.0, volatility_scalar)
            
            # Signal-strength-based sizing tier
            if signal_strength is not None:
                strength_multipliers = {
                    SignalStrength.WEAK: 0.5,
                    SignalStrength.MODERATE: 0.8,
                    SignalStrength.STRONG: 1.0,
                    SignalStrength.VERY_STRONG: 1.2
                }
                multiplier = strength_multipliers.get(signal_strength, 1.0)
                position_size *= multiplier
            
            # Constraints
            max_size = self.config['position_sizing'].get('max_position_size', 0.1)
            return min(position_size, max_size)
            
        except Exception as e:
            self.logger.error(f"Error calculating position size: {e}")
            return self.config['position_sizing']['base_size']
    
    def _generate_rationale(self, signal_type: SignalType, 
                          technical_score: float,
                          sentiment_score: float,
                          ml_score: float,
                          market_regime: MarketRegime) -> str:
        """
        Generate human-readable rationale for the signal.
        
        Args:
            signal_type: Type of signal generated
            technical_score: Technical analysis score
            sentiment_score: Sentiment analysis score
            ml_score: ML model score
            market_regime: Current market regime
            
        Returns:
            Rationale string
        """
        rationale_parts = []
        
        # Technical rationale
        if abs(technical_score) > 0.3:
            if technical_score > 0:
                rationale_parts.append("Technical indicators show bullish momentum")
            else:
                rationale_parts.append("Technical indicators show bearish momentum")
        
        # Sentiment rationale
        if abs(sentiment_score) > 0.2:
            if sentiment_score > 0:
                rationale_parts.append("Positive market sentiment")
            else:
                rationale_parts.append("Negative market sentiment")
        
        # ML rationale
        if abs(ml_score) > 0.2:
            if ml_score > 0:
                rationale_parts.append("ML model predicts upward movement")
            else:
                rationale_parts.append("ML model predicts downward movement")
        
        # Market regime
        if market_regime != MarketRegime.UNKNOWN:
            regime_descriptions = {
                MarketRegime.TRENDING_UP: "trending market upward",
                MarketRegime.TRENDING_DOWN: "trending market downward",
                MarketRegime.SIDEWAYS: "sideways market",
                MarketRegime.VOLATILE: "high volatility environment"
            }
            rationale_parts.append(f"Market is {regime_descriptions.get(market_regime, 'unknown')}")
        
        if not rationale_parts:
            rationale_parts.append("Mixed signals across all indicators")
        
        return "; ".join(rationale_parts)
    
    def generate_signals(self, symbols: list[str], 
                        timestamp: datetime | None = None) -> list[TradingSignal]:
        """
        Generate trading signals for given symbols.
        """
        if timestamp is None:
            timestamp = datetime.now()
        
        start_time = time.time()
        raw_signals = []
        
        self.logger.info(f"Generating signals for {len(symbols)} symbols")
        
        # 1. Fetch Whale movements first to have them ready for sentiment
        if hasattr(self, 'whale_tracker'):
            self.whale_tracker.fetch_whale_movements(symbols)
            
        # 2. Generate signals in parallel
        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = []
            for symbol in symbols:
                future = executor.submit(self._generate_single_signal, symbol, timestamp)
                futures.append((symbol, future))
            
            for symbol, future in futures:
                try:
                    signal = future.result(timeout=30)
                    if signal:
                        raw_signals.append(signal)
                except Exception as e:
                    self.logger.exception(
                        f"Error generating signal for {symbol} ({type(e).__name__})"
                    )
        
        # 3. Correlation-based filtering (only across actionable directional signals
        # when >= 2 signals compete; never discard HOLD/NEUTRAL state records)
        final_signals = raw_signals
        actionable_types = (
            SignalType.BUY, SignalType.SELL,
            SignalType.STRONG_BUY, SignalType.STRONG_SELL,
        )
        actionable_raw = [s for s in raw_signals if s.signal_type in actionable_types]
        hold_raw = [s for s in raw_signals if s.signal_type not in actionable_types]
        if hasattr(self, 'correlation_manager') and len(actionable_raw) > 1:
            # Calculate correlations for symbols with actionable signals
            price_data = {}
            for s in symbols:
                df = self._load_technical_features(s)
                if df is not None and not df.empty:
                    price_data[s] = df['close']
            
            if price_data:
                self.correlation_manager.calculate_correlations(price_data)
                
                signal_dicts = [asdict(s) for s in actionable_raw]
                filtered_dicts = self.correlation_manager.filter_signals_by_correlation(signal_dicts)
                
                filtered_symbols = {d['symbol'] for d in filtered_dicts}
                filtered_actionable = [s for s in actionable_raw if s.symbol in filtered_symbols]
                final_signals = filtered_actionable + hold_raw
        
        generation_time = time.time() - start_time
        self.performance_stats['generation_time'].append(generation_time)
        
        self.logger.info(f"Generated {len(final_signals)} signals after correlation filtering (from {len(raw_signals)} raw)")
        
        # Track consecutive no-trade cycles
        active_signals = [s for s in final_signals if s.signal_type in (SignalType.BUY, SignalType.SELL, SignalType.STRONG_BUY, SignalType.STRONG_SELL)]
        if not active_signals:
            self.consecutive_no_trade_cycles += 1
            if self.consecutive_no_trade_cycles > 10:
                self.logger.warning(
                    f"Warning: system has had {self.consecutive_no_trade_cycles} consecutive no-trade cycles without generating actionable signals."
                )
        else:
            self.consecutive_no_trade_cycles = 0
            
        # Save signals to storage
        self._save_signals(final_signals, timestamp)

        # Paper trades are executed by the caller (main.py monitor loop or monitoring_api.py)
        # self._execute_paper_trades(active_signals)

        return final_signals
    
    def _generate_signal_v2(
        self,
        symbol: str,
        timestamp: datetime,
        cache_key: str,
        features_df: pd.DataFrame,
        sentiment_score: float,
        ml_score: float,
        technical_score: float,
        regime_val: str,
        signal_timeframe: str,
    ) -> TradingSignal | None:
        """Live signal path: 15-agent CouncilOrchestrator + mandatory gate.

        Fails closed: missing orchestrator, uncalibrated meta-labeler, or gate
        rejection yields a non-actionable HOLD signal, never a BUY/SELL.
        """
        try:
            volatility = self._calculate_volatility(features_df)
            volume_ratio = self._calculate_volume_ratio(features_df)
            expiry_secs = self.TIMEFRAME_EXPIRY_SECONDS.get(signal_timeframe, 3600)
            try:
                expires_at = (datetime.now() + timedelta(seconds=expiry_secs)).isoformat()
            except Exception:
                expires_at = None

            if getattr(self, "council_v2", None) is None:
                reason = getattr(self, "_council_v2_init_error", None) or "council_unavailable"
                self.logger.error(
                    f"Council v2 unavailable for {symbol} — failing closed ({reason})"
                )
                meta = {
                    "market_regime": regime_val,
                    "council_version": "v2",
                    "council_v2": True,
                    "gate_stats": {"total": 0, "passed": 0, "rejected": 0},
                    "agent_confidence": {},
                    "technical_score": technical_score,
                    "sentiment_score": sentiment_score,
                    "ml_score": ml_score,
                    "volatility": volatility,
                    "volume_ratio": volume_ratio,
                    "rejected_reason": f"council_v2_unavailable:{reason}",
                }
                if expires_at:
                    meta["expires_at"] = expires_at
                self._save_council_state(symbol, [], sentiment_score, ml_score, regime_val)
                self._log_rejected_signal(symbol, "HOLD", 0.0, str(meta["rejected_reason"]))
                return TradingSignal(
                    symbol=symbol,
                    signal_type=SignalType.HOLD,
                    signal_strength=SignalStrength.WEAK,
                    confidence=0.0,
                    timestamp=timestamp,
                    timeframe=signal_timeframe,
                    metadata=meta,
                    rationale=f"Fail-closed: council v2 unavailable ({reason})",
                )

            tf_directions = self._compute_tf_directions(
                symbol, signal_timeframe, features_df
            )
            meta_prob, meta_status = self._predict_meta_probability(features_df)

            last_price = float(features_df["close"].iloc[-1]) if "close" in features_df.columns else 0.0
            snapshot = _MarketSnapshot(
                timestamp=datetime.now(timezone.utc),
                atr=self._compute_atr(features_df),
                price=last_price,
            )

            try:
                council = self.council_v2.evaluate(
                    symbol=symbol,
                    timeframe=signal_timeframe,
                    features=features_df,
                    regime=regime_val,
                    sentiment=sentiment_score,
                    market_data=snapshot,
                    tf_directions=tf_directions,
                    meta_prob=meta_prob,
                )
            except Exception as e:
                self.logger.exception(f"Council v2 evaluation failed for {symbol}")
                self._log_rejected_signal(
                    symbol, "HOLD", 0.0, f"council_v2_error:{type(e).__name__}"
                )
                err_meta = {
                    "market_regime": regime_val,
                    "council_version": "v2",
                    "council_v2": True,
                    "gate_stats": {"total": 0, "passed": 0, "rejected": 0},
                    "agent_confidence": {},
                    "meta_attempted": meta_prob is not None,
                    "meta_labeler_status": meta_status,
                    "technical_score": technical_score,
                    "sentiment_score": sentiment_score,
                    "ml_score": ml_score,
                    "volatility": volatility,
                    "volume_ratio": volume_ratio,
                    "rejected_reason": f"council_v2_error:{type(e).__name__}",
                }
                if expires_at:
                    err_meta["expires_at"] = expires_at
                return TradingSignal(
                    symbol=symbol,
                    signal_type=SignalType.HOLD,
                    signal_strength=SignalStrength.WEAK,
                    confidence=0.0,
                    timestamp=timestamp,
                    timeframe=signal_timeframe,
                    metadata=err_meta,
                    rationale="Fail-closed: council v2 evaluation error",
                )

            # Per-agent attribution for the dashboard council state.
            agent_details = dict(getattr(council, "agent_signals", {}) or {})
            agent_confidence: dict[str, dict[str, Any]] = {}
            council_records = []
            for agent_name, detail in agent_details.items():
                direction = str(detail.get("direction", "NEUTRAL"))
                conf = float(detail.get("confidence", 0.0) or 0.0)
                gate_passed = bool(detail.get("gate_passed", False))
                gate_reason = str(detail.get("reason", "") or "")
                agent_confidence[agent_name] = {
                    "signal": direction,
                    "confidence": conf,
                    "gate_passed": gate_passed,
                    "reason": gate_reason,
                }
                council_records.append(
                    SimpleNamespace(
                        agent_name=agent_name,
                        symbol=symbol,
                        signal_type=SimpleNamespace(name=direction),
                        confidence=conf,
                        rationale=gate_reason or ("passed" if gate_passed else ""),
                        metadata={
                            "gate_passed": gate_passed,
                            "reason": gate_reason,
                        },
                    )
                )
            self._save_council_state(
                symbol, council_records, sentiment_score, ml_score, regime_val
            )

            gate_stats = dict(getattr(council, "gate_stats", {}) or {})
            council_meta: dict[str, Any] = {
                "market_regime": regime_val,
                "council_version": "v2",
                "council_v2": True,
                "meta_prob": meta_prob,
                "meta_attempted": meta_prob is not None,
                "meta_labeler_status": meta_status,
                "gate_stats": gate_stats,
                "passed_gate_count": int(getattr(council, "passed_gate_count", 0)),
                "total_agents": int(getattr(council, "total_agents", 0)),
                "rejected_agents": list(getattr(council, "rejected_agents", []) or []),
                "agent_confidence": agent_confidence,
                "mtf_directions": tf_directions,
                "consensus_metrics": {
                    "agreement": float(getattr(council, "agreement_pct", 0.0) or 0.0),
                    "committee_votes": dict(getattr(council, "committee_votes", {}) or {}),
                    "diversity": getattr(council, "diversity", None),
                },
                "technical_score": technical_score,
                "sentiment_score": sentiment_score,
                "ml_score": ml_score,
                "volatility": volatility,
                "volume_ratio": volume_ratio,
            }
            if expires_at:
                council_meta["expires_at"] = expires_at

            council_direction = str(getattr(council, "direction", "NEUTRAL"))
            confidence = float(getattr(council, "confidence", 0.0) or 0.0)
            agreement = float(getattr(council, "agreement_pct", 0.0) or 0.0)
            passed_count = int(getattr(council, "passed_gate_count", 0))

            if council_direction not in ("BUY", "SELL") or confidence <= 0:
                self.logger.debug(
                    f"Council v2 NEUTRAL for {symbol}: gate passed {passed_count}/"
                    f"{council_meta['total_agents']} (meta={meta_status})"
                )
                neutral = TradingSignal(
                    symbol=symbol,
                    signal_type=SignalType.HOLD,
                    signal_strength=SignalStrength.WEAK,
                    confidence=0.0,
                    timestamp=timestamp,
                    timeframe=signal_timeframe,
                    metadata=council_meta,
                    rationale=(
                        f"Council v2 NEUTRAL (gate {passed_count}/"
                        f"{council_meta['total_agents']} passed, meta={meta_status})"
                    ),
                )
                if self.config.get("caching", {}).get("enabled", False):
                    self.computation_cache[cache_key] = _CacheEntry(
                        signal=neutral, cache_timestamp=time.time()
                    )
                return neutral

            signal_type = SignalType.BUY if council_direction == "BUY" else SignalType.SELL
            if confidence > 0.8 and agreement > 0.6:
                signal_type = (
                    SignalType.STRONG_BUY
                    if signal_type == SignalType.BUY
                    else SignalType.STRONG_SELL
                )
            signal_strength = self._calculate_signal_strength(confidence, confidence)

            rationale = (
                f"Council v2 {council_direction} consensus: {passed_count}/"
                f"{council_meta['total_agents']} agents passed integrity gate, "
                f"agreement={agreement:.2f}, confidence={confidence:.2f}"
            )
            signal = TradingSignal(
                symbol=symbol,
                signal_type=signal_type,
                signal_strength=signal_strength,
                confidence=confidence,
                timestamp=timestamp,
                timeframe=signal_timeframe,
                metadata=council_meta,
                rationale=rationale,
            )
            signal.position_size = self._calculate_position_size(
                confidence, volatility, signal_strength
            )
            is_valid, reason = self._validate_signal(signal, features_df)
            self._write_signal_trace(
                symbol, timestamp, ml_score, confidence, sentiment_score,
                confidence, signal_type.value, is_valid, reason,
            )
            if not is_valid:
                self.logger.debug(f"Council v2 signal for {symbol} rejected: {reason}")
                self._log_rejected_signal(
                    symbol, signal.signal_type.value, signal.confidence, reason
                )
                return None
            if self.config.get("caching", {}).get("enabled", False):
                self.computation_cache[cache_key] = _CacheEntry(
                    signal=signal, cache_timestamp=time.time()
                )
            return signal
        except Exception as e:
            self.logger.error(f"Error in council v2 signal generation for {symbol}: {e}")
            self.logger.error(traceback.format_exc())
            return None

    def _generate_single_signal(self, symbol: str, 
                              timestamp: datetime) -> TradingSignal | None:
        """
        Generate a single trading signal using the Council of Experts.
        """
        try:
            # Check cache first
            cache_key = f"{symbol}_{timestamp.strftime('%Y%m%d_%H%M')}"
            if self._is_cache_valid(cache_key):
                return self.computation_cache[cache_key].signal
            
            # Load data sources
            sentiment_data = self._load_sentiment_data(symbol, timestamp)
            signal_timeframe = self.config.get('signal_timeframe', '5m')
            features_df = self._load_technical_features(symbol, signal_timeframe)
            
            # Sentiment off bypass
            if self.config.get('sentiment_off', False):
                sentiment_data = {}
            
            if features_df is None:
                self.logger.warning(f"Insufficient data for {symbol} — no technical features available")
                return None
            
            # 1. Detect market regime (HMM) — pass copy to avoid in-place column mutation
            market_regime = self._detect_market_regime(features_df.copy())
            regime_val = market_regime.value if hasattr(market_regime, 'value') else str(market_regime)
            
            # 2. Calculate Phase 4 scores for metadata
            technical_score, _technical_details = self._calculate_technical_score(features_df)
            if self.config.get('sentiment_off', False):
                sentiment_score = 0.0
            else:
                sentiment_score = self._calculate_sentiment_score(sentiment_data, symbol)
            ml_score = self._calculate_ml_score(features_df)
            
            # Calibrate ML score before passing to agents
            if hasattr(self, 'calibrator'):
                calibrated_confidence = self.calibrator.predict_probability(ml_score)
                self.logger.info(f"Calibrated ML score {ml_score:.4f} to probability {calibrated_confidence:.4f}")
                ml_score = 2.0 * calibrated_confidence - 1.0
            
            # 2b. Hard data-integrity gate (DATA-3/SIG-1): reject stale, gapped
            # or malformed candle data before any agent/council evaluation.
            integrity_ok, integrity_reason, _latest_ts = self._check_candle_integrity(
                features_df, signal_timeframe
            )
            if not integrity_ok:
                self.logger.warning(
                    f"Data integrity gate rejected {symbol} ({signal_timeframe}): {integrity_reason}"
                )
                self._log_rejected_signal(
                    symbol, "HOLD", 0.0, f"data_integrity:{integrity_reason}"
                )
                return None

            # 2c. v1.2.0 ARCH-1: default live path is the 15-agent council
            # behind the mandatory SignalIntegrityGate.
            if self.config.get("council_v2_enabled", True):
                return self._generate_signal_v2(
                    symbol=symbol,
                    timestamp=timestamp,
                    cache_key=cache_key,
                    features_df=features_df,
                    sentiment_score=sentiment_score,
                    ml_score=ml_score,
                    technical_score=technical_score,
                    regime_val=regime_val,
                    signal_timeframe=signal_timeframe,
                )

            # 3. Phase 5: Collect votes from Council of Experts (legacy path)
            agent_signals = []
            for agent in self.agents:
                try:
                    sig = agent.generate_signal(features_df, sentiment_score, regime_val, ml_score=ml_score)
                    agent_signals.append(sig)
                except Exception as e:
                    self.logger.error(f"Agent {agent.name} failed for {symbol}: {e}")
            
            # Save council state for dashboard on every cycle, regardless of consensus outcome
            self._save_council_state(symbol, agent_signals, sentiment_score, ml_score, regime_val)
            
            # 4. Aggregate via ConsensusManager.
            # NOTE: `symbol` must be passed so per-pair strategy boosts
            # (config.json pair_strategy_boosts) can actually apply — the old
            # call omitted it, making all pair boosts dead code.
            consensus_results = self.consensus_manager.aggregate_signals(agent_signals, regime_val, symbol)
            
            consensus_type = consensus_results['consensus']
            confidence = consensus_results['confidence']
            agreement = consensus_results['agreement']
            
            if consensus_type == AgentSignalType.NEUTRAL:
                self.logger.debug(f"Council reached NEUTRAL consensus for {symbol}")
                signal_type = SignalType.HOLD
                signal_strength = SignalStrength.WEAK
                neutral_signal = TradingSignal(
                    symbol=symbol, signal_type=signal_type,
                    signal_strength=signal_strength, confidence=0.0,
                    timestamp=timestamp, timeframe=signal_timeframe,
                    metadata={
                        'market_regime': regime_val,
                        'consensus_metrics': {
                            'agreement': agreement,
                            'votes': {str(k): v for k, v in consensus_results['votes'].items()}
                        },
                        'agent_confidence': {a.agent_name: {'signal': a.signal_type.name, 'confidence': a.confidence} for a in agent_signals},
                    },
                    rationale="Council reached NEUTRAL consensus"
                )
                return neutral_signal

            # Trace agent votes for dashboard diagnostics
            vote_summary = ', '.join(
                f"{a.agent_name}={a.signal_type.name}({a.confidence:.2f})"
                for a in agent_signals
            )
            self.logger.info(f"COT {symbol}: votes=[{vote_summary}] consensus={consensus_type.name} conf={confidence:.2f} agree={agreement:.2f}")
            
            # 5. Determine Final Signal Type & Strength
            signal_type = SignalType.BUY if consensus_type == AgentSignalType.BUY else SignalType.SELL
            
            # Upgrade to STRONG if confidence and agreement are high
            if confidence > 0.8 and agreement > 0.6:
                signal_type = SignalType.STRONG_BUY if signal_type == SignalType.BUY else SignalType.STRONG_SELL
            
            signal_strength = self._calculate_signal_strength(consensus_results['weighted_score'], confidence)
            
            # Calculate additional metrics
            volatility = self._calculate_volatility(features_df)
            volume_ratio = self._calculate_volume_ratio(features_df)
            self._assess_data_quality(features_df, sentiment_data)
            
            # 6. Create signal rationale from consensus
            rationale = " | ".join(consensus_results['rationales'])
            if not rationale:
                rationale = f"Consensus {signal_type.value} from Council of Experts"
            
            # Build per-agent confidence map for dashboard radar
            agent_confidence = {}
            for asig in agent_signals:
                agent_confidence[asig.agent_name] = {
                    'signal': asig.signal_type.name,
                    'confidence': asig.confidence
                }
            
            # Create trading signal
            signal = TradingSignal(
                symbol=symbol,
                signal_type=signal_type,
                signal_strength=signal_strength,
                confidence=confidence,
                timestamp=timestamp,
                timeframe=signal_timeframe,
                metadata={
                    'market_regime': regime_val,
                    'consensus_metrics': {
                        'agreement': agreement,
                        'votes': {str(k): v for k, v in consensus_results['votes'].items()}
                    },
                    'agent_confidence': agent_confidence,
                    'technical_score': technical_score,
                    'sentiment_score': sentiment_score,
                    'ml_score': ml_score,
                    'volatility': volatility,
                    'volume_ratio': volume_ratio
                },
                rationale=rationale
            )
            
            # Add position sizing
            signal.position_size = self._calculate_position_size(confidence, volatility, signal_strength)
            
            # Validate signal
            is_valid, reason = self._validate_signal(signal, features_df)
            
            # Trace signal if enabled
            if self.config.get('trace_signals', False):
                try:
                    trace_file = self.logs_dir / 'signal_trace.log'
                    trace_record = {
                        'timestamp': timestamp.isoformat() if hasattr(timestamp, 'isoformat') else str(timestamp),
                        'symbol': symbol,
                        'ml_score': float(ml_score) if ml_score is not None else 0.0,
                        'calibrated_confidence': float(confidence) if confidence is not None else 0.0,
                        'sentiment_score': float(sentiment_score) if sentiment_score is not None else 0.0,
                        'combined_score': float(consensus_results.get('weighted_score', 0.0)),
                        'consensus_type': str(consensus_type.value) if hasattr(consensus_type, 'value') else str(consensus_type),
                        'is_valid': bool(is_valid),
                        'reason': str(reason) if reason else ""
                    }
                    with open(trace_file, 'a') as f:
                        f.write(json.dumps(trace_record) + '\n')
                except Exception as e:
                    self.logger.error(f"Error writing signal trace: {e}")
            
            if not is_valid:
                self.logger.debug(f"Signal for {symbol} rejected: {reason}")
                self._log_rejected_signal(symbol, signal.signal_type.value, signal.confidence, reason)
                return None
            
            # Cache the result
            if self.config['caching']['enabled']:
                self.computation_cache[cache_key] = _CacheEntry(
                    signal=signal,
                    cache_timestamp=time.time(),
                )

            return signal
            
        except Exception as e:
            self.logger.error(f"Error in Phase 5 signal generation for {symbol}: {e}")
            self.logger.error(traceback.format_exc())
            return None
    
    def _is_cache_valid(self, cache_key: str) -> bool:
        """
        Check if cached result is still valid.

        Args:
            cache_key: Cache key to check

        Returns:
            True if cache is valid, False otherwise
        """
        if cache_key not in self.computation_cache:
            return False

        # Check TTL (time to live)
        cache_entry = self.computation_cache[cache_key]
        if isinstance(cache_entry, _CacheEntry):
            cache_age = time.time() - cache_entry.cache_timestamp
            return cache_age < self.config['caching']['ttl_seconds']

        return False
    
    def _assess_data_quality(self, features_df: pd.DataFrame | None, 
                           sentiment_data: dict[str, float]) -> float:
        """
        Assess quality of input data.
        
        Args:
            features_df: Technical features DataFrame
            sentiment_data: Sentiment data dictionary
            
        Returns:
            Data quality score (0 to 1)
        """
        quality_scores = []
        
        # Technical data quality
        if features_df is not None:
            # Check data completeness
            completeness = 1.0 - (features_df.isnull().sum().sum() / 
                                (features_df.shape[0] * features_df.shape[1]))
            quality_scores.append(completeness)
            
            # Check data recency
            if len(features_df) > 1:
                recency = min(len(features_df) / 100, 1.0)  # Prefer 100+ data points
                quality_scores.append(recency)
        else:
            quality_scores.append(0.0)
        
        # Sentiment data quality
        if sentiment_data:
            # Check sentiment data completeness
            sentiment_completeness = sum(1 for v in sentiment_data.values() 
                                      if v != 0.0) / len(sentiment_data)
            quality_scores.append(sentiment_completeness)
        else:
            quality_scores.append(0.0)
        
        return float(np.mean(quality_scores)) if quality_scores else 0.0
    
    def _calculate_volatility(self, features_df: pd.DataFrame | None) -> float:
        """
        Calculate current market volatility.
        
        Args:
            features_df: Technical features DataFrame
            
        Returns:
            Volatility measure
        """
        if features_df is None or 'close' not in features_df.columns:
            return 0.02  # Default 2% volatility
        
        try:
            prices = features_df['close'].tail(20)
            returns = prices.pct_change().dropna()
            volatility = returns.std()
            return float(volatility)
        except Exception as e:
            self.logger.error(f"Error calculating volatility: {e}")
            return 0.02
    
    def _calculate_volume_ratio(self, features_df: pd.DataFrame | None) -> float:
        """
        Calculate current volume ratio.
        
        Args:
            features_df: Technical features DataFrame
            
        Returns:
            Volume ratio (current vs average)
        """
        if features_df is None or 'volume' not in features_df.columns:
            return 1.0
        
        try:
            volume = features_df['volume'].tail(5).mean()
            avg_volume = features_df['volume'].tail(20).mean()
            
            if avg_volume > 0:
                return float(volume / avg_volume)
            else:
                return 1.0
        except Exception as e:
            self.logger.error(f"Error calculating volume ratio: {e}")
            return 1.0
    
    def _save_signals(self, signals: list[TradingSignal], timestamp: datetime) -> None:
        """
        Save signals to CSV and JSON files.
        
        Args:
            signals: List of trading signals
            timestamp: Signal timestamp
        """
        try:
            # Save to CSV
            csv_path = self.data_dir / "signals.csv"
            signals_data = []
            
            for signal in signals:
                signals_data.append({
                    'timestamp': signal.timestamp,
                    'symbol': signal.symbol,
                    'signal_type': signal.signal_type.value,
                    'signal_strength': signal.signal_strength.value,
                    'confidence': signal.confidence,
                    'position_size': signal.position_size,
                    'market_regime': signal.metadata.get('market_regime', 'UNKNOWN') if signal.metadata else 'UNKNOWN',
                    'technical_score': signal.metadata.get('technical_score', 0.0) if signal.metadata else 0.0,
                    'sentiment_score': signal.metadata.get('sentiment_score', 0.0) if signal.metadata else 0.0,
                    'ml_score': signal.metadata.get('ml_score', 0.0) if signal.metadata else 0.0,
                    'rationale': signal.rationale or ''
                })
            
            if signals_data:
                df = pd.DataFrame(signals_data)
                df.to_csv(csv_path, mode='a', header=not csv_path.exists(), index=False)
            
            # Write to signal_performance table for dashboard consumption
            try:
                from db_layer import get_sync_connection
                db_path = Path(__file__).resolve().parent / 'data' / 'monitoring.db'
                # Previously: skipped with a debug log when the DB file was
                # absent — signals silently never reached the dashboard.
                # Now we ensure the directory + table exist so writes always land.
                db_path.parent.mkdir(parents=True, exist_ok=True)
                conn = get_sync_connection(str(db_path))
                cursor = conn.cursor()
                cursor.execute('''CREATE TABLE IF NOT EXISTS signal_performance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    symbol TEXT,
                    signal_type TEXT,
                    confidence REAL,
                    signal_value REAL,
                    actual_return REAL,
                    executed BOOLEAN DEFAULT FALSE,
                    metadata TEXT)''')
                from datetime import timedelta as _td
                # Purge stale signals older than 24 hours
                stale_cutoff = (datetime.now() - _td(hours=24)).isoformat()
                cursor.execute("DELETE FROM signal_performance WHERE timestamp < ?", (stale_cutoff,))
                TIMEFRAME_EXPIRY = {'5m': 300, '15m': 900, '1h': 3600, '4h': 14400, '1d': 86400}
                for sig in signals:
                    tf = getattr(sig, 'timeframe', '1h') or '1h'
                    expires_in = TIMEFRAME_EXPIRY.get(tf, 3600)
                    expires_at = (datetime.now() + _td(seconds=expires_in)).isoformat()
                    meta = dict(sig.metadata or {})
                    meta['timeframe'] = tf
                    meta['expires_at'] = expires_at
                    cursor.execute('''
                        INSERT INTO signal_performance
                        (signal_type, symbol, signal_value, confidence, actual_return,
                         timestamp, executed, metadata)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        sig.signal_type.value,
                        sig.symbol,
                        float(sig.signal_strength.value) if hasattr(sig.signal_strength, 'value') else 0.0,
                        float(sig.confidence),
                        0.0,
                        timestamp.isoformat(),
                        False,  # executed — BOOLEAN column (PG); sqlite3 adapts bool -> 0/1
                        json.dumps(meta)
                    ))
                conn.commit()
                conn.close()
            except Exception as e:
                # Escalate to warning: silent signal loss hides pipeline breakage.
                self.logger.warning(f"Could not write signal_performance to DB: {e}")
            
            # Save to JSON (latest signals)
            json_path = self.data_dir / "processed" / "latest_signals.json"
            json_path.parent.mkdir(exist_ok=True)
            
            latest_signals = {
                'timestamp': timestamp.isoformat(),
                'generation_time': datetime.now().isoformat(),
                'signal_count': len(signals),
                'signals': [asdict(signal) for signal in signals],
                'statistics': {
                    'signal_distribution': self._get_signal_distribution(signals),
                    'average_confidence': np.mean([s.confidence for s in signals]),
                    'performance_metrics': dict(self.performance_stats)
                }
            }
            
            with open(json_path, 'w') as f:
                json.dump(latest_signals, f, indent=2, default=str)
            
            self.logger.info(f"Signals saved to {csv_path} and {json_path}")
            
        except Exception as e:
            self.logger.error(f"Error saving signals: {e}")

    def _execute_paper_trades(self, signals: list[TradingSignal]) -> None:
        if not signals:
            return
        try:
            from monitoring_system.execution_engine import PaperTradingEngine
            engine = PaperTradingEngine()

            if ccxt is None:
                self.logger.warning("ccxt not available, skipping paper trade execution")
                return

            exchange = ccxt.binance({'options': {'defaultType': 'spot'}})
            symbols_to_fetch = list({s.symbol for s in signals})
            tickers = {}
            try:
                raw = exchange.fetch_tickers([s.replace('USDT', '/USDT') for s in symbols_to_fetch])
                for k, v in raw.items():
                    sym = k.replace('/', '')
                    if 'last' in v and v['last'] is not None:
                        tickers[sym] = float(v['last'])
            except Exception:
                for sym in symbols_to_fetch:
                    try:
                        ticker = exchange.fetch_ticker(sym.replace('USDT', '/USDT'))
                        if ticker and 'last' in ticker and ticker['last'] is not None:
                            tickers[sym] = float(ticker['last'])
                    except Exception:
                        continue

            for sig in signals:
                symbol = sig.symbol
                price = tickers.get(symbol)
                if price is None or price <= 0:
                    self.logger.debug(f"No price for {symbol}, skipping paper trade")
                    self._log_rejected_signal(symbol, sig.signal_type.value, sig.confidence, 'price_unavailable')
                    continue

                if sig.confidence < self.config.get('risk_filters', {}).get('min_confidence', 0.4):
                    self._log_rejected_signal(symbol, sig.signal_type.value, sig.confidence, 'low_confidence')
                    continue

                quantity = sig.position_size or self.config.get('position_sizing', {}).get('base_size', 0.02)
                ok = engine.execute_signal(
                    symbol=symbol,
                    signal_type=sig.signal_type.value,
                    price=price,
                    quantity=quantity,
                    confidence=float(sig.confidence),
                    signal_strength=float(sig.signal_strength.value) if hasattr(sig.signal_strength, 'value') else 0.0,
                )
                if ok:
                    self.logger.info(f"Paper trade executed: {sig.signal_type.value} {symbol} @ {price} (qty={quantity:.4f}, conf={sig.confidence:.2%})")
                    # Update the executed flag in signal_performance
                    try:
                        from db_layer import get_sync_connection
                        db_path = Path(__file__).resolve().parent / 'data' / 'monitoring.db'
                        if db_path.exists():
                            conn = get_sync_connection(str(db_path))
                            conn.execute(
                                "UPDATE signal_performance SET executed = ? WHERE symbol = ? AND timestamp = ?",
                                (True, symbol, sig.timestamp.isoformat())
                            )
                            conn.commit()
                            conn.close()
                    except Exception as e:
                        self.logger.debug(f"Could not update executed flag: {e}")
                else:
                    self.logger.debug(f"Paper trade skipped for {symbol}: {sig.signal_type.value} (engine returned False)")
        except Exception as e:
            self.logger.error(f"Error executing paper trades: {e}")

    def _log_rejected_signal(self, symbol: str, signal_type: str, confidence: float, reason: str):
        """Log a rejected signal to the monitoring database (SQLite or TimescaleDB)."""
        try:
            from db_layer import get_sync_connection
            db_path = Path(__file__).resolve().parent / 'data' / 'monitoring.db'
            if not db_path.exists():
                return
            
            conn = get_sync_connection(str(db_path))
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO rejected_signals 
                (timestamp, symbol, signal_type, confidence, rejection_reason, risk_score, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                datetime.now().isoformat(),
                symbol,
                signal_type,
                confidence,
                reason,
                0.0,
                json.dumps({'source': 'signal_generator'})
            ))
            
            conn.commit()
            conn.close()
            self.logger.info(f"Rejected signal logged for {symbol}: {reason}")
        except Exception as e:
            self.logger.error(f"Error logging rejected signal: {e}")

    def _save_council_state(self, symbol: str, agent_signals: list, sentiment_score: float, ml_score: float, regime_val: str):
        """Persist council-of-experts state to a JSON file for dashboard consumption."""
        try:
            safe_agents = []
            for sig in agent_signals:
                safe_agents.append({
                    'agent_name': getattr(sig, 'agent_name', 'unknown'),
                    'symbol': getattr(sig, 'symbol', symbol),
                    'signal_type': getattr(sig, 'signal_type', None).name if hasattr(getattr(sig, 'signal_type', None), 'name') else str(getattr(sig, 'signal_type', 'unknown')),
                    'confidence': float(getattr(sig, 'confidence', 0.0)),
                    'rationale': str(getattr(sig, 'rationale', '')),
                    'metadata': str(getattr(sig, 'metadata', {}))
                })

            state = {
                'timestamp': datetime.now().isoformat(),
                'symbol': symbol,
                'regime': str(regime_val),
                'sentiment_score': float(sentiment_score),
                'ml_score': float(ml_score),
                'agent_count': len(agent_signals),
                'agent_signals': safe_agents
            }

            data_dir = _HERE / 'data'
            data_dir.mkdir(parents=True, exist_ok=True)
            path = data_dir / 'council_state.json'
            with open(path, 'w') as f:
                json.dump(state, f, indent=2, default=str)
        except Exception as e:
            self.logger.warning(f"Failed to save council state: {e}")

    def _get_signal_distribution(self, signals: list[TradingSignal]) -> dict[str, int]:
        """
        Get distribution of signal types.
        
        Args:
            signals: List of trading signals
            
        Returns:
            Dictionary with signal type counts
        """
        distribution: dict[str, int] = defaultdict(int)
        for signal in signals:
            distribution[signal.signal_type.value] += 1
        return dict(distribution)
    
    def get_signal_history(self, symbol: str | None = None, 
                          limit: int = 100) -> list[TradingSignal]:
        """
        Retrieve signal history with optional filtering.
        
        Args:
            symbol: Specific symbol to filter (optional)
            limit: Maximum number of signals to return
            
        Returns:
            List of historical signals
        """
        signals = list(self.signal_history)
        
        # Filter by symbol if specified
        if symbol:
            signals = [s for s in signals if s.symbol == symbol]
        
        # Return most recent signals
        return signals[-limit:]
    
    def get_performance_metrics(self) -> dict[str, Any]:
        """
        Get performance metrics for signal generation.
        
        Returns:
            Dictionary with performance metrics
        """
        metrics = {}
        
        for metric_name, values in self.performance_stats.items():
            if values:
                metrics[metric_name] = {
                    'mean': np.mean(values),
                    'std': np.std(values),
                    'min': np.min(values),
                    'max': np.max(values),
                    'count': len(values)
                }
        
        return metrics
    
    def update_ml_model(self, training_data: pd.DataFrame, 
                       target_column: str = 'signal_target') -> None:
        """
        Update ML model with new training data.
        
        Args:
            training_data: DataFrame with features and targets
            target_column: Name of target column
        """
        try:
            if target_column not in training_data.columns:
                self.logger.error(f"Target column {target_column} not found")
                return
            
            # Prepare features and target
            X = training_data.drop(columns=[target_column])
            y = training_data[target_column]

            # Drop columns that are entirely NaN (cannot be imputed from themselves)
            all_nan_cols = [c for c in X.columns if X[c].isna().all()]
            if all_nan_cols:
                self.logger.warning(f"Dropping {len(all_nan_cols)} all-NaN columns: {all_nan_cols[:5]}")
                X = X.drop(columns=all_nan_cols)

            # Handle missing values
            X = X.fillna(X.mean())
            
            # Scale features
            X_scaled = self.scaler.fit_transform(X)
            
            # Train model
            self.ml_model = RandomForestClassifier(n_estimators=100, random_state=42)
            self.ml_model.fit(X_scaled, y)
            
            # Calculate training accuracy
            y_pred = self.ml_model.predict(X_scaled)
            accuracy = accuracy_score(y, y_pred)
            
            self.model_trained = True
            self.logger.info(f"ML model updated with accuracy: {accuracy:.3f}")
            
        except Exception as e:
            self.logger.error(f"Error updating ML model: {e}")
    
    def clear_cache(self) -> None:
        """Clear computation cache."""
        with self.lock:
            self.computation_cache.clear()
        self.logger.info("Signal computation cache cleared")
    
    def __del__(self) -> None:
        """Cleanup when object is destroyed."""
        try:
            self.logger.info("Signal Generator shutting down")
        except Exception as e:
            try:
                self.logger.debug(f"Shutdown hook swallowed: {e}")
            except Exception:
                pass


# Example usage and testing
if __name__ == "__main__":
    # Initialize signal generator
    generator = SignalGenerator()
    
    # Example symbols
    symbols = ["SOLUSDT", "XRPUSDT", "SUIUSDT", "DOTUSDT", "ADAUSDT", "XLMUSDT"]
    
    # Generate signals
    signals = generator.generate_signals(symbols)
    
    # Display results
    print(f"\nGenerated {len(signals)} signals:")
    print("=" * 50)
    
    for signal in signals:
        print(f"{signal.symbol}: {signal.signal_type.value} "
              f"(Strength: {signal.signal_strength.name}, "
              f"Confidence: {signal.confidence:.3f})")
        print(f"  Rationale: {signal.rationale}")
        print(f"  Position Size: {signal.position_size:.3f}")
        print()
    
    # Performance metrics
    metrics = generator.get_performance_metrics()
    print("Performance Metrics:")
    print(json.dumps(metrics, indent=2, default=str))