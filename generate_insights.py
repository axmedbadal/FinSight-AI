#!/usr/bin/env python3
"""
FinSight AI - Generate Real-Time Insights
This script fetches the absolute latest market data for specified symbols,
passes the data through the FeatureEngineer and SignalGenerator, and outputs
a clean, easy-to-read report containing actionable trading insights.
"""

import asyncio
import pandas as pd
from datetime import datetime
import json

from data_collector import DataCollector
from feature_engineer import FeatureEngineer
from signal_generator import SignalGenerator

async def generate_insights_for_symbols(symbols, timeframes):
    print("=" * 70)
    print("FINSIGHT AI - MULTI-TIMEFRAME MARKET INSIGHTS")
    print(f"Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    # Initialize components
    collector = DataCollector(max_concurrent_requests=5)
    fe = FeatureEngineer()
    sg = SignalGenerator()

    for symbol in symbols:
        print(f"\n" + "*" * 40)
        print(f"Analyzing {symbol}")
        print("*" * 40)
        
        for tf in timeframes:
            print(f"\n--- Timeframe: {tf} ---")
            # 1. Fetch recent data
            df = await collector.fetch_binance_klines(symbol, interval=tf, limit=200)
        
            if df is None or df.empty:
                print(f"  [!] Failed to fetch data for {symbol} at {tf}")
                continue
                
            current_price = df['close'].iloc[-1]
            
            # 2. Generate Features
            try:
                features = fe.process_dataset(df.copy(), symbol=symbol, save_features=False)
            except Exception as e:
                print(f"  [!] Feature engineering failed: {e}")
                continue
                
            if features is None or features.empty:
                print(f"  [!] No features generated for {symbol}")
                continue

            # 3. Use SignalGenerator to get scores
            tech_score, tech_details = sg._calculate_technical_score(features)
            ml_score = sg._calculate_ml_score(features)
            market_regime = sg._detect_market_regime(features)
            
            # Combine scores (without sentiment)
            combined = (0.6 * tech_score) + (0.4 * ml_score)
            
            # Determine final signal
            if combined >= 0.6:
                recommendation = "STRONG BUY"
                color = "\033[92m" # Green
            elif combined >= 0.2:
                recommendation = "BUY"
                color = "\033[92m"
            elif combined <= -0.6:
                recommendation = "STRONG SELL"
                color = "\033[91m" # Red
            elif combined <= -0.2:
                recommendation = "SELL"
                color = "\033[91m"
            else:
                recommendation = "HOLD"
                color = "\033[93m" # Yellow
                
            reset_color = "\033[0m"
            
            # Generate Rationale
            rationale = sg._generate_rationale(None, tech_score, 0.0, ml_score, market_regime)
            
            # Position Sizing
            confidence = abs(combined)
            volatility = df['close'].pct_change().std()
            position_size = sg._calculate_position_size(confidence, volatility)
            
            # 4. Print Report
            print(f"  Price: ${current_price:,.4f} | Regime: {market_regime.value}")
            print(f"  Scores -> Tech: {tech_score:+.2f} | ML: {ml_score:+.2f} | Combined: {combined:+.2f}")
            print(f"  Rationale: {rationale}")
            if recommendation != "HOLD":
                print(f"  >> {color}{recommendation}{reset_color} (Size: {position_size:.1%})")
            else:
                print(f"  >> {color}{recommendation}{reset_color}")
        
    await collector.close_session()
    print("\n" + "=" * 70)
    print("End of Report")

if __name__ == "__main__":
    symbols = ['BTCUSDT', 'XRPUSDT', 'SOLUSDT']
    timeframes = ['5m', '15m', '1h', '4h', '1d']
    asyncio.run(generate_insights_for_symbols(symbols, timeframes))
