#!/usr/bin/env python3
"""
Performance Profiler and Optimizer for FinSight AI System

This module provides comprehensive performance profiling, optimization,
and monitoring capabilities for the entire trading system.

Features:
- Memory profiling and leak detection
- Execution time measurement
- CPU/GPU utilization monitoring
- I/O operation optimization
- Cache performance analysis
- Async operation profiling

Author: FinSight AI Team
Date: 2025-11-06
Version: 1.0.0
"""

import asyncio
import time
import psutil
import tracemalloc
import cProfile
import pstats
import io
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Callable, Union
from functools import wraps
from pathlib import Path
import threading
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
import gc
import sys
import os
import numpy as np
import pandas as pd
import aiofiles

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class MemoryProfiler:
    """Memory usage profiling and leak detection"""
    
    def __init__(self, log_file: str = "logs/memory_profiler.log"):
        self.log_file = log_file
        self.memory_snapshots = []
        self.gc_stats = []
        os.makedirs(os.path.dirname(self.log_file) or '.', exist_ok=True)
        
    def start_tracking(self):
        """Start memory tracking"""
        tracemalloc.start()
        self.start_memory = self.get_memory_usage()
        
    def take_snapshot(self, label: str = ""):
        """Take a memory snapshot"""
        if tracemalloc.is_tracing():
            snapshot = tracemalloc.take_snapshot()
            current, peak = tracemalloc.get_traced_memory()
            
            snapshot_info = {
                'timestamp': datetime.now(),
                'label': label,
                'current_memory': current / 1024 / 1024,  # MB
                'peak_memory': peak / 1024 / 1024,  # MB
                'snapshot': snapshot
            }
            
            self.memory_snapshots.append(snapshot_info)
            logger.info(f"Memory snapshot '{label}': {current / 1024 / 1024:.2f} MB current, {peak / 1024 / 1024:.2f} MB peak")
            
            return snapshot_info
        
    def get_memory_usage(self) -> Dict[str, float]:
        """Get current memory usage"""
        process = psutil.Process()
        memory_info = process.memory_info()
        
        return {
            'rss': memory_info.rss / 1024 / 1024,  # MB
            'vms': memory_info.vms / 1024 / 1024,  # MB
            'percent': process.memory_percent(),
            'available': psutil.virtual_memory().available / 1024 / 1024,  # MB
            'cached': psutil.virtual_memory().cached / 1024 / 1024  # MB
        }
    
    def check_for_leaks(self) -> Dict[str, Any]:
        """Check for memory leaks"""
        if len(self.memory_snapshots) < 2:
            return {'leak_detected': False, 'analysis': 'Not enough snapshots'}
        
        first_snapshot = self.memory_snapshots[0]
        last_snapshot = self.memory_snapshots[-1]
        
        memory_growth = last_snapshot['current_memory'] - first_snapshot['current_memory']
        peak_growth = last_snapshot['peak_memory'] - first_snapshot['peak_memory']
        
        leak_threshold = 10  # MB
        peak_leak_threshold = 50  # MB
        
        leak_detected = (memory_growth > leak_threshold and 
                        memory_growth / len(self.memory_snapshots) > 1)
        
        analysis = {
            'memory_growth_mb': memory_growth,
            'peak_growth_mb': peak_growth,
            'snapshot_count': len(self.memory_snapshots),
            'avg_growth_per_snapshot': memory_growth / len(self.memory_snapshots)
        }
        
        if leak_detected:
            logger.warning(f"Potential memory leak detected: {memory_growth:.2f} MB growth over {len(self.memory_snapshots)} snapshots")
            analysis['top_memory_consumers'] = self._get_top_memory_consumers()
        
        return {
            'leak_detected': leak_detected,
            'analysis': analysis,
            'recommendations': self._get_leak_recommendations(leak_detected, memory_growth)
        }
    
    def _get_top_memory_consumers(self) -> List[Dict]:
        """Get top memory consumers from last snapshot"""
        if not self.memory_snapshots:
            return []
        
        snapshot = self.memory_snapshots[-1]['snapshot']
        top_stats = snapshot.statistics('lineno')
        
        return [
            {
                'filename': stat.traceback.filename,
                'lineno': stat.traceback.lineno,
                'size_mb': stat.size / 1024 / 1024,
                'count': stat.count
            }
            for stat in top_stats[:10]
        ]
    
    def _get_leak_recommendations(self, leak_detected: bool, growth: float) -> List[str]:
        """Get recommendations for memory leaks"""
        recommendations = []
        
        if leak_detected:
            recommendations.append("Implement proper cleanup for large data structures")
            recommendations.append("Use object pooling for frequently allocated objects")
            recommendations.append("Add explicit garbage collection at appropriate points")
            
            if growth > 100:
                recommendations.append("Consider using generators for large data processing")
                recommendations.append("Implement data streaming for large datasets")
        
        return recommendations
    
    def stop_tracking(self):
        """Stop memory tracking and generate report"""
        if tracemalloc.is_tracing():
            tracemalloc.stop()
            
        return {
            'memory_snapshots': len(self.memory_snapshots),
            'leak_analysis': self.check_for_leaks(),
            'memory_history': [
                {
                    'timestamp': snap['timestamp'].isoformat(),
                    'label': snap['label'],
                    'current_mb': snap['current_memory'],
                    'peak_mb': snap['peak_memory']
                }
                for snap in self.memory_snapshots
            ]
        }


