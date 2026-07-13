#!/usr/bin/env python3
"""
Report Writer Demo
==================

Demonstration script for the comprehensive report writer system.
Shows various ways to generate and customize reports.

Author: FinSight AI Trading System
Date: 2025-11-06
"""

import sys
sys.path.append('/workspace')

from report_writer import (
    ReportGenerator, 
    ReportConfig,
    create_sample_report
)
from datetime import datetime, timedelta
import json

def demo_basic_reporting():
    """Demonstrate basic report generation"""
    print("=== Basic Report Generation Demo ===")
    
    # Create configuration
    config = ReportConfig(
        report_title="Demo Trading Report",
        output_formats=['html', 'json'],
        output_directory="output/reports/",
        lookback_days=7,
        include_charts=True,
        email_distribution=False
    )
    
    # Initialize report generator
    generator = ReportGenerator(config)
    
    # Generate comprehensive report
    report_data = generator.generate_comprehensive_report()
    
    # Export reports
    html_file = generator.export_report_html(report_data)
    json_file = generator.export_report_json(report_data)
    
    print(f"Generated reports:")
    print(f"  HTML: {html_file}")
    print(f"  JSON: {json_file}")
    print()

def demo_daily_market_report():
    """Demonstrate daily market report generation"""
    print("=== Daily Market Report Demo ===")
    
    config = ReportConfig(
        report_title="Daily Market Analysis",
        output_formats=['html', 'json', 'pdf'],
        output_directory="output/reports/",
        sector_data_required=True
    )
    
    generator = ReportGenerator(config)
    
    # Generate market report for yesterday
    yesterday = datetime.now() - timedelta(days=1)
    market_report = generator.generate_daily_market_report(yesterday)
    
    print(f"Market report generated for: {market_report.date.strftime('%Y-%m-%d')}")
    print(f"  Top gainers: {len(market_report.top_gainers)}")
    print(f"  Top losers: {len(market_report.top_losers)}")
    print(f"  Market sentiment score: {market_report.market_sentiment.get('score', 'N/A')}")
    print(f"  Key news items: {len(market_report.key_news)}")
    
    # Export as JSON
    json_data = {
        'market_analysis': {
            'date': market_report.date.isoformat(),
            'top_gainers': market_report.top_gainers,
            'top_losers': market_report.top_losers,
            'market_sentiment': market_report.market_sentiment,
            'sector_performance': market_report.sector_performance,
            'volatility_metrics': market_report.volatility_metrics,
            'volume_analysis': market_report.volume_analysis
        }
    }
    
    filename = f"market_report_{yesterday.strftime('%Y%m%d')}.json"
    filepath = config.output_directory + filename
    
    with open(filepath, 'w') as f:
        json.dump(json_data, f, indent=2, default=str)
    
    print(f"  Saved to: {filepath}")
    print()

def demo_trading_signal_report():
    """Demonstrate trading signal report generation"""
    print("=== Trading Signal Report Demo ===")
    
    config = ReportConfig(
        report_title="Trading Signals Performance",
        output_formats=['html', 'json'],
        output_directory="output/reports/"
    )
    
    generator = ReportGenerator(config)
    
    # Generate trading signal report
    today = datetime.now()
    signal_report = generator.generate_trading_signal_report(today)
    
    print(f"Trading signal report generated for: {signal_report.date.strftime('%Y-%m-%d')}")
    print(f"  Signals generated: {signal_report.signals_generated}")
    print(f"  Signal accuracy: {signal_report.signal_accuracy:.2%}")
    print(f"  Daily return: {signal_report.portfolio_performance.get('daily_return', 0):.2%}")
    print(f"  Total P&L: ${signal_report.portfolio_performance.get('total_pnl', 0):,.2f}")
    
    # Export as JSON
    json_data = {
        'trading_signals': {
            'date': signal_report.date.isoformat(),
            'signals_generated': signal_report.signals_generated,
            'signal_accuracy': signal_report.signal_accuracy,
            'model_predictions': signal_report.model_predictions,
            'risk_metrics': signal_report.risk_metrics,
            'portfolio_performance': signal_report.portfolio_performance,
            'trades_summary': signal_report.trades_summary
        }
    }
    
    filename = f"signal_report_{today.strftime('%Y%m%d')}.json"
    filepath = config.output_directory + filename
    
    with open(filepath, 'w') as f:
        json.dump(json_data, f, indent=2, default=str)
    
    print(f"  Saved to: {filepath}")
    print()

def demo_performance_analytics():
    """Demonstrate performance analytics report"""
    print("=== Performance Analytics Demo ===")
    
    config = ReportConfig(
        report_title="Performance Analytics",
        output_formats=['html', 'json', 'pdf'],
        output_directory="output/reports/",
        lookback_days=30
    )
    
    generator = ReportGenerator(config)
    
    # Generate performance report
    today = datetime.now()
    performance_report = generator.generate_performance_analytics_report(today)
    
    print(f"Performance analytics generated for: {performance_report.date.strftime('%Y-%m-%d')}")
    print(f"  Daily P&L: ${performance_report.daily_pnl:,.2f}")
    print(f"  Cumulative returns: {performance_report.cumulative_returns:.2%}")
    print(f"  Sharpe ratio: {performance_report.sharpe_ratio:.2f}")
    print(f"  Max drawdown: {performance_report.max_drawdown:.2%}")
    print(f"  Win rate: {performance_report.win_rate:.2%}")
    
    # Export comprehensive performance report
    performance_data = {
        'performance_analytics': {
            'date': performance_report.date.isoformat(),
            'daily_pnl': performance_report.daily_pnl,
            'cumulative_returns': performance_report.cumulative_returns,
            'sharpe_ratio': performance_report.sharpe_ratio,
            'max_drawdown': performance_report.max_drawdown,
            'win_rate': performance_report.win_rate,
            'benchmark_comparison': performance_report.benchmark_comparison,
            'risk_adjusted_metrics': performance_report.risk_adjusted_metrics
        }
    }
    
    filename = f"performance_report_{today.strftime('%Y%m%d')}.json"
    filepath = config.output_directory + filename
    
    with open(filepath, 'w') as f:
        json.dump(performance_data, f, indent=2, default=str)
    
    print(f"  Saved to: {filepath}")
    
    # Also export as comprehensive HTML report
    html_file = generator.export_report_html(performance_data, f"performance_{today.strftime('%Y%m%d')}.html")
    print(f"  HTML report: {html_file}")
    print()

