"""
Utility functions for the error handling system.
Provides common helper functions and decorators for easy integration.
"""

import functools
import logging
import time
import traceback
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Type, Union

from .. import get_global_handler
from ..config.config_manager import ConfigManager, ErrorHandlingConfig

# Import from correct paths
from ..exceptions import FinSightError
from ..monitoring import AlertManager, AlertSeverity, MonitoringEventType, SystemHealthMonitor
from ..recovery import AgentRecoveryManager, RecoveryOrchestrator
from ..recovery.api_recovery import APIErrorHandler
from ..recovery.data_recovery import DataRecoverySystem
from ..recovery.persistence_recovery import StateManager, StateType, SystemRestartRecovery
from ..recovery.resource_management import SystemResourceMonitor


# Decorators for easy integration
def safe_execute(retry_count: int = 3, retry_delay: float = 1.0, 
                fallback_return: Any = None) -> Callable:
    """Decorator for safe function execution with retry and fallback."""
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(retry_count + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    if attempt == retry_count:
                        # Last attempt failed, return fallback
                        return fallback_return
                    
                    # Log retry attempt
                    logging.warning(f"Attempt {attempt + 1} failed for {func.__name__}: {e}")
                    time.sleep(retry_delay * (2 ** attempt))  # Exponential backoff
            
            return fallback_return
        return wrapper
    return decorator


def monitor_performance(threshold_ms: float = 1000.0) -> Callable:
    """Decorator to monitor function performance."""
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            start_time = time.time()
            try:
                result = func(*args, **kwargs)
                execution_time = (time.time() - start_time) * 1000  # Convert to ms
                
                if execution_time > threshold_ms:
                    logging.warning(
                        f"Slow execution detected: {func.__name__} took {execution_time:.2f}ms "
                        f"(threshold: {threshold_ms}ms)"
                    )
                
                return result
            except Exception as e:
                execution_time = (time.time() - start_time) * 1000
                logging.error(
                    f"Function {func.__name__} failed after {execution_time:.2f}ms: {e}"
                )
                raise
        return wrapper
    return decorator


def validate_input(expected_type: type | None = None, 
                  required_fields: list[str] | None = None,
                  allow_none: bool = False) -> Callable:
    """Decorator to validate function inputs."""
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            # Check positional arguments
            if expected_type and args:
                for arg in args:
                    if arg is not None or not allow_none:
                        if not isinstance(arg, expected_type):
                            raise ValueError(
                                f"Expected {expected_type.__name__}, got {type(arg).__name__}"
                            )
            
            # Check keyword arguments
            if required_fields:
                for field in required_fields:
                    if field not in kwargs:
                        raise ValueError(f"Required field '{field}' not provided")
            
            return func(*args, **kwargs)
        return wrapper
    return decorator


def cache_result(max_age_seconds: int = 300) -> Callable:
    """Decorator to cache function results."""
    cache = {}
    
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            # Create cache key
            cache_key = str(args) + str(sorted(kwargs.items()))
            
            # Check cache
            if cache_key in cache:
                result, timestamp = cache[cache_key]
                if (datetime.now() - timestamp).total_seconds() < max_age_seconds:
                    return result
            
            # Execute function and cache result
            result = func(*args, **kwargs)
            cache[cache_key] = (result, datetime.now())
            
            return result
        return wrapper
    return decorator


# Integration helpers
class ErrorHandlingIntegrator:
    """Integrates error handling components with existing systems."""
    
    def __init__(self, config: ErrorHandlingConfig | None = None):
        self.config = config or ErrorHandlingConfig()
        self.logger = logging.getLogger('error_handling_integrator')
        
        # Initialize components
        self.global_handler = get_global_handler()
        self.agent_recovery = AgentRecoveryManager(self.config.agent_recovery)
        self.api_handler = APIErrorHandler(self.config.api_error_handling)
        self.data_recovery = DataRecoverySystem(self.config.data_recovery)
        self.resource_monitor = SystemResourceMonitor(self.config.resource_management)
        self.state_manager = StateManager(self.config.persistence_recovery)
        self.restart_recovery = SystemRestartRecovery(self.state_manager, 
                                                    {'recovery_timeout': 300})
        
        # Initialize monitoring and alerting
        self.alert_manager = AlertManager(self.config.monitoring_alerting['alert_manager'])
        self.health_monitor = SystemHealthMonitor(self.config.monitoring_alerting['health_monitor'])
        self.health_monitor.set_alert_manager(self.alert_manager)
        
        # Start monitoring
        self.resource_monitor.start_monitoring()
        self.health_monitor.start_monitoring()
        
        self.logger.info("Error handling integrator initialized")
    
    def setup_logging(self):
        """Setup logging configuration."""
        import logging.config
        
        logging_config = self.config.logging_config
        if logging_config:
            try:
                logging.config.dictConfig(logging_config)
                self.logger.info("Logging configuration applied")
            except Exception as e:
                self.logger.error(f"Failed to apply logging configuration: {e}")
    
    def wrap_agent(self, agent_name: str, agent_instance: Any, 
                  health_check_func: Callable | None = None):
        """Wrap an agent with error handling and recovery."""
        self.agent_recovery.register_agent(agent_name, agent_instance, health_check_func)
        self.logger.info(f"Agent '{agent_name}' wrapped with error handling")
    
    def wrap_api_call(self, api_name: str) -> Callable:
        """Create a wrapped API call function."""
        def api_wrapper(func: Callable) -> Callable:
            @functools.wraps(func)
            def wrapper(*args, **kwargs):
                # Add timeout from config
                timeout = kwargs.pop('timeout', self.config.api_error_handling['default_timeout'])
                
                try:
                    return self.api_handler.handle_api_call(
                        api_name, func.__name__, timeout=timeout
                    )
                except Exception as e:
                    self.logger.error(f"API call to {api_name} failed: {e}")
                    raise
            return wrapper
        return api_wrapper
    
    def setup_data_validation(self, data_source: str) -> Callable:
        """Create a data validation wrapper."""
        def validate_wrapper(func: Callable) -> Callable:
            @functools.wraps(func)
            def wrapper(*args, **kwargs):
                result = func(*args, **kwargs)
                
                # Validate result data
                try:
                    processed_result, quality_metrics = self.data_recovery.validate_and_recover_data(
                        result, data_source
                    )
                    
                    if quality_metrics.quality_level.value in ['poor', 'critical']:
                        self.alert_manager.create_alert(
                            severity=AlertSeverity.WARNING,
                            event_type=MonitoringEventType.DATA_QUALITY,
                            title=f"Poor Data Quality - {data_source}",
                            message=f"Data quality score: {quality_metrics.overall_score:.2f}",
                            source="data_recovery_system",
                            metadata={'quality_metrics': quality_metrics.to_dict()}
                        )
                    
                    return processed_result
                    
                except Exception as e:
                    self.logger.error(f"Data validation failed for {data_source}: {e}")
                    return result  # Return original result if validation fails
            
            return wrapper
        return validate_wrapper
    
    def check_resource_availability(self, resource_type: str, required_amount: float) -> bool:
        """Check if sufficient resources are available."""
        from .recovery.resource_management import ResourceType
        
        try:
            resource_enum = ResourceType(resource_type.lower())
            return self.resource_monitor.check_resource_availability(resource_enum, required_amount)
        except ValueError:
            self.logger.warning(f"Unknown resource type: {resource_type}")
            return True
    
    def save_system_state(self, component_name: str, state_data: Any):
        """Save system state with automatic backup."""
        try:
            self.state_manager.save_state(
                f"{component_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                state_data,
                state_type=StateType.SYSTEM_CONFIG,
                component=component_name
            )
        except Exception as e:
            self.logger.error(f"Failed to save system state for {component_name}: {e}")
    
    def load_system_state(self, component_name: str, state_id: str | None = None):
        """Load system state."""
        try:
            if state_id:
                return self.state_manager.load_state(state_id)
            else:
                # Load latest state for component
                states = self.state_manager.list_states(component=component_name)
                if states:
                    latest_state_id = max(states, key=lambda x: x['last_modified'])['state_id']
                    return self.state_manager.load_state(latest_state_id)
                return None
        except Exception as e:
            self.logger.error(f"Failed to load system state for {component_name}: {e}")
            return None
    
    def create_component_health_check(self, component_name: str, 
                                    health_function: Callable[[], float]) -> Callable:
        """Create a health check for a component."""
        self.health_monitor.register_health_checker(component_name, health_function)
        
        def health_wrapper(func: Callable) -> Callable:
            @functools.wraps(func)
            def wrapper(*args, **kwargs):
                try:
                    result = func(*args, **kwargs)
                    # Log successful execution
                    self.health_monitor.register_health_checker(
                        f"{component_name}_success", 
                        lambda: 1.0
                    )
                    return result
                except Exception:
                    # Log failure
                    self.health_monitor.register_health_checker(
                        f"{component_name}_failure",
                        lambda: 0.0
                    )
                    raise
            return wrapper
        return health_wrapper
    
    def get_system_status(self) -> dict[str, Any]:
        """Get comprehensive system status."""
        status = {
            'timestamp': datetime.now().isoformat(),
            'components': {
                'agent_recovery': self.agent_recovery.get_all_agent_status(),
                'resource_monitor': self.resource_monitor.get_resource_status_summary(),
                'state_manager': {
                    'states_count': len(self.state_manager.state_registry),
                    'auto_save_enabled': self.state_manager.auto_save_enabled
                },
                'alert_manager': self.alert_manager.get_alert_summary(),
                'health_monitor': self.health_monitor.get_health_summary()
            }
        }
        
        return status
    
    def cleanup(self):
        """Cleanup resources and stop monitoring."""
        try:
            self.resource_monitor.stop_monitoring()
            self.health_monitor.stop_monitoring()
            self.state_manager.stop()
            self.logger.info("Error handling integrator cleanup completed")
        except Exception as e:
            self.logger.error(f"Error during cleanup: {e}")


# Quick setup functions
def quick_setup(config_path: str | None = None) -> ErrorHandlingIntegrator:
    """Quick setup of the error handling system."""
    # Load configuration
    config_manager = ConfigManager(config_path)
    config = config_manager.load_config()
    
    # Setup logging
    logging.basicConfig(level=logging.INFO)
    
    # Create integrator
    integrator = ErrorHandlingIntegrator(config)
    integrator.setup_logging()
    
    return integrator


def demo_setup() -> ErrorHandlingIntegrator:
    """Demo setup with sample configuration."""
    # Create demo configuration
    demo_config = ErrorHandlingConfig()
    
    # Enable demo features
    demo_config.global_exception_handling['enable_recovery'] = True
    demo_config.resource_management['monitoring_interval'] = 5
    demo_config.monitoring_alerting['alert_manager']['log']['enabled'] = True
    
    # Setup logging
    logging.basicConfig(level=logging.INFO)
    
    # Create integrator
    integrator = ErrorHandlingIntegrator(demo_config)
    integrator.setup_logging()
    
    return integrator


# Utility functions for common patterns
def handle_ml_model_errors(func: Callable) -> Callable:
    """Decorator specifically for ML model operations."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            from .exceptions import ModelError
            logging.error(f"ML model operation failed: {e}")
            raise ModelError(
                message=f"Model operation failed: {e!s}",
                error_code="MODEL_OPERATION_FAILED",
                context={'function': func.__name__}
            )
    return wrapper


def handle_data_pipeline_errors(func: Callable) -> Callable:
    """Decorator specifically for data pipeline operations."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            from .exceptions import DataError
            logging.error(f"Data pipeline operation failed: {e}")
            raise DataError(
                message=f"Data pipeline operation failed: {e!s}",
                error_code="DATA_PIPELINE_FAILED",
                context={'function': func.__name__}
            )
    return wrapper


def create_health_endpoint() -> dict[str, Any]:
    """Create a health check endpoint response."""
    integrator = quick_setup()
    return integrator.get_system_status()


def create_error_recovery_report(error_history: list[dict[str, Any]]) -> str:
    """Create a recovery report from error history."""
    if not error_history:
        return "No errors to report."
    
    report = []
    report.append("=== Error Recovery Report ===\n")
    
    # Group by error type
    error_groups = {}
    for error_record in error_history:
        error_type = error_record.get('error_type', 'unknown')
        if error_type not in error_groups:
            error_groups[error_type] = []
        error_groups[error_type].append(error_record)
    
    # Generate report
    for error_type, errors in error_groups.items():
        report.append(f"Error Type: {error_type}")
        report.append(f"Count: {len(errors)}")
        
        if errors:
            first_error = errors[0]
            last_error = errors[-1]
            report.append(f"First Occurrence: {first_error.get('timestamp', 'unknown')}")
            report.append(f"Last Occurrence: {last_error.get('timestamp', 'unknown')}")
            
            # Recovery statistics
            recovered_count = sum(1 for e in errors if e.get('recovered', False))
            recovery_rate = (recovered_count / len(errors)) * 100
            report.append(f"Recovery Rate: {recovery_rate:.1f}%")
        
        report.append("")
    
    return "\n".join(report)


# Context managers for common scenarios
class DatabaseErrorContext:
    """Context manager for database operations with error handling."""
    
    def __init__(self, integrator: ErrorHandlingIntegrator):
        self.integrator = integrator
        self.logger = logging.getLogger('db_context')
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_val:
            self.logger.error(f"Database operation failed: {exc_val}")
            # Could trigger alerts or recovery actions here
            return False  # Don't suppress the exception


class APIErrorContext:
    """Context manager for API operations with error handling."""
    
    def __init__(self, integrator: ErrorHandlingIntegrator, api_name: str):
        self.integrator = integrator
        self.api_name = api_name
        self.logger = logging.getLogger('api_context')
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_val:
            self.logger.error(f"API operation to {self.api_name} failed: {exc_val}")
            # Could trigger circuit breaker or failover here
            return False


# Performance monitoring utilities
class PerformanceMonitor:
    """Monitor system performance and detect issues."""
    
    def __init__(self, integrator: ErrorHandlingIntegrator):
        self.integrator = integrator
        self.performance_history = []
    
    def record_operation(self, operation_name: str, duration: float, success: bool = True):
        """Record an operation's performance."""
        record = {
            'timestamp': datetime.now(),
            'operation': operation_name,
            'duration': duration,
            'success': success
        }
        
        self.performance_history.append(record)
        
        # Keep only recent history
        if len(self.performance_history) > 1000:
            self.performance_history = self.performance_history[-1000:]
        
        # Check for performance degradation
        self._check_performance_degradation(operation_name)
    
    def _check_performance_degradation(self, operation_name: str):
        """Check if operation performance has degraded."""
        # Get recent operations
        recent_operations = [
            r for r in self.performance_history[-50:]  # Last 50 operations
            if r['operation'] == operation_name and (datetime.now() - r['timestamp']).seconds < 300  # Last 5 minutes
        ]
        
        if len(recent_operations) < 10:
            return  # Not enough data
        
        # Calculate average duration
        avg_duration = sum(op['duration'] for op in recent_operations) / len(recent_operations)
        
        # Check for performance issues
        if avg_duration > 5.0:  # More than 5 seconds average
            self.integrator.alert_manager.create_alert(
                severity=AlertSeverity.WARNING,
                event_type=MonitoringEventType.PERFORMANCE_DEGRADATION,
                title=f"Slow Operation: {operation_name}",
                message=f"Average duration: {avg_duration:.2f}s over last {len(recent_operations)} operations",
                source="performance_monitor"
            )


# Factory functions
def create_config_manager(config_path: str | None = None) -> ConfigManager:
    """Create a configured config manager."""
    return ConfigManager(config_path)


def load_error_handling_config(config_path: str | None = None) -> ErrorHandlingConfig:
    """Load error handling configuration."""
    config_manager = ConfigManager(config_path)
    return config_manager.load_config()


def create_sample_config(output_path: str):
    """Create a sample configuration file."""
    config_manager = ConfigManager()
    config_manager.create_sample_config(output_path)