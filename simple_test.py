"""
Simplified test for core backtester functionality
"""

import sys

try:
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import warnings

warnings.filterwarnings('ignore')

def test_core_functionality():
    """Test core backtester functionality with minimal dependencies"""
    print("Testing Core Backtester Functionality")
    print("=" * 50)
    
    try:
        # Test basic imports
        from backtester import (
            BacktestConfig,
            Backtester,
            SMAStrategy,
            create_sample_data,
        )
        print("✓ Core imports successful")
        
        # Create sample data
        data = create_sample_data('2020-01-01', '2021-01-01', '1D')
        print(f"✓ Sample data created: {len(data)} days")
        
        # Create strategy
        strategy = SMAStrategy(short_window=20, long_window=50)
        print("✓ SMA strategy created")
        
        # Configure backtester
        config = BacktestConfig(
            initial_capital=100000,
            commission=0.001,
            slippage=0.0005
        )
        backtester = Backtester(config)
        print("✓ Backtester configured")
        
        # Run backtest
        result = backtester.run_backtest(data, strategy)
        print("✓ Backtest completed")
        
        # Check results
        metrics = result['performance_metrics']
        print(f"  Total Return: {metrics.total_return:.2%}")
        print(f"  Sharpe Ratio: {metrics.sharpe_ratio:.3f}")
        print(f"  Max Drawdown: {metrics.max_drawdown:.2%}")
        print(f"  Win Rate: {metrics.win_rate:.2%}")
        print(f"  Number of trades: {len(result['trades'])}")
        
        # Test data integrity
        assert len(result['equity_curve']) == len(data), "Equity curve length mismatch"
        assert result['equity_curve'].iloc[0] == config.initial_capital, "Initial capital mismatch"
        assert result['equity_curve'].iloc[-1] > 0, "Final portfolio value invalid"
        
        print("✓ All tests passed!")
        return True
        
    except Exception as e:
        print(f"✗ Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_strategy_diversity():
    """Test different strategies"""
    print("\\nTesting Multiple Strategies")
    print("-" * 30)
    
    try:
        from backtester import (
            BacktestConfig,
            Backtester,
            MACDStrategy,
            RSIStrategy,
            SMAStrategy,
            create_sample_data,
        )
        
        data = create_sample_data('2020-01-01', '2021-06-01', '1D')
        config = BacktestConfig(initial_capital=100000)
        backtester = Backtester(config)
        
        strategies = [
            ("SMA", SMAStrategy(10, 30)),
            ("RSI", RSIStrategy(14, 25, 75)),
            ("MACD", MACDStrategy(12, 26, 9))
        ]
        
        results = {}
        for name, strategy in strategies:
            result = backtester.run_backtest(data, strategy)
            metrics = result['performance_metrics']
            results[name] = {
                'return': metrics.total_return,
                'sharpe': metrics.sharpe_ratio,
                'drawdown': metrics.max_drawdown
            }
            print(f"{name:4}: Return={metrics.total_return:6.2%}, Sharpe={metrics.sharpe_ratio:5.3f}, DD={metrics.max_drawdown:5.2%}")
        
        print("✓ Strategy diversity test passed!")
        return True
        
    except Exception as e:
        print(f"✗ Strategy diversity test failed: {e}")
        return False

if __name__ == "__main__":
    success1 = test_core_functionality()
    success2 = test_strategy_diversity()
    
    print("\\n" + "=" * 50)
    if success1 and success2:
        print("🎉 ALL CORE TESTS PASSED!")
    else:
        print("⚠️ Some tests failed")
    print("=" * 50)