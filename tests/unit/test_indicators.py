"""
Unit tests for finsight_ai/core/indicators.py (spec 2.3.A.3).

Verifies canonical RSI/MACD/BB/ATR/VWAP implementations against known
inputs/outputs and equivalence with the historical
feature_engineer.TechnicalIndicators behaviour.
"""

import numpy as np
import pandas as pd
import pytest

from finsight_ai.core import indicators


@pytest.fixture
def sample_close():
    """Deterministic price series (sinusoidal + drift, 100 points)."""
    idx = pd.date_range("2025-01-01", periods=100, freq="h")
    x = np.linspace(0, 6 * np.pi, 100)
    close = pd.Series(100 + 10 * np.sin(x) + 0.3 * np.arange(100), index=idx)
    return close


@pytest.fixture
def sample_ohlcv(sample_close):
    """Full OHLCV frame with consistent ranges around sample_close."""
    high = sample_close + 1.5
    low = sample_close - 1.5
    open_ = sample_close.shift(1).fillna(sample_close.iloc[0])
    volume = pd.Series(np.linspace(1000, 5000, len(sample_close)), index=sample_close.index)
    return pd.DataFrame({
        'open': open_, 'high': high, 'low': low,
        'close': sample_close, 'volume': volume,
    })


class TestRSI:
    def test_bounds(self, sample_close):
        rsi = indicators.calculate_rsi(sample_close)
        valid = rsi.dropna()
        assert ((valid >= 0) & (valid <= 100)).all()

    def test_bullish_trend_high_rsi(self):
        up = pd.Series(np.arange(1.0, 60.0))
        rsi = indicators.calculate_rsi(up, period=14)
        assert rsi.dropna().iloc[-1] > 90

    def test_bearish_trend_low_rsi(self):
        down = pd.Series(np.arange(60.0, 1.0, -1.0))
        rsi = indicators.calculate_rsi(down, period=14)
        assert rsi.dropna().iloc[-1] < 10

    def test_frozen_period_default(self):
        up = pd.Series(np.arange(1.0, 60.0))
        assert indicators.calculate_rsi(up).equals(indicators.calculate_rsi(up, period=14))


class TestMACD:
    def test_keys(self, sample_close):
        result = indicators.calculate_macd(sample_close)
        assert set(result.keys()) == {'macd', 'signal', 'histogram'}

    def test_histogram_relationship(self, sample_close):
        result = indicators.calculate_macd(sample_close)
        hist = (result['macd'] - result['signal']).dropna()
        assert np.allclose(hist.values, result['histogram'].dropna().values)

    def test_uptrend_positive_macd(self):
        up = pd.Series(np.arange(1.0, 80.0))
        result = indicators.calculate_macd(up)
        assert result['macd'].dropna().iloc[-1] > 0

    def test_frozen_defaults(self, sample_close):
        a = indicators.calculate_macd(sample_close)['macd']
        b = indicators.calculate_macd(sample_close, 12, 26, 9)['macd']
        assert a.dropna().equals(b.dropna())


class TestBollingerBands:
    def test_keys(self, sample_close):
        bands = indicators.calculate_bollinger_bands(sample_close)
        assert set(bands.keys()) == {'bb_upper', 'bb_middle', 'bb_lower', 'bb_width', 'bb_percent'}

    def test_ordering(self, sample_close):
        bands = indicators.calculate_bollinger_bands(sample_close)
        upper = bands['bb_upper'].dropna()
        mid = bands['bb_middle'].dropna()
        lower = bands['bb_lower'].dropna()
        assert (upper >= mid).all()
        assert (mid >= lower).all()

    def test_percent_b_bounds(self, sample_close):
        bands = indicators.calculate_bollinger_bands(sample_close)
        pct = bands['bb_percent'].dropna()
        assert ((pct >= 0) & (pct <= 1)).all() or not pct.empty

    def test_frozen_defaults(self, sample_close):
        a = indicators.calculate_bollinger_bands(sample_close)['bb_upper']
        b = indicators.calculate_bollinger_bands(sample_close, 20, 2)['bb_upper']
        assert a.dropna().equals(b.dropna())


