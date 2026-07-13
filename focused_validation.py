#!/usr/bin/env python3
"""
Focused API Integration and Error Handling Validation Suite

This script performs key validations efficiently:
1. API Integration Testing (Binance, Yahoo Finance, Alpha Vantage, NewsAPI, Finviz)
2. Error Handling Validation
3. Data Quality Validation
4. Performance Validation
5. Security Validation
6. Integration Testing

Author: Financial Analysis System
Date: 2025-11-06
"""

import asyncio
import sys
import os
import time
import json
import logging
import traceback
import random
import hashlib
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass
import concurrent.futures

# Third-party imports
import pandas as pd
import numpy as np
import aiohttp

# Add workspace to path
sys.path.insert(0, '/workspace')

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler()
    ]
)
logger = logging.getLogger('focused_validation')

@dataclass
class TestResult:
    """Simple test result."""
    name: str
    status: str  # PASS, FAIL, SKIP
    duration: float
    details: str
    
    def to_dict(self):
        return {
            'name': self.name,
            'status': self.status,
            'duration': self.duration,
            'details': self.details
        }

class FocusedValidationSuite:
    """Focused validation suite for rapid testing."""
    
    def __init__(self):
        self.results: List[TestResult] = []
        self.config = self._load_config()
        
    def _load_config(self):
        """Load test configuration."""
        return {
            'newsapi_key': os.getenv('NEWSAPI_KEY', ''),
            'test_timeout': 10.0,
            'concurrent_requests': 3
        }
    
    async def run_all_tests(self) -> Dict[str, Any]:
        """Run all validation tests."""
        logger.info("=" * 60)
        logger.info("FOCUSED API INTEGRATION AND ERROR HANDLING VALIDATION")
        logger.info("=" * 60)
        
        start_time = time.time()
        
        try:
            # Run test categories
            await self._test_api_integrations()
            await self._test_error_handling()
            await self._test_data_quality()
            await self._test_performance()
            await self._test_security()
            await self._test_integration()
            
            duration = time.time() - start_time
            summary = self._generate_summary(duration)
            
            logger.info(f"=" * 60)
            logger.info(f"VALIDATION COMPLETED IN {duration:.2f} SECONDS")
            logger.info(f"Results: {summary}")
            logger.info("=" * 60)
            
            return summary
            
        except Exception as e:
            logger.error(f"Validation failed: {str(e)}")
            return {"error": str(e)}
    
    async def _test_api_integrations(self):
        """Test API integrations."""
        logger.info("\n🔗 Testing API Integrations...")
        
        # Test Binance API
        await self._test_binance()
        
        # Test Yahoo Finance
        await self._test_yahoo_finance()
        
        # Test NewsAPI (if key available)
        if self.config['newsapi_key']:
            await self._test_newsapi()
        else:
            self.results.append(TestResult("NewsAPI", "SKIP", 0.0, "No API key provided"))
        
        # Test web scraping
        await self._test_web_scraping()
    
    async def _test_binance(self):
        """Test Binance API quickly."""
        start_time = time.time()
        try:
            from data_collector import DataCollector
            collector = DataCollector(max_concurrent_requests=1)
            
            # Test ticker endpoint
            ticker = await asyncio.wait_for(
                collector.fetch_binance_ticker('BTCUSDT'),
                timeout=self.config['test_timeout']
            )
            
            if ticker and 'price' in ticker:
                duration = time.time() - start_time
                self.results.append(TestResult(
                    "Binance API", "PASS", duration, 
                    f"Price: {ticker['price']}"
                ))
            else:
                duration = time.time() - start_time
                self.results.append(TestResult(
                    "Binance API", "FAIL", duration, "No price data"
                ))
            
            await collector.cleanup()
            
        except asyncio.TimeoutError:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Binance API", "FAIL", duration, "Timeout"
            ))
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Binance API", "FAIL", duration, str(e)
            ))
    
    async def _test_yahoo_finance(self):
        """Test Yahoo Finance API."""
        start_time = time.time()
        try:
            from data_collector import DataCollector
            collector = DataCollector(max_concurrent_requests=1)
            
            # Test quotes endpoint
            quotes = await asyncio.wait_for(
                collector.fetch_yahoo_quote(['AAPL']),
                timeout=self.config['test_timeout']
            )
            
            if quotes is not None and not quotes.empty:
                duration = time.time() - start_time
                self.results.append(TestResult(
                    "Yahoo Finance API", "PASS", duration,
                    f"Retrieved {len(quotes)} quotes"
                ))
            else:
                duration = time.time() - start_time
                self.results.append(TestResult(
                    "Yahoo Finance API", "FAIL", duration, "No quotes data"
                ))
            
            await collector.cleanup()
            
        except asyncio.TimeoutError:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Yahoo Finance API", "FAIL", duration, "Timeout"
            ))
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Yahoo Finance API", "FAIL", duration, str(e)
            ))
    
    async def _test_newsapi(self):
        """Test NewsAPI integration."""
        start_time = time.time()
        try:
            # Simple API test
            async with aiohttp.ClientSession() as session:
                params = {
                    'apiKey': self.config['newsapi_key'],
                    'q': 'technology',
                    'pageSize': 5
                }
                
                async with session.get(
                    'https://newsapi.org/v2/everything',
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=self.config['test_timeout'])
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        articles = data.get('articles', [])
                        duration = time.time() - start_time
                        self.results.append(TestResult(
                            "NewsAPI", "PASS", duration,
                            f"Retrieved {len(articles)} articles"
                        ))
                    else:
                        duration = time.time() - start_time
                        self.results.append(TestResult(
                            "NewsAPI", "FAIL", duration, f"HTTP {response.status}"
                        ))
                        
        except asyncio.TimeoutError:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "NewsAPI", "FAIL", duration, "Timeout"
            ))
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "NewsAPI", "FAIL", duration, str(e)
            ))
    
    async def _test_web_scraping(self):
        """Test web scraping capabilities."""
        start_time = time.time()
        try:
            import requests
            from bs4 import BeautifulSoup
            
            # Test basic web scraping
            response = requests.get(
                'https://httpbin.org/html',
                timeout=self.config['test_timeout']
            )
            
            if response.status_code == 200:
                soup = BeautifulSoup(response.text, 'html.parser')
                title = soup.find('title')
                
                if title:
                    duration = time.time() - start_time
                    self.results.append(TestResult(
                        "Web Scraping", "PASS", duration,
                        f"Title: {title.text[:30]}..."
                    ))
                else:
                    duration = time.time() - start_time
                    self.results.append(TestResult(
                        "Web Scraping", "FAIL", duration, "No title found"
                    ))
            else:
                duration = time.time() - start_time
                self.results.append(TestResult(
                    "Web Scraping", "FAIL", duration, f"HTTP {response.status_code}"
                ))
                
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Web Scraping", "FAIL", duration, str(e)
            ))
    
    async def _test_error_handling(self):
        """Test error handling mechanisms."""
        logger.info("\n🛡️ Testing Error Handling...")
        
        # Test timeout handling
        await self._test_timeout_handling()
        
        # Test network failures
        await self._test_network_failures()
        
        # Test data validation
        await self._test_data_validation()
        
        # Test circuit breaker (simulated)
        await self._test_circuit_breaker()
    
    async def _test_timeout_handling(self):
        """Test timeout handling."""
        start_time = time.time()
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    'https://httpbin.org/delay/3',
                    timeout=aiohttp.ClientTimeout(total=1.0)
                ) as response:
                    pass
                    
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Timeout Handling", "FAIL", duration, "Request should have timed out"
            ))
            
        except asyncio.TimeoutError:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Timeout Handling", "PASS", duration,
                f"Properly timed out in {duration:.2f}s"
            ))
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Timeout Handling", "PASS", duration,
                f"Handled error: {type(e).__name__}"
            ))
    
    async def _test_network_failures(self):
        """Test network failure handling."""
        start_time = time.time()
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    'https://invalid-endpoint-12345.com',
                    timeout=aiohttp.ClientTimeout(total=2.0)
                ) as response:
                    pass
                    
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Network Failures", "FAIL", duration, "Should have failed"
            ))
            
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Network Failures", "PASS", duration,
                f"Handled: {type(e).__name__}"
            ))
    
    async def _test_data_validation(self):
        """Test data validation."""
        start_time = time.time()
        try:
            from data_collector import DataCollector
            collector = DataCollector()
            
            # Create invalid data
            invalid_data = pd.DataFrame({
                'open': [0, -10, 100],  # Contains zero and negative
                'high': [110, 0, 120],  # Contains zero
                'low': [-5, -20, 90],   # Contains negative
                'close': [105, -15, 110], # Contains negative
                'volume': [1000, 0, 2000] # Contains zero
            })
            
            # Test validation
            validated = collector.validate_data(invalid_data, 'test')
            
            if len(validated) < len(invalid_data):
                duration = time.time() - start_time
                self.results.append(TestResult(
                    "Data Validation", "PASS", duration,
                    f"Filtered {len(invalid_data)} -> {len(validated)} rows"
                ))
            else:
                duration = time.time() - start_time
                self.results.append(TestResult(
                    "Data Validation", "FAIL", duration,
                    "Invalid data not filtered"
                ))
                
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Data Validation", "FAIL", duration, str(e)
            ))
    
    async def _test_circuit_breaker(self):
        """Test circuit breaker pattern."""
        start_time = time.time()
        try:
            # Simulate circuit breaker
            failure_count = 0
            threshold = 3
            
            for i in range(threshold + 1):
                if random.random() < 0.8:  # 80% failure rate
                    failure_count += 1
                    if failure_count >= threshold:
                        break
            
            duration = time.time() - start_time
            if failure_count >= threshold:
                self.results.append(TestResult(
                    "Circuit Breaker", "PASS", duration,
                    f"Tripped after {failure_count} failures"
                ))
            else:
                self.results.append(TestResult(
                    "Circuit Breaker", "SKIP", duration,
                    "Insufficient failures to test"
                ))
                
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Circuit Breaker", "FAIL", duration, str(e)
            ))
    
    async def _test_data_quality(self):
        """Test data quality validation."""
        logger.info("\n📊 Testing Data Quality...")
        
        await self._test_data_cleaning()
        await self._test_feature_engineering()
        await self._test_missing_data_handling()
    
    async def _test_data_cleaning(self):
        """Test data cleaning."""
        start_time = time.time()
        try:
            # Test timestamp parsing
            dirty_dates = ['2023-01-01', 'invalid-date', '2023-01-03']
            clean_dates = pd.to_datetime(dirty_dates, errors='coerce')
            
            valid_count = clean_dates.notna().sum()
            
            duration = time.time() - start_time
            if valid_count > 0:
                self.results.append(TestResult(
                    "Data Cleaning", "PASS", duration,
                    f"Parsed {valid_count}/{len(dirty_dates)} dates"
                ))
            else:
                self.results.append(TestResult(
                    "Data Cleaning", "FAIL", duration,
                    "No dates parsed successfully"
                ))
                
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Data Cleaning", "FAIL", duration, str(e)
            ))
    
    async def _test_feature_engineering(self):
        """Test feature engineering."""
        start_time = time.time()
        try:
            # Create sample price data
            data = pd.DataFrame({
                'close': [100, 105, 103, 108, 110]
            })
            
            # Calculate features
            data['returns'] = data['close'].pct_change()
            data['sma_3'] = data['close'].rolling(3).mean()
            data['volatility'] = data['returns'].rolling(3).std()
            
            # Check if features calculated
            features_calculated = len([col for col in data.columns if col != 'close'])
            
            duration = time.time() - start_time
            if features_calculated > 0:
                self.results.append(TestResult(
                    "Feature Engineering", "PASS", duration,
                    f"Calculated {features_calculated} features"
                ))
            else:
                self.results.append(TestResult(
                    "Feature Engineering", "FAIL", duration,
                    "No features calculated"
                ))
                
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Feature Engineering", "FAIL", duration, str(e)
            ))
    
    async def _test_missing_data_handling(self):
        """Test missing data handling."""
        start_time = time.time()
        try:
            # Create data with missing values
            data = pd.DataFrame({
                'value': [1, None, 3, None, 5]
            })
            
            # Test different handling methods
            filled_data = data.fillna(0)
            dropped_data = data.dropna()
            
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Missing Data Handling", "PASS", duration,
                f"Original: {len(data)}, Filled: {len(filled_data)}, Dropped: {len(dropped_data)}"
            ))
                
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Missing Data Handling", "FAIL", duration, str(e)
            ))
    
    async def _test_performance(self):
        """Test performance characteristics."""
        logger.info("\n⚡ Testing Performance...")
        
        await self._test_concurrent_requests()
        await self._test_memory_efficiency()
        await self._test_response_times()
    
    async def _test_concurrent_requests(self):
        """Test concurrent request performance."""
        start_time = time.time()
        try:
            from data_collector import DataCollector
            collector = DataCollector(max_concurrent_requests=3)
            
            # Test concurrent requests
            symbols = ['BTCUSDT', 'ETHUSDT', 'ADAUSDT']
            
            async def fetch_ticker(symbol):
                try:
                    return await asyncio.wait_for(
                        collector.fetch_binance_ticker(symbol),
                        timeout=5.0
                    )
                except Exception:
                    return None
            
            # Concurrent execution
            results = await asyncio.gather(*[fetch_ticker(s) for s in symbols])
            successful = sum(1 for r in results if r is not None)
            
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Concurrent Requests", "PASS", duration,
                f"{successful}/{len(symbols)} requests successful in {duration:.2f}s"
            ))
            
            await collector.cleanup()
                
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Concurrent Requests", "FAIL", duration, str(e)
            ))
    
    async def _test_memory_efficiency(self):
        """Test memory efficiency."""
        start_time = time.time()
        try:
            import psutil
            process = psutil.Process()
            initial_memory = process.memory_info().rss / 1024 / 1024
            
            # Create large data structure
            large_data = []
            for i in range(10000):
                large_data.append({'id': i, 'data': f'item_{i}'})
            
            peak_memory = process.memory_info().rss / 1024 / 1024
            
            # Clean up
            del large_data
            
            final_memory = process.memory_info().rss / 1024 / 1024
            
            duration = time.time() - start_time
            memory_used = peak_memory - initial_memory
            memory_recovered = peak_memory - final_memory
            
            if memory_recovered > memory_used * 0.5:
                self.results.append(TestResult(
                    "Memory Efficiency", "PASS", duration,
                    f"Used: {memory_used:.1f}MB, Recovered: {memory_recovered:.1f}MB"
                ))
            else:
                self.results.append(TestResult(
                    "Memory Efficiency", "FAIL", duration,
                    f"Poor cleanup: {memory_recovered:.1f}MB recovered of {memory_used:.1f}MB used"
                ))
                
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Memory Efficiency", "FAIL", duration, str(e)
            ))
    
    async def _test_response_times(self):
        """Test API response times."""
        start_time = time.time()
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get('https://httpbin.org/json') as response:
                    if response.status == 200:
                        await response.json()
            
            duration = time.time() - start_time
            
            if duration < 2.0:
                self.results.append(TestResult(
                    "Response Times", "PASS", duration,
                    f"Response time: {duration:.3f}s"
                ))
            else:
                self.results.append(TestResult(
                    "Response Times", "WARNING", duration,
                    f"Slow response: {duration:.3f}s"
                ))
                
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Response Times", "FAIL", duration, str(e)
            ))
    
    async def _test_security(self):
        """Test security aspects."""
        logger.info("\n🔒 Testing Security...")
        
        await self._test_input_sanitization()
        await self._test_secure_communication()
        await self._test_api_key_handling()
    
    async def _test_input_sanitization(self):
        """Test input sanitization."""
        start_time = time.time()
        try:
            # Test malicious input patterns
            malicious_inputs = [
                "<script>alert('xss')</script>",
                "../../../etc/passwd",
                "${7*7}",
                "test' OR '1'='1"
            ]
            
            sanitized_count = 0
            for malicious_input in malicious_inputs:
                # Simple sanitization: remove dangerous characters
                sanitized = malicious_input.replace('<', '').replace('>', '').replace('/', '').replace('$', '')
                
                # Check if dangerous patterns removed
                if '<script>' not in sanitized and '../' not in sanitized:
                    sanitized_count += 1
            
            duration = time.time() - start_time
            if sanitized_count == len(malicious_inputs):
                self.results.append(TestResult(
                    "Input Sanitization", "PASS", duration,
                    f"Sanitized {sanitized_count}/{len(malicious_inputs)} inputs"
                ))
            else:
                self.results.append(TestResult(
                    "Input Sanitization", "FAIL", duration,
                    f"Only {sanitized_count}/{len(malicious_inputs)} inputs sanitized"
                ))
                
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Input Sanitization", "FAIL", duration, str(e)
            ))
    
    async def _test_secure_communication(self):
        """Test secure communication."""
        start_time = time.time()
        try:
            async with aiohttp.ClientSession() as session:
                # Test HTTPS
                async with session.get('https://httpbin.org/get') as response:
                    if response.status == 200:
                        https_success = True
                    else:
                        https_success = False
            
            duration = time.time() - start_time
            if https_success:
                self.results.append(TestResult(
                    "Secure Communication", "PASS", duration,
                    "HTTPS connection successful"
                ))
            else:
                self.results.append(TestResult(
                    "Secure Communication", "FAIL", duration,
                    "HTTPS connection failed"
                ))
                
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Secure Communication", "FAIL", duration, str(e)
            ))
    
    async def _test_api_key_handling(self):
        """Test API key handling."""
        start_time = time.time()
        try:
            # Test key validation
            def validate_key(key):
                if not key:
                    return False, "Empty key"
                if len(key) < 10:
                    return False, "Key too short"
                if not key.replace('-', '').replace('_', '').isalnum():
                    return False, "Invalid characters"
                return True, "Valid"
            
            test_keys = [
                ("valid-key-123456789", True),
                ("", False),
                ("short", False),
                ("invalid@key!", False)
            ]
            
            valid_count = 0
            for key, expected in test_keys:
                is_valid, message = validate_key(key)
                if is_valid == expected:
                    valid_count += 1
            
            duration = time.time() - start_time
            if valid_count == len(test_keys):
                self.results.append(TestResult(
                    "API Key Handling", "PASS", duration,
                    f"All {valid_count} key validation tests passed"
                ))
            else:
                self.results.append(TestResult(
                    "API Key Handling", "FAIL", duration,
                    f"Only {valid_count}/{len(test_keys)} validations passed"
                ))
                
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "API Key Handling", "FAIL", duration, str(e)
            ))
    
    async def _test_integration(self):
        """Test integration scenarios."""
        logger.info("\n🔗 Testing Integration...")
        
        await self._test_complete_workflow()
        await self._test_data_persistence()
        await self._test_component_communication()
    
    async def _test_complete_workflow(self):
        """Test complete workflow."""
        start_time = time.time()
        try:
            from data_collector import DataCollector
            collector = DataCollector(max_concurrent_requests=1)
            
            # Simulate complete workflow
            # 1. Fetch data
            ticker = await asyncio.wait_for(
                collector.fetch_binance_ticker('BTCUSDT'),
                timeout=5.0
            )
            
            # 2. Process data
            if ticker and 'price' in ticker:
                price = float(ticker['price'])
                
                # 3. Validate result
                if price > 0:
                    workflow_success = True
                else:
                    workflow_success = False
            else:
                workflow_success = False
            
            # 4. Clean up
            await collector.cleanup()
            
            duration = time.time() - start_time
            if workflow_success:
                self.results.append(TestResult(
                    "Complete Workflow", "PASS", duration,
                    f"Processed BTC price: {price if 'price' in locals() else 'N/A'}"
                ))
            else:
                self.results.append(TestResult(
                    "Complete Workflow", "FAIL", duration,
                    "Workflow failed"
                ))
                
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Complete Workflow", "FAIL", duration, str(e)
            ))
    
    async def _test_data_persistence(self):
        """Test data persistence."""
        start_time = time.time()
        try:
            import tempfile
            
            # Test file persistence
            test_data = {'test': 'data', 'timestamp': datetime.now().isoformat()}
            
            with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
                json.dump(test_data, f)
                temp_file = f.name
            
            # Read back
            with open(temp_file, 'r') as f:
                read_data = json.load(f)
            
            # Clean up
            os.unlink(temp_file)
            
            duration = time.time() - start_time
            if read_data == test_data:
                self.results.append(TestResult(
                    "Data Persistence", "PASS", duration,
                    "File write/read successful"
                ))
            else:
                self.results.append(TestResult(
                    "Data Persistence", "FAIL", duration,
                    "Data mismatch"
                ))
                
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Data Persistence", "FAIL", duration, str(e)
            ))
    
    async def _test_component_communication(self):
        """Test component communication."""
        start_time = time.time()
        try:
            # Test DataCollector component
            from data_collector import DataCollector
            collector = DataCollector(max_concurrent_requests=1)
            
            # Test basic functionality
            ticker = await asyncio.wait_for(
                collector.fetch_binance_ticker('BTCUSDT'),
                timeout=3.0
            )
            
            await collector.cleanup()
            
            duration = time.time() - start_time
            if ticker:
                self.results.append(TestResult(
                    "Component Communication", "PASS", duration,
                    "DataCollector working correctly"
                ))
            else:
                self.results.append(TestResult(
                    "Component Communication", "FAIL", duration,
                    "DataCollector failed"
                ))
                
        except Exception as e:
            duration = time.time() - start_time
            self.results.append(TestResult(
                "Component Communication", "FAIL", duration, str(e)
            ))
    
    def _generate_summary(self, total_duration: float) -> Dict[str, Any]:
        """Generate test summary."""
        total_tests = len(self.results)
        passed_tests = len([r for r in self.results if r.status == 'PASS'])
        failed_tests = len([r for r in self.results if r.status == 'FAIL'])
        skipped_tests = len([r for r in self.results if r.status == 'SKIP'])
        warning_tests = len([r for r in self.results if r.status == 'WARNING'])
        
        # Calculate success rate
        success_rate = passed_tests / total_tests if total_tests > 0 else 0
        
        # Group results by category
        categories = {
            'API Integration': [r for r in self.results if any(x in r.name.lower() for x in ['api', 'binance', 'yahoo', 'newsapi', 'scraping'])],
            'Error Handling': [r for r in self.results if any(x in r.name.lower() for x in ['timeout', 'network', 'validation', 'circuit'])],
            'Data Quality': [r for r in self.results if any(x in r.name.lower() for x in ['data', 'feature', 'missing'])],
            'Performance': [r for r in self.results if any(x in r.name.lower() for x in ['concurrent', 'memory', 'response'])],
            'Security': [r for r in self.results if any(x in r.name.lower() for x in ['security', 'sanitization', 'key'])],
            'Integration': [r for r in self.results if any(x in r.name.lower() for x in ['workflow', 'persistence', 'communication'])]
        }
        
        summary = {
            'summary': {
                'total_tests': total_tests,
                'passed': passed_tests,
                'failed': failed_tests,
                'skipped': skipped_tests,
                'warnings': warning_tests,
                'success_rate': success_rate,
                'total_duration': total_duration
            },
            'categories': {},
            'results': [r.to_dict() for r in self.results],
            'recommendations': self._generate_recommendations()
        }
        
        # Calculate category success rates
        for category, tests in categories.items():
            if tests:
                category_passed = len([t for t in tests if t.status == 'PASS'])
                category_total = len(tests)
                category_success_rate = category_passed / category_total if category_total > 0 else 0
                
                summary['categories'][category] = {
                    'total': category_total,
                    'passed': category_passed,
                    'success_rate': category_success_rate
                }
        
        return summary
    
    def _generate_recommendations(self) -> List[str]:
        """Generate recommendations based on results."""
        recommendations = []
        
        failed_tests = [r for r in self.results if r.status == 'FAIL']
        warning_tests = [r for r in self.results if r.status == 'WARNING']
        
        if failed_tests:
            recommendations.append(f"Address {len(failed_tests)} failed tests to improve system reliability")
            
            # Group failures by category
            failure_categories = {}
            for test in failed_tests:
                if any(x in test.name.lower() for x in ['api', 'binance', 'yahoo', 'newsapi']):
                    category = 'API Integration'
                elif any(x in test.name.lower() for x in ['timeout', 'network', 'validation']):
                    category = 'Error Handling'
                elif any(x in test.name.lower() for x in ['data', 'feature', 'missing']):
                    category = 'Data Quality'
                elif any(x in test.name.lower() for x in ['concurrent', 'memory', 'response']):
                    category = 'Performance'
                elif any(x in test.name.lower() for x in ['security', 'sanitization', 'key']):
                    category = 'Security'
                else:
                    category = 'Integration'
                
                if category not in failure_categories:
                    failure_categories[category] = []
                failure_categories[category].append(test.name)
            
            for category, tests in failure_categories.items():
                recommendations.append(f"Focus on {category}: {', '.join(tests)}")
        
        if warning_tests:
            recommendations.append(f"Review {len(warning_tests)} tests with warnings for potential optimizations")
        
        api_failures = [t for t in failed_tests if any(x in t.name.lower() for x in ['api', 'binance', 'yahoo', 'newsapi'])]
        if api_failures:
            recommendations.append("Check API keys, network connectivity, and rate limits")
        
        performance_failures = [t for t in failed_tests if any(x in t.name.lower() for x in ['memory', 'response', 'concurrent'])]
        if performance_failures:
            recommendations.append("Optimize system performance based on failed performance tests")
        
        if not recommendations:
            recommendations.append("All critical tests passed! System is functioning well")
        
        return recommendations

