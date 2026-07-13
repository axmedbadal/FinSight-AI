#!/usr/bin/env python3
"""
News Analyzer Usage Examples
============================

This file demonstrates how to use the NewsAnalyzer in various scenarios.
Run these examples to understand the different capabilities.

Usage:
    python news_analyzer_examples.py [example_name]
    
Available examples:
    - basic: Basic news analysis
    - financial_focus: Focus on financial news
    - real_time_monitoring: Start real-time monitoring
    - batch_analysis: Analyze multiple batches
    - sentiment_analysis: Deep sentiment analysis
"""

import asyncio
import json
import sys
from pathlib import Path

# Add workspace to path
sys.path.append('/workspace')

from news_analyzer import NewsAnalyzer, load_config, background_news_monitor


async def example_basic_analysis():
    """Basic news analysis example."""
    print("=" * 60)
    print("BASIC NEWS ANALYSIS EXAMPLE")
    print("=" * 60)
    
    # Load configuration
    config = load_config('/workspace/config.json')
    
    # Initialize analyzer
    analyzer = NewsAnalyzer(config)
    
    # Run basic analysis
    results = await analyzer.run_analysis(
        newsapi_keywords=['finance', 'market', 'stock'],
        finviz_limit=20,
        relevance_threshold=0.3,
        save_to_file=True
    )
    
    print(f"\nResults:")
    print(f"- Total articles processed: {results['total_articles_processed']}")
    print(f"- High relevance articles: {results['high_relevance_articles']}")
    print(f"- Saved to: {results['saved_file']}")
    
    # Show sentiment summary
    if 'sentiment_summary' in results:
        summary = results['sentiment_summary']
        print(f"\nSentiment Analysis:")
        print(f"- Average sentiment: {summary.get('average_sentiment', 0):.3f}")
        print(f"- Sentiment trend: {summary.get('sentiment_trend', 'Unknown')}")


async def example_financial_focus():
    """Financial news analysis with specific focus."""
    print("=" * 60)
    print("FINANCIAL FOCUS ANALYSIS EXAMPLE")
    print("=" * 60)
    
    config = load_config('/workspace/config.json')
    analyzer = NewsAnalyzer(config)
    
    # Define financial keywords and categories
    financial_keywords = [
        'earnings', 'revenue', 'dividend', 'merger', 'acquisition',
        'IPO', 'stock split', 'bond', 'interest rate', 'federal reserve'
    ]
    
    financial_categories = ['business', 'economy']
    
    # Run focused analysis
    results = await analyzer.run_analysis(
        newsapi_keywords=financial_keywords,
        newsapi_categories=financial_categories,
        finviz_limit=30,
        relevance_threshold=0.4,  # Higher threshold for financial news
        save_to_file=True
    )
    
    print(f"\nFinancial Analysis Results:")
    print(f"- Articles processed: {results['total_articles_processed']}")
    print(f"- High relevance: {results['high_relevance_articles']}")
    print(f"- Sources: {results['sources']}")
    
    # Show ticker analysis
    if 'sentiment_summary' in results:
        ticker_analysis = results['sentiment_summary'].get('ticker_analysis', {})
        if ticker_analysis:
            print(f"\nTop Ticker Analysis:")
            most_mentioned = ticker_analysis.get('most_mentioned', {})
            if most_mentioned.get('ticker'):
                print(f"- Most mentioned: {most_mentioned['ticker']} ({most_mentioned['mentions']} times)")


