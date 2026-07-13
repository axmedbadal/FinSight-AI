"""
Signal pre-processor for FinSight AI v5.1 crypto-only pipeline.

Optimizes feature engineering for the 6-pair x 5-timeframe universe.
Enriches raw OHLCV with crypto-specific features (funding proxy,
whale flow, liquidation heat, microstructure) and validates data
quality before agent consumption.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

CRYPTO_FRESHNESS = {
    "5m": 120,
    "15m": 300,
    "1h": 1800,
    "4h": 7200,
    "1d": 86400,
}


@dataclass
class PreprocessorResult:
    symbol: str
    timeframe: str
    features: pd.DataFrame
    n_features: int
    quality_score: float
    passed_quality: bool
    enriched: bool
    generated_at: str = ""


@dataclass
class QualityReport:
    passed: bool
    missing_pct: float
    zero_volume: bool
    negative_prices: bool
    price_jumps: bool
    n_rows: int
    n_cols: int


class SignalPreprocessor:
    """
    Optimized pre-processing for the 6-pair x 5-timeframe crypto pipeline.
    Consumes raw OHLCV, computes indicators, enriches with on-chain data,
    and validates quality before passing to agents.
    """

    def __init__(
        self,
        atr_period: int = 14,
        volume_lookback: int = 20,
        whale_weight: float = 0.10,
        min_rows: int = 30,
    ):
        self.atr_period = atr_period
        self.volume_lookback = volume_lookback
        self.whale_weight = whale_weight
        self.min_rows = min_rows

    def preprocess(
        self,
        df: pd.DataFrame,
        symbol: str,
        timeframe: str,
        whale_flow: Optional[float] = None,
        liquidation_heat: Optional[float] = None,
    ) -> PreprocessorResult:
        """
        Full preprocessing pipeline for a single symbol/timeframe.
        """
        qr = self._check_quality(df)
        if not qr.passed:
            logger.warning("Quality check failed for %s %s: missing=%.1f%% rows=%d",
                           symbol, timeframe, qr.missing_pct, qr.n_rows)

        df = self._clean_data(df)
        df = self._compute_technical_features(df)
        df = self._compute_crypto_features(df)
        df = self._compute_mtf_context(df, timeframe)

        if whale_flow is not None or liquidation_heat is not None:
            df = self._enrich_onchain(df, whale_flow, liquidation_heat)

        n_features = len([c for c in df.columns if c not in ("timestamp", "open", "high", "low", "close", "volume")])

        return PreprocessorResult(
            symbol=symbol,
            timeframe=timeframe,
            features=df,
            n_features=n_features,
            quality_score=1.0 - qr.missing_pct / 100.0 if qr.passed else 0.0,
            passed_quality=qr.passed,
            enriched=whale_flow is not None or liquidation_heat is not None,
            generated_at=datetime.now(timezone.utc).isoformat(),
        )

    def _check_quality(self, df: pd.DataFrame) -> QualityReport:
        if df is None or df.empty:
            return QualityReport(False, 100.0, True, True, True, 0, 0)

        missing = df[["open", "high", "low", "close", "volume"]].isnull().sum().sum()
        total = len(df) * 5
        missing_pct = (missing / total) * 100 if total else 100

        has_zero_vol = (df["volume"] == 0).any() if "volume" in df else False
        has_neg_price = ((df[["open", "high", "low", "close"]] <= 0).any().any())
        has_jumps = False
        if "close" in df and len(df) > 1:
            pct_chg = df["close"].pct_change().abs()
            has_jumps = (pct_chg > 0.5).any()

        passed = (
            len(df) >= self.min_rows
            and missing_pct < 10
            and not has_neg_price
        )

        return QualityReport(passed, missing_pct, has_zero_vol, has_neg_price, has_jumps, len(df), len(df.columns))

    def _clean_data(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        if "timestamp" in df.columns:
            df["timestamp"] = pd.to_datetime(df["timestamp"])
            df = df.set_index("timestamp") if df.index.name != "timestamp" else df

        for col in ["open", "high", "low", "close", "volume"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")

        df = df.sort_index()
        return df

    def _compute_technical_features(self, df: pd.DataFrame) -> pd.DataFrame:
        from feature_engineer import TechnicalIndicators

        close = df["close"]
        high = df["high"]
        low = df["low"]
        volume = df["volume"]

        rsi = TechnicalIndicators.rsi(close, 14)
        macd_data = TechnicalIndicators.macd(close)
        bb = TechnicalIndicators.bollinger_bands(close)
        atr = TechnicalIndicators.atr(high, low, close, self.atr_period)
        vol_ind = TechnicalIndicators.volume_indicators(volume, close, self.volume_lookback)

        df["rsi"] = rsi
        df["macd"] = macd_data["macd"]
        df["macd_signal"] = macd_data["signal"]
        df["macd_histogram"] = macd_data["histogram"]
        df["bb_upper"] = bb["bb_upper"]
        df["bb_middle"] = bb["bb_middle"]
        df["bb_lower"] = bb["bb_lower"]
        df["bb_percent"] = bb["bb_percent"]
        df["bb_width"] = bb["bb_width"]
        df["atr"] = atr
        df["vpt"] = vol_ind["vpt"]
        df["obv"] = vol_ind["obv"]
        df["volume_sma"] = vol_ind["volume_sma"]
        df["volume_ratio"] = vol_ind["volume_ratio"]

        for w in [5, 10, 20, 50]:
            df[f"sma_{w}"] = close.rolling(w).mean()
            df[f"ema_{w}"] = close.ewm(span=w).mean()

        df["returns_1"] = close.pct_change(1)
        df["returns_5"] = close.pct_change(5)
        df["returns_20"] = close.pct_change(20)
        df["log_return"] = np.log(close / close.shift(1))
        df["volatility_10"] = df["returns_1"].rolling(10).std()
        df["volatility_20"] = df["returns_1"].rolling(20).std()
        df["high_low_pct"] = (high - low) / close * 100
        df["high_close_pct"] = (high - close.shift(1)) / close.shift(1) * 100
        df["low_close_pct"] = (low - close.shift(1)) / close.shift(1) * 100

        return df

    def _compute_crypto_features(self, df: pd.DataFrame) -> pd.DataFrame:
        if "volume_ratio" not in df.columns or "returns_1" not in df.columns:
            return df

        df["volume_momentum"] = df["volume"].pct_change(5)
        df["dollar_volume"] = df["close"] * df["volume"]
        df["vwap"] = (df["volume"] * (df["high"] + df["low"] + df["close"]) / 3).cumsum() / df["volume"].cumsum()

        df["price_deviation"] = (df["close"] - df["vwap"]) / df["vwap"] * 100
        df["funding_proxy"] = df["price_deviation"].rolling(3).mean()

        df["microstructure_inefficiency"] = abs(df["high"] - df["low"]) / (df["close"] + 1e-10)
        df["intraday_volatility"] = (df["high"] - df["low"]) / df["open"] * 100

        if "atr" in df.columns:
            df["atr_pct"] = df["atr"] / df["close"] * 100
            df["volatility_regime"] = pd.cut(
                df["atr_pct"],
                bins=[0, 0.5, 1.5, 3.0, 100],
                labels=["LOW", "NORMAL", "HIGH", "EXTREME"],
            )

        return df

    def _compute_mtf_context(self, df: pd.DataFrame, timeframe: str) -> pd.DataFrame:
        if "rsi" in df.columns:
            df["rsi_overbought"] = (df["rsi"] > 70).astype(int)
            df["rsi_oversold"] = (df["rsi"] < 30).astype(int)

        if all(c in df.columns for c in ("sma_20", "sma_50")):
            df["trend_direction"] = np.where(
                df["sma_20"] > df["sma_50"], 1,
                np.where(df["sma_20"] < df["sma_50"], -1, 0),
            )
            df["trend_strength"] = abs((df["sma_20"] - df["sma_50"]) / df["sma_50"]) * 100

        if all(c in df.columns for c in ("bb_upper", "bb_lower", "close")):
            df["bb_squeeze"] = ((df["bb_upper"] - df["bb_lower"]) / df["bb_middle"]).rolling(20).min() > 0

        return df

    def _enrich_onchain(
        self,
        df: pd.DataFrame,
        whale_flow: Optional[float] = None,
        liquidation_heat: Optional[float] = None,
    ) -> pd.DataFrame:
        if whale_flow is not None:
            df["whale_flow"] = whale_flow
            df["whale_sentiment"] = 1 if whale_flow > 0 else (-1 if whale_flow < 0 else 0)

        if liquidation_heat is not None:
            df["liquidation_heat"] = liquidation_heat

        return df

    def compute_tf_directions(
        self,
        symbol: str,
        timeframe: str,
        features_by_tf: Dict[str, pd.DataFrame],
    ) -> Dict[str, int]:
        """
        Compute MTF direction agreement for a given symbol/timeframe.
        Returns dict of {higher_tf: direction} where direction is 1 (bull), -1 (bear), 0 (neutral).
        """
        from signal_integrity_gate import MTF_RULES

        rules = MTF_RULES.get(timeframe, {"confirm_tfs": [], "min_agreement": 0})
        directions = {}

        for confirm_tf in rules["confirm_tfs"]:
            tf_df = features_by_tf.get(confirm_tf)
            if tf_df is None or tf_df.empty:
                directions[confirm_tf] = 0
                continue

            last_row = tf_df.iloc[-1]
            if "trend_direction" in last_row.index:
                directions[confirm_tf] = int(last_row["trend_direction"])
            elif all(c in last_row.index for c in ("sma_20", "sma_50")):
                directions[confirm_tf] = 1 if last_row["sma_20"] > last_row["sma_50"] else -1
            else:
                directions[confirm_tf] = 0

        return directions

    def compute_avg_volume(self, df: pd.DataFrame, lookback: int = 50) -> Optional[float]:
        if "volume" not in df.columns or len(df) < lookback:
            return None
        return float(df["volume"].tail(lookback).mean())