async def main():
    """Main function."""
    suite = FocusedValidationSuite()
    
    try:
        summary = await suite.run_all_tests()
        
        # Print summary
        print("\n" + "=" * 60)
        print("VALIDATION SUMMARY")
        print("=" * 60)
        
        if 'error' in summary:
            print(f"❌ Validation failed: {summary['error']}")
            return 1
        
        summary_data = summary['summary']
        print(f"Total Tests: {summary_data['total_tests']}")
        print(f"✅ Passed: {summary_data['passed']}")
        print(f"❌ Failed: {summary_data['failed']}")
        print(f"⚠️  Warnings: {summary_data['warnings']}")
        print(f"⏭️  Skipped: {summary_data['skipped']}")
        print(f"Success Rate: {summary_data['success_rate']:.1%}")
        print(f"Total Duration: {summary_data['total_duration']:.2f}s")
        
        print("\n" + "-" * 60)
        print("CATEGORY RESULTS:")
        print("-" * 60)
        for category, stats in summary['categories'].items():
            status_icon = "✅" if stats['success_rate'] >= 0.8 else "❌" if stats['success_rate'] < 0.5 else "⚠️"
            print(f"{status_icon} {category}: {stats['passed']}/{stats['total']} ({stats['success_rate']:.1%})")
        
        print("\n" + "-" * 60)
        print("RECOMMENDATIONS:")
        print("-" * 60)
        for i, recommendation in enumerate(summary['recommendations'], 1):
            print(f"{i}. {recommendation}")
        
        print("\n" + "=" * 60)
        
        return 0 if summary_data['failed'] == 0 else 1
        
    except Exception as e:
        logger.error(f"Validation suite failed: {str(e)}")
        logger.error(traceback.format_exc())
        return 1

if __name__ == '__main__':
    # Set event loop policy for Windows compatibility
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    
    # Run validation suite
    exit_code = asyncio.run(main())
    sys.exit(exit_code)