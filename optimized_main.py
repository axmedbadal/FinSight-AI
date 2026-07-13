#!/usr/bin/env python3
"""
Optimized FinSight AI Trading System - Main Entry Point
========================================================

Optimized version with performance improvements:
- Async/await throughout the system
- Optimized data collection with caching
- Memory-efficient feature engineering
- GPU-accelerated ML training
- Intelligent resource management
- Performance monitoring and optimization

Author: FinSight AI Team
Date: 2025-11-06
Version: 3.0.0 Optimized
"""

import asyncio
import argparse
import json
import logging
import os
import sys
import signal
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Union, Any
from dataclasses import dataclass, asdict
import traceback
from contextlib import asynccontextmanager
import warnings

# Suppress warnings for cleaner output
warnings.filterwarnings('ignore')

# Configure logging
from logging_config import get_logger

# Import optimized system components
from optimized_system_orchestrator import OptimizedSystemOrchestrator, create_optimized_orchestrator
from optimized_data_collector import OptimizedDataCollector, OptimizedFeatureEngineer
from optimized_ml_trainer import OptimizedTrainer, create_optimized_trainer
from performance_profiler import PerformanceOptimizer
import torch


@dataclass
class OptimizedSystemConfig:
    """Optimized system-wide configuration"""
    
    # Operation settings
    operation_mode: str = "optimized_monitor"
    symbols: List[str] = None
    timeframes: List[str] = None
    
    # Performance optimization settings
    enable_performance_monitoring: bool = True
    enable_auto_optimization: bool = True
    cache_enabled: bool = True
    use_mixed_precision: bool = True
    memory_efficient: bool = True
    
    # Data collection optimization
    max_concurrent_requests: int = 50
    cache_size: int = 1000
    cache_ttl: int = 300
    
    # ML training optimization
    model_type: str = "lstm"
    sequence_length: int = 60
    use_cuda: bool = True
    num_workers: int = 4
    gradient_accumulation_steps: int = 4
    
    # System optimization
    max_workers: int = 8
    adaptive_scheduling: bool = True
    resource_monitoring: bool = True
    
    # Paths
    data_dir: str = "/workspace/data"
    logs_dir: str = "/workspace/logs"
    models_dir: str = "/workspace/models"
    output_dir: str = "/workspace/output"
    
    def __post_init__(self):
        if self.symbols is None:
            self.symbols = ["SOLUSDT", "XRPUSDT", "SUIUSDT", "DOTUSDT", "ADAUSDT", "XLMUSDT"]
        
        if self.timeframes is None:
            self.timeframes = ["5m", "15m", "1h", "4h", "1d"]


