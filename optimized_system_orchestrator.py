#!/usr/bin/env python3
"""
Optimized System Orchestrator for FinSight AI

This is the main orchestrator that coordinates all optimized components
with performance monitoring, resource management, and intelligent scheduling.

Performance optimizations:
1. Intelligent task scheduling and prioritization
2. Resource-aware operation scheduling
3. Dynamic load balancing
4. Smart caching at system level
5. Memory-aware data flow management
6. Parallel execution with dependency resolution
7. System health monitoring and auto-recovery
8. Performance-based adaptive behavior

Author: FinSight AI Team
Date: 2025-11-06
Version: 2.0.0
"""

import asyncio
import json
import logging
import os
import signal
import sys
import time
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Union, Any, Callable, Set
from dataclasses import dataclass, asdict
from contextlib import asynccontextmanager
from collections import defaultdict, deque
import psutil
import weakref
import tracemalloc
import pandas as pd
import numpy as np

# Import optimized components
from optimized_data_collector import OptimizedDataCollector, OptimizedFeatureEngineer
from optimized_ml_trainer import OptimizedTrainer, create_optimized_trainer
from performance_profiler import PerformanceOptimizer, performance_optimizer

# Import other components
try:
    from news_analyzer import NewsAnalyzer
    from backtester import Backtester, BacktestConfig
    from adaptive_retraining import AdaptiveRetraining
except ImportError as e:
    logging.warning(f"Could not import some modules: {e}")
    NewsAnalyzer = None
    Backtester = None
    AdaptiveRetraining = None

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@dataclass
class SystemMetrics:
    """System performance metrics"""
    timestamp: datetime
    cpu_percent: float
    memory_percent: float
    gpu_usage: Optional[Dict] = None
    active_tasks: int = 0
    queued_tasks: int = 0
    cache_hit_rate: float = 0.0
    avg_response_time: float = 0.0
    throughput: float = 0.0


@dataclass
class TaskInfo:
    """Task information for scheduling"""
    task_id: str
    task_type: str  # collect, analyze, train, monitor, backtest
    priority: int  # 1-10, higher is more important
    dependencies: Set[str]
    estimated_duration: float
    resource_requirements: Dict[str, Any]
    callback: Callable
    metadata: Dict[str, Any] = None


class SystemCache:
    """High-performance system-level cache"""
    
    def __init__(self, max_size: int = 500, default_ttl: int = 300):
        self.cache = {}
        self.access_times = {}
        self._lock = asyncio.Lock()
        self.max_size = max_size
        self.default_ttl = default_ttl
        
    async def get(self, key: str) -> Optional[Any]:
        """Get value from cache"""
        async with self._lock:
            if key not in self.cache:
                return None
            
            item = self.cache[key]
            if item['expires_at'] < time.time():
                del self.cache[key]
                del self.access_times[key]
                return None
            
            self.access_times[key] = time.time()
            return item['value']
    
    async def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        """Set value in cache"""
        ttl = ttl or self.default_ttl
        expires_at = time.time() + ttl
        
        async with self._lock:
            # Clean up if cache is full
            if len(self.cache) >= self.max_size:
                await self._evict_lru()
            
            self.cache[key] = {'value': value, 'expires_at': expires_at}
            self.access_times[key] = time.time()
    
    async def _evict_lru(self):
        """Evict least recently used item"""
        if not self.access_times:
            return
        
        oldest_key = min(self.access_times.keys(), key=lambda k: self.access_times[k])
        del self.cache[oldest_key]
        del self.access_times[oldest_key]