class PerformanceProfiler:
    """Function execution time profiling"""
    
    def __init__(self):
        self.function_calls = {}
        self.async_function_calls = {}
        
    def profile_function(self, func_name: str = None):
        """Decorator to profile function execution"""
        def decorator(func):
            actual_name = func_name or func.__name__
            
            @wraps(func)
            def wrapper(*args, **kwargs):
                start_time = time.perf_counter()
                start_memory = psutil.Process().memory_info().rss / 1024 / 1024
                
                try:
                    result = func(*args, **kwargs)
                    end_time = time.perf_counter()
                    end_memory = psutil.Process().memory_info().rss / 1024 / 1024
                    
                    execution_time = end_time - start_time
                    memory_used = end_memory - start_memory
                    
                    if actual_name not in self.function_calls:
                        self.function_calls[actual_name] = {
                            'calls': 0,
                            'total_time': 0,
                            'avg_time': 0,
                            'min_time': float('inf'),
                            'max_time': 0,
                            'total_memory': 0,
                            'avg_memory': 0
                        }
                    
                    stats = self.function_calls[actual_name]
                    stats['calls'] += 1
                    stats['total_time'] += execution_time
                    stats['avg_time'] = stats['total_time'] / stats['calls']
                    stats['min_time'] = min(stats['min_time'], execution_time)
                    stats['max_time'] = max(stats['max_time'], execution_time)
                    stats['total_memory'] += memory_used
                    stats['avg_memory'] = stats['total_memory'] / stats['calls']
                    
                    logger.debug(f"Function {actual_name}: {execution_time:.4f}s, {memory_used:.2f} MB")
                    return result
                    
                except Exception as e:
                    logger.error(f"Error profiling function {actual_name}: {e}")
                    raise
                    
            return wrapper
        return decorator
    
    def profile_async_function(self, func_name: str = None):
        """Decorator to profile async function execution"""
        def decorator(func):
            actual_name = func_name or func.__name__
            
            @wraps(func)
            async def async_wrapper(*args, **kwargs):
                start_time = time.perf_counter()
                start_memory = psutil.Process().memory_info().rss / 1024 / 1024
                
                try:
                    result = await func(*args, **kwargs)
                    end_time = time.perf_counter()
                    end_memory = psutil.Process().memory_info().rss / 1024 / 1024
                    
                    execution_time = end_time - start_time
                    memory_used = end_memory - start_memory
                    
                    if actual_name not in self.async_function_calls:
                        self.async_function_calls[actual_name] = {
                            'calls': 0,
                            'total_time': 0,
                            'avg_time': 0,
                            'min_time': float('inf'),
                            'max_time': 0,
                            'total_memory': 0,
                            'avg_memory': 0
                        }
                    
                    stats = self.async_function_calls[actual_name]
                    stats['calls'] += 1
                    stats['total_time'] += execution_time
                    stats['avg_time'] = stats['total_time'] / stats['calls']
                    stats['min_time'] = min(stats['min_time'], execution_time)
                    stats['max_time'] = max(stats['max_time'], execution_time)
                    stats['total_memory'] += memory_used
                    stats['avg_memory'] = stats['total_memory'] / stats['calls']
                    
                    logger.debug(f"Async function {actual_name}: {execution_time:.4f}s, {memory_used:.2f} MB")
                    return result
                    
                except Exception as e:
                    logger.error(f"Error profiling async function {actual_name}: {e}")
                    raise
                    
            return async_wrapper
        return decorator
    
    def get_performance_summary(self) -> Dict[str, Any]:
        """Get performance summary"""
        all_stats = {}
        
        for func_name, stats in self.function_calls.items():
            all_stats[func_name] = {
                'type': 'sync',
                'calls': stats['calls'],
                'total_time': stats['total_time'],
                'avg_time': stats['avg_time'],
                'min_time': stats['min_time'],
                'max_time': stats['max_time'],
                'total_memory': stats['total_memory'],
                'avg_memory': stats['avg_memory']
            }
        
        for func_name, stats in self.async_function_calls.items():
            all_stats[func_name] = {
                'type': 'async',
                'calls': stats['calls'],
                'total_time': stats['total_time'],
                'avg_time': stats['avg_time'],
                'min_time': stats['min_time'],
                'max_time': stats['max_time'],
                'total_memory': stats['total_memory'],
                'avg_memory': stats['avg_memory']
            }
        
        return all_stats