class OptimizedFinSightAI:
    """Optimized FinSight AI main system"""
    
    def __init__(self, config: OptimizedSystemConfig):
        self.config = config
        self.logger = get_logger("OptimizedFinSightAI")
        self.orchestrator = None
        self.running = False
        self.performance_optimizer = PerformanceOptimizer()
        
        # Performance tracking
        self.start_time = None
        self.performance_metrics = {}
        
        self.logger.info("Optimized FinSight AI initialized")
    
    async def initialize(self):
        """Initialize the optimized system"""
        try:
            self.logger.info("Initializing Optimized FinSight AI System...")
            
            # Create directories
            for directory in [self.config.data_dir, self.config.logs_dir, 
                            self.config.models_dir, self.config.output_dir]:
                Path(directory).mkdir(parents=True, exist_ok=True)
            
            # Initialize optimized orchestrator
            orchestrator_config = asdict(self.config)
            self.orchestrator = create_optimized_orchestrator(orchestrator_config)
            
            # Start performance monitoring if enabled
            if self.config.enable_performance_monitoring:
                await self.orchestrator._start_monitoring_tasks()
            
            self.logger.info("Optimized FinSight AI initialized successfully!")
            
        except Exception as e:
            self.logger.error(f"Error during initialization: {e}")
            self.logger.error(traceback.format_exc())
            raise
    
    async def run_optimized_monitoring(self, duration_minutes: int = 60):
        """Run optimized monitoring mode"""
        self.logger.info(f"Starting optimized monitoring for {duration_minutes} minutes")
        
        try:
            self.start_time = datetime.now()
            
            # Run optimized monitoring workflow
            monitoring_results = await self.orchestrator.run_optimized_monitoring(duration_minutes)
            
            # Generate performance report
            await self._generate_performance_report(monitoring_results)
            
            self.logger.info("Optimized monitoring completed successfully")
            return monitoring_results
            
        except Exception as e:
            self.logger.error(f"Error in optimized monitoring: {e}")
            self.logger.error(traceback.format_exc())
            raise
    
    async def run_optimized_training(self):
        """Run optimized model training"""
        self.logger.info("Starting optimized model training")
        
        try:
            # Collect optimized data
            data = await self.orchestrator.collect_data_optimized(self.config.symbols)
            
            if not data:
                raise ValueError("No data collected for training")
            
            # Analyze data with optimizations
            analysis_data = await self.orchestrator.analyze_data_optimized(data)
            
            # Train models with optimizations
            training_results = await self.orchestrator.train_models_optimized(analysis_data)
            
            # Save training results
            results_file = Path(self.config.output_dir) / f"optimized_training_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(results_file, 'w') as f:
                json.dump(training_results, f, indent=2, default=str)
            
            self.logger.info(f"Optimized training completed. Results saved to {results_file}")
            return training_results
            
        except Exception as e:
            self.logger.error(f"Error in optimized training: {e}")
            self.logger.error(traceback.format_exc())
            raise
    
    async def run_performance_benchmark(self):
        """Run performance benchmark"""
        self.logger.info("Running performance benchmark")
        
        try:
            # Run comprehensive benchmarking
            benchmark_results = await self.performance_optimizer.run_full_profiling(duration_seconds=60)
            
            # Save benchmark results
            benchmark_file = Path(self.config.output_dir) / f"performance_benchmark_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(benchmark_file, 'w') as f:
                json.dump(benchmark_results, f, indent=2, default=str)
            
            self.logger.info(f"Performance benchmark completed. Results saved to {benchmark_file}")
            return benchmark_results
            
        except Exception as e:
            self.logger.error(f"Error in performance benchmark: {e}")
            self.logger.error(traceback.format_exc())
            raise
    
    async def _generate_performance_report(self, monitoring_results: Dict[str, Any]):
        """Generate performance report"""
        try:
            if not monitoring_results:
                return
            
            # Calculate performance metrics
            total_cycles = monitoring_results.get('total_cycles', 0)
            performance_summary = monitoring_results.get('performance_summary', {})
            
            report = {
                'timestamp': datetime.now().isoformat(),
                'monitoring_duration_minutes': total_cycles,
                'performance_summary': performance_summary,
                'optimization_status': 'active',
                'system_configuration': asdict(self.config)
            }
            
            # Save report
            report_file = Path(self.config.output_dir) / f"optimized_performance_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(report_file, 'w') as f:
                json.dump(report, f, indent=2, default=str)
            
            self.logger.info(f"Performance report saved to {report_file}")
            
        except Exception as e:
            self.logger.error(f"Error generating performance report: {e}")
    
    async def start_optimized_system(self):
        """Start the optimized system"""
        self.logger.info("Starting Optimized FinSight AI System")
        
        try:
            await self.initialize()
            
            if self.config.operation_mode == "optimized_monitor":
                return await self.run_optimized_monitoring()
            elif self.config.operation_mode == "optimized_train":
                return await self.run_optimized_training()
            elif self.config.operation_mode == "optimized_benchmark":
                return await self.run_performance_benchmark()
            else:
                self.logger.error(f"Unknown operation mode: {self.config.operation_mode}")
                return None
                
        except Exception as e:
            self.logger.error(f"Error starting optimized system: {e}")
            self.logger.error(traceback.format_exc())
            raise
    
    async def shutdown(self):
        """Graceful shutdown"""
        self.logger.info("Shutting down Optimized FinSight AI System")
        
        try:
            if self.orchestrator:
                await self.orchestrator.shutdown()
            
            self.logger.info("Optimized FinSight AI System shutdown complete")
            
        except Exception as e:
            self.logger.error(f"Error during shutdown: {e}")


def load_optimized_config(config_file: str) -> OptimizedSystemConfig:
    """Load optimized configuration from JSON file"""
    try:
        if os.path.exists(config_file):
            with open(config_file, 'r') as f:
                config_data = json.load(f)
            return OptimizedSystemConfig(**config_data)
        else:
            print(f"Config file {config_file} not found, using optimized defaults")
            return OptimizedSystemConfig()
    except Exception as e:
        print(f"Error loading config: {e}, using optimized defaults")
        return OptimizedSystemConfig()