class ResourceManager:
    """Manage system resources and scheduling"""
    
    def __init__(self):
        self.max_concurrent_tasks = min(16, os.cpu_count() or 4) * 2
        self.current_tasks = set()
        self.resource_monitoring = True
        self.adaptive_scheduling = True
        
        # Resource thresholds
        self.cpu_threshold = 80.0
        self.memory_threshold = 85.0
        self.gpu_threshold = 90.0
        
        self.metrics_history = deque(maxlen=1000)
    
    def get_current_load(self) -> Dict[str, float]:
        """Get current system load"""
        return {
            'cpu_percent': psutil.cpu_percent(interval=0.1),
            'memory_percent': psutil.virtual_memory().percent,
            'disk_usage': psutil.disk_usage('/').percent,
            'active_tasks': len(self.current_tasks)
        }
    
    def should_limit_new_tasks(self) -> bool:
        """Determine if new tasks should be limited"""
        load = self.get_current_load()
        
        return (
            load['cpu_percent'] > self.cpu_threshold or
            load['memory_percent'] > self.memory_threshold or
            len(self.current_tasks) >= self.max_concurrent_tasks
        )
    
    def get_optimal_task_count(self) -> int:
        """Get optimal number of concurrent tasks"""
        load = self.get_current_load()
        
        # Reduce task count based on resource usage
        base_count = self.max_concurrent_tasks
        reduction_factor = 1.0
        
        if load['cpu_percent'] > 70:
            reduction_factor *= 0.8
        if load['memory_percent'] > 75:
            reduction_factor *= 0.7
        if len(self.current_tasks) > base_count * 0.8:
            reduction_factor *= 0.6
        
        return max(1, int(base_count * reduction_factor))
    
    async def register_task(self, task_id: str):
        """Register a running task"""
        self.current_tasks.add(task_id)
    
    async def unregister_task(self, task_id: str):
        """Unregister a completed task"""
        self.current_tasks.discard(task_id)


class TaskScheduler:
    """Intelligent task scheduler with dependency resolution"""
    
    def __init__(self, resource_manager: ResourceManager):
        self.resource_manager = resource_manager
        self.task_queue = asyncio.PriorityQueue()
        self.running_tasks = {}
        self.completed_tasks = {}
        self.task_dependencies = {}
        self.task_priorities = {}
        
    async def schedule_task(self, task_info: TaskInfo) -> str:
        """Schedule a task for execution"""
        # Store task information
        self.task_dependencies[task_info.task_id] = task_info.dependencies
        self.task_priorities[task_info.task_id] = task_info.priority
        
        # Add to priority queue (negative priority for min-heap behavior)
        await self.task_queue.put((-task_info.priority, task_info.task_id, task_info))
        
        logger.debug(f"Scheduled task {task_info.task_id} with priority {task_info.priority}")
        return task_info.task_id
    
    async def get_next_task(self) -> Optional[TaskInfo]:
        """Get next task ready for execution"""
        while not self.task_queue.empty():
            _, task_id, task_info = await self.task_queue.get()
            
            # Check if dependencies are met
            if await self._check_dependencies(task_id):
                return task_info
            else:
                # Re-queue if dependencies not met
                await self.task_queue.put((-task_info.priority, task_id, task_info))
                break
        
        return None
    
    async def _check_dependencies(self, task_id: str) -> bool:
        """Check if task dependencies are satisfied"""
        if task_id not in self.task_dependencies:
            return True
        
        dependencies = self.task_dependencies[task_id]
        return all(dep in self.completed_tasks for dep in dependencies)
    
    async def complete_task(self, task_id: str, result: Any = None):
        """Mark task as completed"""
        self.completed_tasks[task_id] = result
        self.running_tasks.pop(task_id, None)
        logger.debug(f"Completed task {task_id}")


