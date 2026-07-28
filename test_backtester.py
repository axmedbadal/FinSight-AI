"""
Test script for the backtester system
Run this to verify that all components are working correctly
"""

import sys
import traceback
from datetime import datetime

import numpy as np

# Import backtester components
try:
    from backtester import (
        BacktestConfig,
        Backtester,
        MACDStrategy,
        PerformanceMetrics,
        ReportGenerator,
        RSIStrategy,
        SMAStrategy,
        create_sample_data,
    )
    print("✓ Successfully imported all backtester components")
except ImportError as e:
    print(f"✗ Import error: {e}")
    sys.exit(1)

def test_sample_data_generation():
    """Test sample data generation"""
    print("\\nTesting sample data generation...")
    try:
        data = create_sample_data('2020-01-01', '2021-01-01', '1D')
        
        # Check required columns
        required_cols = ['open', 'high', 'low', 'close', 'volume']
        assert all(col in data.columns for col in required_cols), "Missing required columns"
        
        # Check data quality
        assert len(data) > 0, "No data generated"
        assert data.index.is_monotonic_increasing, "Date index not sorted"
        assert data['close'].isna().sum() == 0, "NaN values in close prices"
        
        print(f"✓ Generated {len(data)} days of sample data")
        print(f"  Date range: {data.index[0]} to {data.index[-1]}")
        print(f"  Price range: ${data['close'].min():.2f} - ${data['close'].max():.2f}")
        return True
        
    except Exception as e:
        print(f"✗ Sample data generation failed: {e}")
        return False

def test_strategy_classes():
    """Test strategy implementations"""
    print("\\nTesting strategy classes...")
    try:
        # Create test data
        data = create_sample_data('2020-01-01', '2021-01-01', '1D')
        
        strategies = [
            SMAStrategy(10, 20),
            RSIStrategy(14, 30, 70),
            MACDStrategy(12, 26, 9)
        ]
        
        for strategy in strategies:
            # Test signal generation
            signals = strategy.generate_signals(data)
            assert len(signals) == len(data), f"Signal length mismatch for {strategy.name}"
            assert signals.isin([-1, 0, 1]).all(), f"Invalid signals for {strategy.name}"
            
            # Test position sizing
            positions = strategy.get_position_size(data, signals, 100000)
            assert len(positions) == len(data), f"Position length mismatch for {strategy.name}"
            
            print(f"✓ {strategy.name} passed all tests")
        
        return True
        
    except Exception as e:
        print(f"✗ Strategy testing failed: {e}")
        traceback.print_exc()
        return False

def test_backtester_basic():
    """Test basic backtesting functionality"""
    print("\\nTesting basic backtesting...")
    try:
        # Create test data and strategy
        data = create_sample_data('2020-01-01', '2021-01-01', '1D')
        strategy = SMAStrategy(10, 20)
        
        # Configure backtester
        config = BacktestConfig(initial_capital=100000, commission=0.001)
        backtester = Backtester(config)
        
        # Run backtest
        result = backtester.run_backtest(data, strategy)
        
        # Validate results
        assert 'performance_metrics' in result, "Missing performance metrics"
        assert 'trades' in result, "Missing trades data"
        assert 'equity_curve' in result, "Missing equity curve"
        
        # Check performance metrics
        metrics = result['performance_metrics']
        assert isinstance(metrics, PerformanceMetrics), "Invalid metrics type"
        assert -1 <= metrics.total_return <= 10, "Unreasonable total return"
        assert metrics.max_drawdown >= 0, "Invalid max drawdown"
        assert 0 <= metrics.win_rate <= 1, "Invalid win rate"
        
        print("✓ Backtest completed successfully")
        print(f"  Total return: {metrics.total_return:.2%}")
        print(f"  Number of trades: {len(result['trades'])}")
        print(f"  Final value: ${backtester.portfolio_value.iloc[-1]:,.2f}")
        
        return True
        
    except Exception as e:
        print(f"✗ Basic backtesting failed: {e}")
        traceback.print_exc()
        return False

