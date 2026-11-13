"""
Canonical technical indicator functions (spec 2.3.A).

Single source of truth for RSI, MACD, Bollinger Bands, ATR and VWAP.
All consuming modules MUST import from here to prevent parameter drift
(e.g. RSI(14) vs RSI(12)) between the signal generator, council agents,
and feature engineering.

Frozen parameters (do not change without a spec update):
    calculate_rsi            -> period=14
    calculate_macd           -> fast=12, slow=26, signal=9
    calculate_bollinger_bands-> period=20, std_dev=2
    calculate_atr            -> period=14
    calculate_vwap           -> windowed VWAP over provided volume

All functions are pandas Series in / pandas Series out, mirroring the
behaviour that previously lived in `feature_engineer.TechnicalIndicators`
so refactoring is behaviour-preserving.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# Frozen parameter constants (spec 2.3.A.2)
RSI_PERIOD = 14
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9
BB_PERIOD = 20
BB_STD_DEV = 2.0
ATR_PERIOD = 14


def calculate_rsi(close: pd.Series, period: int = RSI_PERIOD) -> pd.Series:
    """Relative Strength Index (SMA-based / Cutler's method)."""
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    # Guard: when loss == 0 (all-gain window) RS -> inf; treat as RSI 100.
    # When the window is completely flat (gain == loss == 0), RSI is neutral 50.
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    rsi = rsi.mask((loss == 0) & (gain > 0), 100.0)
    rsi = rsi.mask((loss == 0) & (gain == 0), 50.0)
    return rsi


def calculate_macd(
    close: pd.Series,
    fast: int = MACD_FAST,
    slow: int = MACD_SLOW,
    signal: int = MACD_SIGNAL,
) -> dict[str, pd.Series]:
    """Moving Average Convergence Divergence.

    Returns keys: ``macd``, ``signal``, ``histogram``.
    """
    ema_fast = close.ewm(span=fast).mean()
    ema_slow = close.ewm(span=slow).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal).mean()
    histogram = macd_line - signal_line
    return {
        'macd': macd_line,
        'signal': signal_line,
        'histogram': histogram,
    }


def calculate_bollinger_bands(
    close: pd.Series,
    period: int = BB_PERIOD,
    std_dev: float = BB_STD_DEV,
) -> dict[str, pd.Series]:
    """Bollinger Bands.

    Returns keys: ``bb_upper``, ``bb_middle``, ``bb_lower``, ``bb_width``,
    ``bb_percent``.
    """
    sma = close.rolling(window=period).mean()
    std = close.rolling(window=period).std()
    upper_band = sma + (std * std_dev)
    lower_band = sma - (std * std_dev)
    # Guard divisions: bands collapse to zero-width whenever the rolling std
    # is 0 (flat prices) or NaN during the warm-up window. Without the guard
    # both bandwidth and %B produce inf/NaN that later poison agent inputs.
    band_range = (upper_band - lower_band).replace(0, np.nan)
    sma_safe = sma.replace(0, np.nan)
    bandwidth = (upper_band - lower_band) / sma_safe
    percent_b = (close - lower_band) / band_range
    return {
        'bb_upper': upper_band,
        'bb_middle': sma,
        'bb_lower': lower_band,
        'bb_width': bandwidth,
        'bb_percent': percent_b,
    }


def calculate_atr(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = ATR_PERIOD,
) -> pd.Series:
    """Average True Range (Simple Moving Average of True Range)."""
    high_low = high - low
    high_close = np.abs(high - close.shift())
    low_close = np.abs(low - close.shift())
    true_range = np.maximum(high_low, np.maximum(high_close, low_close))
    atr = true_range.rolling(window=period).mean()
    return atr


def calculate_vwap(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    volume: pd.Series,
) -> pd.Series:
    """Volume-Weighted Average Price (cumulative).

    vwap = sum(volume * typical_price) / sum(volume) where
    typical_price = (high + low + close) / 3.
    """
    typical_price = (high + low + close) / 3.0
    vwap = (volume * typical_price).cumsum() / volume.cumsum()
    return vwap


