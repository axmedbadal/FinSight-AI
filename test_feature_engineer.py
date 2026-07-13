"""
Feature Engineer Validation Test Suite

This script validates all components of the feature_engineer.py module
to ensure proper functionality and performance.
"""

import numpy as np
import pandas as pd
from feature_engineer import FeatureEngineer, TechnicalIndicators, create_sample_data
import warnings
warnings.filterwarnings('ignore')

def test_technical_indicators():
    """Test all technical indicators calculations."""
    print("🔍 Testing Technical Indicators...")
    
    # Create sample data
    data = create_sample_data('1h', 100)
    indicators = TechnicalIndicators()
    
    # Test RSI
    rsi = indicators.rsi(data['close'])
    assert not rsi.isnull().all(), "RSI calculation failed"
    rsi_valid = rsi.dropna()
    assert len(rsi_valid) > 0, "No valid RSI values"
    assert (rsi_valid >= 0).all() and (rsi_valid <= 100).all(), "RSI values out of range"
    print("  ✅ RSI: OK")
    
    # Test MACD
    macd_data = indicators.macd(data['close'])
    assert len(macd_data) == 3, "MACD should return 3 series"
    print("  ✅ MACD: OK")
    
    # Test Bollinger Bands
    bb_data = indicators.bollinger_bands(data['close'])
    assert len(bb_data) == 5, "Bollinger Bands should return 5 series"
    print("  ✅ Bollinger Bands: OK")
    
    # Test moving averages
    ma_data = indicators.moving_averages(data['close'])
    assert len(ma_data) == 10, "Moving averages should return 10 series"
    print("  ✅ Moving Averages: OK")
    
    # Test Stochastic
    stoch_data = indicators.stochastic(data['high'], data['low'], data['close'])
    assert len(stoch_data) == 2, "Stochastic should return 2 series"
    print("  ✅ Stochastic: OK")
    
    # Test Williams %R
    wr = indicators.williams_r(data['high'], data['low'], data['close'])
    wr_valid = wr.dropna()
    assert len(wr_valid) > 0, "No valid Williams %R values"
    assert (wr_valid >= -100).all() and (wr_valid <= 0).all(), "Williams %R values out of range"
    print("  ✅ Williams %R: OK")
    
    # Test CCI
    cci = indicators.cci(data['high'], data['low'], data['close'])
    assert not cci.isnull().all(), "CCI calculation failed"
    print("  ✅ CCI: OK")
    
    # Test ATR
    atr = indicators.atr(data['high'], data['low'], data['close'])
    atr_valid = atr.dropna()
    assert len(atr_valid) > 0, "No valid ATR values"
    assert (atr_valid >= 0).all(), "ATR should be non-negative"
    print("  ✅ ATR: OK")
    
    # Test Volume indicators
    vol_data = indicators.volume_indicators(data['volume'], data['close'])
    assert len(vol_data) == 4, "Volume indicators should return 4 series"
    print("  ✅ Volume Indicators: OK")
    
    print("✅ All Technical Indicators: PASSED\n")

def test_feature_engineering():
    """Test feature engineering pipeline."""
    print("🔍 Testing Feature Engineering Pipeline...")
    
    # Create sample data
    data = create_sample_data('1h', 100)
    fe = FeatureEngineer()
    
    # Test complete pipeline
    features = fe.process_dataset(data, symbol="TEST", save_features=False)
    
    assert len(features.columns) > 10, "Should generate multiple features"
    assert not features.isnull().all().all(), "Features contain all NaN values"
    print(f"  ✅ Generated {len(features.columns)} features")
    
    # Test specific feature types
    assert 'rsi' in features.columns, "RSI feature missing"
    assert 'momentum_5' in features.columns, "Momentum feature missing"
    assert 'volatility_10' in features.columns, "Volatility feature missing"
    print("  ✅ Feature categories: OK")
    
    # Test lagged features
    lagged_features = [col for col in features.columns if 'lag_' in col]
    assert len(lagged_features) > 0, "No lagged features generated"
    print(f"  ✅ Lagged features: {len(lagged_features)} created")
    
    print("✅ Feature Engineering Pipeline: PASSED\n")

def test_data_quality():
    """Test data validation and quality checks."""
    print("🔍 Testing Data Quality Validation...")
    
    # Create sample data
    data = create_sample_data('1h', 100)
    fe = FeatureEngineer()
    
    # Test validation
    validation_results = fe.validate_data_quality(data)
    
    assert 'total_rows' in validation_results, "Missing validation results"
    assert validation_results['total_rows'] == 100, "Row count mismatch"
    print(f"  ✅ Validation completed: {validation_results['total_rows']} rows")
    
    # Test missing value handling
    data_with_nan = data.copy()
    data_with_nan.iloc[:10, data_with_nan.columns.get_loc('close')] = np.nan
    
    cleaned_data = fe.handle_missing_values(data_with_nan)
    assert not cleaned_data['close'].isnull().any(), "Missing values not handled"
    print("  ✅ Missing value handling: OK")
    
    # Test normalization
    normalized_data = fe.normalize_features(data, method='standard')
    assert abs(normalized_data['close'].mean()) < 0.1, "Standard normalization failed"
    print("  ✅ Normalization: OK")
    
    print("✅ Data Quality Validation: PASSED\n")

def test_performance():
    """Test performance with larger datasets."""
    print("🔍 Testing Performance...")
    
    # Create larger dataset
    data = create_sample_data('1h', 1000)
    fe = FeatureEngineer()
    
    import time
    start_time = time.time()
    
    features = fe.process_dataset(data, symbol="PERF_TEST", save_features=False)
    
    end_time = time.time()
    processing_time = end_time - start_time
    
    print(f"  ✅ Processed {len(data)} rows in {processing_time:.2f} seconds")
    print(f"  ✅ Generated {len(features.columns)} features")
    print(f"  ✅ Processing rate: {len(data)/processing_time:.0f} rows/sec")
    
    # Check memory usage
    memory_usage = features.memory_usage(deep=True).sum() / 1024**2
    print(f"  ✅ Memory usage: {memory_usage:.2f} MB")
    
    assert processing_time < 30, "Processing took too long"
    print("✅ Performance Test: PASSED\n")

def test_batch_processing():
    """Test batch processing multiple symbols."""
    print("🔍 Testing Batch Processing...")
    
    # Create multiple datasets
    data_dict = {
        'AAPL': create_sample_data('1h', 50),
        'GOOGL': create_sample_data('1h', 50),
        'MSFT': create_sample_data('1h', 50)
    }
    
    fe = FeatureEngineer()
    results = fe.batch_process(data_dict, symbols=['AAPL', 'GOOGL', 'MSFT'])
    
    assert len(results) == 3, "Batch processing failed"
    assert all(symbol in results for symbol in ['AAPL', 'GOOGL', 'MSFT']), "Missing symbols"
    
    for symbol, df in results.items():
        assert len(df.columns) > 10, f"{symbol} has insufficient features"
        print(f"  ✅ {symbol}: {len(df.columns)} features")
    
    print("✅ Batch Processing: PASSED\n")

def main():
    """Run all validation tests."""
    print("🚀 Starting Feature Engineer Validation Suite\n")
    print("=" * 60)
    
    try:
        test_technical_indicators()
        test_feature_engineering()
        test_data_quality()
        test_performance()
        test_batch_processing()
        
        print("=" * 60)
        print("🎉 ALL TESTS PASSED! Feature Engineer is ready for production.")
        print("=" * 60)
        
    except AssertionError as e:
        print(f"❌ Test failed: {e}")
        return False
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return False
    
    return True

if __name__ == "__main__":
    main()