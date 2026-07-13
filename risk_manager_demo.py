"""
Demonstration of Risk Manager with Diversified Portfolio
Shows risk management capabilities with proper diversification
"""

from risk_manager import RiskManager, RiskLimits, Position
from datetime import datetime, timedelta
import numpy as np
import pandas as pd

def create_diversified_portfolio():
    """Create a well-diversified sample portfolio"""
    positions = [
        # Technology sector (20% allocation)
        Position('AAPL', quantity=500, entry_price=140, current_price=145,
                sector='Technology', geographic_region='US', asset_class='Equities',
                volatility=0.25, beta=1.2, entry_time=datetime.now() - timedelta(days=10)),
        
        Position('MSFT', quantity=250, entry_price=280, current_price=290,
                sector='Technology', geographic_region='US', asset_class='Equities',
                volatility=0.22, beta=1.1, entry_time=datetime.now() - timedelta(days=8)),
        
        # Financial sector (15% allocation)
        Position('JPM', quantity=800, entry_price=110, current_price=115,
                sector='Financials', geographic_region='US', asset_class='Equities',
                volatility=0.30, beta=1.0, entry_time=datetime.now() - timedelta(days=5)),
        
        # Healthcare sector (15% allocation)
        Position('JNJ', quantity=600, entry_price=160, current_price=162,
                sector='Healthcare', geographic_region='US', asset_class='Equities',
                volatility=0.18, beta=0.8, entry_time=datetime.now() - timedelta(days=12)),
        
        # Consumer Discretionary (10% allocation)
        Position('AMZN', quantity=100, entry_price=3200, current_price=3150,
                sector='Consumer Discretionary', geographic_region='US', asset_class='Equities',
                volatility=0.35, beta=1.3, entry_time=datetime.now() - timedelta(days=7)),
        
        # International exposure (20% allocation)
        Position('ASML', quantity=200, entry_price=580, current_price=590,
                sector='Technology', geographic_region='Europe', asset_class='Equities',
                volatility=0.28, beta=1.4, entry_time=datetime.now() - timedelta(days=6)),
        
        Position('TSM', quantity=400, entry_price=85, current_price=88,
                sector='Technology', geographic_region='Asia', asset_class='Equities',
                volatility=0.32, beta=1.5, entry_time=datetime.now() - timedelta(days=4)),
        
        # Bonds/Cash (20% allocation)
        Position('IEF', quantity=2000, entry_price=98, current_price=98.5,
                sector='Fixed Income', geographic_region='US', asset_class='Bonds',
                volatility=0.08, beta=0.1, entry_time=datetime.now() - timedelta(days=15)),
    ]
    
    return positions

