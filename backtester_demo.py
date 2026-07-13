"""
Backtester Demo Script

This script demonstrates how to use the comprehensive backtester system
with various strategies, optimizations, and analysis techniques.

Usage:
    python backtester_demo.py

Requirements:
    - backtester.py
    - pandas, numpy, matplotlib, plotly
    - yfinance (for real market data)
"""

import pandas as pd
import numpy as np
import yfinance as yf
from backtester import (
    Backtester, BacktestConfig, ReportGenerator,
    SMAStrategy, RSIStrategy, MACDStrategy,
    create_sample_data
)
import logging
from datetime import datetime, timedelta
import warnings

# Suppress warnings
warnings.filterwarnings('ignore')

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def demo_sample_data():
    """Demonstrate backtesting with sample generated data"""
    print("=" * 60)
    print("DEMO 1: Sample Data Backtesting")
    print("=" * 60)
    
    # Create sample data
    print("Creating sample market data...")
    data = create_sample_data('2020-01-01', '2024-01-01', '1D')
    print(f"Data shape: {data.shape}")
    print(f"Date range: {data.index[0]} to {data.index[-1]}")
    
    # Configure backtester
    config = BacktestConfig(
        initial_capital=100000,
        commission=0.001,
        slippage=0.0005,
        spread=0.0002,
        risk_free_rate=0.02
    )
    
    backtester = Backtester(config)
    
    # Test strategies
    strategies = [
        SMAStrategy(20, 50),
        RSIStrategy(14, 30, 70),
        MACDStrategy(12, 26, 9)
    ]
    
    results = {}
    
    for strategy in strategies:
        print(f"\\nTesting {strategy.name}...")
        
        # Run backtest
        result = backtester.run_backtest(data, strategy)
        results[strategy.name] = result
        
        # Display metrics
        metrics = result['performance_metrics']
        print(f"  Total Return: {metrics.total_return:.2%}")
        print(f"  Sharpe Ratio: {metrics.sharpe_ratio:.2f}")
        print(f"  Max Drawdown: {metrics.max_drawdown:.2%}")
        print(f"  Win Rate: {metrics.win_rate:.2%}")
    
    return results

def demo_real_data():
    """Demonstrate backtesting with real market data"""
    print("\\n" + "=" * 60)
    print("DEMO 2: Real Market Data Backtesting")
    print("=" * 60)
    
    # Fetch real data
    print("Fetching Apple (AAPL) stock data...")
    ticker = "AAPL"
    end_date = datetime.now()
    start_date = end_date - timedelta(days=365*3)  # 3 years
    
    try:
        stock_data = yf.download(
            ticker,
            start=start_date,
            end=end_date,
            progress=False
        )
        
        if stock_data.empty:
            raise ValueError("No data fetched")
            
        print(f"Fetched {len(stock_data)} days of data")
        print(f"Price range: ${stock_data['Close'].min():.2f} - ${stock_data['Close'].max():.2f}")
        
        # Configure backtester for real data
        config = BacktestConfig(
            initial_capital=50000,
            commission=0.001,
            slippage=0.0005,
            risk_free_rate=0.05  # Current rates
        )
        
        backtester = Backtester(config)
        
        # Test strategy
        strategy = SMAStrategy(10, 30)
        print(f"\\nTesting {strategy.name} on real AAPL data...")
        
        result = backtester.run_backtest(stock_data, strategy)
        
        # Display metrics
        metrics = result['performance_metrics']
        print(f"  Total Return: {metrics.total_return:.2%}")
        print(f"  Annualized Return: {metrics.annualized_return:.2%}")
        print(f"  Sharpe Ratio: {metrics.sharpe_ratio:.2f}")
        print(f"  Volatility: {metrics.volatility:.2%}")
        print(f"  Max Drawdown: {metrics.max_drawdown:.2%}")
        print(f"  Calmar Ratio: {metrics.calmar_ratio:.2f}")
        print(f"  Win Rate: {metrics.win_rate:.2%}")
        print(f"  Profit Factor: {metrics.profit_factor:.2f}")
        
        # Generate report
        report_generator = ReportGenerator()
        report_path = report_generator.generate_report(backtester, f"{ticker}_{strategy.name}")
        print(f"\\nReport generated: {report_path}")
        
        return result
        
    except Exception as e:
        print(f"Error fetching real data: {e}")
        print("Using sample data instead...")
        return demo_sample_data()