async def example_batch_analysis():
    """Analyze multiple batches of news."""
    print("=" * 60)
    print("BATCH ANALYSIS EXAMPLE")
    print("=" * 60)
    
    config = load_config('/workspace/config.json')
    analyzer = NewsAnalyzer(config)
    
    # Define different analysis scenarios
    scenarios = [
        {
            'name': 'Market Movers',
            'keywords': ['market movers', 'top gainers', 'top losers'],
            'threshold': 0.5
        },
        {
            'name': 'Earnings Season',
            'keywords': ['earnings', 'quarterly results', 'revenue'],
            'threshold': 0.4
        },
        {
            'name': 'Breaking News',
            'keywords': ['breaking news', 'alert', 'urgent'],
            'threshold': 0.6
        }
    ]
    
    all_results = []
    
    for scenario in scenarios:
        print(f"\nAnalyzing: {scenario['name']}")
        
        results = await analyzer.run_analysis(
            newsapi_keywords=scenario['keywords'],
            finviz_limit=15,
            relevance_threshold=scenario['threshold'],
            save_to_file=True
        )
        
        results['scenario'] = scenario['name']
        all_results.append(results)
        
        print(f"- Articles: {results['total_articles_processed']}")
        print(f"- High relevance: {results['high_relevance_articles']}")
    
    # Summary
    print(f"\n" + "=" * 40)
    print("BATCH ANALYSIS SUMMARY")
    print("=" * 40)
    
    total_articles = sum(r['total_articles_processed'] for r in all_results)
    total_high_relevance = sum(r['high_relevance_articles'] for r in all_results)
    
    print(f"Total scenarios analyzed: {len(all_results)}")
    print(f"Total articles processed: {total_articles}")
    print(f"Total high relevance: {total_high_relevance}")
    
    # Show best performing scenario
    best_scenario = max(all_results, key=lambda x: x['high_relevance_articles'])
    print(f"Best scenario: {best_scenario['scenario']} ({best_scenario['high_relevance_articles']} articles)")


async def example_sentiment_analysis():
    """Deep sentiment analysis example."""
    print("=" * 60)
    print("DEEP SENTIMENT ANALYSIS EXAMPLE")
    print("=" * 60)
    
    config = load_config('/workspace/config.json')
    analyzer = NewsAnalyzer(config)
    
    # Run analysis with focus on sentiment
    results = await analyzer.run_analysis(
        newsapi_keywords=['stock market', 'financial crisis', 'economic outlook'],
        finviz_limit=25,
        relevance_threshold=0.2,  # Lower threshold to capture sentiment
        save_to_file=True
    )
    
    # Get detailed market sentiment summary
    sentiment_summary = await analyzer.get_market_sentiment_summary(hours_back=24)
    
    print(f"\nSentiment Analysis Results:")
    print(f"- Total articles analyzed: {sentiment_summary.get('total_articles', 0)}")
    print(f"- Average sentiment: {sentiment_summary.get('average_sentiment', 0):.3f}")
    print(f"- Sentiment trend: {sentiment_summary.get('sentiment_trend', 'Unknown')}")
    
    # Show category breakdown
    categories = sentiment_summary.get('categories', {})
    if categories:
        print(f"\nCategories:")
        for category, count in sorted(categories.items(), key=lambda x: x[1], reverse=True):
            print(f"- {category}: {count} articles")
    
    # Show ticker sentiment
    ticker_analysis = sentiment_summary.get('ticker_analysis', {})
    if ticker_analysis:
        print(f"\nTicker Sentiment:")
        
        most_mentioned = ticker_analysis.get('most_mentioned', {})
        if most_mentioned.get('ticker'):
            print(f"- Most mentioned: {most_mentioned['ticker']} ({most_mentioned['mentions']} mentions)")
        
        most_positive = ticker_analysis.get('most_positive', {})
        if most_positive.get('ticker'):
            print(f"- Most positive: {most_positive['ticker']} (sentiment: {most_positive['sentiment']:.3f})")
        
        most_negative = ticker_analysis.get('most_negative', {})
        if most_negative.get('ticker'):
            print(f"- Most negative: {most_negative['ticker']} (sentiment: {most_negative['sentiment']:.3f})")


async def example_real_time_monitoring():
    """Start real-time monitoring example."""
    print("=" * 60)
    print("REAL-TIME MONITORING EXAMPLE")
    print("=" * 60)
    
    config = load_config('/workspace/config.json')
    analyzer = NewsAnalyzer(config)
    
    print("Starting background monitoring...")
    print("This will run continuously and analyze news every 30 minutes.")
    print("Press Ctrl+C to stop.")
    
    try:
        # Start background monitoring
        await background_news_monitor(
            analyzer=analyzer,
            interval_minutes=30,  # Run every 30 minutes
            relevance_threshold=0.4
        )
    except KeyboardInterrupt:
        print("\nMonitoring stopped by user.")