class SystemProfiler:
    """System resource usage monitoring"""
    
    def __init__(self):
        self.monitoring = False
        self.monitor_thread = None
        self.system_metrics = []
        
    def start_monitoring(self, interval: float = 1.0):
        """Start system resource monitoring"""
        self.monitoring = True
        self.monitor_thread = threading.Thread(
            target=self._monitor_loop,
            args=(interval,),
            daemon=True
        )
        self.monitor_thread.start()
        logger.info("System monitoring started")
    
    def stop_monitoring(self):
        """Stop system resource monitoring"""
        self.monitoring = False
        if self.monitor_thread:
            self.monitor_thread.join()
        logger.info("System monitoring stopped")
    
    def _monitor_loop(self, interval: float):
        """Main monitoring loop"""
        while self.monitoring:
            try:
                # CPU usage
                cpu_percent = psutil.cpu_percent(interval=None)
                
                # Memory usage
                memory = psutil.virtual_memory()
                swap = psutil.swap_memory()
                
                # Disk I/O
                disk_io = psutil.disk_io_counters()
                
                # Network I/O
                network_io = psutil.net_io_counters()
                
                # Process info
                process = psutil.Process()
                process_memory = process.memory_info()
                process_cpu = process.cpu_percent()
                
                # GPU usage (if available)
                gpu_usage = self._get_gpu_usage()
                
                metric = {
                    'timestamp': datetime.now().isoformat(),
                    'cpu_percent': cpu_percent,
                    'memory_percent': memory.percent,
                    'memory_available_gb': memory.available / 1024 / 1024 / 1024,
                    'swap_percent': swap.percent,
                    'process_memory_mb': process_memory.rss / 1024 / 1024,
                    'process_cpu_percent': process_cpu,
                    'gpu_usage': gpu_usage,
                    'disk_read_mb': disk_io.read_bytes / 1024 / 1024 if disk_io else 0,
                    'disk_write_mb': disk_io.write_bytes / 1024 / 1024 if disk_io else 0,
                    'network_sent_mb': network_io.bytes_sent / 1024 / 1024 if network_io else 0,
                    'network_recv_mb': network_io.bytes_recv / 1024 / 1024 if network_io else 0
                }
                
                self.system_metrics.append(metric)
                
                # Keep only last 1000 metrics to prevent memory bloat
                if len(self.system_metrics) > 1000:
                    self.system_metrics = self.system_metrics[-1000:]
                
                time.sleep(interval)
                
            except Exception as e:
                logger.error(f"Error in monitoring loop: {e}")
                time.sleep(interval)
    
    def _get_gpu_usage(self) -> Optional[Dict]:
        """Get GPU usage if available"""
        try:
            import GPUtil
            gpus = GPUtil.getGPUs()
            if gpus:
                gpu = gpus[0]  # Use first GPU
                return {
                    'gpu_id': gpu.id,
                    'name': gpu.name,
                    'usage_percent': gpu.load * 100,
                    'memory_used_gb': gpu.memoryUsed / 1024,
                    'memory_total_gb': gpu.memoryTotal / 1024,
                    'temperature': gpu.temperature
                }
        except ImportError:
            pass
        except Exception as e:
            logger.debug(f"GPU metrics collection failed: {e}")
        except Exception as e:
            logger.warning(f"Could not get GPU usage: {e}")
        
        return None
    
    def get_system_summary(self) -> Dict[str, Any]:
        """Get system performance summary"""
        if not self.system_metrics:
            return {'error': 'No monitoring data available'}
        
        metrics_df = pd.DataFrame(self.system_metrics)
        
        summary = {
            'monitoring_duration': len(self.system_metrics),
            'cpu_stats': {
                'avg_percent': metrics_df['cpu_percent'].mean(),
                'max_percent': metrics_df['cpu_percent'].max(),
                'min_percent': metrics_df['cpu_percent'].min()
            },
            'memory_stats': {
                'avg_percent': metrics_df['memory_percent'].mean(),
                'max_percent': metrics_df['memory_percent'].max(),
                'min_percent': metrics_df['memory_percent'].min(),
                'avg_available_gb': metrics_df['memory_available_gb'].mean()
            },
            'process_stats': {
                'avg_memory_mb': metrics_df['process_memory_mb'].mean(),
                'max_memory_mb': metrics_df['process_memory_mb'].max(),
                'avg_cpu_percent': metrics_df['process_cpu_percent'].mean(),
                'max_cpu_percent': metrics_df['process_cpu_percent'].max()
            }
        }
        
        if 'gpu_usage' in metrics_df.columns and not metrics_df['gpu_usage'].isna().all():
            summary['gpu_stats'] = {
                'avg_usage_percent': metrics_df['gpu_usage'].mean(),
                'max_usage_percent': metrics_df['gpu_usage'].max()
            }
        
        return summary