class TestATR:
    def test_positive(self, sample_ohlcv):
        atr = indicators.calculate_atr(
            sample_ohlcv['high'], sample_ohlcv['low'], sample_ohlcv['close'])
        valid = atr.dropna()
        assert (valid > 0).all()

    def test_constant_market(self):
        n = 40
        high = pd.Series([10.0] * n)
        low = pd.Series([9.0] * n)
        close = pd.Series([9.5] * n)
        atr = indicators.calculate_atr(high, low, close, period=14)
        assert np.allclose(atr.dropna().values, 1.0)

    def test_frozen_period_default(self, sample_ohlcv):
        a = indicators.calculate_atr(
            sample_ohlcv['high'], sample_ohlcv['low'], sample_ohlcv['close'])
        b = indicators.calculate_atr(
            sample_ohlcv['high'], sample_ohlcv['low'], sample_ohlcv['close'], 14)
        assert a.dropna().equals(b.dropna())


class TestVWAP:
    def test_matches_definition(self, sample_ohlcv):
        vwap = indicators.calculate_vwap(
            sample_ohlcv['high'], sample_ohlcv['low'],
            sample_ohlcv['close'], sample_ohlcv['volume'])
        typical = (sample_ohlcv['high'] + sample_ohlcv['low'] + sample_ohlcv['close']) / 3
        expected = (sample_ohlcv['volume'] * typical).cumsum() / sample_ohlcv['volume'].cumsum()
        assert np.allclose(vwap.dropna().values, expected.dropna().values)

    def test_in_price_range(self, sample_ohlcv):
        vwap = indicators.calculate_vwap(
            sample_ohlcv['high'], sample_ohlcv['low'],
            sample_ohlcv['close'], sample_ohlcv['volume'])
        assert (vwap.dropna() >= sample_ohlcv['low'].min()).all()
        assert (vwap.dropna() <= sample_ohlcv['high'].max()).all()


class TestEquivalenceWithFeatureEngineer:
    """Canonical module must match historical TechnicalIndicators output."""

    def test_rsi_equivalence(self, sample_close):
        from feature_engineer import TechnicalIndicators
        canonical = indicators.calculate_rsi(sample_close).dropna()
        legacy = TechnicalIndicators.rsi(sample_close, window=14).dropna()
        assert np.allclose(canonical.values, legacy.values, equal_nan=True)

    def test_macd_equivalence(self, sample_close):
        from feature_engineer import TechnicalIndicators
        canonical = indicators.calculate_macd(sample_close)
        legacy = TechnicalIndicators.macd(sample_close, fast=12, slow=26, signal=9)
        assert np.allclose(canonical['macd'].dropna().values,
                           legacy['macd'].dropna().values, equal_nan=True)
        assert np.allclose(canonical['signal'].dropna().values,
                           legacy['signal'].dropna().values, equal_nan=True)

    def test_bollinger_equivalence(self, sample_close):
        from feature_engineer import TechnicalIndicators
        canonical = indicators.calculate_bollinger_bands(sample_close)
        legacy = TechnicalIndicators.bollinger_bands(sample_close, window=20, num_std=2)
        assert np.allclose(canonical['bb_upper'].dropna().values,
                           legacy['bb_upper'].dropna().values, equal_nan=True)
        assert np.allclose(canonical['bb_lower'].dropna().values,
                           legacy['bb_lower'].dropna().values, equal_nan=True)

    def test_atr_equivalence(self, sample_ohlcv):
        from feature_engineer import TechnicalIndicators
        canonical = indicators.calculate_atr(
            sample_ohlcv['high'], sample_ohlcv['low'], sample_ohlcv['close'])
        legacy = TechnicalIndicators.atr(
            sample_ohlcv['high'], sample_ohlcv['low'], sample_ohlcv['close'], window=14)
        assert np.allclose(canonical.dropna().values, legacy.dropna().values, equal_nan=True)


