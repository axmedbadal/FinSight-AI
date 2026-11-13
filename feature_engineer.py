"""
Feature Engineer for Technical Analysis and Financial Data Processing

This module provides comprehensive feature engineering capabilities for financial data,
including technical indicators, feature preparation, and multi-timeframe analysis.

Author: FinSight AI Team
Date: 2025-11-06
"""

import logging
import warnings
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from finsight_ai.core import indicators as _canonical_indicators

# Suppress warnings for cleaner output
warnings.filterwarnings('ignore')

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class TechnicalIndicators:
    """Calculate various technical indicators for financial data.
    
    Thin compatibility wrapper around ``finsight_ai.core.indicators``
    (the canonical implementation per spec 2.3.A). Kept so existing callers
    (backtester, signal_preprocessor, trading_orchestrator) continue to work.
    """
    
    @staticmethod
    def rsi(prices: pd.Series, window: int = 14) -> pd.Series:
        """Calculate Relative Strength Index (RSI)."""
        return _canonical_indicators.calculate_rsi(prices, period=window)
    
    @staticmethod
    def macd(prices: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> dict[str, pd.Series]:
        """Calculate Moving Average Convergence Divergence (MACD)."""
        return _canonical_indicators.calculate_macd(prices, fast=fast, slow=slow, signal=signal)
    
    @staticmethod
    def bollinger_bands(prices: pd.Series, window: int = 20, num_std: float = 2) -> dict[str, pd.Series]:
        """Calculate Bollinger Bands."""
        return _canonical_indicators.calculate_bollinger_bands(prices, period=window, std_dev=num_std)
    
    @staticmethod
    def moving_averages(prices: pd.Series, windows: list[int] | None = None) -> dict[str, pd.Series]:
        """Calculate various moving averages."""
        if windows is None:
            windows = [5, 10, 20, 50, 200]
        mas = {}
        for window in windows:
            mas[f'sma_{window}'] = prices.rolling(window=window).mean()
            mas[f'ema_{window}'] = prices.ewm(span=window).mean()
        return mas
    
    @staticmethod
    def stochastic(high: pd.Series, low: pd.Series, close: pd.Series, 
                   k_window: int = 14, d_window: int = 3) -> dict[str, pd.Series]:
        """Calculate Stochastic Oscillator."""
        lowest_low = low.rolling(window=k_window).min()
        highest_high = high.rolling(window=k_window).max()
        k_percent = 100 * ((close - lowest_low) / (highest_high - lowest_low))
        d_percent = k_percent.rolling(window=d_window).mean()
        return {
            'stoch_k': k_percent,
            'stoch_d': d_percent
        }
    
    @staticmethod
    def williams_r(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 14) -> pd.Series:
        """Calculate Williams %R."""
        highest_high = high.rolling(window=window).max()
        lowest_low = low.rolling(window=window).min()
        wr = -100 * ((highest_high - close) / (highest_high - lowest_low))
        return wr
    
    @staticmethod
    def cci(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 20) -> pd.Series:
        """Calculate Commodity Channel Index (CCI).

        Uses ``raw=True`` in the rolling mean-deviation apply (Phase 3.4):
        the cProfile hotspot was the per-window pandas Series boxing with
        ``raw=False``. ``raw=True`` passes numpy arrays, preserving exact
        values while cutting wall-clock time substantially.
        """
        typical_price = (high + low + close) / 3
        sma_tp = typical_price.rolling(window=window).mean()
        mean_deviation = typical_price.rolling(window=window).apply(
            lambda x: np.mean(np.abs(x - np.mean(x))), raw=True
        )
        cci = (typical_price - sma_tp) / (0.015 * mean_deviation)
        return cci
    
    @staticmethod
    def atr(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 14) -> pd.Series:
        """Calculate Average True Range (ATR)."""
        return _canonical_indicators.calculate_atr(high, low, close, period=window)
    
    @staticmethod
    def volume_indicators(volume: pd.Series, close: pd.Series, window: int = 20) -> dict[str, pd.Series]:
        """Calculate volume-based indicators."""
        price_change = close.pct_change()
        volume_price_trend = (volume * price_change).rolling(window=window).sum()
        on_balance_volume = (volume * np.sign(price_change)).cumsum()
        volume_sma = volume.rolling(window=window).mean()
        volume_ratio = volume / volume_sma
        return {
            'vpt': volume_price_trend,
            'obv': on_balance_volume,
            'volume_sma': volume_sma,
            'volume_ratio': volume_ratio
        }


class FeatureEngineer:
    """Main feature engineering class for financial data processing."""
    
    def __init__(self, output_dir: str = "data/processed/features"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.indicators = TechnicalIndicators()
        
    def calculate_all_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        """Calculate all technical indicators for the given DataFrame."""
        logger.info("Calculating technical indicators...")
        
        # Ensure required columns exist
        required_cols = ['open', 'high', 'low', 'close', 'volume']
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            raise ValueError(f"Missing required columns: {missing_cols}")
        
        # Create a copy to avoid modifying original data
        features_df = df.copy()

        def _add_indicator_columns(data: dict[str, pd.Series]) -> None:
            """Add indicator columns, skipping any that already exist.

            Avoids duplicate columns when the input is already-engineered
            features (e.g. a previously saved features_*.csv being re-fed
            through the pipeline), which otherwise breaks downstream
            alignment like ``df['close'] / df.get('sma_20', ...)``.
            """
            for col, series in data.items():
                if col not in features_df.columns:
                    features_df[col] = series

        # Price-based indicators
        _add_indicator_columns({'rsi': self.indicators.rsi(df['close'])})

        macd_data = self.indicators.macd(df['close'])
        _add_indicator_columns(macd_data)

        bb_data = self.indicators.bollinger_bands(df['close'])
        _add_indicator_columns(bb_data)

        ma_data = self.indicators.moving_averages(df['close'])
        _add_indicator_columns(ma_data)

        # Price-action indicators
        stoch_data = self.indicators.stochastic(df['high'], df['low'], df['close'])
        _add_indicator_columns(stoch_data)

        _add_indicator_columns({'williams_r': self.indicators.williams_r(df['high'], df['low'], df['close'])})
        _add_indicator_columns({'cci': self.indicators.cci(df['high'], df['low'], df['close'])})
        _add_indicator_columns({'atr': self.indicators.atr(df['high'], df['low'], df['close'])})

        # Volume indicators
        vol_data = self.indicators.volume_indicators(df['volume'], df['close'])
        _add_indicator_columns(vol_data)

        logger.info(f"Calculated {len([col for col in features_df.columns if col not in df.columns])} technical indicators")
        return features_df
    
    def create_momentum_features(self, df: pd.DataFrame, windows: list[int] | None = None) -> pd.DataFrame:
        """Create price momentum features."""
        if windows is None:
            windows = [1, 3, 5, 10, 20]
        logger.info("Creating momentum features...")
        
        features_df = df.copy()
        
        for window in windows:
            # Price momentum
            features_df[f'momentum_{window}'] = df['close'].pct_change(window)
            features_df[f'price_change_{window}'] = df['close'] / df['close'].shift(window) - 1
            
            # Log returns
            features_df[f'log_return_{window}'] = np.log(df['close'] / df['close'].shift(window))
            
            # Price range momentum
            features_df[f'high_low_ratio_{window}'] = df['high'].rolling(window).max() / df['low'].rolling(window).min()
            
        return features_df
    
    def create_volatility_features(self, df: pd.DataFrame, windows: list[int] | None = None) -> pd.DataFrame:
        """Create volatility-based features."""
        if windows is None:
            windows = [5, 10, 20, 50]
        logger.info("Creating volatility features...")
        
        features_df = df.copy()
        
        for window in windows:
            # Price volatility
            features_df[f'volatility_{window}'] = df['close'].pct_change().rolling(window).std()
            features_df[f'price_range_{window}'] = (df['high'] - df['low']) / df['close']
            
            # Realized volatility (annualized std dev)
            log_returns = np.log(df['close'] / df['close'].shift(1))
            features_df[f'realized_vol_{window}'] = np.sqrt(log_returns.rolling(window).var() * 252)
            
            # GARCH-like features
            features_df[f'squared_returns_{window}'] = log_returns.pow(2).rolling(window).mean()
            
        return features_df
    
    def create_volume_price_features(self, df: pd.DataFrame, windows: list[int] | None = None) -> pd.DataFrame:
        """Create volume-price relationship features."""
        if windows is None:
            windows = [5, 10, 20]
        logger.info("Creating volume-price features...")
        
        features_df = df.copy()
        
        for window in windows:
            # Volume-price correlation
            price_change = df['close'].pct_change()
            vol_price_corr = price_change.rolling(window).corr(df['volume'].pct_change())
            features_df[f'volume_price_corr_{window}'] = vol_price_corr
            
            # Volume-weighted average price approximation
            features_df[f'vwap_{window}'] = (df['close'] * df['volume']).rolling(window).sum() / df['volume'].rolling(window).sum()
            
            # Volume momentum
            features_df[f'volume_momentum_{window}'] = df['volume'].pct_change(window)
            
            # Accumulation/Distribution Line
            money_flow_multiplier = ((df['close'] - df['low']) - (df['high'] - df['close'])) / (df['high'] - df['low'])
            money_flow_volume = money_flow_multiplier * df['volume']
            features_df[f'ad_line_{window}'] = money_flow_volume.rolling(window).sum()
            
        return features_df
    
    def create_market_structure_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Create market structure and trend features."""
        logger.info("Creating market structure features...")
        
        features_df = df.copy()
        
        # Trend features
        features_df['sma_ratio'] = df['close'] / df.get('sma_20', df['close'])
        features_df['ema_ratio'] = df['close'] / df.get('ema_20', df['close'])
        
        # Support and resistance levels
        features_df['support_level'] = df['low'].rolling(window=20).min()
        features_df['resistance_level'] = df['high'].rolling(window=20).max()
        features_df['support_distance'] = (df['close'] - features_df['support_level']) / df['close']
        features_df['resistance_distance'] = (features_df['resistance_level'] - df['close']) / df['close']
        
        # Trend strength
        features_df['trend_strength'] = np.where(
            df['close'] > df['close'].shift(5), 1,
            np.where(df['close'] < df['close'].shift(5), -1, 0)
        )
        
        # Market regime detection
        volatility = df['close'].pct_change().rolling(20).std()
        features_df['high_volatility'] = (volatility > volatility.quantile(0.8)).astype(int)
        features_df['low_volatility'] = (volatility < volatility.quantile(0.2)).astype(int)
        
        return features_df
    
    def create_lagged_features(self, df: pd.DataFrame, lags: list[int] | None = None) -> pd.DataFrame:
        """Create lagged features for time series modeling."""
        if lags is None:
            lags = [1, 2, 3, 5, 10]
        logger.info("Creating lagged features...")
        
        features_df = df.copy()
        key_features = ['rsi', 'macd', 'bb_percent', 'atr', 'volume_ratio']
        
        for feature in key_features:
            if feature in df.columns:
                for lag in lags:
                    features_df[f'{feature}_lag_{lag}'] = df[feature].shift(lag)
        
        return features_df
    
    @staticmethod
    def _indicator_columns() -> set:
        """Return column names that should NOT be normalized (agent thresholds depend on raw values)."""
        return {
            'rsi', 'macd', 'macd_signal', 'signal', 'macd_histogram', 'histogram',
            'bb_upper', 'bb_middle', 'bb_lower', 'bb_width', 'bb_percent',
            'atr', 'cci', 'williams_r',
            'ema_20', 'ema_50', 'ema_200', 'sma_20', 'sma_50', 'sma_200',
        }

    def normalize_features(self, df: pd.DataFrame, method: str = 'standard') -> pd.DataFrame:
        """Normalize features using various scaling methods.
        Core indicator columns are preserved in raw form so agent threshold logic remains valid.
        """
        logger.info(f"Normalizing features using {method} method...")
        
        features_df = df.copy()
        skip = self._indicator_columns()
        numeric_columns = [c for c in df.select_dtypes(include=[np.number]).columns if c not in skip]
        
        if not numeric_columns:
            return features_df
        
        if method == 'standard':
            features_df[numeric_columns] = (df[numeric_columns] - df[numeric_columns].mean()) / df[numeric_columns].std()
        elif method == 'minmax':
            features_df[numeric_columns] = (df[numeric_columns] - df[numeric_columns].min()) / (df[numeric_columns].max() - df[numeric_columns].min())
        elif method == 'robust':
            # NOTE: DataFrame.mad() was REMOVED in pandas 2.0 — computing the
            # mean absolute deviation manually keeps this path alive.
            median = df[numeric_columns].median()
            mad = (df[numeric_columns] - median).abs().mean()
            features_df[numeric_columns] = (df[numeric_columns] - median) / mad.replace(0, np.nan)
        
        return features_df
    
    def handle_missing_values(self, df: pd.DataFrame, method: str = 'forward_fill') -> pd.DataFrame:
        """Handle missing values in the dataset."""
        logger.info(f"Handling missing values using {method} method...")
        
        features_df = df.copy()
        
        if method == 'forward_fill':
            features_df = features_df.ffill()   # fillna(method=...) deprecated in pandas 2.x
        elif method == 'backward_fill':
            features_df = features_df.bfill()
        elif method == 'interpolate':
            features_df = features_df.interpolate(method='linear')
        elif method == 'drop':
            features_df = features_df.dropna()
        
        # Fill remaining NaNs with median for numeric columns
        numeric_columns = features_df.select_dtypes(include=[np.number]).columns
        features_df[numeric_columns] = features_df[numeric_columns].fillna(features_df[numeric_columns].median())
        
        return features_df
    
    def feature_selection(self, df: pd.DataFrame, target_col: str | None = None, 
                         correlation_threshold: float = 0.95, variance_threshold: float = 0.01) -> pd.DataFrame:
        """Select relevant features based on various criteria."""
        logger.info("Performing feature selection...")
        
        # Remove constant features
        numeric_columns = df.select_dtypes(include=[np.number]).columns
        variance_filter = df[numeric_columns].var() > variance_threshold
        df_filtered = df[numeric_columns][variance_filter]
        
        # Remove highly correlated features
        corr_matrix = df_filtered.corr().abs()
        upper_triangle = corr_matrix.where(np.triu(np.ones(corr_matrix.shape), k=1).astype(bool))
        to_drop = [column for column in upper_triangle.columns if any(upper_triangle[column] > correlation_threshold)]
        df_final = df_filtered.drop(columns=to_drop)
        
        logger.info(f"Feature selection: {len(df.columns)} -> {len(df_final.columns)} features")
        logger.info(f"Removed {len(to_drop)} highly correlated features: {to_drop[:10]}...")
        
        return df_final
    
    def create_timeframe_features(self, data_dict: dict[str, pd.DataFrame]) -> pd.DataFrame:
        """Create cross-timeframe features from multiple timeframes."""
        logger.info("Creating cross-timeframe features...")
        
        # Use the highest timeframe as base (e.g., 1d)
        base_timeframe = max(data_dict.keys())
        base_df = data_dict[base_timeframe].copy()
        
        # Add timeframe-specific features
        for tf, tf_df in data_dict.items():
            if tf != base_timeframe:
                # Resample to match base timeframe
                tf_resampled = self.resample_to_timeframe(tf_df, base_timeframe)
                
                # Add features with timeframe suffix
                tf_features = {
                    f'rsi_{tf}': tf_resampled.get('rsi'),
                    f'macd_{tf}': tf_resampled.get('macd'),
                    f'bb_percent_{tf}': tf_resampled.get('bb_percent'),
                    f'volume_ratio_{tf}': tf_resampled.get('volume_ratio')
                }
                
                for feature_name, feature_data in tf_features.items():
                    if feature_data is not None:
                        base_df[feature_name] = feature_data
        
        # Create cross-timeframe signals
        for feature_type in ['rsi', 'bb_percent']:
            feature_cols = [col for col in base_df.columns if col.startswith(feature_type)]
            if len(feature_cols) > 1:
                base_df[f'{feature_type}_multiframe_consensus'] = base_df[feature_cols].mean(axis=1)
        
        return base_df
    
    def resample_to_timeframe(self, df: pd.DataFrame, target_timeframe: str) -> pd.DataFrame:
        """Resample data to target timeframe."""
        # Simple OHLCV aggregation for demonstration
        aggregation = {
            'open': 'first',
            'high': 'max',
            'low': 'min',
            'close': 'last',
            'volume': 'sum'
        }
        
        # Determine resampling frequency based on target timeframe
        freq_map = {
            '1m': '1T', '5m': '5T', '15m': '15T', '30m': '30T',
            '1h': '1H', '4h': '4H', '1d': '1D', '1w': '1W', '1M': '1M'
        }
        
        if target_timeframe in freq_map:
            resampled = df.resample(freq_map[target_timeframe]).agg(aggregation).dropna()
            return resampled
        
        return df
    
    def validate_data_quality(self, df: pd.DataFrame) -> dict[str, Any]:
        """Validate data quality and perform sanity checks."""
        logger.info("Validating data quality...")
        
        validation_results = {
            'total_rows': len(df),
            'missing_values': df.isnull().sum().to_dict(),
            # NOTE: the old fallback `pd.Series([0]) * len(df)` produced a
            # length-1 series (scalar multiplication, not repetition), breaking
            # the zero-volume check whenever `volume` was missing.
            'zero_volume_count': (df['volume'] == 0).sum() if 'volume' in df.columns else 0,
            'negative_prices': (df[['open', 'high', 'low', 'close']] < 0).any(axis=1).sum(),
            'price_anomalies': 0,
            'extreme_returns': 0
        }
        
        # Check for price anomalies (high < low)
        if all(col in df.columns for col in ['open', 'high', 'low', 'close']):
            validation_results['price_anomalies'] = (df['high'] < df['low']).sum()
        
        # Check for extreme returns
        returns = df['close'].pct_change()
        validation_results['extreme_returns'] = (np.abs(returns) > 0.2).sum()  # >20% changes
        
        # Log validation results
        logger.info("Data validation completed:")
        logger.info(f"  Total rows: {validation_results['total_rows']}")
        logger.info(f"  Missing values: {sum(validation_results['missing_values'].values())}")
        logger.info(f"  Zero volume entries: {validation_results['zero_volume_count']}")
        logger.info(f"  Price anomalies: {validation_results['price_anomalies']}")
        logger.info(f"  Extreme returns: {validation_results['extreme_returns']}")
        
        return validation_results
    
    def process_dataset(self, df: pd.DataFrame, symbol: str = "UNKNOWN", 
                       target_column: str | None = None,
                       save_features: bool = True) -> pd.DataFrame:
        """Complete feature engineering pipeline for a dataset."""
        logger.info(f"Starting feature engineering for {symbol}...")
        
        # 1. Validate input data
        validation_results = self.validate_data_quality(df)
        
        # 2. Calculate technical indicators
        features_df = self.calculate_all_indicators(df)
        
        # 3. Create momentum features
        features_df = self.create_momentum_features(features_df)
        
        # 4. Create volatility features
        features_df = self.create_volatility_features(features_df)
        
        # 5. Create volume-price features
        features_df = self.create_volume_price_features(features_df)
        
        # 6. Create market structure features
        features_df = self.create_market_structure_features(features_df)
        
        # 7. Create lagged features
        features_df = self.create_lagged_features(features_df)
        
        # 8. Handle missing values
        features_df = self.handle_missing_values(features_df)
        
        # 9. Feature selection
        if target_column:
            features_df = self.feature_selection(features_df, target_column)
        
        # 10. Normalize features — DISABLED: agents compare raw thresholds
        # (RSI < 30, close < bb_lower, etc.) against feature values.
        # StandardScaler breaks these comparisons. ML model handles its
        # own scaling internally via ml_trainer.py.
        # features_df = self.normalize_features(features_df)
        
        # 11. Save features if requested
        if save_features:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = self.output_dir / f"features_{symbol}_{timestamp}.csv"
            features_df.to_csv(output_file, index=False)
            logger.info(f"Features saved to: {output_file}")
            
            # Save feature summary
            summary_file = self.output_dir / f"feature_summary_{symbol}_{timestamp}.txt"
            with open(summary_file, 'w') as f:
                f.write(f"Feature Engineering Summary for {symbol}\n")
                f.write(f"Generated: {datetime.now()}\n")
                f.write(f"Total features: {len(features_df.columns)}\n")
                f.write(f"Data points: {len(features_df)}\n")
                f.write(f"Validation results: {validation_results}\n")
                f.write("\nFeature list:\n")
                f.writelines(f"{i:3d}. {col}\n" for i, col in enumerate(features_df.columns, 1))
            logger.info(f"Feature summary saved to: {summary_file}")
        
        logger.info(f"Feature engineering completed for {symbol}")
        return features_df
    
    def batch_process(self, data_dict: dict[str, pd.DataFrame], 
                     symbols: list[str] | None = None) -> dict[str, pd.DataFrame]:
        """Process multiple datasets in batch."""
        if symbols is None:
            symbols = list(data_dict.keys())
        
        logger.info(f"Starting batch processing for {len(symbols)} symbols...")
        
        results = {}
        with ThreadPoolExecutor(max_workers=4) as executor:
            future_to_symbol = {
                executor.submit(self.process_dataset, data_dict[symbol], symbol): symbol 
                for symbol in symbols
            }
            
            for future in future_to_symbol:
                symbol = future_to_symbol[future]
                try:
                    processed_df = future.result()
                    results[symbol] = processed_df
                    logger.info(f"Successfully processed {symbol}")
                except Exception as e:
                    logger.error(f"Error processing {symbol}: {e}")
        
        return results


def create_sample_data(timeframe: str = "1h", periods: int = 1000) -> pd.DataFrame:
    """Create sample OHLCV data for testing."""
    np.random.seed(42)
    
    # Generate timestamp index
    freq_map = {
        '1m': '1T', '5m': '5T', '15m': '15T', '30m': '30T',
        '1h': '1H', '4h': '4H', '1d': '1D', '1w': '1W'
    }
    
    if timeframe in freq_map:
        freq = freq_map[timeframe]
        dates = pd.date_range(start='2023-01-01', periods=periods, freq=freq)
    else:
        dates = pd.date_range(start='2023-01-01', periods=periods, freq='1H')
    
    # Generate price data with random walk
    initial_price = 100
    returns = np.random.normal(0, 0.02, periods)
    prices = initial_price * np.exp(np.cumsum(returns))
    
    # Generate OHLC data
    high_noise = np.random.uniform(0, 0.01, periods)
    low_noise = np.random.uniform(0, 0.01, periods)
    
    df = pd.DataFrame({
        'timestamp': dates,
        'open': prices * (1 + np.random.normal(0, 0.005, periods)),
        'high': prices * (1 + high_noise),
        'low': prices * (1 - low_noise),
        'close': prices,
        'volume': np.random.lognormal(10, 1, periods)
    })
    
    # Ensure OHLC consistency
    df['high'] = df[['open', 'close', 'high']].max(axis=1)
    df['low'] = df[['open', 'close', 'low']].min(axis=1)
    
    return df.set_index('timestamp')


if __name__ == "__main__":
    # Example usage
    logger.info("Starting Feature Engineer demonstration...")
    
    # Create sample data
    sample_data = create_sample_data('1h', 500)
    logger.info(f"Created sample data with {len(sample_data)} rows")
    
    # Initialize feature engineer
    fe = FeatureEngineer(output_dir="data/processed/features")
    
    # Process the data
    processed_features = fe.process_dataset(sample_data, symbol="SAMPLE")
    
    logger.info(f"Generated {len(processed_features.columns)} features")
    logger.info(f"Generated {len(processed_features.columns)} features")
    logger.info(f"Feature columns: {list(processed_features.columns)[:10]}...")
    
    # Display sample of processed features
    print("\nSample of processed features:")
    print(processed_features.head())
    
    print(f"\nFeatures saved to: {fe.output_dir}")
    logger.info("Feature Engineering demonstration completed!")