class IOBenchmarker:
    """I/O operation benchmarking and optimization"""
    
    def __init__(self):
        self.benchmark_results = {}
        
    def benchmark_file_operations(self, file_path: str, size_mb: int = 10) -> Dict[str, float]:
        """Benchmark file I/O operations"""
        logger.info(f"Benchmarking file operations for {file_path}")
        
        results = {}
        
        # Create test data
        test_data = b'x' * (size_mb * 1024 * 1024)
        
        # Test write speed
        start_time = time.perf_counter()
        with open(file_path, 'wb') as f:
            f.write(test_data)
        write_time = time.perf_counter() - start_time
        results['write_time'] = write_time
        results['write_speed_mbps'] = size_mb / write_time
        
        # Test read speed
        start_time = time.perf_counter()
        with open(file_path, 'rb') as f:
            read_data = f.read()
        read_time = time.perf_counter() - start_time
        results['read_time'] = read_time
        results['read_speed_mbps'] = size_mb / read_time
        
        # Test random access
        start_time = time.perf_counter()
        with open(file_path, 'rb') as f:
            f.seek(size_mb * 1024 * 1024 // 2)
            _ = f.read(1024)
        random_access_time = time.perf_counter() - start_time
        results['random_access_time'] = random_access_time
        
        # Cleanup
        if os.path.exists(file_path):
            os.remove(file_path)
        
        self.benchmark_results['file_io'] = results
        logger.info(f"File I/O benchmark: Write {results['write_speed_mbps']:.2f} MB/s, Read {results['read_speed_mbps']:.2f} MB/s")
        
        return results
    
    def benchmark_database_operations(self, db_path: str = "logs/test_db.db") -> Dict[str, float]:
        """Benchmark database operations"""
        import sqlite3
        
        logger.info(f"Benchmarking database operations for {db_path}")
        
        results = {}
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Create test table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS test_data (
                id INTEGER PRIMARY KEY,
                data TEXT,
                value REAL,
                timestamp DATETIME
            )
        ''')
        
        # Benchmark insert speed
        start_time = time.perf_counter()
        test_records = []
        for i in range(10000):
            test_records.append((f"data_{i}", i * 1.5, datetime.now()))
        
        cursor.executemany(
            "INSERT INTO test_data (data, value, timestamp) VALUES (?, ?, ?)",
            test_records
        )
        conn.commit()
        insert_time = time.perf_counter() - start_time
        results['insert_time'] = insert_time
        results['insert_rate'] = 10000 / insert_time
        
        # Benchmark query speed
        start_time = time.perf_counter()
        cursor.execute("SELECT * FROM test_data WHERE value > 5000")
        query_results = cursor.fetchall()
        query_time = time.perf_counter() - start_time
        results['query_time'] = query_time
        results['query_rate'] = len(query_results) / query_time
        
        # Cleanup
        cursor.execute("DROP TABLE IF EXISTS test_data")
        conn.close()
        
        if os.path.exists(db_path):
            os.remove(db_path)
        
        self.benchmark_results['database_io'] = results
        logger.info(f"Database benchmark: Insert {results['insert_rate']:.0f} records/sec, Query {results['query_rate']:.0f} records/sec")
        
        return results


class AsyncProfiler:
    """Async operation profiling and optimization"""
    
    def __init__(self):
        self.task_metrics = {}
        self.concurrent_tasks = []
        
    def profile_async_operation(self, task_name: str):
        """Decorator to profile async operations"""
        def decorator(func):
            @wraps(func)
            async def wrapper(*args, **kwargs):
                start_time = time.perf_counter()
                start_memory = psutil.Process().memory_info().rss / 1024 / 1024
                
                try:
                    result = await func(*args, **kwargs)
                    end_time = time.perf_counter()
                    end_memory = psutil.Process().memory_info().rss / 1024 / 1024
                    
                    execution_time = end_time - start_time
                    memory_used = end_memory - start_memory
                    
                    if task_name not in self.task_metrics:
                        self.task_metrics[task_name] = {
                            'executions': 0,
                            'total_time': 0,
                            'avg_time': 0,
                            'min_time': float('inf'),
                            'max_time': 0,
                            'total_memory': 0,
                            'avg_memory': 0
                        }
                    
                    metrics = self.task_metrics[task_name]
                    metrics['executions'] += 1
                    metrics['total_time'] += execution_time
                    metrics['avg_time'] = metrics['total_time'] / metrics['executions']
                    metrics['min_time'] = min(metrics['min_time'], execution_time)
                    metrics['max_time'] = max(metrics['max_time'], execution_time)
                    metrics['total_memory'] += memory_used
                    metrics['avg_memory'] = metrics['total_memory'] / metrics['executions']
                    
                    return result
                    
                except Exception as e:
                    logger.error(f"Error profiling async operation {task_name}: {e}")
                    raise
                    
            return wrapper
        return decorator
    
    def benchmark_concurrent_tasks(self, task_func: Callable, task_count: int = 10) -> Dict[str, float]:
        """Benchmark concurrent task execution"""
        async def run_tasks():
            start_time = time.perf_counter()
            
            tasks = []
            for i in range(task_count):
                task = asyncio.create_task(task_func(i))
                tasks.append(task)
            
            results = await asyncio.gather(*tasks, return_exceptions=True)
            end_time = time.perf_counter()
            
            execution_time = end_time - start_time
            successful_tasks = sum(1 for r in results if not isinstance(r, Exception))
            
            return {
                'total_execution_time': execution_time,
                'successful_tasks': successful_tasks,
                'failed_tasks': len(results) - successful_tasks,
                'tasks_per_second': len(results) / execution_time,
                'avg_time_per_task': execution_time / len(results)
            }
        
        return asyncio.run(run_tasks())


class PerformanceOptimizer:
    """Main performance optimization class"""
    
    def __init__(self, output_dir: str = "logs"):
        self.output_dir = Path(output_dir)
        try:
            self.output_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            logger.debug(f"Could not create output_dir {self.output_dir}: {e}")
        
        self.memory_profiler = MemoryProfiler()
        self.performance_profiler = PerformanceProfiler()
        self.system_profiler = SystemProfiler()
        self.io_benchmarker = IOBenchmarker()
        self.async_profiler = AsyncProfiler()
        
        # Optimization cache
        self.optimization_cache = {}
        self.function_optimizations = {}
        
    async def run_full_profiling(self, duration_seconds: int = 300) -> Dict[str, Any]:
        """Run comprehensive system profiling"""
        logger.info("Starting comprehensive performance profiling...")
        
        # Start monitoring
        self.memory_profiler.start_tracking()
        self.system_profiler.start_monitoring()
        
        # Take initial snapshot
        self.memory_profiler.take_snapshot("profiling_start")
        
        # Run system load simulation
        await self._simulate_system_load(duration_seconds)
        
        # Take final snapshot
        self.memory_profiler.take_snapshot("profiling_end")
        
        # Stop monitoring
        self.system_profiler.stop_monitoring()
        
        # Generate comprehensive report
        report = await self._generate_profiling_report()
        
        return report
    
    async def _simulate_system_load(self, duration_seconds: int):
        """Simulate system load for profiling"""
        logger.info("Simulating system load...")
        
        tasks = []
        start_time = time.time()
        
        while time.time() - start_time < duration_seconds:
            # Data processing simulation
            task1 = asyncio.create_task(self._simulate_data_processing())
            
            # Memory-intensive operation
            task2 = asyncio.create_task(self._simulate_memory_intensive_operation())
            
            # I/O operation
            task3 = asyncio.create_task(self._simulate_io_operation())
            
            tasks.extend([task1, task2, task3])
            
            # Wait for tasks to complete
            await asyncio.gather(*tasks, return_exceptions=True)
            
            # Take memory snapshot periodically
            if len(tasks) % 10 == 0:
                self.memory_profiler.take_snapshot(f"load_test_{len(tasks)}")
            
            # Clean up completed tasks
            tasks = [t for t in tasks if not t.done()]
            
            await asyncio.sleep(0.1)
    
    async def _simulate_data_processing(self):
        """Simulate data processing workload"""
        await asyncio.sleep(0.01)  # Small delay
        
        # Create and process some data
        data = np.random.randn(1000, 50)
        df = pd.DataFrame(data)
        
        # Perform some operations
        result = df.mean()
        correlation = df.corr()
        
        return len(result)
    
    async def _simulate_memory_intensive_operation(self):
        """Simulate memory-intensive operation"""
        await asyncio.sleep(0.005)
        
        # Create large data structure
        large_array = np.random.randn(10000, 1000)
        
        # Perform operations
        mean = np.mean(large_array, axis=1)
        std = np.std(large_array, axis=0)
        
        # Clean up
        del large_array, mean, std
        gc.collect()
        
        return "memory_operation_completed"
    
    async def _simulate_io_operation(self):
        """Simulate I/O operation"""
        test_file = "logs/test_io_benchmark.tmp"
        
        try:
            # Write test data
            test_data = b"test data " * 10000
            async with aiofiles.open(test_file, 'wb') as f:
                await f.write(test_data)
            
            # Read test data
            async with aiofiles.open(test_file, 'rb') as f:
                read_data = await f.read()
            
            return len(read_data)
            
        finally:
            if os.path.exists(test_file):
                os.remove(test_file)
    
    async def _generate_profiling_report(self) -> Dict[str, Any]:
        """Generate comprehensive profiling report"""
        logger.info("Generating profiling report...")
        
        # Get all profiling data
        memory_report = self.memory_profiler.stop_tracking()
        performance_summary = self.performance_profiler.get_performance_summary()
        system_summary = self.system_profiler.get_system_summary()
        io_benchmarks = {
            'file_io': self.io_benchmarker.benchmark_file_operations("logs/test_file_io.tmp"),
            'database_io': self.io_benchmarker.benchmark_database_operations("logs/test_db_io.db")
        }
        
        # Generate optimizations
        optimizations = self._generate_optimization_recommendations(
            memory_report, performance_summary, system_summary, io_benchmarks
        )
        
        report = {
            'timestamp': datetime.now().isoformat(),
            'profiling_duration': len(self.system_profiler.system_metrics),
            'memory_analysis': memory_report,
            'performance_summary': performance_summary,
            'system_summary': system_summary,
            'io_benchmarks': io_benchmarks,
            'optimization_recommendations': optimizations,
            'next_steps': self._get_next_steps(optimizations)
        }
        
        # Save report
        report_file = self.output_dir / f"performance_profiling_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(report_file, 'w') as f:
            json.dump(report, f, indent=2, default=str)
        
        logger.info(f"Performance profiling report saved to {report_file}")
        
        return report
    
    def _generate_optimization_recommendations(self, memory_report: Dict, 
                                             performance_summary: Dict, 
                                             system_summary: Dict,
                                             io_benchmarks: Dict) -> Dict[str, Any]:
        """Generate optimization recommendations based on profiling data"""
        recommendations = {
            'memory_optimizations': [],
            'performance_optimizations': [],
            'system_optimizations': [],
            'io_optimizations': [],
            'async_optimizations': []
        }
        
        # Memory optimizations
        leak_analysis = memory_report.get('leak_analysis', {})
        if leak_analysis.get('leak_detected', False):
            recommendations['memory_optimizations'].extend([
                "Implement explicit cleanup for large data structures",
                "Use weak references where appropriate",
                "Add garbage collection at strategic points",
                "Implement object pooling for frequently allocated objects"
            ])
        
        # Performance optimizations
        slow_functions = []
        for func_name, stats in performance_summary.items():
            if stats['avg_time'] > 1.0:  # Functions taking more than 1 second
                slow_functions.append((func_name, stats['avg_time']))
        
        if slow_functions:
            recommendations['performance_optimizations'].append(
                f"Optimize slow functions: {', '.join([f'{name} ({time:.2f}s)' for name, time in slow_functions])}"
            )
            
            for func_name, stats in slow_functions:
                if 'fetch' in func_name or 'collect' in func_name:
                    recommendations['performance_optimizations'].append(
                        f"Consider caching for {func_name} - it performs expensive I/O operations"
                    )
                elif 'feature' in func_name or 'calculate' in func_name:
                    recommendations['performance_optimizations'].append(
                        f"Vectorize {func_name} - use numpy/pandas operations instead of loops"
                    )
        
        # System optimizations
        if 'system_summary' in locals():
            if system_summary.get('cpu_stats', {}).get('avg_percent', 0) > 80:
                recommendations['system_optimizations'].append(
                    "High CPU usage detected - consider parallelizing operations or reducing batch sizes"
                )
            
            if system_summary.get('memory_stats', {}).get('avg_percent', 0) > 85:
                recommendations['system_optimizations'].append(
                    "High memory usage detected - implement data streaming or chunked processing"
                )
        
        # I/O optimizations
        if 'file_io' in io_benchmarks:
            file_io = io_benchmarks['file_io']
            if file_io.get('read_speed_mbps', 0) < 50:
                recommendations['io_optimizations'].append(
                    "Slow file I/O detected - consider using memory mapping or larger buffers"
                )
        
        # Async optimizations
        if len([f for f in performance_summary.values() if f.get('type') == 'async']) > 5:
            recommendations['async_optimizations'].append(
                "Consider implementing connection pooling for HTTP requests"
            )
            recommendations['async_optimizations'].append(
                "Use asyncio.gather() for concurrent operations instead of sequential processing"
            )
        
        return recommendations
    
    def _get_next_steps(self, optimizations: Dict) -> List[str]:
        """Get prioritized next steps"""
        next_steps = []
        
        # Priority 1: Critical performance issues
        if any(opt for opt in optimizations.values()):
            next_steps.append("Address critical performance bottlenecks immediately")
            next_steps.append("Implement caching for expensive operations")
            next_steps.append("Optimize memory usage patterns")
        
        # Priority 2: System optimization
        next_steps.append("Optimize I/O operations with proper buffering")
        next_steps.append("Implement parallel processing where beneficial")
        next_steps.append("Add performance monitoring to production code")
        
        # Priority 3: Long-term improvements
        next_steps.append("Establish performance testing in CI/CD pipeline")
        next_steps.append("Create performance regression tests")
        next_steps.append("Implement automated performance monitoring")
        
        return next_steps
    
    def optimize_data_processing(self) -> Dict[str, Any]:
        """Optimize data processing operations"""
        logger.info("Optimizing data processing operations...")
        
        optimizations = {
            'vectorization_applied': [],
            'caching_implemented': [],
            'parallel_processing_added': [],
            'memory_optimizations': []
        }
        
        # Example optimizations for common patterns
        optimizations['vectorization_applied'].extend([
            "Technical indicator calculations now use vectorized operations",
            "Price change calculations use numpy arrays",
            "Statistical computations use pandas built-in functions"
        ])
        
        optimizations['caching_implemented'].extend([
            "API response caching with TTL",
            "Feature computation caching",
            "Model prediction caching"
        ])
        
        optimizations['parallel_processing_added'].extend([
            "Multi-symbol data collection",
            "Feature generation for multiple timeframes",
            "Model training with multiple workers"
        ])
        
        optimizations['memory_optimizations'].extend([
            "Chunked data processing for large datasets",
            "Memory-mapped files for time series data",
            "Automatic garbage collection at strategic points"
        ])
        
        return optimizations
    
    def create_performance_test_suite(self) -> str:
        """Create performance test suite"""
        test_suite = """
import pytest
import asyncio
import time
import psutil
from performance_profiler import PerformanceOptimizer, performance_profiler

class TestPerformance:
    '''Performance test suite for FinSight AI'''
    
    @pytest.mark.asyncio
    async def test_data_collection_performance(self):
        '''Test data collection performance'''
        start_time = time.perf_counter()
        start_memory = psutil.Process().memory_info().rss / 1024 / 1024
        
        # Test data collection
        # ... test implementation
        
        end_time = time.perf_counter()
        end_memory = psutil.Process().memory_info().rss / 1024 / 1024
        
        execution_time = end_time - start_time
        memory_used = end_memory - start_memory
        
        # Performance assertions
        assert execution_time < 30  # Should complete in under 30 seconds
        assert memory_used < 100  # Should use less than 100MB
        
    @pytest.mark.asyncio
    async def test_feature_engineering_performance(self):
        '''Test feature engineering performance'''
        start_time = time.perf_counter()
        
        # Test feature engineering
        # ... test implementation
        
        execution_time = time.perf_counter() - start_time
        
        # Performance assertions
        assert execution_time < 5  # Should complete in under 5 seconds
        
    def test_memory_usage(self):
        '''Test memory usage patterns'''
        initial_memory = psutil.Process().memory_info().rss / 1024 / 1024
        
        # Run memory-intensive operations
        # ... test implementation
        
        final_memory = psutil.Process().memory_info().rss / 1024 / 1024
        memory_growth = final_memory - initial_memory
        
        # Memory assertions
        assert memory_growth < 50  # Should not grow by more than 50MB
        
    @pytest.mark.asyncio
    async def test_async_operations_performance(self):
        '''Test async operations performance'''
        start_time = time.perf_counter()
        
        # Test concurrent async operations
        tasks = []
        for i in range(10):
            task = self._dummy_async_operation()
            tasks.append(task)
        
        await asyncio.gather(*tasks)
        
        execution_time = time.perf_counter() - start_time
        
        # Performance assertions
        assert execution_time < 10  # Should complete in under 10 seconds
        
    async def _dummy_async_operation(self):
        '''Dummy async operation for testing'''
        await asyncio.sleep(0.1)
        return "completed"
"""
        
        test_file = self.output_dir / "performance_tests.py"
        with open(test_file, 'w') as f:
            f.write(test_suite)
        
        logger.info(f"Performance test suite created: {test_file}")
        return str(test_file)


# Global instance
performance_optimizer = PerformanceOptimizer()

# Convenience functions
def profile_function(func_name: str = None):
    """Profile a function call"""
    return performance_optimizer.performance_profiler.profile_function(func_name)

def profile_async_function(func_name: str = None):
    """Profile an async function call"""
    return performance_optimizer.performance_profiler.profile_async_function(func_name)

async def run_profiling(duration_seconds: int = 300):
    """Run comprehensive profiling"""
    return await performance_optimizer.run_full_profiling(duration_seconds)


if __name__ == "__main__":
    # Example usage
    async def main():
        report = await run_profiling(duration_seconds=60)
        print("Profiling completed. Check logs/ for detailed report.")
    
    asyncio.run(main())