def demo_optimization():
    """Demonstrate parameter optimization"""
    print("\\n" + "=" * 60)
    print("DEMO 3: Parameter Optimization")
    print("=" * 60)
    
    # Create sample data
    data = create_sample_data('2020-01-01', '2024-01-01', '1D')
    
    # Configure backtester
    config = BacktestConfig(initial_capital=100000)
    backtester = Backtester(config)
    
    # Define parameter ranges for SMA strategy
    param_ranges = {
        'short_window': [5, 10, 15, 20, 25],
        'long_window': [30, 40, 50, 60, 70]
    }
    
    print("Running grid search optimization...")
    optimization_result = backtester.optimize_parameters(
        data, SMAStrategy, param_ranges, 'sharpe_ratio', 'grid'
    )
    
    print(f"Best parameters: {optimization_result['best_parameters']}")
    print(f"Best Sharpe ratio: {optimization_result['best_score']:.4f}")
    print(f"Total combinations tested: {len(optimization_result['all_results'])}")
    
    # Show top 5 results
    sorted_results = sorted(
        optimization_result['all_results'], 
        key=lambda x: x['objective_value'], 
        reverse=True
    )
    
    print("\\nTop 5 parameter combinations:")
    for i, result in enumerate(sorted_results[:5]):
        print(f"{i+1}. {result['parameters']} - Sharpe: {result['objective_value']:.4f}")
    
    return optimization_result

def demo_walk_forward():
    """Demonstrate walk-forward analysis"""
    print("\\n" + "=" * 60)
    print("DEMO 4: Walk-Forward Analysis")
    print("=" * 60)
    
    # Create sample data
    data = create_sample_data('2020-01-01', '2024-01-01', '1D')
    
    # Configure backtester
    config = BacktestConfig(initial_capital=100000)
    backtester = Backtester(config)
    
    # Test with optimized SMA strategy
    strategy = SMAStrategy(15, 50)  # Optimized parameters
    
    print("Running walk-forward analysis...")
    print("Training period: 12 months, Testing period: 3 months")
    
    wfa_results = backtester.walk_forward_analysis(
        data, strategy, train_months=12, test_months=3, step_months=1
    )
    
    print(f"Completed {len(wfa_results)} walk-forward periods")
    
    # Calculate average performance
    avg_return = np.mean([r.annualized_return for r in wfa_results.values()])
    avg_sharpe = np.mean([r.sharpe_ratio for r in wfa_results.values()])
    avg_dd = np.mean([r.max_drawdown for r in wfa_results.values()])
    
    print(f"Average annualized return: {avg_return:.2%}")
    print(f"Average Sharpe ratio: {avg_sharpe:.4f}")
    print(f"Average max drawdown: {avg_dd:.2%}")
    
    # Show period-by-period results
    print("\\nPeriod-by-period results:")
    for period, metrics in wfa_results.items():
        print(f"{period}: Return={metrics.annualized_return:.2%}, Sharpe={metrics.sharpe_ratio:.2f}")
    
    return wfa_results

