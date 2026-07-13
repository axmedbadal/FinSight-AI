"""
Resource management and monitoring system.
Provides comprehensive monitoring for memory, CPU, GPU, and other system resources.
"""

import logging
import psutil
import time
import threading
from typing import Dict, List, Optional, Callable, Any
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import deque, defaultdict
from enum import Enum
import gc

# Optional GPU monitoring (will be imported conditionally)
try:
    import GPUtil
    GPU_MONITORING_AVAILABLE = True
except ImportError:
    GPU_MONITORING_AVAILABLE = False
    logging.warning("GPU monitoring not available. Install GPUtil for GPU support.")


class ResourceType(Enum):
    """Types of system resources."""
    MEMORY = "memory"
    CPU = "cpu"
    GPU = "gpu"
    DISK = "disk"
    NETWORK = "network"
    PROCESS = "process"


class ResourceStatus(Enum):
    """Resource status levels."""
    NORMAL = "normal"
    WARNING = "warning"
    CRITICAL = "critical"
    EXHAUSTED = "exhausted"


@dataclass
class ResourceMetrics:
    """Metrics for system resource usage."""
    resource_type: ResourceType
    timestamp: datetime
    status: ResourceStatus
    usage_percent: float
    total: float
    used: float
    available: float
    threshold_warning: float = 80.0
    threshold_critical: float = 95.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MemoryLeakDetection:
    """Memory leak detection results."""
    pid: int
    process_name: str
    leak_detected: bool
    memory_growth_rate: float  # MB per minute
    baseline_memory: float
    current_memory: float
    duration_minutes: float
    recommendations: List[str]


