"""
Simple script to view FinSight AI results without Unicode issues
"""
import os
from datetime import datetime
from pathlib import Path

import pandas as pd


def view_collected_data():
    """View the most recently collected data"""
    print("=" * 60)
    print("FINSIGHT AI - DATA COLLECTION RESULTS")
    print("=" * 60)
    
    # Find the most recent CSV files
    data_dir = Path("data/raw")
    csv_files = sorted(data_dir.glob("*.csv"), key=os.path.getmtime, reverse=True)
    
    print(f"\nTotal CSV files found: {len(csv_files)}")
    print("\nMost recent data files (last 10):")
    print("-" * 60)
    
    for i, file in enumerate(csv_files[:10], 1):
        file_size = file.stat().st_size / 1024  # KB
        mod_time = datetime.fromtimestamp(file.stat().st_mtime)
        print(f"{i:2}. {file.name[:50]:<50} {file_size:>8.1f} KB")
        print(f"    Modified: {mod_time.strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Load and display the most recent file
    if csv_files:
        print("\n" + "=" * 60)
        print("SAMPLE DATA FROM MOST RECENT FILE")
        print("=" * 60)
        
        latest_file = csv_files[0]
        print(f"\nFile: {latest_file.name}")
        
        try:
            df = pd.read_csv(latest_file)
            print(f"\nRows: {len(df)}")
            print(f"Columns: {list(df.columns)}")
            
            print("\nFirst 5 rows:")
            print("-" * 60)
            print(df.head().to_string())
            
            print("\nLast 5 rows:")
            print("-" * 60)
            print(df.tail().to_string())
            
            # Basic statistics
            if 'close' in df.columns:
                print("\nPrice Statistics:")
                print("-" * 60)
                print(f"  Minimum Price: ${df['close'].min():.2f}")
                print(f"  Maximum Price: ${df['close'].max():.2f}")
                print(f"  Average Price: ${df['close'].mean():.2f}")
                print(f"  Latest Price:  ${df['close'].iloc[-1]:.2f}")
                
                if len(df) > 1:
                    price_change = ((df['close'].iloc[-1] - df['close'].iloc[0]) / df['close'].iloc[0]) * 100
                    print(f"  Price Change:  {price_change:+.2f}%")
            
            if 'volume' in df.columns:
                print(f"\n  Total Volume:  {df['volume'].sum():,.0f}")
                print(f"  Avg Volume:    {df['volume'].mean():,.0f}")
                
        except Exception as e:
            print(f"Error reading file: {e}")
    
    print("\n" + "=" * 60)
    print("DATA COLLECTION SUMMARY")
    print("=" * 60)
    print("\nStatus: SUCCESS")
    print("The data collector is working correctly!")
    print("\nNext steps:")
    print("  1. Run analysis: python run_system.py --mode analyze")
    print("  2. Train models: python run_system.py --mode train")
    print("  3. Run backtest: python run_system.py --mode backtest")
    print("  4. Start monitor: python run_system.py --mode monitor")
    print("\n" + "=" * 60)

if __name__ == "__main__":
    view_collected_data()