def test_performance_metrics():
    """Test performance metrics calculation"""
    print("\\nTesting performance metrics...")
    try:
        data = create_sample_data('2020-01-01', '2021-01-01', '1D')
        strategy = SMAStrategy(10, 20)
        
        config = BacktestConfig(initial_capital=100000)
        backtester = Backtester(config)
        result = backtester.run_backtest(data, strategy)
        
        metrics = result['performance_metrics']
        
        # Test all metrics are calculated
        required_metrics = [
            'total_return', 'annualized_return', 'volatility',
            'sharpe_ratio', 'sortino_ratio', 'max_drawdown',
            'calmar_ratio', 'win_rate', 'profit_factor',
            'var_95', 'var_99'
        ]
        
        for metric in required_metrics:
            assert hasattr(metrics, metric), f"Missing metric: {metric}"
            value = getattr(metrics, metric)
            assert not np.isnan(value), f"NaN value for {metric}"
        
        print("✓ All performance metrics calculated correctly")
        print(f"  Sharpe ratio: {metrics.sharpe_ratio:.3f}")
        print(f"  Sortino ratio: {metrics.sortino_ratio:.3f}")
        print(f"  Max drawdown: {metrics.max_drawdown:.2%}")
        
        return True
        
    except Exception as e:
        print(f"✗ Performance metrics testing failed: {e}")
        traceback.print_exc()
        return False

def test_parameter_optimization():
    """Test parameter optimization"""
    print("\\nTesting parameter optimization...")
    try:
        data = create_sample_data('2020-01-01', '2021-01-01', '1D')
        
        # Test grid search optimization
        config = BacktestConfig(initial_capital=100000)
        backtester = Backtester(config)
        
        param_ranges = {
            'short_window': [5, 10],
            'long_window': [20, 30]
        }
        
        optimization_result = backtester.optimize_parameters(
            data, SMAStrategy, param_ranges, 'sharpe_ratio', 'grid'
        )
        
        # Validate optimization results
        assert 'best_parameters' in optimization_result, "Missing best parameters"
        assert 'best_score' in optimization_result, "Missing best score"
        assert 'all_results' in optimization_result, "Missing all results"
        
        best_params = optimization_result['best_parameters']
        assert 'short_window' in best_params, "Missing short_window in best params"
        assert 'long_window' in best_params, "Missing long_window in best params"
        
        print("✓ Parameter optimization completed")
        print(f"  Best parameters: {best_params}")
        print(f"  Best Sharpe ratio: {optimization_result['best_score']:.3f}")
        print(f"  Combinations tested: {len(optimization_result['all_results'])}")
        
        return True
        
    except Exception as e:
        print(f"✗ Parameter optimization testing failed: {e}")
        traceback.print_exc()
        return False

def test_walk_forward_analysis():
    """Test walk-forward analysis"""
    print("\\nTesting walk-forward analysis...")
    try:
        data = create_sample_data('2020-01-01', '2023-01-01', '1D')
        strategy = SMAStrategy(10, 20)
        
        config = BacktestConfig(initial_capital=100000)
        backtester = Backtester(config)
        
        wfa_results = backtester.walk_forward_analysis(
            data, strategy, train_months=6, test_months=2, step_months=1
        )
        
        # Validate walk-forward results
        assert len(wfa_results) > 0, "No walk-forward periods completed"
        
        for period, metrics in wfa_results.items():
            assert isinstance(metrics, PerformanceMetrics), f"Invalid metrics for {period}"
            assert -1 <= metrics.total_return <= 10, f"Unreasonable return for {period}"
        
        print("✓ Walk-forward analysis completed")
        print(f"  Periods analyzed: {len(wfa_results)}")
        
        return True
        
    except Exception as e:
        print(f"✗ Walk-forward analysis testing failed: {e}")
        traceback.print_exc()
        return False

def test_monte_carlo_simulation():
    """Test Monte Carlo simulation"""
    print("\\nTesting Monte Carlo simulation...")
    try:
        data = create_sample_data('2020-01-01', '2021-01-01', '1D')
        strategy = SMAStrategy(10, 20)
        
        config = BacktestConfig(initial_capital=100000)
        backtester = Backtester(config)
        
        # Run a quick backtest first
        backtester.run_backtest(data, strategy)
        
        # Run Monte Carlo simulation with fewer iterations for speed
        mc_results = backtester.monte_carlo_simulation(data, strategy, 50)
        
        # Validate Monte Carlo results
        assert 'cumulative_returns' in mc_results, "Missing cumulative returns"
        assert 'mean_path' in mc_results, "Missing mean path"
        assert 'percentile_5' in mc_results, "Missing 5th percentile"
        assert 'percentile_95' in mc_results, "Missing 95th percentile"
        
        # Check dimensions
        expected_sims = 50
        assert mc_results['cumulative_returns'].shape[0] == expected_sims, "Wrong simulation count"
        
        print("✓ Monte Carlo simulation completed")
        print(f"  Simulations: {expected_sims}")
        print(f"  Mean final value: {mc_results['mean_path'][-1]:.3f}x")
        
        return True
        
    except Exception as e:
        print(f"✗ Monte Carlo simulation testing failed: {e}")
        traceback.print_exc()
        return False