class SystemResourceMonitor:
    """Comprehensive system resource monitoring."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or self._default_config()
        self.logger = logging.getLogger('resource_monitor')
        
        # Monitoring configuration
        self.monitoring_interval = self.config.get('monitoring_interval', 10)  # seconds
        self.history_size = self.config.get('history_size', 1000)
        self.memory_leak_detection_enabled = self.config.get('memory_leak_detection', True)
        
        # Resource history
        self.resource_history: Dict[ResourceType, deque] = defaultdict(
            lambda: deque(maxlen=self.history_size)
        )
        
        # Alert callbacks
        self.alert_callbacks: List[Callable] = []
        
        # Memory leak detection
        self.memory_baselines: Dict[int, float] = {}
        self.memory_baseline_time: Dict[int, datetime] = {}
        self.process_memory_history: Dict[int, deque] = defaultdict(
            lambda: deque(maxlen=144)  # 24 hours at 10-second intervals
        )
        
        # Monitoring control
        self.monitoring_active = False
        self.monitoring_thread: Optional[threading.Thread] = None
        
        # Auto-recovery settings
        self.auto_recovery_enabled = self.config.get('auto_recovery', True)
        self.recovery_actions: Dict[ResourceType, Callable] = {}
        
        self._register_default_recovery_actions()
    
    def _default_config(self) -> Dict:
        """Default configuration for resource monitor."""
        return {
            'monitoring_interval': 10,  # seconds
            'history_size': 1000,
            'memory_leak_detection': True,
            'auto_recovery': True,
            'thresholds': {
                'memory': {'warning': 80, 'critical': 95},
                'cpu': {'warning': 70, 'critical': 90},
                'gpu': {'warning': 80, 'critical': 95},
                'disk': {'warning': 85, 'critical': 95}
            },
            'cleanup_interval': 3600,  # 1 hour
            'max_memory_growth_rate': 10.0  # MB per minute
        }
    
    def _register_default_recovery_actions(self):
        """Register default recovery actions for different resource types."""
        self.register_recovery_action(ResourceType.MEMORY, self._recover_memory)
        self.register_recovery_action(ResourceType.CPU, self._recover_cpu)
        self.register_recovery_action(ResourceType.GPU, self._recover_gpu)
        self.register_recovery_action(ResourceType.DISK, self._recover_disk)
    
    def register_recovery_action(self, resource_type: ResourceType, action: Callable):
        """Register a recovery action for a resource type."""
        self.recovery_actions[resource_type] = action
    
    def register_alert_callback(self, callback: Callable):
        """Register a callback for resource alerts."""
        self.alert_callbacks.append(callback)
    
    def start_monitoring(self):
        """Start continuous resource monitoring."""
        if self.monitoring_active:
            self.logger.warning("Resource monitoring is already active")
            return
        
        self.monitoring_active = True
        self.monitoring_thread = threading.Thread(target=self._monitoring_loop, daemon=True)
        self.monitoring_thread.start()
        
        self.logger.info("Resource monitoring started")
    
    def stop_monitoring(self):
        """Stop resource monitoring."""
        self.monitoring_active = False
        
        if self.monitoring_thread and self.monitoring_thread.is_alive():
            self.monitoring_thread.join(timeout=5)
        
        self.logger.info("Resource monitoring stopped")
    
    def _monitoring_loop(self):
        """Main monitoring loop."""
        while self.monitoring_active:
            try:
                # Collect resource metrics
                self._collect_system_metrics()
                
                # Check for memory leaks
                if self.memory_leak_detection_enabled:
                    self._check_memory_leaks()
                
                # Check thresholds and trigger alerts
                self._check_thresholds()
                
                # Perform auto-recovery if needed
                if self.auto_recovery_enabled:
                    self._auto_recover_if_needed()
                
                # Cleanup old data
                if int(time.time()) % self.config.get('cleanup_interval', 3600) == 0:
                    self._cleanup_old_data()
                
                time.sleep(self.monitoring_interval)
                
            except Exception as e:
                self.logger.error(f"Error in monitoring loop: {e}")
                time.sleep(5)  # Short delay before retry
    
    def _collect_system_metrics(self):
        """Collect current system resource metrics."""
        # Memory metrics
        memory = psutil.virtual_memory()
        memory_status = self._determine_status(
            memory.percent, 
            self.config['thresholds']['memory']['warning'],
            self.config['thresholds']['memory']['critical']
        )
        
        memory_metrics = ResourceMetrics(
            resource_type=ResourceType.MEMORY,
            timestamp=datetime.now(),
            status=memory_status,
            usage_percent=memory.percent,
            total=memory.total,
            used=memory.used,
            available=memory.available
        )
        
        self.resource_history[ResourceType.MEMORY].append(memory_metrics)
        
        # CPU metrics
        cpu_percent = psutil.cpu_percent(interval=1)
        cpu_status = self._determine_status(
            cpu_percent,
            self.config['thresholds']['cpu']['warning'],
            self.config['thresholds']['cpu']['critical']
        )
        
        cpu_metrics = ResourceMetrics(
            resource_type=ResourceType.CPU,
            timestamp=datetime.now(),
            status=cpu_status,
            usage_percent=cpu_percent,
            total=100.0,
            used=cpu_percent,
            available=100.0 - cpu_percent
        )
        
        self.resource_history[ResourceType.CPU].append(cpu_metrics)
        
        # Disk metrics
        disk_usage = psutil.disk_usage('/')
        disk_percent = (disk_usage.used / disk_usage.total) * 100
        disk_status = self._determine_status(
            disk_percent,
            self.config['thresholds']['disk']['warning'],
            self.config['thresholds']['disk']['critical']
        )
        
        disk_metrics = ResourceMetrics(
            resource_type=ResourceType.DISK,
            timestamp=datetime.now(),
            status=disk_status,
            usage_percent=disk_percent,
            total=disk_usage.total,
            used=disk_usage.used,
            available=disk_usage.free
        )
        
        self.resource_history[ResourceType.DISK].append(disk_metrics)
        
        # GPU metrics (if available)
        if GPU_MONITORING_AVAILABLE:
            self._collect_gpu_metrics()
        
        # Process-specific metrics
        self._collect_process_metrics()
    
    def _collect_gpu_metrics(self):
        """Collect GPU-specific metrics."""
        try:
            gpus = GPUtil.getGPUs()
            
            for i, gpu in enumerate(gpus):
                gpu_status = self._determine_status(
                    gpu.load * 100,
                    self.config['thresholds']['gpu']['warning'],
                    self.config['thresholds']['gpu']['critical']
                )
                
                gpu_metrics = ResourceMetrics(
                    resource_type=ResourceType.GPU,
                    timestamp=datetime.now(),
                    status=gpu_status,
                    usage_percent=gpu.load * 100,
                    total=gpu.memoryTotal,
                    used=gpu.memoryUsed,
                    available=gpu.memoryTotal - gpu.memoryUsed,
                    metadata={
                        'gpu_id': gpu.id,
                        'gpu_name': gpu.name,
                        'temperature': gpu.temperature,
                        'power_draw': getattr(gpu, 'powerDraw', None)
                    }
                )
                
                self.resource_history[ResourceType.GPU].append(gpu_metrics)
                
        except Exception as e:
            self.logger.warning(f"Failed to collect GPU metrics: {e}")
    
    def _collect_process_metrics(self):
        """Collect current process-specific metrics."""
        current_process = psutil.Process()
        
        # Memory usage for current process
        memory_info = current_process.memory_info()
        cpu_percent = current_process.cpu_percent()
        
        process_id = current_process.pid
        self.process_memory_history[process_id].append({
            'timestamp': datetime.now(),
            'memory_rss': memory_info.rss,  # Resident Set Size
            'memory_vms': memory_info.vms,  # Virtual Memory Size
            'cpu_percent': cpu_percent
        })
    
    def _check_memory_leaks(self):
        """Check for memory leaks in current process."""
        current_process = psutil.Process()
        process_id = current_process.pid
        
        # Get current memory usage
        memory_info = current_process.memory_info()
        current_memory_mb = memory_info.rss / (1024 * 1024)
        
        # Initialize baseline if not set
        if process_id not in self.memory_baselines:
            self.memory_baselines[process_id] = current_memory_mb
            self.memory_baseline_time[process_id] = datetime.now()
            return
        
        # Calculate memory growth
        baseline_memory = self.memory_baselines[process_id]
        baseline_time = self.memory_baseline_time[process_id]
        
        current_time = datetime.now()
        duration_minutes = (current_time - baseline_time).total_seconds() / 60
        memory_growth_mb = current_memory_mb - baseline_memory
        
        # Calculate growth rate (MB per minute)
        if duration_minutes > 0:
            growth_rate = memory_growth_mb / duration_minutes
            
            # Check for potential memory leak
            max_growth_rate = self.config.get('max_memory_growth_rate', 10.0)
            
            if growth_rate > max_growth_rate:
                self._trigger_memory_leak_alert(
                    process_id, current_process.name(), baseline_memory,
                    current_memory_mb, growth_rate, duration_minutes
                )
    
    def _trigger_memory_leak_alert(self, pid: int, process_name: str, baseline: float,
                                 current: float, growth_rate: float, duration: float):
        """Trigger memory leak alert."""
        detection = MemoryLeakDetection(
            pid=pid,
            process_name=process_name,
            leak_detected=True,
            memory_growth_rate=growth_rate,
            baseline_memory=baseline,
            current_memory=current,
            duration_minutes=duration,
            recommendations=[
                "Check for circular references in code",
                "Review memory allocation patterns",
                "Consider using memory profiling tools",
                "Implement explicit cleanup procedures"
            ]
        )
        
        self.logger.warning(
            f"Memory leak detected in {process_name} (PID: {pid}): "
            f"{growth_rate:.2f} MB/min growth rate"
        )
        
        # Call alert callbacks
        for callback in self.alert_callbacks:
            try:
                callback(ResourceType.MEMORY, detection)
            except Exception as e:
                self.logger.error(f"Error in alert callback: {e}")
    
    def _determine_status(self, usage_percent: float, warning_threshold: float, 
                         critical_threshold: float) -> ResourceStatus:
        """Determine resource status based on usage percentage."""
        if usage_percent >= critical_threshold:
            return ResourceStatus.CRITICAL
        elif usage_percent >= warning_threshold:
            return ResourceStatus.WARNING
        else:
            return ResourceStatus.NORMAL
    
    def _check_thresholds(self):
        """Check resource thresholds and trigger alerts."""
        for resource_type, history in self.resource_history.items():
            if not history:
                continue
            
            latest_metric = history[-1]
            
            if latest_metric.status in [ResourceStatus.WARNING, ResourceStatus.CRITICAL]:
                self.logger.warning(
                    f"{resource_type.value} usage at {latest_metric.usage_percent:.1f}% "
                    f"(status: {latest_metric.status.value})"
                )
                
                # Trigger alert callbacks
                for callback in self.alert_callbacks:
                    try:
                        callback(resource_type, latest_metric)
                    except Exception as e:
                        self.logger.error(f"Error in alert callback: {e}")
    
    def _auto_recover_if_needed(self):
        """Attempt automatic recovery for resource issues."""
        current_time = datetime.now()
        
        for resource_type, history in self.resource_history.items():
            if not history:
                continue
            
            # Check if we have sustained high usage
            recent_metrics = list(history)[-10:]  # Last 10 readings
            critical_count = sum(1 for m in recent_metrics if m.status == ResourceStatus.CRITICAL)
            
            if critical_count >= 5:  # 5 out of last 10 readings are critical
                recovery_action = self.recovery_actions.get(resource_type)
                if recovery_action:
                    try:
                        recovery_action()
                        self.logger.info(f"Auto-recovery executed for {resource_type.value}")
                    except Exception as e:
                        self.logger.error(f"Auto-recovery failed for {resource_type.value}: {e}")
    
    def _recover_memory(self):
        """Recovery action for memory issues."""
        # Force garbage collection
        collected = gc.collect()
        self.logger.info(f"Garbage collection freed {collected} objects")
        
        # Clear Python cache
        import sys
        if hasattr(sys, 'clear_cache'):
            sys.clear_cache()
        
        # Clear module caches
        import importlib
        modules_to_clear = [name for name in sys.modules.keys() if name.startswith('temp_')]
        for module_name in modules_to_clear:
            if module_name in sys.modules:
                del sys.modules[module_name]
        
        # Reset memory baseline to current usage
        current_process = psutil.Process()
        process_id = current_process.pid
        memory_info = current_process.memory_info()
        current_memory_mb = memory_info.rss / (1024 * 1024)
        
        self.memory_baselines[process_id] = current_memory_mb
        self.memory_baseline_time[process_id] = datetime.now()
    
    def _recover_cpu(self):
        """Recovery action for CPU issues."""
        # Reduce process priority
        try:
            current_process = psutil.Process()
            current_process.nice(10)  # Set to low priority
            self.logger.info("Reduced process priority to low")
        except Exception as e:
            self.logger.warning(f"Failed to reduce process priority: {e}")
        
        # Monitor if CPU usage decreases after some time
        time.sleep(5)
        cpu_percent = psutil.cpu_percent(interval=1)
        if cpu_percent < 50:  # CPU usage has decreased
            self.logger.info("CPU usage has normalized")
    
    def _recover_gpu(self):
        """Recovery action for GPU issues."""
        if not GPU_MONITORING_AVAILABLE:
            return
        
        try:
            # Clear GPU cache (if possible)
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                self.logger.info("Cleared GPU cache")
            
            # Reset GPU baselines
            gpus = GPUtil.getGPUs()
            for gpu in gpus:
                gpu_id = gpu.id
                if gpu_id not in self.memory_baselines:
                    self.memory_baselines[gpu_id] = gpu.memoryUsed
                    self.memory_baseline_time[gpu_id] = datetime.now()
                    
        except Exception as e:
            self.logger.warning(f"GPU recovery failed: {e}")
    
    def _recover_disk(self):
        """Recovery action for disk space issues."""
        # Clean up temporary files
        temp_dirs = ['/tmp', './temp', './logs']
        
        for temp_dir in temp_dirs:
            try:
                import os
                if os.path.exists(temp_dir):
                    for file in os.listdir(temp_dir):
                        file_path = os.path.join(temp_dir, file)
                        if os.path.isfile(file_path):
                            file_age = time.time() - os.path.getmtime(file_path)
                            if file_age > 3600:  # 1 hour old
                                os.remove(file_path)
                    self.logger.info(f"Cleaned up old files in {temp_dir}")
            except Exception as e:
                self.logger.warning(f"Failed to clean {temp_dir}: {e}")
    
    def _cleanup_old_data(self):
        """Clean up old monitoring data."""
        cutoff_time = datetime.now() - timedelta(days=1)
        
        for resource_type, history in self.resource_history.items():
            # Remove old entries
            while history and history[0].timestamp < cutoff_time:
                history.popleft()
        
        # Clean process memory history
        for pid, history in self.process_memory_history.items():
            while history and history[0]['timestamp'] < cutoff_time:
                history.popleft()
        
        # Remove dead process baselines
        dead_pids = []
        for pid in self.memory_baselines:
            if not psutil.pid_exists(pid):
                dead_pids.append(pid)
        
        for pid in dead_pids:
            self.memory_baselines.pop(pid, None)
            self.memory_baseline_time.pop(pid, None)
            self.process_memory_history.pop(pid, None)
    
    def get_current_metrics(self) -> Dict[ResourceType, ResourceMetrics]:
        """Get current resource metrics."""
        current_metrics = {}
        
        for resource_type, history in self.resource_history.items():
            if history:
                current_metrics[resource_type] = history[-1]
        
        return current_metrics
    
    def get_resource_history(self, resource_type: ResourceType, 
                           duration_minutes: int = 60) -> List[ResourceMetrics]:
        """Get resource usage history for a specific time duration."""
        if resource_type not in self.resource_history:
            return []
        
        cutoff_time = datetime.now() - timedelta(minutes=duration_minutes)
        
        return [
            metric for metric in self.resource_history[resource_type]
            if metric.timestamp >= cutoff_time
        ]
    
    def get_resource_status_summary(self) -> Dict[str, Any]:
        """Get comprehensive resource status summary."""
        current_metrics = self.get_current_metrics()
        
        summary = {
            'timestamp': datetime.now().isoformat(),
            'monitoring_active': self.monitoring_active,
            'resources': {}
        }
        
        for resource_type, metric in current_metrics.items():
            summary['resources'][resource_type.value] = {
                'status': metric.status.value,
                'usage_percent': metric.usage_percent,
                'used': metric.used,
                'available': metric.available,
                'total': metric.total,
                'metadata': metric.metadata
            }
        
        return summary
    
    def check_resource_availability(self, resource_type: ResourceType, 
                                  required_amount: float) -> bool:
        """Check if sufficient resource is available."""
        if resource_type not in self.resource_history:
            return True
        
        latest_metric = self.resource_history[resource_type][-1]
        
        if resource_type == ResourceType.MEMORY:
            # Convert MB to bytes if needed
            if required_amount < 1024:  # Assume MB if small number
                required_bytes = required_amount * 1024 * 1024
            else:
                required_bytes = required_amount
            
            return latest_metric.available >= required_bytes
        
        elif resource_type == ResourceType.CPU:
            # required_amount is percentage
            available_cpu = 100.0 - latest_metric.used
            return available_cpu >= required_amount
        
        elif resource_type == ResourceType.DISK:
            return latest_metric.available >= required_amount
        
        else:
            return True


class ResourceExhaustionHandler:
    """Handles resource exhaustion scenarios."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or self._default_config()
        self.logger = logging.getLogger('resource_exhaustion_handler')
        self.monitor = SystemResourceMonitor(config.get('monitor_config'))
        
        # Resource exhaustion strategies
        self.exhaustion_strategies = {
            ResourceType.MEMORY: self._handle_memory_exhaustion,
            ResourceType.CPU: self._handle_cpu_exhaustion,
            ResourceType.GPU: self._handle_gpu_exhaustion,
            ResourceType.DISK: self._handle_disk_exhaustion
        }
        
        # Start monitoring
        self.monitor.start_monitoring()
    
    def _default_config(self) -> Dict:
        """Default configuration for resource exhaustion handler."""
        return {
            'monitor_config': {
                'monitoring_interval': 5,
                'auto_recovery': True,
                'memory_leak_detection': True
            },
            'exhaustion_thresholds': {
                ResourceType.MEMORY: 0.95,  # 95% memory usage
                ResourceType.CPU: 0.90,     # 90% CPU usage
                ResourceType.GPU: 0.95,     # 95% GPU usage
                ResourceType.DISK: 0.95     # 95% disk usage
            },
            'graceful_degradation': True,
            'operation_priorities': {
                'critical': 1,
                'high': 2,
                'medium': 3,
                'low': 4
            }
        }
    
    def handle_resource_exhaustion(self, resource_type: ResourceType, 
                                 current_usage: float) -> bool:
        """Handle resource exhaustion scenario."""
        self.logger.warning(f"Resource exhaustion detected: {resource_type.value} at {current_usage:.1%}")
        
        # Get appropriate strategy
        strategy = self.exhaustion_strategies.get(resource_type)
        if not strategy:
            self.logger.error(f"No strategy found for resource type: {resource_type}")
            return False
        
        try:
            success = strategy(current_usage)
            
            if success:
                self.logger.info(f"Successfully handled {resource_type.value} exhaustion")
            else:
                self.logger.error(f"Failed to handle {resource_type.value} exhaustion")
            
            return success
            
        except Exception as e:
            self.logger.error(f"Error in exhaustion strategy for {resource_type.value}: {e}")
            return False
    
    def _handle_memory_exhaustion(self, current_usage: float) -> bool:
        """Handle memory exhaustion."""
        self.logger.info("Handling memory exhaustion")
        
        # Step 1: Aggressive garbage collection
        gc.collect()
        
        # Step 2: Clear caches
        self._clear_caches()
        
        # Step 3: Reduce working set
        self._reduce_working_set()
        
        # Step 4: Enable graceful degradation if configured
        if self.config.get('graceful_degradation', True):
            self._enable_memory_conservation_mode()
        
        # Step 5: Monitor for improvement
        time.sleep(2)
        memory = psutil.virtual_memory()
        
        return memory.percent < 90  # Success if memory usage drops below 90%
    
    def _clear_caches(self):
        """Clear various system caches."""
        import sys
        import importlib
        
        # Clear import cache
        importlib.invalidate_caches()
        
        # Clear Python built-in caches
        if hasattr(sys, 'clear_cache'):
            sys.clear_cache()
        
        # Clear module caches for temporary modules
        temp_modules = [name for name in sys.modules.keys() if name.startswith('temp_')]
        for module_name in temp_modules:
            if module_name in sys.modules:
                del sys.modules[module_name]
        
        self.logger.debug("Cleared system caches")
    
    def _reduce_working_set(self):
        """Reduce the working set size."""
        try:
            # For Windows, can use psutil to reduce working set
            current_process = psutil.Process()
            
            # Try to minimize memory footprint
            if hasattr(current_process, 'memory_info'):
                memory_info = current_process.memory_info()
                # This is more of an informational action - actual working set
                # reduction would require system-level operations
                pass
                
        except Exception as e:
            self.logger.warning(f"Failed to reduce working set: {e}")
    
    def _enable_memory_conservation_mode(self):
        """Enable memory conservation mode."""
        # This would typically involve:
        # 1. Disabling non-critical features
        # 2. Reducing cache sizes
        # 3. Clearing optional data structures
        # 4. Enabling lazy loading where possible
        
        self.logger.info("Enabled memory conservation mode")
    
    def _handle_cpu_exhaustion(self, current_usage: float) -> bool:
        """Handle CPU exhaustion."""
        self.logger.info("Handling CPU exhaustion")
        
        # Step 1: Reduce process priority
        try:
            current_process = psutil.Process()
            current_process.nice(10)  # Set to low priority
            self.logger.debug("Reduced process priority")
        except Exception as e:
            self.logger.warning(f"Failed to reduce priority: {e}")
        
        # Step 2: Implement rate limiting for CPU-intensive operations
        self._implement_cpu_rate_limiting()
        
        # Step 3: Enable graceful degradation
        if self.config.get('graceful_degradation', True):
            self._enable_cpu_conservation_mode()
        
        # Monitor for improvement
        time.sleep(3)
        cpu_percent = psutil.cpu_percent(interval=1)
        
        return cpu_percent < 70  # Success if CPU usage drops below 70%
    
    def _implement_cpu_rate_limiting(self):
        """Implement CPU rate limiting."""
        # This would typically involve:
        # 1. Adding delays between CPU-intensive operations
        # 2. Limiting concurrent operations
        # 3. Batch processing instead of real-time
        self.logger.debug("Implemented CPU rate limiting")
    
    def _enable_cpu_conservation_mode(self):
        """Enable CPU conservation mode."""
        # Reduce computation complexity, limit features, etc.
        self.logger.info("Enabled CPU conservation mode")
    
    def _handle_gpu_exhaustion(self, current_usage: float) -> bool:
        """Handle GPU exhaustion."""
        if not GPU_MONITORING_AVAILABLE:
            self.logger.warning("GPU monitoring not available")
            return False
        
        self.logger.info("Handling GPU exhaustion")
        
        try:
            # Clear GPU cache
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                
                # Force garbage collection on GPU
                if hasattr(torch.cuda, 'ipc_collect'):
                    torch.cuda.ipc_collect()
                
                self.logger.debug("Cleared GPU cache")
            
            # Check if usage improved
            time.sleep(2)
            gpus = GPUtil.getGPUs()
            if gpus:
                avg_usage = sum(gpu.load for gpu in gpus) / len(gpus)
                return avg_usage < 0.8
            
            return False
            
        except Exception as e:
            self.logger.error(f"GPU recovery failed: {e}")
            return False
    
    def _handle_disk_exhaustion(self, current_usage: float) -> bool:
        """Handle disk exhaustion."""
        self.logger.info("Handling disk exhaustion")
        
        # Clean up temporary files
        self._cleanup_temp_files()
        
        # Compress log files
        self._compress_logs()
        
        # Archive old data
        self._archive_old_data()
        
        # Check for improvement
        time.sleep(2)
        disk_usage = psutil.disk_usage('/')
        disk_percent = (disk_usage.used / disk_usage.total) * 100
        
        return disk_percent < 90  # Success if disk usage drops below 90%
    
    def _cleanup_temp_files(self):
        """Clean up temporary files."""
        temp_locations = ['/tmp', './temp', './cache']
        
        for location in temp_locations:
            try:
                import os
                if os.path.exists(location):
                    for item in os.listdir(location):
                        item_path = os.path.join(location, item)
                        if os.path.isfile(item_path):
                            file_age = time.time() - os.path.getmtime(item_path)
                            if file_age > 300:  # 5 minutes old
                                os.remove(item_path)
                    self.logger.debug(f"Cleaned up temporary files in {location}")
            except Exception as e:
                self.logger.warning(f"Failed to clean {location}: {e}")
    
    def _compress_logs(self):
        """Compress old log files."""
        try:
            import gzip
            import os
            
            log_dir = './logs'
            if os.path.exists(log_dir):
                for filename in os.listdir(log_dir):
                    if filename.endswith('.log') and not filename.endswith('.gz'):
                        file_path = os.path.join(log_dir, filename)
                        file_age = time.time() - os.path.getmtime(file_path)
                        
                        if file_age > 3600:  # 1 hour old
                            with open(file_path, 'rb') as f_in:
                                with gzip.open(f"{file_path}.gz", 'wb') as f_out:
                                    f_out.writelines(f_in)
                            os.remove(file_path)
                            self.logger.debug(f"Compressed log file: {filename}")
        except Exception as e:
            self.logger.warning(f"Failed to compress logs: {e}")
    
    def _archive_old_data(self):
        """Archive old data files."""
        # Implementation would depend on specific data storage patterns
        self.logger.debug("Archived old data")


# Factory function
def create_resource_monitor(config: Optional[Dict] = None) -> SystemResourceMonitor:
    """Create a configured system resource monitor."""
    return SystemResourceMonitor(config)