def detect_rsi_divergence(
    close: pd.Series,
    high: pd.Series,
    low: pd.Series,
    rsi_period: int = RSI_PERIOD,
    pivot_window: int = 5,
    rsi_threshold: float = 30.0,
) -> dict[str, pd.Series]:
    """Detect RSI price divergence (MQL5-equivalent swing-pivot method).

    Finds alternating swing highs/lows on the price series (a bar is a pivot
    only if its high/low is extreme relative to ``pivot_window`` bars on
    each side), then compares price swing direction against the RSI value
    at the same bar:

    * **Bullish divergence**: price makes a lower low while RSI makes a
      higher low -> weakening downside momentum, potential reversal up.
    * **Bearish divergence**: price makes a higher high while RSI makes a
      lower high -> weakening upside momentum, potential reversal down.

    Returns a dict with boolean Series:
        ``bullish``  : True where a completed bullish divergence exists
        ``bearish``  : True where a completed bearish divergence exists
        ``rsi``      : the underlying RSI series (for inspection/plotting)

    Values are forward-filled from the completing pivot onward so downstream
    consumers can simply read ``series.iloc[-1]``.
    """
    rsi_series = calculate_rsi(close, period=rsi_period)

    n = len(close)
    if n < 2 * pivot_window + 1:
        # Too short to find a valid pivot — return all-false signals.
        return {
            'bullish': pd.Series(False, index=close.index),
            'bearish': pd.Series(False, index=close.index),
            'rsi': rsi_series,
        }

    swing_high_idx: list[int] = []
    swing_low_idx: list[int] = []
    high_arr = high.to_numpy()
    low_arr = low.to_numpy()

    for i in range(pivot_window, n - pivot_window):
        window_highs = high_arr[i - pivot_window : i + pivot_window + 1]
        if high_arr[i] == window_highs.max() and not pd.isna(high_arr[i]):
            swing_high_idx.append(i)
        window_lows = low_arr[i - pivot_window : i + pivot_window + 1]
        if low_arr[i] == window_lows.min() and not pd.isna(low_arr[i]):
            swing_low_idx.append(i)

    def _swing_rsi(pivots: list[int]) -> list[tuple[int, float]]:
        out: list[tuple[int, float]] = []
        for idx in pivots:
            val = rsi_series.iloc[idx]
            if pd.notna(val):
                out.append((idx, float(val)))
        return out

    bullish = pd.Series(False, index=close.index)
    bearish = pd.Series(False, index=close.index)

    # Bullish divergence on swing lows
    rsi_swings = _swing_rsi(swing_low_idx)
    for (idx_a, rsi_a), (idx_b, rsi_b) in zip(rsi_swings, rsi_swings[1:]):
        price_a = low_arr[idx_a]
        price_b = low_arr[idx_b]
        if price_a > price_b and rsi_a < rsi_b and rsi_b < rsi_threshold:
            bullish.iloc[idx_b] = True

    # Bearish divergence on swing highs
    rsi_swings_h = _swing_rsi(swing_high_idx)
    for (idx_a, rsi_a), (idx_b, rsi_b) in zip(rsi_swings_h, rsi_swings_h[1:]):
        price_a = high_arr[idx_a]
        price_b = high_arr[idx_b]
        if price_a < price_b and rsi_a > rsi_b and rsi_b > (100 - rsi_threshold):
            bearish.iloc[idx_b] = True

    return {
        'bullish': bullish.astype(bool),
        'bearish': bearish.astype(bool),
        'rsi': rsi_series,
    }


# Backwards-compatible aliases matching feature_engineer.TechnicalIndicators
rsi = calculate_rsi
macd = calculate_macd
bollinger_bands = calculate_bollinger_bands
atr = calculate_atr
vwap = calculate_vwap
rsi_divergence = detect_rsi_divergence