def test_stress_testing():
    """Test stress testing"""
    print("\\nTesting stress testing...")
    try:
        data = create_sample_data('2020-01-01', '2022-01-01', '1D')
        strategy = SMAStrategy(10, 20)
        
        config = BacktestConfig(initial_capital=100000)
        backtester = Backtester(config)
        
        stress_results = backtester.stress_test(data, strategy)
        
        # Validate stress test results
        assert len(stress_results) > 0, "No stress test scenarios completed"
        
        for scenario, metrics in stress_results.items():
            assert isinstance(metrics, PerformanceMetrics), f"Invalid metrics for {scenario}"
        
        print("✓ Stress testing completed")
        print(f"  Scenarios tested: {len(stress_results)}")
        
        return True
        
    except Exception as e:
        print(f"✗ Stress testing failed: {e}")
        traceback.print_exc()
        return False

def test_report_generation():
    """Test report generation (basic version)"""
    print("\\nTesting report generation...")
    try:
        data = create_sample_data('2020-01-01', '2021-01-01', '1D')
        strategy = SMAStrategy(10, 20)
        
        config = BacktestConfig(initial_capital=100000)
        backtester = Backtester(config)
        
        # Run backtest
        backtester.run_backtest(data, strategy)
        
        # Test report generator initialization
        report_generator = ReportGenerator()
        
        # Test HTML report generation (basic check)
        html_content = report_generator._create_html_report(backtester, strategy.name)
        assert len(html_content) > 1000, "HTML report too short"
        assert strategy.name in html_content, "Strategy name not in report"
        
        # Test metrics display
        assert "Total Return" in html_content, "Missing Total Return in report"
        assert "Sharpe Ratio" in html_content, "Missing Sharpe Ratio in report"
        
        print("✓ Report generation completed")
        print(f"  Report size: {len(html_content)} characters")
        
        return True
        
    except Exception as e:
        print(f"✗ Report generation testing failed: {e}")
        traceback.print_exc()
        return False

def run_all_tests():
    """Run all tests and report results"""
    print("BACKTESTER SYSTEM TEST SUITE")
    print("=" * 50)
    print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    tests = [
        ("Sample Data Generation", test_sample_data_generation),
        ("Strategy Classes", test_strategy_classes),
        ("Basic Backtesting", test_backtester_basic),
        ("Performance Metrics", test_performance_metrics),
        ("Parameter Optimization", test_parameter_optimization),
        ("Walk-Forward Analysis", test_walk_forward_analysis),
        ("Monte Carlo Simulation", test_monte_carlo_simulation),
        ("Stress Testing", test_stress_testing),
        ("Report Generation", test_report_generation)
    ]
    
    passed = 0
    failed = 0
    
    for test_name, test_func in tests:
        print(f"\\n{'─' * 30}")
        print(f"Running: {test_name}")
        print(f"{'─' * 30}")
        
        try:
            if test_func():
                passed += 1
                print(f"✓ {test_name} PASSED")
            else:
                failed += 1
                print(f"✗ {test_name} FAILED")
        except Exception as e:
            failed += 1
            print(f"✗ {test_name} FAILED with exception: {e}")
    
    print("\\n" + "=" * 50)
    print("TEST RESULTS SUMMARY")
    print("=" * 50)
    print(f"Total tests: {passed + failed}")
    print(f"Passed: {passed} ✓")
    print(f"Failed: {failed} ✗")
    print(f"Success rate: {passed/(passed+failed)*100:.1f}%")
    
    if failed == 0:
        print("\\n🎉 ALL TESTS PASSED! The backtester system is working correctly.")
    else:
        print(f"\\n⚠️  {failed} tests failed. Please review the errors above.")
    
    return failed == 0

if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)