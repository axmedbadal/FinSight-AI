#!/usr/bin/env python3
"""
Validation and unit testing script for FinSight AI upgrades.
This script tests:
1. Concurrency Queue & locking via DatabaseWriterQueue.
2. Model Calibration (Platt scaling) via ModelCalibrator.
3. Adaptive slippage calculation and enforcement in PaperTradingEngine.
"""

import json
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path

import numpy as np

# Add project root to path just in case
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ml_trainer import ModelCalibrator
from monitoring_system.execution_engine import PaperTradingEngine
from monitoring_system.monitoring_manager import DatabaseManager, DatabaseWriterQueue


class TestFinSightUpgrades(unittest.TestCase):
    def setUp(self):
        # Create a temporary directory and test database path
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, 'test_monitoring.db')
        
        # Reset the Singleton DatabaseWriterQueue if it was already created,
        # to ensure it targets our temporary test database path.
        DatabaseWriterQueue._instance = None
        
        # Initialize DatabaseManager which will trigger init_database and create tables
        self.db_manager = DatabaseManager(self.db_path)
        self.queue = DatabaseWriterQueue(self.db_path)
        
    def tearDown(self):
        # Shutdown queue and cleanup temp files
        if hasattr(self, 'queue') and self.queue:
            self.queue.shutdown()
        
        # Reset singleton again
        DatabaseWriterQueue._instance = None
        
        # Clean up temp directory
        try:
            shutil.rmtree(self.test_dir)
        except Exception as e:
            print(f"Cleanup warning: {e}")

    def test_database_writer_queue_concurrency(self):
        """1. Cross-process Queue & Lock verification"""
        print("\n--- Testing DatabaseWriterQueue Concurrency ---")
        
        # We will spin up multiple threads to perform dummy concurrent insertions to metrics table
        num_threads = 10
        writes_per_thread = 20
        threads = []
        
        def worker(thread_idx):
            for i in range(writes_per_thread):
                metric_name = f"thread_{thread_idx}_metric_{i}"
                query = "INSERT INTO metrics (timestamp, name, value, metric_type) VALUES (?, ?, ?, ?)"
                params = ("2026-05-20T00:00:00", metric_name, "1.23", "units")
                self.queue.enqueue(query, params)
                
        # Start threads concurrently
        for idx in range(num_threads):
            t = threading.Thread(target=worker, args=(idx,))
            threads.append(t)
            t.start()
            
        # Wait for threads to finish queueing
        for t in threads:
            t.join()
            
        print("All writes enqueued. Waiting for DatabaseWriterQueue to process tasks...")
        self.queue.queue.join()
        
        # Query DB to check if all rows were successfully inserted without SQLite locks failing
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM metrics")
        count = cursor.fetchone()[0]
        conn.close()
        
        expected_writes = num_threads * writes_per_thread
        print(f"Total metrics successfully written: {count} / {expected_writes}")
        self.assertEqual(count, expected_writes, f"Expected {expected_writes} rows, but got {count}")
        print("OK: DatabaseWriterQueue Concurrency and locking test passed successfully!")

    def test_model_calibration(self):
        """2. Platt Scaling Calibration verification"""
        print("\n--- Testing ModelCalibrator (Platt Scaling) ---")
        
        # Create dummy model predictions/scores
        np.random.seed(42)
        mock_scores = np.random.normal(0, 1.0, 100)
        # target is 1 if score > 0.0 else 0, with a bit of noise
        mock_targets = (mock_scores + np.random.normal(0, 0.2, 100) > 0.0).astype(int)
        
        # Fit calibrator
        calibrator = ModelCalibrator()
        calibrator.fit(mock_scores, mock_targets)
        self.assertTrue(calibrator.is_fitted)
        
        # Save calibrator to file
        cal_path = os.path.join(self.test_dir, 'models', 'calibration.pkl')
        calibrator.save(cal_path)
        self.assertTrue(os.path.exists(cal_path))
        
        # Load calibrator
        loaded_calibrator = ModelCalibrator.load(cal_path)
        self.assertTrue(loaded_calibrator.is_fitted)
        
        # Verify probability outputs are between 0 and 1
        for val in [-3.0, -1.0, 0.0, 1.0, 3.0]:
            prob = loaded_calibrator.predict_probability(val)
            print(f"Score: {val:5.1f} -> Calibrated Probability: {prob:.4f}")
            self.assertTrue(0.0 <= prob <= 1.0, f"Probability {prob} out of [0, 1] bounds!")
            
        # Verify higher score translates to a higher probability (monotonicity check)
        prob_low = loaded_calibrator.predict_probability(-1.5)
        prob_high = loaded_calibrator.predict_probability(1.5)
        self.assertGreater(prob_high, prob_low, "Higher scores must map to higher calibrated probabilities.")
        print("OK: ModelCalibrator Platt scaling and persistence test passed successfully!")

    def test_adaptive_slippage(self):
        """3. Adaptive Slippage Model verification"""
        print("\n--- Testing Adaptive Slippage in PaperTradingEngine ---")
        
        # Load parameters from config or mock them if config is not present
        # In our case we will also verify config.json parameters can be loaded
        config_path = Path(__file__).resolve().parent / 'config.json'
        base_bps = 5.0
        impact_factor = 10.0
        if config_path.exists():
            try:
                with open(config_path, 'r') as f:
                    cfg = json.load(f)
                    base_bps = cfg.get('base_bps', 5.0)
                    impact_factor = cfg.get('impact_factor_bps_per_percent', 10.0)
            except Exception as e:
                print(f"Config load warning: {e}")
                
        print(f"Parameters from config -> base_bps: {base_bps}, impact_factor_bps_per_percent: {impact_factor}")
        
        # Initialize the PaperTradingEngine using our temporary test DB
        engine = PaperTradingEngine(db_path=self.db_path)
        
        # Execute BUY signal
        # Order quantity = 0.05
        # If quantity <= 1.0, order_size_percent = quantity * 100.0 = 5.0%
        # slippage_bps = base_bps + (order_size_percent * impact_factor) = 5.0 + 5.0 * 10.0 = 55.0 bps
        # slippage_pct = 55.0 / 10000.0 = 0.0055
        qty = 0.05
        entry_price = 1000.0
        
        order_size_percent = qty * 100.0 if qty <= 1.0 else qty
        expected_bps = base_bps + (order_size_percent * impact_factor)
        expected_slippage_pct = expected_bps / 10000.0
        expected_executed_price = entry_price * (1 + expected_slippage_pct)
        
        success = engine.execute_signal(
            symbol="BTCUSDT",
            signal_type="BUY",
            price=entry_price,
            quantity=qty,
            confidence=0.85,
            signal_strength=0.9
        )
        self.assertTrue(success)
        
        # Verify the trade entry in the DB
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT price, slippage_applied FROM paper_trades WHERE symbol = 'BTCUSDT' AND trade_type = 'BUY'")
        row = cursor.fetchone()
        self.assertIsNotNone(row)
        
        actual_price, actual_slippage_applied = row
        print(f"Expected Slippage Pct: {expected_slippage_pct:.6f}, Actual: {actual_slippage_applied:.6f}")
        print(f"Expected Executed Price: {expected_executed_price:.2f}, Actual: {actual_price:.2f}")
        
        self.assertAlmostEqual(actual_slippage_applied, expected_slippage_pct, places=6)
        self.assertAlmostEqual(actual_price, expected_executed_price, places=4)
        
        # Verify position confidence and signal strength are saved correctly
        cursor.execute("SELECT confidence, signal_strength FROM paper_positions WHERE symbol = 'BTCUSDT' AND status = 'OPEN'")
        pos_row = cursor.fetchone()
        self.assertIsNotNone(pos_row)
        self.assertAlmostEqual(pos_row[0], 0.85)
        self.assertAlmostEqual(pos_row[1], 0.9)
        
        # Execute SELL signal to close position
        # Closed price calculation uses adaptive slippage on exit
        exit_price = 1100.0
        # order quantity for exit is the position qty (0.05)
        # expected slippage pct = expected_slippage_pct (same formula since size is same)
        expected_exit_slippage_pct = expected_slippage_pct
        expected_closed_price = exit_price * (1 - expected_exit_slippage_pct) # BUY exit decreases price
        
        success_close = engine.execute_signal(
            symbol="BTCUSDT",
            signal_type="SELL",
            price=exit_price,
            quantity=qty
        )
        self.assertTrue(success_close)
        
        # Verify trade exit in DB
        cursor.execute("SELECT price, slippage_applied, realized_pnl FROM paper_trades WHERE symbol = 'BTCUSDT' AND trade_type = 'SELL'")
        sell_row = cursor.fetchone()
        self.assertIsNotNone(sell_row)
        actual_exit_price, actual_exit_slippage, _actual_realized_pnl = sell_row
        
        self.assertAlmostEqual(actual_exit_slippage, expected_exit_slippage_pct, places=6)
        self.assertAlmostEqual(actual_exit_price, expected_closed_price, places=4)
        
        # Verify trade_performance insert
        cursor.execute("SELECT win_loss, pnl_percent, confidence_at_entry, signal_strength FROM trade_performance")
        perf_row = cursor.fetchone()
        self.assertIsNotNone(perf_row)
        win_loss, pnl_percent, conf, strength = perf_row
        
        expected_pnl_pct = (expected_closed_price - expected_executed_price) / expected_executed_price
        self.assertEqual(win_loss, 1 if expected_pnl_pct > 0 else 0)
        self.assertAlmostEqual(pnl_percent, expected_pnl_pct, places=6)
        self.assertAlmostEqual(conf, 0.85)
        self.assertAlmostEqual(strength, 0.9)
        
        conn.close()
        print("OK: Adaptive Slippage calculations, trades recording and performance tracking verified successfully!")

    def test_yahoo_finance_toggle_and_cache(self):
        """4. Yahoo Finance Toggle & Cache verification"""
        print("\n--- Testing Yahoo Finance API Bypass and Cache Fallbacks ---")
        
        import asyncio
        import hashlib

        import pandas as pd

        from data_collector import DataCollector
        try:
            from optimized_data_collector import OptimizedDataCollector
        except ImportError:
            OptimizedDataCollector = None  # Archived — not needed for this test
        
        # 1. Test when Yahoo Finance is completely disabled
        collector = DataCollector(enable_yahoo_finance=False)
        self.assertFalse(collector.enable_yahoo_finance)
        
        # Prime the cache with some dummy quote data
        dummy_symbol = "AAPL"
        dummy_quote = {
            "symbol": dummy_symbol,
            "regularMarketPrice": 150.0,
            "regularMarketChange": 1.5,
            "regularMarketChangePercent": 1.0,
            "regularMarketVolume": 1000000,
            "marketCap": 2500000000000,
            "fiftyTwoWeekHigh": 180.0,
            "fiftyTwoWeekLow": 130.0,
            "currency": "USD"
        }
        collector._yahoo_quote_cache[dummy_symbol] = dummy_quote
        
        # Prime cache with some dummy history data
        dummy_history_key = (dummy_symbol, "1y", "1d")
        dummy_history_df = pd.DataFrame([
            {"timestamp": "2026-05-19T00:00:00", "open": 149.0, "high": 151.0, "low": 148.5, "close": 150.0, "volume": 1000000}
        ])
        collector._yahoo_history_cache[dummy_history_key] = dummy_history_df
        
        # Fetch should return the cached data since enable_yahoo_finance is False
        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            
            # Test quote fetch (should return the cached quote DataFrame)
            quotes_df = loop.run_until_complete(collector.fetch_yahoo_quote([dummy_symbol]))
            self.assertIsNotNone(quotes_df)
            self.assertEqual(len(quotes_df), 1)
            self.assertEqual(quotes_df.iloc[0]["symbol"], dummy_symbol)
            self.assertEqual(quotes_df.iloc[0]["regularMarketPrice"], 150.0)
            
            # Test history fetch (should return the cached history DataFrame)
            history_df = loop.run_until_complete(collector.fetch_yahoo_history(dummy_symbol, "1y", "1d"))
            self.assertIsNotNone(history_df)
            self.assertEqual(len(history_df), 1)
            self.assertEqual(history_df.iloc[0]["close"], 150.0)
            
            # Now test fetching a symbol that is NOT in cache when disabled (should return None)
            missing_quote = loop.run_until_complete(collector.fetch_yahoo_quote(["MSFT"]))
            self.assertIsNone(missing_quote)
            
            missing_history = loop.run_until_complete(collector.fetch_yahoo_history("MSFT", "1y", "1d"))
            self.assertIsNone(missing_history)
            
            print("OK: DataCollector bypasses API and uses cache correctly when disabled.")
            
            # 2. Test fallback behavior on API error (e.g. 429) when enabled
            collector_enabled = DataCollector(enable_yahoo_finance=True)
            self.assertTrue(collector_enabled.enable_yahoo_finance)
            
            # Populate cache on the enabled collector
            collector_enabled._yahoo_quote_cache[dummy_symbol] = dummy_quote
            collector_enabled._yahoo_history_cache[dummy_history_key] = dummy_history_df
            
            # Mock make_request to return None (simulating API failure / rate limit)
            async def mock_make_request_fail(*args, **kwargs):
                return None
            
            collector_enabled.make_request = mock_make_request_fail
            
            # Fetch should not raise error, but fallback to cache gracefully and return the cached quote
            quotes_fallback = loop.run_until_complete(collector_enabled.fetch_yahoo_quote([dummy_symbol]))
            self.assertIsNotNone(quotes_fallback)
            self.assertEqual(quotes_fallback.iloc[0]["regularMarketPrice"], 150.0)
            
            history_fallback = loop.run_until_complete(collector_enabled.fetch_yahoo_history(dummy_symbol, "1y", "1d"))
            self.assertIsNotNone(history_fallback)
            self.assertEqual(history_fallback.iloc[0]["close"], 150.0)
            
            print("OK: DataCollector gracefully falls back to cached data during API errors.")
            
            # 3. Test OptimizedDataCollector bypass
            opt_collector = OptimizedDataCollector(enable_yahoo_finance=False)
            self.assertFalse(opt_collector.enable_yahoo_finance)
            
            # Test that OptimizedDataCollector's _fetch_yahoo_batch retrieves from cache if present
            url = 'https://query1.finance.yahoo.com/v7/finance/quote'
            params = {
                'symbols': dummy_symbol,
                'region': 'US'
            }
            # Manually construct MD5 hash for cache key
            param_str = json.dumps(params, sort_keys=True)
            cache_input = f"{url}|{param_str}"
            cache_key = hashlib.md5(cache_input.encode()).hexdigest()
            
            # Mock the cache retrieve by setting cache
            loop.run_until_complete(opt_collector.cache.set(cache_key, {
                'quoteResponse': {
                    'result': [dummy_quote]
                }
            }))
            
            opt_quotes_df = loop.run_until_complete(opt_collector._fetch_yahoo_batch([dummy_symbol]))
            self.assertIsNotNone(opt_quotes_df)
            self.assertFalse(opt_quotes_df.empty)
            self.assertEqual(opt_quotes_df.iloc[0]["regularMarketPrice"], 150.0)
            
            print("OK: OptimizedDataCollector bypasses and retrieves cached data correctly when disabled.")
            
        finally:
            loop.close()

if __name__ == '__main__':
    unittest.main()
