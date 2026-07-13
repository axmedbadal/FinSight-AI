#!/usr/bin/env python3
"""
Test script for data_collector.py

This script tests the DataCollector functionality with a small subset of data
to ensure all integrations work correctly.
"""

import asyncio
import sys
import os
from pathlib import Path

# Add workspace to path
sys.path.insert(0, '/workspace')

from data_collector import DataCollector

async def test_basic_functionality():
    """Test basic DataCollector functionality"""
    print("="*50)
    print("Testing DataCollector Basic Functionality")
    print("="*50)
    
    # Initialize collector
    collector = DataCollector(max_concurrent_requests=2)
    
    try:
        # Test 1: Binance ticker
        print("\n1. Testing Binance ticker...")
        ticker = await collector.fetch_binance_ticker('BTCUSDT')
        if ticker:
            print(f"✓ Binance BTCUSDT price: {ticker['price']}")
        else:
            print("✗ Failed to fetch Binance ticker")
        
        # Test 2: Binance klines
        print("\n2. Testing Binance klines...")
        klines = await collector.fetch_binance_klines('ETHUSDT', '1h', 5)
        if klines is not None and not klines.empty:
            print(f"✓ Binance ETHUSDT klines: {len(klines)} rows")
            print(f"  Columns: {list(klines.columns)}")
        else:
            print("✗ Failed to fetch Binance klines")
        
        # Test 3: Yahoo Finance quotes
        print("\n3. Testing Yahoo Finance quotes...")
        quotes = await collector.fetch_yahoo_quote(['AAPL', 'GOOGL'])
        if quotes is not None and not quotes.empty:
            print(f"✓ Yahoo quotes: {len(quotes)} rows")
            print(f"  Symbols: {quotes['symbol'].tolist()}")
        else:
            print("✗ Failed to fetch Yahoo quotes")
        
        # Test 4: Data validation
        print("\n4. Testing data validation...")
        test_df = klines if klines is not None else None
        if test_df is not None:
            validated_df = collector.validate_data(test_df, 'test')
            print(f"✓ Data validation: {len(test_df)} -> {len(validated_df)} rows")
        
        # Test 5: File saving
        print("\n5. Testing file saving...")
        if test_df is not None:
            filepath = collector.save_data(test_df, 'test_crypto', 'crypto')
            if filepath and Path(filepath).exists():
                print(f"✓ File saved: {filepath}")
            else:
                print("✗ Failed to save file")
        
        print("\n" + "="*50)
        print("Basic functionality tests completed!")
        print("="*50)
        
    except Exception as e:
        print(f"✗ Test failed with error: {str(e)}")
        import traceback
        traceback.print_exc()
    
    finally:
        await collector.cleanup()


async def test_apis_individually():
    """Test each API integration individually"""
    print("\n" + "="*50)
    print("Testing Individual API Integrations")
    print("="*50)
    
    collector = DataCollector(max_concurrent_requests=1)
    
    try:
        # Test Binance API
        print("\n[Testing Binance API]")
        ticker = await collector.fetch_binance_ticker('BTCUSDT')
        if ticker:
            print(f"✓ Binance ticker: {ticker}")
        
        # Test Yahoo Finance API
        print("\n[Testing Yahoo Finance API]")
        quotes = await collector.fetch_yahoo_quote(['AAPL'])
        if quotes is not None and not quotes.empty:
            print(f"✓ Yahoo quotes: {quotes.shape}")
        
        # Test Alpha Vantage API (comment out if no API key)
        print("\n[Testing Alpha Vantage API]")
        try:
            forex_data = await collector.fetch_alpha_vantage_forex('EUR', 'USD', '60min')
            if forex_data is not None and not forex_data.empty:
                print(f"✓ Alpha Vantage forex: {forex_data.shape}")
        except Exception as e:
            print(f"⚠ Alpha Vantage test skipped (may need API key): {str(e)}")
        
    except Exception as e:
        print(f"✗ API test failed: {str(e)}")
    
    finally:
        await collector.cleanup()


async def main():
    """Main test function"""
    print("Starting DataCollector Tests")
    print(f"Python version: {sys.version}")
    print(f"Working directory: {os.getcwd()}")
    
    # Test basic functionality
    await test_basic_functionality()
    
    # Test individual APIs
    await test_apis_individually()
    
    print("\n" + "="*50)
    print("All tests completed!")
    print("="*50)


if __name__ == '__main__':
    # Set event loop policy for Windows compatibility
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    
    # Run tests
    asyncio.run(main())