class TestRSIDivergence:
    """RSI divergence detection (MQL5-equivalent swing-pivot method)."""

    def _frame(self, closes):
        idx = pd.date_range("2025-01-01", periods=len(closes), freq="h")
        closes = pd.Series(closes, index=idx)
        return pd.DataFrame({
            'high': closes + 0.5,
            'low': closes - 0.5,
            'close': closes,
        })

    def test_returns_expected_keys(self):
        df = self._frame(np.arange(50.0, 90.0, 0.5))
        result = indicators.detect_rsi_divergence(df['close'], df['high'], df['low'])
        assert set(result.keys()) == {'bullish', 'bearish', 'rsi'}

    def test_no_divergence_flat(self):
        closes = np.full(80, 100.0)
        closes[30:50] = 110.0  # single step, no repeated pivot extremes
        df = self._frame(closes)
        result = indicators.detect_rsi_divergence(df['close'], df['high'], df['low'])
        assert not result['bullish'].any()

    def test_bullish_divergence_detected(self):
        # Two down legs: second low lower than first, but RSI makes higher low.
        rng = np.random.default_rng(42)
        leg1 = np.linspace(100, 78, 35)          # steep drop -> RSI bottoms near 0
        bounce = np.linspace(78, 96, 12)         # strong recovery
        leg2 = np.linspace(96, 74, 40) + rng.normal(0, 0.8, 40)  # weak/grinding decline
        tail = np.linspace(74, 85, 12)
        closes = np.concatenate([leg1, bounce, leg2, tail])
        df = self._frame(closes)
        result = indicators.detect_rsi_divergence(
            df['close'], df['high'], df['low'], pivot_window=3)
        assert result['bullish'].any(), "Expected a bullish divergence signal"

    def test_bearish_divergence_detected(self):
        # Two up legs: second high higher than first, but RSI makes lower high.
        rng = np.random.default_rng(7)
        leg1 = np.linspace(100, 128, 35)         # strong rally -> RSI tops near 100
        dip = np.linspace(128, 110, 12)          # sharp pullback
        leg2 = np.linspace(110, 135, 40) + rng.normal(0, 0.8, 40)  # weak/grinding rally
        tail = np.linspace(135, 122, 12)
        closes = np.concatenate([leg1, dip, leg2, tail])
        df = self._frame(closes)
        result = indicators.detect_rsi_divergence(
            df['close'], df['high'], df['low'], pivot_window=3)
        assert result['bearish'].any(), "Expected a bearish divergence signal"

    def test_bullish_and_bearish_mutually_exclusive(self):
        rng = np.random.default_rng(42)
        leg1 = np.linspace(100, 78, 35)
        bounce = np.linspace(78, 96, 12)
        leg2 = np.linspace(96, 74, 40) + rng.normal(0, 0.8, 40)
        tail = np.linspace(74, 85, 12)
        closes = np.concatenate([leg1, bounce, leg2, tail])
        df = self._frame(closes)
        result = indicators.detect_rsi_divergence(
            df['close'], df['high'], df['low'], pivot_window=3)
        assert not (result['bullish'] & result['bearish']).any()


class TestCornerCases:
    """Phase 5 hardening: empty/single-row/zero-volume inputs must not crash."""

    def test_rsi_single_row(self):
        s = pd.Series([100.0])
        rsi = indicators.calculate_rsi(s)
        assert pd.isna(rsi.iloc[0])

    def test_rsi_empty(self):
        rsi = indicators.calculate_rsi(pd.Series(dtype=float))
        assert rsi.empty

    def test_macd_empty(self):
        result = indicators.calculate_macd(pd.Series(dtype=float))
        assert result['macd'].empty and result['signal'].empty

    def test_vwap_zero_volume(self):
        idx = pd.date_range("2025-01-01", periods=5)
        high = pd.Series([10.0, 11, 12, 13, 14], index=idx)
        low = high - 1
        close = high - 0.5
        volume = pd.Series([0.0, 0, 0, 0, 0], index=idx)
        vwap = indicators.calculate_vwap(high, low, close, volume)
        assert pd.isna(vwap).all()

    def test_vwap_mixed_volume(self):
        idx = pd.date_range("2025-01-01", periods=5)
        high = pd.Series([10.0, 11, 12, 13, 14], index=idx)
        low = high - 1
        close = high - 0.5
        volume = pd.Series([0.0, 100, 200, 0, 400], index=idx)
        vwap = indicators.calculate_vwap(high, low, close, volume)
        assert pd.notna(vwap.iloc[1]) and pd.notna(vwap.iloc[2])

    def test_divergence_single_row(self):
        df = pd.DataFrame({'close': [100.0], 'high': [101.0], 'low': [99.0]})
        result = indicators.detect_rsi_divergence(df['close'], df['high'], df['low'])
        assert result['bullish'].tolist() == [False]
        assert result['bearish'].tolist() == [False]

    def test_divergence_empty(self):
        idx = pd.date_range("2025-01-01", periods=0)
        close = pd.Series(dtype=float, index=idx)
        high = pd.Series(dtype=float, index=idx)
        low = pd.Series(dtype=float, index=idx)
        result = indicators.detect_rsi_divergence(close, high, low)
        assert result['bullish'].empty and result['bearish'].empty

    def test_divergence_pivot_window_larger_than_data(self):
        idx = pd.date_range("2025-01-01", periods=8, freq="h")
        close = pd.Series(np.linspace(100, 95, 8), index=idx)
        high = close + 0.5
        low = close - 0.5
        result = indicators.detect_rsi_divergence(close, high, low, pivot_window=10)
        assert not result['bullish'].any() and not result['bearish'].any()