async def example_database_querying():
    """Example of querying the article database."""
    print("=" * 60)
    print("DATABASE QUERYING EXAMPLE")
    print("=" * 60)
    
    config = load_config('/workspace/config.json')
    analyzer = NewsAnalyzer(config)
    
    # Run a quick analysis to populate database
    print("Running quick analysis to populate database...")
    await analyzer.run_analysis(
        newsapi_keywords=['market'],
        finviz_limit=10,
        relevance_threshold=0.3,
        save_to_file=False  # Don't save file for this example
    )
    
    # Query database for recent high-sentiment articles
    import sqlite3
    from datetime import datetime, timedelta
    
    print("\nQuerying database for recent high-sentiment articles...")
    
    try:
        with sqlite3.connect(analyzer.db_path) as conn:
            # Get articles from last 24 hours with positive sentiment
            cutoff_time = datetime.now() - timedelta(hours=24)
            cursor = conn.execute('''
                SELECT title, sentiment_score, relevance_score, published_at, category
                FROM articles 
                WHERE published_at >= ? AND sentiment_score > 0.3
                ORDER BY sentiment_score DESC
                LIMIT 10
            ''', (cutoff_time,))
            
            articles = cursor.fetchall()
            
            if articles:
                print(f"\nFound {len(articles)} high-sentiment articles:")
                for i, (title, sentiment, relevance, published, category) in enumerate(articles, 1):
                    print(f"{i}. [{sentiment:.3f}] {title[:60]}...")
                    print(f"   Category: {category}, Relevance: {relevance:.2f}, Published: {published}")
            else:
                print("No high-sentiment articles found in recent database.")
                
    except Exception as e:
        print(f"Error querying database: {e}")


def show_usage_instructions():
    """Show usage instructions."""
    print("=" * 60)
    print("NEWS ANALYZER USAGE EXAMPLES")
    print("=" * 60)
    
    print("\nAvailable examples:")
    examples = [
        ("basic", "Basic news analysis with default settings"),
        ("financial_focus", "Financial news analysis with specific keywords"),
        ("batch_analysis", "Analyze multiple scenarios in batch"),
        ("sentiment_analysis", "Deep sentiment analysis and market overview"),
        ("real_time_monitoring", "Start background real-time monitoring"),
        ("database_querying", "Query and analyze stored articles"),
        ("all", "Run all examples")
    ]
    
    for name, description in examples:
        print(f"  python {__file__} {name:<20} - {description}")
    
    print("\n" + "=" * 60)
    print("SETUP INSTRUCTIONS:")
    print("=" * 60)
    print("1. Copy config.json to your preferred location")
    print("2. Update NEWSAPI_KEY in config.json or environment variable")
    print("3. Install requirements: pip install -r news_analyzer_requirements.txt")
    print("4. Run example: python news_analyzer_examples.py basic")
    print("\nNote: Without NewsAPI key, only Finviz scraping will work.")


async def run_all_examples():
    """Run all available examples."""
    print("Running all examples...\n")
    
    examples = [
        example_basic_analysis,
        example_financial_focus,
        example_batch_analysis,
        example_sentiment_analysis,
        example_database_querying
    ]
    
    for example in examples:
        try:
            await example()
            print("\n" + "=" * 60 + "\n")
        except Exception as e:
            print(f"Error running example {example.__name__}: {e}")
            print("\n" + "=" * 60 + "\n")
    
    print("All examples completed!")


async def main():
    """Main function."""
    if len(sys.argv) < 2:
        show_usage_instructions()
        return
    
    example_name = sys.argv[1].lower()
    
    example_functions = {
        'basic': example_basic_analysis,
        'financial_focus': example_financial_focus,
        'batch_analysis': example_batch_analysis,
        'sentiment_analysis': example_sentiment_analysis,
        'real_time_monitoring': example_real_time_monitoring,
        'database_querying': example_database_querying,
        'all': run_all_examples
    }
    
    if example_name not in example_functions:
        print(f"Unknown example: {example_name}")
        show_usage_instructions()
        return
    
    try:
        await example_functions[example_name]()
    except KeyboardInterrupt:
        print("\nExample interrupted by user.")
    except Exception as e:
        print(f"Error running example: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())