def demo_monte_carlo():
    """Demonstrate Monte Carlo simulation"""
    print("\\n" + "=" * 60)
    print("DEMO 5: Monte Carlo Simulation")
    print("=" * 60)
    
    # Create sample data
    data = create_sample_data('2020-01-01', '2024-01-01', '1D')
    
    # Configure backtester
    config = BacktestConfig(initial_capital=100000)
    backtester = Backtester(config)
    
    # First run a regular backtest to get baseline
    strategy = SMAStrategy(20, 50)
    base_result = backtester.run_backtest(data, strategy)
    
    print("Running Monte Carlo simulation (1000 iterations)...")
    mc_results = backtester.monte_carlo_simulation(data, strategy, 1000)
    
    # Analyze results
    final_values = mc_results['cumulative_returns'][:, -1] * config.initial_capital
    
    print(f"Baseline final value: ${base_result['equity_curve'].iloc[-1]:,.2f}")
    print(f"Monte Carlo mean final value: ${mc_results['mean_path'][-1] * config.initial_capital:,.2f}")
    print(f"Monte Carlo median final value: ${np.median(final_values):,.2f}")
    print(f"5th percentile: ${np.percentile(final_values, 5):,.2f}")
    print(f"95th percentile: ${np.percentile(final_values, 95):,.2f}")
    print(f"Probability of profit: {(final_values > config.initial_capital).mean():.2%}")
    print(f"Value at Risk (5%): ${config.initial_capital - np.percentile(final_values, 5):,.2f}")
    
    return mc_results

def demo_stress_testing():
    """Demonstrate stress testing"""
    print("\\n" + "=" * 60)
    print("DEMO 6: Stress Testing")
    print("=" * 60)
    
    # Create sample data
    data = create_sample_data('2020-01-01', '2024-01-01', '1D')
    
    # Configure backtester
    config = BacktestConfig(initial_capital=100000)
    backtester = Backtester(config)
    
    # Test strategy
    strategy = SMAStrategy(20, 50)
    
    print("Running stress test scenarios...")
    stress_results = backtester.stress_test(data, strategy)
    
    # Base case
    base_result = backtester.run_backtest(data, strategy)
    base_return = base_result['performance_metrics'].total_return
    
    print(f"\\nScenario Analysis:")
    print(f"Baseline return: {base_return:.2%}")
    
    for scenario_name, metrics in stress_results.items():
        print(f"{scenario_name}: {metrics.total_return:.2%} (vs {base_return:.2%})")
        
    return stress_results

def demo_comprehensive_report():
    """Demonstrate comprehensive report generation"""
    print("\\n" + "=" * 60)
    print("DEMO 7: Comprehensive Report Generation")
    print("=" * 60)
    
    # Create sample data
    data = create_sample_data('2020-01-01', '2024-01-01', '1D')
    
    # Configure backtester
    config = BacktestConfig(initial_capital=100000)
    backtester = Backtester(config)
    
    # Run multiple strategies
    strategies = [SMAStrategy(20, 50), RSIStrategy(14, 30, 70)]
    
    report_generator = ReportGenerator()
    
    for strategy in strategies:
        print(f"Generating report for {strategy.name}...")
        
        # Run backtest
        result = backtester.run_backtest(data, strategy)
        
        # Generate comprehensive report
        additional_data = {
            'parameter_sensitivity': 'High' if strategy.name == 'RSI_MeanReversion' else 'Medium',
            'recommended_frequency': 'Daily',
            'risk_level': 'Medium'
        }
        
        report_path = report_generator.generate_report(
            backtester, strategy.name, additional_data
        )
        print(f"Report saved: {report_path}")
    
    return True

def main():
    """Run all demonstrations"""
    print("COMPREHENSIVE BACKTESTER DEMONSTRATION")
    print("=====================================")
    print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    try:
        # Run all demos
        demo_sample_data()
        demo_real_data()
        demo_optimization()
        demo_walk_forward()
        demo_monte_carlo()
        demo_stress_testing()
        demo_comprehensive_report()
        
        print("\\n" + "=" * 60)
        print("ALL DEMONSTRATIONS COMPLETED SUCCESSFULLY!")
        print("=" * 60)
        print(f"Check output/reports/ for generated reports and charts")
        
    except Exception as e:
        print(f"\\nError during demonstration: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()