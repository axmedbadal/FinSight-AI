#!/usr/bin/env python3
"""
Usage examples for data_collector.py

This script demonstrates various ways to use the DataCollector class
for collecting financial market data.
"""

import asyncio
import sys
import os
from pathlib import Path

# Add workspace to path
sys.path.insert(0, '/workspace')

from data_collector import DataCollector

async def example_crypto_collection():
    """Example: Collect cryptocurrency data"""
    print("\n" + "="*60)
    print("EXAMPLE 1: Cryptocurrency Data Collection")
    print("="*60)
    
    collector = DataCollector(max_concurrent_requests=3)
    
    try:
        # Collect data for specific cryptocurrencies
        crypto_symbols = ['BTCUSDT', 'ETHUSDT', 'ADAUSDT', 'DOTUSDT']
        intervals = ['1h', '4h']  # Multiple timeframes
        
        print(f"Collecting crypto data for: {crypto_symbols}")
        print(f"Timeframes: {intervals}")
        
        files = await collector.collect_crypto_data(
            symbols=crypto_symbols,
            intervals=intervals,
            limit=100  # Last 100 candles per timeframe
        )
        
        print(f"\n✓ Collection completed! Saved {len(files)} files:")
        for file in files:
            print(f"  - {Path(file).name}")
    
    except Exception as e:
        print(f"✗ Collection failed: {str(e)}")
    
    finally:
        await collector.cleanup()


async def example_stock_collection():
    """Example: Collect stock and index data"""
    print("\n" + "="*60)
    print("EXAMPLE 2: Stock and Index Data Collection")
    print("="*60)
    
    collector = DataCollector(max_concurrent_requests=2)
    
    try:
        # Collect data for major tech stocks
        stock_symbols = ['AAPL', 'GOOGL', 'MSFT', 'AMZN', 'TSLA']
        periods = ['6mo', '1y']  # 6 months and 1 year data
        
        print(f"Collecting stock data for: {stock_symbols}")
        print(f"Periods: {periods}")
        
        # Collect stock data
        stock_files = await collector.collect_stock_data(
            symbols=stock_symbols,
            periods=periods
        )
        
        print(f"\n✓ Stock collection completed! Saved {len(stock_files)} files")
        
        # Note: Index data is collected automatically in collect_stock_data()
        print("✓ Index data (S&P 500, NASDAQ, etc.) collected automatically")
        
        # List all saved files
        for file in stock_files:
            print(f"  - {Path(file).name}")
    
    except Exception as e:
        print(f"✗ Collection failed: {str(e)}")
    
    finally:
        await collector.cleanup()


async def example_forex_collection():
    """Example: Collect forex data"""
    print("\n" + "="*60)
    print("EXAMPLE 3: Forex Data Collection")
    print("="*60)
    
    collector = DataCollector(max_concurrent_requests=2)
    
    try:
        # Collect data for major forex pairs
        forex_pairs = ['EUR/USD', 'GBP/USD', 'USD/JPY', 'USD/CHF', 'AUD/USD']
        
        print(f"Collecting forex data for: {forex_pairs}")
        
        files = await collector.collect_forex_data(pairs=forex_pairs)
        
        print(f"\n✓ Collection completed! Saved {len(files)} files:")
        for file in files:
            print(f"  - {Path(file).name}")
    
    except Exception as e:
        print(f"✗ Collection failed: {str(e)}")
    
    finally:
        await collector.cleanup()


async def example_economic_indicators():
    """Example: Collect economic indicators"""
    print("\n" + "="*60)
    print("EXAMPLE 4: Economic Indicators Collection")
    print("="*60)
    
    collector = DataCollector(max_concurrent_requests=1)
    
    try:
        print("Collecting economic indicators (WTI, GDP, Inflation, etc.)...")
        
        files = await collector.collect_economic_indicators()
        
        print(f"\n✓ Collection completed! Saved {len(files)} files:")
        for file in files:
            print(f"  - {Path(file).name}")
        
        print("\nNote: Economic indicators require API key for full functionality")
    
    except Exception as e:
        print(f"✗ Collection failed: {str(e)}")
    
    finally:
        await collector.cleanup()


