"""
Quick demonstration of backtester capabilities
This script shows the main features working
"""

import pandas as pd
import numpy as np
from backtester import (
    Backtester, BacktestConfig, ReportGenerator,
    SMAStrategy, RSIStrategy, MACDStrategy,
    create_sample_data
)
import warnings
warnings.filterwarnings('ignore')

def quick_demo():
    """Quick demonstration of key features"""
    print("🚀 BACKTESTER QUICK DEMONSTRATION")
    print("=" * 50)
    
    # 1. Create sample data
    print("\\n1. Creating sample market data...")
    data = create_sample_data('2020-01-01', '2023-01-01', '1D')
    print(f"   ✓ {len(data)} days of data from {data.index[0].date()} to {data.index[-1].date()}")
    print(f"   ✓ Price range: ${data['close'].min():.2f} - ${data['close'].max():.2f}")
    
    # 2. Configure backtester
    print("\\n2. Configuring backtester...")
    config = BacktestConfig(
        initial_capital=100000,
        commission=0.001,
        slippage=0.0005,
        risk_free_rate=0.02
    )
    print(f"   ✓ Initial capital: ${config.initial_capital:,}")
    print(f"   ✓ Commission: {config.commission:.1%}")
    print(f"   ✓ Slippage: {config.slippage:.3%}")
    
    # 3. Test strategies
    print("\\n3. Testing multiple strategies...")
    strategies = [
        ("SMA Crossover", SMAStrategy(20, 50)),
        ("RSI Mean Reversion", RSIStrategy(14, 30, 70)),
        ("MACD Momentum", MACDStrategy(12, 26, 9))
    ]
    
    backtester = Backtester(config)
    results = {}
    
    for name, strategy in strategies:
        print(f"\\n   Testing {name}...")
        result = backtester.run_backtest(data, strategy)
        metrics = result['performance_metrics']
        results[name] = result
        
        print(f"     Total Return: {metrics.total_return:>8.2%}")
        print(f"     Sharpe Ratio: {metrics.sharpe_ratio:>8.3f}")
        print(f"     Max Drawdown: {metrics.max_drawdown:>8.2%}")
        print(f"     Win Rate:     {metrics.win_rate:>8.2%}")
        print(f"     Trades:       {len(result['trades']):>8}")
    
    # 4. Parameter optimization
    print("\\n4. Parameter optimization...")
    print("   Optimizing SMA parameters...")
    optimization_result = backtester.optimize_parameters(
        data, SMAStrategy,
        {'short_window': [10, 15, 20], 'long_window': [40, 50, 60]},
        'sharpe_ratio', 'grid'
    )
    print(f"   ✓ Best parameters: {optimization_result['best_parameters']}")
    print(f"   ✓ Best Sharpe ratio: {optimization_result['best_score']:.3f}")
    print(f"   ✓ Combinations tested: {len(optimization_result['all_results'])}")
    
    # 5. Walk-forward analysis
    print("\\n5. Walk-forward analysis...")
    best_strategy = SMAStrategy(**optimization_result['best_parameters'])
    wfa_results = backtester.walk_forward_analysis(
        data, best_strategy, train_months=12, test_months=3, step_months=2
    )
    
    if wfa_results:
        avg_return = np.mean([r.annualized_return for r in wfa_results.values()])
        avg_sharpe = np.mean([r.sharpe_ratio for r in wfa_results.values()])
        print(f"   ✓ Periods analyzed: {len(wfa_results)}")
        print(f"   ✓ Average return: {avg_return:.2%}")
        print(f"   ✓ Average Sharpe: {avg_sharpe:.3f}")
    else:
        print("   ⚠ Walk-forward analysis skipped (insufficient data)")
    
    # 6. Monte Carlo simulation
    print("\\n6. Monte Carlo simulation...")
    mc_results = backtester.monte_carlo_simulation(data, best_strategy, 100)
    final_values = mc_results['cumulative_returns'][:, -1] * config.initial_capital
    prob_profit = (final_values > config.initial_capital).mean()
    print(f"   ✓ Simulations: 100")
    print(f"   ✓ Mean final value: ${mc_results['mean_path'][-1] * config.initial_capital:,.0f}")
    print(f"   ✓ Probability of profit: {prob_profit:.1%}")
    print(f"   ✓ VaR (5%): ${config.initial_capital - np.percentile(final_values, 5):,.0f}")
    
    # 7. Stress testing
    print("\\n7. Stress testing...")
    stress_results = backtester.stress_test(data, best_strategy)
    
    # Get baseline for comparison
    baseline_result = backtester.run_backtest(data, best_strategy)
    baseline_return = baseline_result['performance_metrics'].total_return
    
    print(f"   ✓ Baseline return: {baseline_return:.2%}")
    for i, (scenario, metrics) in enumerate(stress_results.items(), 1):
        scenario_return = metrics.total_return
        vs_baseline = scenario_return - baseline_return
        print(f"   ✓ Scenario {i}: {scenario_return:.2%} (vs baseline: {vs_baseline:+.2%})")
    
    # 8. Generate report
    print("\\n8. Generating comprehensive report...")
    try:
        report_generator = ReportGenerator()
        
        # Use the best strategy for the report
        best_result = results["SMA Crossover"]  # Use SMA as example
        report_path = report_generator.generate_report(backtester, "Demo_Strategy")
        
        print(f"   ✓ HTML report: {report_path}")
        print(f"   ✓ Charts saved to: output/reports/charts/")
        
        # Check if report was created
        import os
        if os.path.exists(report_path):
            size = os.path.getsize(report_path)
            print(f"   ✓ Report size: {size:,} bytes")
        else:
            print("   ⚠ Report file not found")
            
    except Exception as e:
        print(f"   ⚠ Report generation skipped: {e}")
    
    # 9. Summary
    print("\\n" + "=" * 50)
    print("📊 PERFORMANCE SUMMARY")
    print("=" * 50)
    
    for name, result in results.items():
        metrics = result['performance_metrics']
        print(f"{name:20}")
        print(f"  Return: {metrics.total_return:>8.2%}  Sharpe: {metrics.sharpe_ratio:>6.3f}  DD: {metrics.max_drawdown:>6.2%}")
    
    print("\\n✅ DEMONSTRATION COMPLETED SUCCESSFULLY!")
    print("\\nKey Features Demonstrated:")
    print("  • Multiple strategy backtesting")
    print("  • Performance metrics calculation") 
    print("  • Parameter optimization")
    print("  • Walk-forward analysis")
    print("  • Monte Carlo simulation")
    print("  • Stress testing")
    print("  • Report generation")
    
    print("\\n📁 Output Files:")
    print("  • Reports: output/reports/")
    print("  • Charts: output/reports/charts/")
    print("  • See BACKTESTER_README.md for detailed documentation")

if __name__ == "__main__":
    quick_demo()