class OptimizedSystemOrchestrator:
    """Main system orchestrator with performance optimization"""
    
    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or self._default_config()
        
        # Initialize components
        self.data_collector = None
        self.feature_engineer = OptimizedFeatureEngineer()
        self.ml_trainer = None
        self.news_analyzer = None
        self.backtester = None
        self.adaptive_retraining = None
        
        # System components
        self.cache = SystemCache()
        self.resource_manager = ResourceManager()
        self.task_scheduler = TaskScheduler(self.resource_manager)
        self.performance_optimizer = PerformanceOptimizer()
        
        # System state
        self.running = False
        self.shutdown_event = asyncio.Event()
        self.performance_metrics = deque(maxlen=1000)
        self.system_health_score = 100.0
        
        # Task management
        self.background_tasks = set()
        self.active_workflows = {}
        
        # Monitoring
        self.health_monitor_task = None
        self.performance_monitor_task = None
        
        logger.info("Optimized System Orchestrator initialized")
    
    def _default_config(self) -> Dict[str, Any]:
        """Default configuration"""
        return {
            'operation_mode': 'monitor',
            'symbols': ['BTCUSDT', 'ETHUSDT', 'AAPL', 'GOOGL'],
            'timeframes': ['1h', '4h', '1d'],
            'initial_capital': 100000.0,
            'max_position_size': 0.1,
            'model_type': 'lstm',
            'sequence_length': 60,
            'max_workers': min(16, os.cpu_count() or 4),
            'enable_performance_monitoring': True,
            'enable_auto_optimization': True,
            'cache_enabled': True,
            'adaptive_scheduling': True
        }
    
    async def initialize(self):
        """Initialize all system components with optimizations"""
        logger.info("Initializing Optimized FinSight AI System...")
        
        try:
            # Initialize data collector
            self.data_collector = OptimizedDataCollector(
                max_concurrent_requests=50,
                cache_size=1000,
                cache_ttl=300
            )
            await self.data_collector.start()
            
            # Initialize ML trainer
            self.ml_trainer = create_optimized_trainer(
                model_type=self.config['model_type'],
                use_cuda=True,
                use_mixed_precision=True,
                memory_efficient=True
            )
            
            # Initialize other components if available
            if NewsAnalyzer:
                self.news_analyzer = NewsAnalyzer(config={})
            
            if Backtester:
                try:
                    backtest_config = BacktestConfig(initial_capital=self.config['initial_capital'])
                    self.backtester = Backtester(config=backtest_config)
                except Exception:
                    self.backtester = Backtester()
            
            if AdaptiveRetraining:
                self.adaptive_retraining = AdaptiveRetraining(ml_trainer=self.ml_trainer)
            
            # Start monitoring tasks
            if self.config.get('enable_performance_monitoring', True):
                await self._start_monitoring_tasks()
            
            logger.info("All components initialized successfully!")
            
        except Exception as e:
            logger.error(f"Error during initialization: {e}")
            raise
    
    async def _start_monitoring_tasks(self):
        """Start background monitoring tasks"""
        # Health monitoring
        self.health_monitor_task = asyncio.create_task(self._health_monitor_loop())
        self.background_tasks.add(self.health_monitor_task)
        
        # Performance monitoring
        self.performance_monitor_task = asyncio.create_task(self._performance_monitor_loop())
        self.background_tasks.add(self.performance_monitor_task)
        
        logger.info("Monitoring tasks started")
    
    async def _health_monitor_loop(self):
        """System health monitoring loop"""
        while self.running:
            try:
                # Check system health
                health_score = await self._calculate_health_score()
                self.system_health_score = health_score
                
                if health_score < 70:
                    logger.warning(f"System health degraded: {health_score:.1f}")
                    await self._handle_health_issues(health_score)
                
                await asyncio.sleep(30)  # Check every 30 seconds
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Health monitor error: {e}")
                await asyncio.sleep(30)
    
    async def _performance_monitor_loop(self):
        """Performance monitoring loop"""
        while self.running:
            try:
                # Collect performance metrics
                metrics = await self._collect_system_metrics()
                self.performance_metrics.append(metrics)
                
                # Performance optimization if enabled
                if self.config.get('enable_auto_optimization', False):
                    await self._perform_optimization_if_needed(metrics)
                
                await asyncio.sleep(60)  # Check every minute
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Performance monitor error: {e}")
                await asyncio.sleep(60)
    
    async def _calculate_health_score(self) -> float:
        """Calculate system health score"""
        load = self.resource_manager.get_current_load()
        
        # Base score
        score = 100.0
        
        # Deduct for high CPU usage
        if load['cpu_percent'] > 90:
            score -= 30
        elif load['cpu_percent'] > 80:
            score -= 15
        elif load['cpu_percent'] > 70:
            score -= 5
        
        # Deduct for high memory usage
        if load['memory_percent'] > 95:
            score -= 25
        elif load['memory_percent'] > 85:
            score -= 10
        elif load['memory_percent'] > 75:
            score -= 5
        
        # Deduct for many active tasks
        if len(self.resource_manager.current_tasks) > self.resource_manager.max_concurrent_tasks:
            score -= 10
        
        # Deduct for high disk usage
        if load['disk_usage'] > 90:
            score -= 20
        elif load['disk_usage'] > 80:
            score -= 10
        
        return max(0.0, score)
    
    async def _handle_health_issues(self, health_score: float):
        """Handle system health issues"""
        if health_score < 50:
            # Critical health - stop new tasks
            logger.critical("Critical system health detected, stopping new tasks")
            self.resource_manager.adaptive_scheduling = False
        
        elif health_score < 70:
            # Degraded health - reduce task load
            logger.warning("System health degraded, reducing task load")
            await self._reduce_task_load()
    
    async def _reduce_task_load(self):
        """Reduce system task load"""
        # Clear task queue
        while not self.task_scheduler.task_queue.empty():
            try:
                self.task_scheduler.task_queue.get_nowait()
            except asyncio.QueueEmpty:
                break
        
        # Reduce concurrent task limit
        self.resource_manager.max_concurrent_tasks = max(1, int(self.resource_manager.max_concurrent_tasks * 0.7))
        
        logger.info(f"Reduced task load, new limit: {self.resource_manager.max_concurrent_tasks}")
    
    async def _collect_system_metrics(self) -> SystemMetrics:
        """Collect current system metrics"""
        load = self.resource_manager.get_current_load()
        
        # Get cache metrics
        cache_hit_rate = 0.0  # Would need to track this in cache
        
        # Get data collector metrics
        collector_metrics = {}
        if self.data_collector:
            collector_metrics = self.data_collector.get_performance_metrics()
            cache_hit_rate = collector_metrics.get('cache_hit_rate', 0.0)
        
        return SystemMetrics(
            timestamp=datetime.now(),
            cpu_percent=load['cpu_percent'],
            memory_percent=load['memory_percent'],
            active_tasks=len(self.resource_manager.current_tasks),
            queued_tasks=self.task_scheduler.task_queue.qsize(),
            cache_hit_rate=cache_hit_rate,
            avg_response_time=collector_metrics.get('average_response_time', 0.0),
            throughput=0.0  # Would need to calculate
        )
    
    async def _perform_optimization_if_needed(self, metrics: SystemMetrics):
        """Perform optimizations based on performance metrics"""
        # Auto-scaling based on resources
        if metrics.cpu_percent < 50 and metrics.memory_percent < 60:
            # Resources available, increase task limit
            if self.resource_manager.max_concurrent_tasks < min(32, os.cpu_count() or 4) * 2:
                self.resource_manager.max_concurrent_tasks += 2
                logger.debug("Increased concurrent task limit")
        
        elif metrics.cpu_percent > 90 or metrics.memory_percent > 85:
            # High resource usage, decrease task limit
            if self.resource_manager.max_concurrent_tasks > 4:
                self.resource_manager.max_concurrent_tasks = max(4, int(self.resource_manager.max_concurrent_tasks * 0.8))
                logger.debug("Decreased concurrent task limit")
    
    async def collect_data_optimized(self, symbols: List[str] = None) -> Dict[str, Any]:
        """Optimized data collection"""
        if not symbols:
            symbols = self.config['symbols']
        
        logger.info(f"Starting optimized data collection for {len(symbols)} symbols")
        
        # Check cache first
        cache_key = f"data_collection_{hash(tuple(sorted(symbols)))}"
        cached_result = await self.cache.get(cache_key)
        if cached_result:
            logger.info("Returning cached data collection results")
            return cached_result
        
        # Schedule data collection task
        task_id = f"collect_{int(time.time())}"
        
        async def collect_data_task():
            # Use optimized data collector
            result = await self.data_collector.collect_market_data_optimized(
                symbols, data_types=['ohlcv', 'quotes']
            )
            return result
        
        task_info = TaskInfo(
            task_id=task_id,
            task_type='collect',
            priority=5,
            dependencies=set(),
            estimated_duration=30.0,
            resource_requirements={'cpu': 0.3, 'memory': 0.2},
            callback=collect_data_task
        )
        
        # Execute task
        result = await self._execute_task(task_info)
        
        # Cache result
        if result:
            await self.cache.set(cache_key, result, ttl=300)
        
        return result
    
    async def analyze_data_optimized(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Optimized data analysis"""
        logger.info("Starting optimized data analysis")
        
        analysis_results = {}
        
        # Process each data type
        for data_type, data_df in data.items():
            if data_type.startswith('_'):
                continue
            
            if isinstance(data_df, pd.DataFrame) and not data_df.empty:
                # Calculate features using optimized feature engineer
                features_df = OptimizedFeatureEngineer.calculate_technical_indicators_vectorized(data_df)
                features_df = OptimizedFeatureEngineer.add_time_based_features(features_df)
                
                analysis_results[data_type] = {
                    'raw_data': data_df,
                    'features': features_df,
                    'feature_count': len(features_df.columns),
                    'timestamp': datetime.now().isoformat()
                }
        
        return analysis_results
    
    async def train_models_optimized(self, analysis_data: Dict[str, Any]) -> Dict[str, Any]:
        """Optimized model training"""
        training_results = {}
        
        for data_type, analysis in analysis_data.items():
            if 'features' not in analysis:
                continue
            
            logger.info(f"Training model for {data_type}")
            
            try:
                # Prepare data for training
                features_df = analysis['features']
                
                # Train model using optimized trainer
                model_results = await self._train_model_async(
                    features_df, f"{data_type}_model"
                )
                
                training_results[data_type] = model_results
                
            except Exception as e:
                logger.error(f"Error training model for {data_type}: {e}")
                training_results[data_type] = {'error': str(e)}
        
        return training_results
    
    async def _train_model_async(self, data: pd.DataFrame, model_name: str) -> Dict[str, Any]:
        """Async wrapper for model training"""
        loop = asyncio.get_event_loop()
        
        def train_in_thread():
            return self.ml_trainer.train_model_optimized(
                data=data,
                model_save_path=f"/workspace/models/{model_name}.pth"
            )
        
        # Run training in thread pool to avoid blocking
        return await loop.run_in_executor(None, train_in_thread)
    
    async def run_optimized_monitoring(self, duration_minutes: int = 60):
        """Run optimized monitoring workflow"""
        logger.info(f"Starting optimized monitoring for {duration_minutes} minutes")
        
        start_time = datetime.now()
        end_time = start_time + timedelta(minutes=duration_minutes)
        
        workflow_results = {
            'monitoring_start': start_time.isoformat(),
            'operations_completed': [],
            'performance_summary': {},
            'health_history': []
        }
        
        try:
            while datetime.now() < end_time and self.running:
                # Schedule monitoring operations
                await self._schedule_monitoring_operations()
                
                # Wait before next cycle
                await asyncio.sleep(60)  # 1 minute cycles
                
                # Log progress
                elapsed = datetime.now() - start_time
                logger.info(f"Monitoring cycle {len(workflow_results['operations_completed'])} completed, "
                          f"elapsed: {elapsed}")
            
            # Collect final performance summary
            if self.performance_metrics:
                recent_metrics = list(self.performance_metrics)[-10:]  # Last 10 metrics
                
                workflow_results['performance_summary'] = {
                    'avg_cpu_percent': sum(m.cpu_percent for m in recent_metrics) / len(recent_metrics),
                    'avg_memory_percent': sum(m.memory_percent for m in recent_metrics) / len(recent_metrics),
                    'avg_active_tasks': sum(m.active_tasks for m in recent_metrics) / len(recent_metrics),
                    'monitoring_duration': duration_minutes,
                    'total_cycles': len(workflow_results['operations_completed'])
                }
                
                workflow_results['health_history'] = [m.timestamp.isoformat() for m in recent_metrics]
        
        except Exception as e:
            logger.error(f"Error in monitoring workflow: {e}")
            workflow_results['error'] = str(e)
        
        finally:
            workflow_results['monitoring_end'] = datetime.now().isoformat()
        
        return workflow_results
    
    async def _schedule_monitoring_operations(self):
        """Schedule operations for monitoring cycle"""
        # Data collection operation
        await self.task_scheduler.schedule_task(TaskInfo(
            task_id=f"monitor_collect_{int(time.time())}",
            task_type='collect',
            priority=8,
            dependencies=set(),
            estimated_duration=10.0,
            resource_requirements={'cpu': 0.2, 'memory': 0.1},
            callback=self.collect_data_optimized
        ))
        
        # Analysis operation (depends on collection)
        await self.task_scheduler.schedule_task(TaskInfo(
            task_id=f"monitor_analyze_{int(time.time())}",
            task_type='analyze',
            priority=7,
            dependencies=set(),  # Would be set after scheduling collection
            estimated_duration=15.0,
            resource_requirements={'cpu': 0.4, 'memory': 0.3},
            callback=self._monitoring_analysis_task
        ))
    
    async def _monitoring_analysis_task(self):
        """Task for monitoring analysis"""
        # This would get the latest collected data and analyze it
        # For now, return a mock result
        return {
            'analysis_timestamp': datetime.now().isoformat(),
            'status': 'completed',
            'alerts': []
        }
    
    async def _execute_task(self, task_info: TaskInfo) -> Any:
        """Execute a task with resource management"""
        task_id = task_info.task_id
        
        # Register task
        await self.resource_manager.register_task(task_id)
        
        try:
            # Check if we should proceed based on current load
            if self.resource_manager.should_limit_new_tasks():
                logger.warning(f"System load high, delaying task {task_id}")
                await asyncio.sleep(5)  # Delay before proceeding
            
            # Execute task
            result = await task_info.callback()
            
            # Mark task as completed
            await self.task_scheduler.complete_task(task_id, result)
            
            return result
            
        except Exception as e:
            logger.error(f"Error executing task {task_id}: {e}")
            raise
        
        finally:
            await self.resource_manager.unregister_task(task_id)
    
    async def start_optimized_system(self):
        """Start the optimized system"""
        logger.info("Starting Optimized FinSight AI System...")
        
        try:
            self.running = True
            
            # Initialize components
            await self.initialize()
            
            # Run initial data collection
            initial_data = await self.collect_data_optimized()
            
            # Run initial analysis
            analysis_data = await self.analyze_data_optimized(initial_data)
            
            # Run initial model training
            training_results = await self.train_models_optimized(analysis_data)
            
            # Start monitoring if configured
            if self.config['operation_mode'] == 'monitor':
                monitoring_results = await self.run_optimized_monitoring(duration_minutes=30)
                
                logger.info("Monitoring completed")
                logger.info(f"Final system health score: {self.system_health_score:.1f}")
            
            logger.info("Optimized FinSight AI System started successfully")
            
            return {
                'status': 'running',
                'initial_data_collected': bool(initial_data),
                'models_trained': len(training_results),
                'system_health_score': self.system_health_score,
                'config': self.config
            }
            
        except Exception as e:
            logger.error(f"Error starting system: {e}")
            await self.shutdown()
            raise
    
    async def shutdown(self):
        """Graceful shutdown"""
        logger.info("Shutting down Optimized FinSight AI System...")
        
        self.running = False
        self.shutdown_event.set()
        
        # Cancel background tasks
        for task in self.background_tasks:
            task.cancel()
        
        # Wait for tasks to complete
        if self.background_tasks:
            await asyncio.gather(*self.background_tasks, return_exceptions=True)
        
        # Cleanup components
        if self.data_collector:
            await self.data_collector.stop()
        
        # Generate final performance report
        if self.performance_metrics:
            await self._generate_final_performance_report()
        
        logger.info("Optimized FinSight AI System shutdown complete")
    
    async def _generate_final_performance_report(self):
        """Generate final performance report"""
        if not self.performance_metrics:
            return
        
        metrics_list = list(self.performance_metrics)
        
        report = {
            'timestamp': datetime.now().isoformat(),
            'system_summary': {
                'total_operations': len(metrics_list),
                'avg_cpu_usage': sum(m.cpu_percent for m in metrics_list) / len(metrics_list),
                'avg_memory_usage': sum(m.memory_percent for m in metrics_list) / len(metrics_list),
                'avg_active_tasks': sum(m.active_tasks for m in metrics_list) / len(metrics_list),
                'final_health_score': self.system_health_score
            },
            'optimizations_applied': {
                'adaptive_scheduling': self.resource_manager.adaptive_scheduling,
                'caching_enabled': self.config.get('cache_enabled', True),
                'performance_monitoring': self.config.get('enable_performance_monitoring', True),
                'auto_optimization': self.config.get('enable_auto_optimization', False)
            },
            'recommendations': self._generate_performance_recommendations(metrics_list)
        }
        
        # Save report
        report_file = f"/workspace/logs/optimized_performance_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        os.makedirs(os.path.dirname(report_file), exist_ok=True)
        
        with open(report_file, 'w') as f:
            json.dump(report, f, indent=2, default=str)
        
        logger.info(f"Performance report saved to {report_file}")
    
    def _generate_performance_recommendations(self, metrics: List[SystemMetrics]) -> List[str]:
        """Generate performance recommendations"""
        recommendations = []
        
        avg_cpu = sum(m.cpu_percent for m in metrics) / len(metrics)
        avg_memory = sum(m.memory_percent for m in metrics) / len(metrics)
        avg_tasks = sum(m.active_tasks for m in metrics) / len(metrics)
        
        if avg_cpu > 80:
            recommendations.append("Consider reducing concurrent operations or upgrading CPU")
        
        if avg_memory > 85:
            recommendations.append("Consider increasing RAM or implementing more aggressive caching")
        
        if avg_tasks < 2:
            recommendations.append("System may be underutilized, consider increasing task parallelism")
        
        recommendations.extend([
            "Monitor system performance regularly",
            "Consider implementing distributed processing for larger workloads",
            "Use performance profiling to identify bottlenecks"
        ])
        
        return recommendations


# Factory function
def create_optimized_orchestrator(config: Dict[str, Any] = None) -> OptimizedSystemOrchestrator:
    """Create optimized system orchestrator"""
    return OptimizedSystemOrchestrator(config)


if __name__ == "__main__":
    # Example usage
    async def main():
        # Configure the system
        config = {
            'operation_mode': 'monitor',
            'symbols': ['BTCUSDT', 'ETHUSDT'],
            'enable_performance_monitoring': True,
            'enable_auto_optimization': True,
            'cache_enabled': True
        }
        
        # Create and start orchestrator
        orchestrator = create_optimized_orchestrator(config)
        
        try:
            result = await orchestrator.start_optimized_system()
            print("System started:", result)
            
            # Keep running for demonstration
            await asyncio.sleep(60)
            
        except KeyboardInterrupt:
            print("Shutting down...")
        finally:
            await orchestrator.shutdown()
    
    asyncio.run(main())