async def example_comprehensive_collection():
    """Example: Comprehensive data collection from all sources"""
    print("\n" + "="*60)
    print("EXAMPLE 5: Comprehensive Data Collection")
    print("="*60)
    
    collector = DataCollector(max_concurrent_requests=5)
    
    try:
        print("Collecting data from all sources (crypto, stocks, forex, indicators)...")
        print("This may take several minutes due to API rate limits...")
        
        results = await collector.collect_all_data()
        
        print(f"\n✓ Comprehensive collection completed!")
        print(f"Results summary:")
        total_files = 0
        for data_type, files in results.items():
            count = len(files)
            total_files += count
            print(f"  - {data_type.capitalize()}: {count} files")
        
        print(f"\nTotal files saved: {total_files}")
        print(f"Data saved to: /workspace/data/raw/")
    
    except Exception as e:
        print(f"✗ Comprehensive collection failed: {str(e)}")
    
    finally:
        await collector.cleanup()


async def example_custom_usage():
    """Example: Custom usage with specific requirements"""
    print("\n" + "="*60)
    print("EXAMPLE 6: Custom Usage")
    print("="*60)
    
    collector = DataCollector(max_concurrent_requests=2)
    
    try:
        # Custom collection for specific use case
        print("Custom usage example - collecting specific assets with specific parameters...")
        
        # Custom crypto symbols
        custom_crypto = ['BTCUSDT', 'ETHUSDT']
        custom_intervals = ['5m', '1h']  # Short-term timeframes
        
        # Custom stock symbols
        custom_stocks = ['AAPL', 'TSLA']
        custom_periods = ['3mo']  # Short-term period
        
        print(f"\nCustom crypto: {custom_crypto}, intervals: {custom_intervals}")
        print(f"Custom stocks: {custom_stocks}, periods: {custom_periods}")
        
        # Collect custom crypto data
        crypto_files = await collector.collect_crypto_data(
            symbols=custom_crypto,
            intervals=custom_intervals,
            limit=50  # Recent data only
        )
        
        # Collect custom stock data
        stock_files = await collector.collect_stock_data(
            symbols=custom_stocks,
            periods=custom_periods
        )
        
        print(f"\n✓ Custom collection completed!")
        print(f"Crypto files: {len(crypto_files)}")
        print(f"Stock files: {len(stock_files)}")
    
    except Exception as e:
        print(f"✗ Custom collection failed: {str(e)}")
    
    finally:
        await collector.cleanup()


async def main():
    """Main function to run all examples"""
    print("Data Collector Usage Examples")
    print("="*60)
    print("This script demonstrates various ways to use the DataCollector")
    print("All examples will collect real financial market data")
    print("="*60)
    
    # List of examples to run
    examples = [
        ("Basic Crypto Collection", example_crypto_collection),
        ("Stock and Index Collection", example_stock_collection),
        ("Forex Data Collection", example_forex_collection),
        ("Economic Indicators", example_economic_indicators),
        ("Comprehensive Collection", example_comprehensive_collection),
        ("Custom Usage", example_custom_usage),
    ]
    
    print(f"\nAvailable examples ({len(examples)}):")
    for i, (name, _) in enumerate(examples, 1):
        print(f"  {i}. {name}")
    
    print("\nRunning all examples...\n")
    
    # Run all examples
    for name, example_func in examples:
        try:
            print(f"\n{'='*20} {name} {'='*20}")
            await example_func()
            print(f"✓ {name} completed successfully")
            
            # Add delay between examples to respect rate limits
            await asyncio.sleep(2)
            
        except KeyboardInterrupt:
            print(f"\n⚠ Example '{name}' interrupted by user")
            break
        except Exception as e:
            print(f"✗ Example '{name}' failed: {str(e)}")
            continue
    
    print("\n" + "="*60)
    print("All examples completed!")
    print("Check /workspace/data/raw/ for collected data files")
    print("="*60)


if __name__ == '__main__':
    # Set event loop policy for Windows compatibility
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    
    # Run examples
    asyncio.run(main())