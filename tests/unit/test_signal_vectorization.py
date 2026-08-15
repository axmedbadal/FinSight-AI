"""
Unit tests for vectorized technical scoring in signal_generator (Phase 3.3).

Verifies that _calculate_technical_score_vectorized produces the same last-bar
score as the scalar _calculate_technical_score, and returns sane series output.
"""

import numpy as np
import pandas as pd
import pytest


@pytest.fixture
def features_df():
    """A feature frame with the columns signal_generator consumes."""
    rng = np.random.default_rng(11)
    idx = pd.date_range("2025-01-01", periods=120, freq="h")
    close = 100 + np.cumsum(rng.normal(0, 1.2, len(idx)))
    close = pd.Series(close, index=idx)
    df = pd.DataFrame({'close': close}, index=idx)
    df['rsi'] = 50 + 40 * np.sin(np.linspace(0, 8, len(idx))) + rng.normal(0, 3, len(idx))
    df['macd'] = np.cumsum(rng.normal(0, 0.3, len(idx)))
    df['macd_signal'] = df['macd'].rolling(9).mean()
    df['ma_20'] = close.rolling(20).mean()
    df['ma_50'] = close.rolling(50).mean()
    df['bb_upper'] = close.rolling(20).mean() + 2 * close.rolling(20).std()
    df['bb_lower'] = close.rolling(20).mean() - 2 * close.rolling(20).std()
    df['volume'] = rng.integers(500, 5000, len(idx)).astype(float)
    df['volume_sma'] = df['volume'].rolling(20).mean()
    return df


class TestVectorizedTechnicalScore:
    def test_returns_series_indexed_like_input(self, features_df):
        from signal_generator import SignalGenerator
        gen = SignalGenerator.__new__(SignalGenerator)
        result = gen._calculate_technical_score_vectorized(features_df)
        assert isinstance(result, pd.Series)
        assert len(result) == len(features_df)

    def test_bounds(self, features_df):
        from signal_generator import SignalGenerator
        gen = SignalGenerator.__new__(SignalGenerator)
        result = gen._calculate_technical_score_vectorized(features_df)
        valid = result.dropna()
        assert ((valid >= -1) & (valid <= 1)).all()

    def test_matches_scalar_last_bar(self, features_df):
        from signal_generator import SignalGenerator
        gen = SignalGenerator.__new__(SignalGenerator)
        scalar_score, _ = gen._calculate_technical_score(features_df)
        vector_series = gen._calculate_technical_score_vectorized(features_df)
        last = vector_series.iloc[-1]
        assert last == pytest.approx(scalar_score, abs=1e-6)

    def test_empty_frame(self):
        from signal_generator import SignalGenerator
        gen = SignalGenerator.__new__(SignalGenerator)
        result = gen._calculate_technical_score_vectorized(pd.DataFrame())
        assert result.empty