def demo_custom_formats():
    """Demonstrate custom report formats"""
    print("=== Custom Format Demo ===")
    
    # Create custom configuration
    config = ReportConfig(
        report_title="Custom Multi-Format Report",
        output_formats=['html', 'json', 'pdf'],
        output_directory="output/reports/",
        include_charts=True,
        include_tables=True,
        lookback_days=14,
        sector_data_required=True
    )
    
    generator = ReportGenerator(config)
    
    # Generate comprehensive report with custom settings
    report_data = generator.generate_comprehensive_report()
    
    # Add custom metadata
    report_data['custom_metadata'] = {
        'report_version': '2.0.0',
        'custom_notes': 'This is a custom report with enhanced analytics',
        'executive_summary': 'Strong performance this week with improved signal accuracy',
        'key_recommendations': [
            'Maintain current portfolio allocation',
            'Monitor Fed policy impacts',
            'Consider increasing position sizes in tech sector'
        ]
    }
    
    # Export in all formats
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    
    html_file = generator.export_report_html(report_data, f"custom_report_{timestamp}.html")
    json_file = generator.export_report_json(report_data, f"custom_report_{timestamp}.json")
    pdf_file = generator.export_report_pdf(report_data, f"custom_report_{timestamp}.pdf")
    
    print(f"Custom multi-format reports generated:")
    print(f"  HTML: {html_file}")
    print(f"  JSON: {json_file}")
    print(f"  PDF: {pdf_file}")
    print()

def demo_scheduled_reporting():
    """Demonstrate scheduled reporting capabilities"""
    print("=== Scheduled Reporting Demo ===")
    
    config = ReportConfig(
        report_title="Automated Daily Report",
        output_formats=['html', 'json'],
        output_directory="output/reports/",
        email_distribution=False,  # Set to True to enable email
        email_list=['trading-team@company.com'],
        lookback_days=7
    )
    
    generator = ReportGenerator(config)
    
    # Configure scheduling (would normally run continuously)
    schedule_config = {
        'daily_reports': True,
        'weekly_reports': True
    }
    
    generator.schedule_reports(schedule_config)
    
    print("Scheduled reporting configured:")
    print("  Daily reports at 8:00 AM and 6:00 PM")
    print("  Weekly reports on Mondays at 9:00 AM")
    print("  Note: In production, use run_scheduler() to start automated generation")
    print()
    
    # Generate immediate demo report
    report_data = generator.generate_comprehensive_report()
    generator.export_report_html(report_data, "scheduled_report_demo.html")
    print("Demo scheduled report generated: scheduled_report_demo.html")
    print()

def demo_integration_example():
    """Demonstrate integration with other system components"""
    print("=== System Integration Demo ===")
    
    config = ReportConfig(
        report_title="Integrated System Report",
        output_formats=['html', 'json'],
        output_directory="output/reports/",
        include_charts=True
    )
    
    generator = ReportGenerator(config)
    
    print("This report writer integrates with:")
    print("  ✓ Signal Generator - for signal performance analysis")
    print("  ✓ Backtester - for strategy validation")
    print("  ✓ Risk Manager - for risk metrics and analysis")
    print("  ✓ Data Collector - for market data aggregation")
    print("  ✓ Feature Engineer - for technical indicator analysis")
    print("  ✓ ML Trainer - for model performance tracking")
    print("  ✓ News Analyzer - for sentiment analysis")
    print("  ✓ Adaptive Retrainer - for model updates")
    
    # Generate sample integrated report
    report_data = generator.generate_comprehensive_report()
    filename = generator.export_report_html(report_data, "integration_demo.html")
    
    print(f"  Integration demo report: {filename}")
    print()

def run_all_demos():
    """Run all demonstration functions"""
    print("🚀 FinSight AI Report Writer Demonstrations")
    print("=" * 50)
    print()
    
    try:
        demo_basic_reporting()
        demo_daily_market_report()
        demo_trading_signal_report()
        demo_performance_analytics()
        demo_custom_formats()
        demo_scheduled_reporting()
        demo_integration_example()
        
        print("✅ All demonstrations completed successfully!")
        print()
        print("Generated Reports Directory:")
        print("  📁 output/reports/")
        print("  📊 All report formats are available for review")
        print()
        print("Next Steps:")
        print("  1. Review the generated HTML reports for interactive visualizations")
        print("  2. Check JSON files for API integration examples")
        print("  3. Configure email distribution for automated reports")
        print("  4. Set up scheduled reporting in production environment")
        
    except Exception as e:
        print(f"❌ Error running demonstrations: {e}")
        return 1
    
    return 0

if __name__ == "__main__":
    exit(run_all_demos())