async def main():
    """Main application entry point"""
    parser = argparse.ArgumentParser(
        description="Optimized FinSight AI Trading System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Optimized Operation Modes:
  optimized_monitor    Optimized real-time monitoring with performance features
  optimized_train      Optimized model training with GPU acceleration
  optimized_benchmark  Run comprehensive performance benchmarking

Performance Features:
  - Async/await throughout the system
  - Optimized data collection with caching
  - Memory-efficient feature engineering
  - GPU-accelerated ML training with mixed precision
  - Intelligent resource management
  - Real-time performance monitoring

Examples:
  python optimized_main.py --mode optimized_monitor --symbols BTCUSDT ETHUSDT
  python optimized_main.py --mode optimized_train --use-cuda --model-type lstm
  python optimized_main.py --mode optimized_benchmark --duration 60
        """
    )
    
    # Mode selection
    parser.add_argument(
        '--mode', 
        choices=['optimized_monitor', 'optimized_train', 'optimized_benchmark'],
        default='optimized_monitor',
        help='Optimized operation mode (default: optimized_monitor)'
    )
    
    # Configuration
    parser.add_argument(
        '--config',
        default='optimized_config.json',
        help='Optimized configuration file path (default: optimized_config.json)'
    )
    
    # Symbols and data
    parser.add_argument(
        '--symbols',
        nargs='+',
        help='Symbols to trade/analyze (e.g., BTCUSDT ETHUSDT AAPL)'
    )
    
    # Performance optimization flags
    parser.add_argument(
        '--enable-performance-monitoring',
        action='store_true',
        default=True,
        help='Enable performance monitoring (default: True)'
    )
    
    parser.add_argument(
        '--enable-auto-optimization',
        action='store_true',
        default=True,
        help='Enable automatic optimization (default: True)'
    )
    
    parser.add_argument(
        '--use-cuda',
        action='store_true',
        default=True,
        help='Use CUDA for GPU acceleration (default: True)'
    )
    
    parser.add_argument(
        '--mixed-precision',
        action='store_true',
        default=True,
        help='Use mixed precision training (default: True)'
    )
    
    parser.add_argument(
        '--memory-efficient',
        action='store_true',
        default=True,
        help='Use memory-efficient operations (default: True)'
    )
    
    # Model parameters
    parser.add_argument(
        '--model-type',
        choices=['lstm', 'gru', 'bilstm', 'attention'],
        default='lstm',
        help='ML model type (default: lstm)'
    )
    
    parser.add_argument(
        '--sequence-length',
        type=int,
        default=60,
        help='Sequence length for models (default: 60)'
    )
    
    # Performance parameters
    parser.add_argument(
        '--max-concurrent-requests',
        type=int,
        default=50,
        help='Maximum concurrent requests (default: 50)'
    )
    
    parser.add_argument(
        '--cache-size',
        type=int,
        default=1000,
        help='Cache size for optimization (default: 1000)'
    )
    
    parser.add_argument(
        '--duration',
        type=int,
        default=60,
        help='Duration for monitoring/benchmarking in minutes (default: 60)'
    )
    
    # Debug and logging
    parser.add_argument(
        '--log-level',
        choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
        default='INFO',
        help='Logging level (default: INFO)'
    )
    
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Enable verbose logging'
    )
    
    args = parser.parse_args()
    
    # Load configuration
    print("Loading optimized configuration...")
    config = load_optimized_config(args.config)
    
    # Override config with command line arguments
    config.operation_mode = args.mode
    
    if args.symbols:
        config.symbols = args.symbols
    
    config.enable_performance_monitoring = args.enable_performance_monitoring
    config.enable_auto_optimization = args.enable_auto_optimization
    config.use_cuda = args.use_cuda and torch.cuda.is_available()
    config.use_mixed_precision = args.mixed_precision and config.use_cuda
    config.memory_efficient = args.memory_efficient
    config.model_type = args.model_type
    config.sequence_length = args.sequence_length
    config.max_concurrent_requests = args.max_concurrent_requests
    config.cache_size = args.cache_size
    
    # Setup logging
    log_level = getattr(logging, args.log_level)
    if args.verbose:
        log_level = logging.DEBUG
    
    # Print startup information
    print("\n" + "="*80)
    print("OPTIMIZED FinSight AI TRADING SYSTEM")
    print("="*80)
    print(f"Operation Mode: {config.operation_mode}")
    print(f"Symbols: {', '.join(config.symbols)}")
    print(f"Performance Monitoring: {config.enable_performance_monitoring}")
    print(f"Auto Optimization: {config.enable_auto_optimization}")
    print(f"CUDA Acceleration: {config.use_cuda}")
    print(f"Mixed Precision: {config.use_mixed_precision}")
    print(f"Memory Efficient: {config.memory_efficient}")
    print(f"Model Type: {config.model_type}")
    print(f"Concurrent Requests: {config.max_concurrent_requests}")
    print("="*80 + "\n")
    
    # Create and start optimized system
    finsight_ai = OptimizedFinSightAI(config)
    
    # Setup signal handlers
    def signal_handler(signum, frame):
        print(f"\nReceived signal {signum}, shutting down gracefully...")
        finsight_ai.running = False
        if finsight_ai.orchestrator and hasattr(finsight_ai.orchestrator, 'running'):
            finsight_ai.orchestrator.running = False
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        # Start the optimized system
        result = await finsight_ai.start_optimized_system()
        
        if result:
            print(f"\n✅ Optimized system completed successfully!")
            print(f"📊 Check {config.logs_dir}/ for detailed logs and reports")
        
    except KeyboardInterrupt:
        print("\nReceived keyboard interrupt, shutting down...")
    except Exception as e:
        print(f"\n❌ Fatal error: {e}")
        print(traceback.format_exc())
    finally:
        # Graceful shutdown
        await finsight_ai.shutdown()
        print("Optimized FinSight AI system shutdown complete.")


if __name__ == "__main__":
    try:
        # Run the async main function
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nApplication interrupted by user")
    except Exception as e:
        print(f"\nFatal error: {e}")
        print(traceback.format_exc())
        sys.exit(1)