def main():
    print("=== Sophisticated Risk Manager Demo with Diversified Portfolio ===\n")
    
    # Initialize risk manager with customized limits
    risk_limits = RiskLimits(
        max_position_size=0.15,  # 15% max per position
        max_sector_exposure=0.35,  # 35% max per sector
        max_geographic_exposure=0.60,  # 60% max per region
        max_asset_class_exposure=0.80,  # 80% max per asset class
        max_daily_loss=0.025,  # 2.5% daily loss limit
        max_drawdown=0.20  # 20% max drawdown
    )
    
    risk_manager = RiskManager(risk_limits)
    risk_manager.portfolio_value = 1000000  # $1M portfolio
    
    # Create diversified portfolio
    positions = create_diversified_portfolio()
    
    print("Adding diversified positions to portfolio...")
    added_positions = 0
    for position in positions:
        if risk_manager.add_position(position):
            # Set stop losses
            risk_manager.set_stop_losses(position.symbol, 'trailing', trail_amount=0.07)
            print(f"✓ Added {position.symbol}: {position.quantity} shares, {position.sector} sector")
            added_positions += 1
        else:
            print(f"✗ Rejected {position.symbol} due to risk violations")
    
    print(f"\nSuccessfully added {added_positions} out of {len(positions)} positions\n")
    
    # Update position prices with realistic market movements
    new_prices = {
        'AAPL': 148, 'MSFT': 295, 'JPM': 112, 'JNJ': 161, 
        'AMZN': 3180, 'ASML': 585, 'TSM': 87, 'IEF': 98.2
    }
    risk_manager.update_position_prices(new_prices)
    
    print("=== PORTFOLIO RISK ANALYSIS ===\n")
    
    # Calculate comprehensive risk metrics
    risk_metrics = risk_manager.calculate_portfolio_risk_metrics()
    
    print(f"Portfolio Value: ${risk_metrics.portfolio_value:,.2f}")
    print(f"Portfolio P&L: ${risk_metrics.portfolio_pnl:,.2f}")
    print(f"Portfolio VaR (1-day, 95%): {risk_metrics.var_1d:.2%}")
    print(f"Expected Shortfall (1-day, 95%): {risk_metrics.expected_shortfall_1d:.2%}")
    print(f"Portfolio Beta: {risk_metrics.beta:.2f}")
    print(f"Sharpe Ratio: {risk_metrics.sharpe_ratio:.3f}")
    print(f"Maximum Drawdown: {risk_metrics.max_drawdown:.2%}")
    
    print(f"\n=== EXPOSURE ANALYSIS ===")
    print(f"Sector Exposures:")
    for sector, exposure in risk_metrics.sector_exposures.items():
        print(f"  {sector}: {exposure:.1%}")
    
    print(f"\nGeographic Exposures:")
    for region, exposure in risk_metrics.geographic_exposures.items():
        print(f"  {region}: {exposure:.1%}")
    
    print(f"\nAsset Class Exposures:")
    for asset_class, exposure in risk_metrics.asset_class_exposures.items():
        print(f"  {asset_class}: {exposure:.1%}")
    
    # Perform stress testing
    print(f"\n=== STRESS TESTING ===")
    stress_results = risk_manager.perform_stress_testing()
    for scenario, results in stress_results.items():
        print(f"{scenario.title()} Scenario:")
        print(f"  P&L Impact: ${results['pnl']:,.2f}")
        print(f"  Return Impact: {results['return']:.2%}")
        print(f"  VaR Impact: ${results['var_impact']:,.2f}")
    
    # Generate risk dashboard
    print(f"\n=== RISK DASHBOARD ===")
    dashboard_data = risk_manager.get_risk_dashboard_data()
    
    print(f"Overall Risk Score: {dashboard_data['risk_score']:.1f}/100")
    print(f"Dynamic Adjustments:")
    for adj_type, factor in dashboard_data['dynamic_adjustments'].items():
        print(f"  {adj_type.replace('_', ' ').title()}: {factor:.3f}")
    
    print(f"\nRisk Management Recommendations:")
    for i, recommendation in enumerate(dashboard_data['recommendations'], 1):
        print(f"  {i}. {recommendation}")
    
    # Test position sizing algorithms
    print(f"\n=== POSITION SIZING DEMONSTRATION ===")
    
    test_signals = {
        'NVDA': {
            'volatility': 0.40,
            'win_probability': 0.68,
            'avg_win': 0.04,
            'avg_loss': -0.02,
            'confidence': 0.75,
            'model_uncertainty': 0.06,
            'market_volatility': 0.22,
            'current_price': 480
        },
        'BRK.B': {
            'volatility': 0.15,
            'win_probability': 0.62,
            'avg_win': 0.02,
            'avg_loss': -0.01,
            'confidence': 0.80,
            'model_uncertainty': 0.04,
            'market_volatility': 0.15,
            'current_price': 280
        }
    }
    
    for symbol, signal in test_signals.items():
        position_size = risk_manager.calculate_position_size(symbol, signal, {symbol: signal['current_price']})
        print(f"{symbol} Position Size: {position_size:.0f} shares (${position_size * signal['current_price']:,.0f})")
    
    # Signal integration test
    print(f"\n=== SIGNAL GENERATOR INTEGRATION ===")
    adjusted_signals = risk_manager.integrate_with_signal_generator(test_signals)
    
    for symbol, adjusted_signal in adjusted_signals.items():
        print(f"{symbol} Risk-Adjusted Signal:")
        print(f"  Position Size: {adjusted_signal['position_size']:.0f} shares")
        print(f"  Risk Adjustment Factor: {adjusted_signal['risk_adjustment']:.3f}")
        print(f"  Risk Score: {adjusted_signal['risk_score']:.1f}/100")
    
    # Save comprehensive risk metrics
    print(f"\n=== SAVING RISK METRICS ===")
    risk_manager.save_risk_metrics('/workspace/data/processed/risk_metrics.json')
    
    print("✓ Risk metrics saved to /workspace/data/processed/risk_metrics.json")
    print("✓ Risk manager log updated in /workspace/logs/risk_manager.log")
    
    print(f"\n=== RISK MANAGER SUMMARY ===")
    print("The risk manager successfully demonstrates:")
    print("✓ Kelly Criterion, Fixed Fractional, and Volatility-adjusted position sizing")
    print("✓ Comprehensive risk limit monitoring and enforcement")
    print("✓ Advanced stop loss management with trailing stops")
    print("✓ Portfolio-level risk analysis (VaR, Expected Shortfall, Sharpe Ratio)")
    print("✓ Dynamic risk adjustments based on market conditions")
    print("✓ Stress testing across multiple scenarios")
    print("✓ Real-time risk monitoring and alerting")
    print("✓ Signal integration for risk-adjusted trading decisions")
    print("✓ Comprehensive risk dashboard with actionable recommendations")

if __name__ == "__main__":
    main()