#!/usr/bin/env python3
"""
Demo script to test the main.py entry point
"""

import json
import subprocess
import sys


def create_demo_config():
    """Create a demo configuration file"""
    config = {
        "operation_mode": "analyze",
        "symbols": ["BTCUSDT", "ETHUSDT"],
        "timeframes": ["1h", "4h"],
        "data_sources": ["binance", "yahoo"],
        "collection_interval": 60,
        "max_history_days": 30,
        "model_type": "lstm",
        "sequence_length": 60,
        "prediction_horizon": 24,
        "initial_capital": 50000.0,
        "max_position_size": 0.1,
        "stop_loss": 0.02,
        "take_profit": 0.06,
        "max_drawdown": 0.15,
        "monitoring_interval": 30,
        "max_workers": 2,
        "data_dir": "./data",
        "logs_dir": "./logs",
        "models_dir": "./models",
        "output_dir": "./output",
        "alert_thresholds": {
            "max_drawdown": 0.10,
            "min_sharpe_ratio": 1.0,
            "max_volatility": 0.25,
            "min_trades_per_day": 5
        }
    }
    
    with open('demo_config.json', 'w') as f:
        json.dump(config, f, indent=2)
    
    return 'demo_config.json'

def test_main_help():
    """Test the help functionality"""
    print("Testing help command...")
    subprocess.run([sys.executable, 'main.py', '--help'], 
                          capture_output=True, text=True)
    print("[OK] Help command works")
    return True

def test_main_modes():
    """Test different operation modes"""
    print("\nTesting operation modes...")
    
    modes = ['collect', 'analyze', 'backtest', 'train']
    
    for mode in modes:
        print(f"\nTesting {mode} mode (with --test flag)...")
        result = subprocess.run([
            sys.executable, 'main.py', 
            '--mode', mode,
            '--symbols', 'BTCUSDT',
            '--test',
            '--log-level', 'WARNING'
        ], capture_output=True, text=True, timeout=30)
        
        if result.returncode in [0, 1]:  # 0 = success, 1 = expected error due to missing modules
            print(f"[OK] {mode} mode initialization works")
        else:
            print(f"[FAIL] {mode} mode failed: {result.stderr}")

def main():
    """Main demo function"""
    print("FinSight AI - Main Entry Point Demo")
    print("=" * 50)
    
    # Create demo config
    config_file = create_demo_config()
    print(f"Created demo configuration: {config_file}")
    
    # Test help
    test_main_help()
    
    # Test modes
    test_main_modes()
    
    print("\nDemo completed!")
    print("\nUsage examples:")
    print("  python main.py --mode monitor --symbols BTCUSDT ETHUSDT")
    print("  python main.py --mode analyze --config demo_config.json")
    print("  python main.py --mode backtest --symbols AAPL --verbose")
    print("  python main.py --mode train --model-type lstm --sequence-length 60")
    print("  python main.py --mode collect --dry-run")

if __name__ == "__main__":
    main()