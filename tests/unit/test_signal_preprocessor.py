"""Tests for signal_preprocessor.py — Signal pre-processing layer."""

import numpy as np
import pandas as pd
import pytest

from signal_preprocessor import SignalPreprocessor, QualityReport


@pytest.fixture
def sample_ohlcv():
    dates = pd.date_range("2026-01-01", periods=100, freq="15min")
    return pd.DataFrame({
        "timestamp": dates,
        "open": np.random.uniform(100, 110, 100),
        "high": np.random.uniform(105, 115, 100),
        "low": np.random.uniform(95, 105, 100),
        "close": np.random.uniform(100, 110, 100),
        "volume": np.random.uniform(1000, 5000, 100),
    })


@pytest.fixture
def sp():
    return SignalPreprocessor(min_rows=20)


class TestQualityCheck:
    def test_passes_valid_data(self, sp, sample_ohlcv):
        qr = sp._check_quality(sample_ohlcv)
        assert qr.passed is True

    def test_fails_empty_data(self, sp):
        qr = sp._check_quality(pd.DataFrame())
        assert qr.passed is False

    def test_fails_too_few_rows(self, sp):
        df = pd.DataFrame({"open": [100], "high": [101], "low": [99], "close": [100.5], "volume": [1000]})
        qr = sp._check_quality(df)
        assert qr.passed is False

    def test_fails_negative_prices(self, sp):
        df = pd.DataFrame({
            "open": [-100], "high": [-99], "low": [-101], "close": [-100.5], "volume": [1000],
        })
        qr = sp._check_quality(df)
        assert qr.passed is False

    def test_missing_data_detected(self, sp, sample_ohlcv):
        df = sample_ohlcv.copy()
        df.loc[0:4, "close"] = np.nan
        qr = sp._check_quality(df)
        assert qr.missing_pct > 0


class TestPreprocessing:
    def test_clean_data_sets_index(self, sp, sample_ohlcv):
        df = sp._clean_data(sample_ohlcv)
        assert df.index.name == "timestamp"

    def test_technical_features_added(self, sp, sample_ohlcv):
        df = sp._clean_data(sample_ohlcv)
        result = sp._compute_technical_features(df)
        assert "rsi" in result.columns
        assert "macd" in result.columns
        assert "bb_upper" in result.columns
        assert "atr" in result.columns
        assert "volume_ratio" in result.columns
        assert "returns_1" in result.columns

    def test_crypto_features_added(self, sp, sample_ohlcv):
        df = sp._clean_data(sample_ohlcv)
        df = sp._compute_technical_features(df)
        result = sp._compute_crypto_features(df)
        assert "vwap" in result.columns
        assert "funding_proxy" in result.columns
        assert "microstructure_inefficiency" in result.columns
        assert "dollar_volume" in result.columns

    def test_full_preprocess_returns_result(self, sp, sample_ohlcv):
        result = sp.preprocess(sample_ohlcv, "SOLUSDT", "15m")
        assert result.symbol == "SOLUSDT"
        assert result.timeframe == "15m"
        assert result.passed_quality is True
        assert result.n_features > 10

    def test_preprocess_with_onchain(self, sp, sample_ohlcv):
        result = sp.preprocess(sample_ohlcv, "SOLUSDT", "15m", whale_flow=50000.0, liquidation_heat=0.3)
        assert result.enriched is True
        assert "whale_flow" in result.features.columns
        assert "liquidation_heat" in result.features.columns

    def test_preprocess_fails_bad_data(self, sp):
        bad_df = pd.DataFrame({"open": [-1], "high": [0], "low": [-2], "close": [-1.5], "volume": [0]})
        result = sp.preprocess(bad_df, "SOLUSDT", "15m")
        assert result.passed_quality is False
        assert result.quality_score == 0.0


class TestTFDirections:
    def test_compute_tf_directions_returns_dict(self, sp):
        dates = pd.date_range("2026-01-01", periods=50, freq="1h")
        base = pd.DataFrame({
            "timestamp": dates, "open": 100, "high": 101, "low": 99, "close": 100, "volume": 1000,
        })
        df_clean = sp._clean_data(base)
        df_feat = sp._compute_technical_features(df_clean)
        features_by_tf = {"1h": df_feat, "4h": df_feat, "1d": df_feat}
        directions = sp.compute_tf_directions("SOLUSDT", "15m", features_by_tf)
        assert isinstance(directions, dict)

    def test_compute_tf_directions_no_rules(self, sp):
        directions = sp.compute_tf_directions("SOLUSDT", "1d", {})
        assert directions == {}


class TestAvgVolume:
    def test_compute_avg_volume(self, sp, sample_ohlcv):
        df = sp._clean_data(sample_ohlcv)
        avg = sp.compute_avg_volume(df, lookback=20)
        assert avg is not None
        assert avg > 0

    def test_compute_avg_volume_too_few_rows(self, sp):
        small_df = pd.DataFrame({"volume": [100, 200]})
        avg = sp.compute_avg_volume(small_df, lookback=50)
        assert avg is None


class TestIntegration:
    def test_mtf_context_added(self, sp, sample_ohlcv):
        df = sp._clean_data(sample_ohlcv)
        df = sp._compute_technical_features(df)
        result = sp._compute_mtf_context(df, "15m")
        assert "trend_direction" in result.columns
        assert "trend_strength" in result.columns
        assert "rsi_overbought" in result.columns

    def test_volatility_regime_computed(self, sp, sample_ohlcv):
        df = sp._clean_data(sample_ohlcv)
        df = sp._compute_technical_features(df)
        result = sp._compute_crypto_features(df)
        assert "volatility_regime" in result.columns

    def test_quality_score_reflects_missing(self, sp, sample_ohlcv):
        df = sample_ohlcv.copy()
        df.loc[0:9, "close"] = np.nan
        result = sp.preprocess(df, "SOLUSDT", "15m")
        assert result.quality_score < 1.0
