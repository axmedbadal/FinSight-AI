"""
Global exception handler and error recovery system.
Provides centralized error handling and recovery mechanisms.
"""

import functools
import logging
import sys
from collections.abc import Callable
from datetime import datetime
from typing import Any

from .exceptions import FinSightError

# Import utility functions
try:
    from .utils import (
        ErrorHandlingIntegrator as ErrorHandlingIntegrator,
    )
    from .utils import (
        demo_setup,
        monitor_performance,
        quick_setup,
        safe_execute,
    )
except ImportError:
    # If utils not available, create simple versions
    def quick_setup(config_path=None):
        from .config.config_manager import ErrorHandlingConfig
        from .utils import ErrorHandlingIntegrator
        config = ErrorHandlingConfig() if config_path is None else None
        return ErrorHandlingIntegrator(config)
    
    def demo_setup():
        from .config.config_manager import ErrorHandlingConfig
        from .utils import ErrorHandlingIntegrator
        config = ErrorHandlingConfig()
        config.global_exception_handling['enable_recovery'] = True
        config.resource_management['monitoring_interval'] = 5
        config.monitoring_alerting['alert_manager']['log']['enabled'] = True
        return ErrorHandlingIntegrator(config)
    
    def safe_execute(retry_count=3, retry_delay=1.0, fallback_return=None):
        def decorator(func):
            @functools.wraps(func)
            def wrapper(*args, **kwargs):
                for attempt in range(retry_count + 1):
                    try:
                        return func(*args, **kwargs)
                    except Exception as e:
                        if attempt == retry_count:
                            return fallback_return
                        logging.warning(f"Attempt {attempt + 1} failed for {func.__name__}: {e}")
                        import time
                        time.sleep(retry_delay * (2 ** attempt))
                return fallback_return
            return wrapper
        return decorator
    
    def monitor_performance(threshold_ms=1000.0):
        def decorator(func):
            @functools.wraps(func)
            def wrapper(*args, **kwargs):
                import time
                start_time = time.time()
                try:
                    result = func(*args, **kwargs)
                    execution_time = (time.time() - start_time) * 1000
                    if execution_time > threshold_ms:
                        logging.warning(f"Slow execution: {func.__name__} took {execution_time:.2f}ms")
                    return result
                except Exception as e:
                    execution_time = (time.time() - start_time) * 1000
                    logging.error(f"Function {func.__name__} failed after {execution_time:.2f}ms: {e}")
                    raise
            return wrapper
        return decorator
    
    def cache_result(ttl_seconds=60):
        def decorator(func):
            cache = {}
            @functools.wraps(func)
            def wrapper(*args, **kwargs):
                import time
                key = str(args) + str(kwargs)
                now = time.time()
                if key in cache:
                    result, timestamp = cache[key]
                    if now - timestamp < ttl_seconds:
                        return result
                
                result = func(*args, **kwargs)
                cache[key] = (result, now)
                return result
            return wrapper
        return decorator


class GlobalExceptionHandler:
    """Global exception handler with recovery and logging capabilities."""
    
    def __init__(self, config: dict | None = None):
        self.config = config or self._default_config()
        self.logger = self._setup_logger()
        self.recovery_strategies = {}
        self.error_counters = {}
        self.is_circuit_breaker_open = False
        self.circuit_breaker_failures = 0
        
        # Register global exception handler
        self._register_global_handler()
    
    def _default_config(self) -> dict:
        """Default configuration for the error handler."""
        return {
            'max_retry_attempts': 3,
            'retry_delay': 1.0,
            'circuit_breaker_threshold': 5,
            'circuit_breaker_timeout': 60,
            'enable_global_logging': True,
            'enable_recovery': True,
            'enable_monitoring': True,
            'log_level': 'ERROR',
            'recovery_strategies': {
                'default': 'retry_with_backoff'
            }
        }
    
    def _setup_logger(self) -> logging.Logger:
        """Set up dedicated logger for error handling."""
        logger = logging.getLogger('error_handling')
        logger.setLevel(getattr(logging, self.config.get('log_level', 'ERROR')))
        
        if not logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
            )
            handler.setFormatter(formatter)
            logger.addHandler(handler)
        
        return logger
    
    def _register_global_handler(self):
        """Register global exception handler."""
        sys.excepthook = self._handle_uncaught_exception
    
    def _handle_uncaught_exception(self, exc_type: type[Exception], exc_value: Exception, exc_traceback):
        """Handle uncaught exceptions at the system level."""
        try:
            # Log the exception
            self.logger.critical(
                f"Uncaught exception: {exc_type.__name__}: {exc_value}",
                exc_info=(exc_type, exc_value, exc_traceback)
            )
            
            # Convert to FinSightError if needed
            if not isinstance(exc_value, FinSightError):
                error = FinSightError(
                    message=str(exc_value),
                    error_code="UNCAUGHT_EXCEPTION",
                    context={'exception_type': exc_type.__name__},
                    recoverable=True
                )
            else:
                error = exc_value
            
            # Attempt recovery if enabled
            if self.config.get('enable_recovery', True):
                self._attempt_recovery(error)
            
            # Call original handler as fallback
            if hasattr(sys, '_excepthook'):
                sys._excepthook(exc_type, exc_value, exc_traceback)
                
        except Exception as e:
            self.logger.error(f"Exception in global exception handler: {e}")
    
    def handle_exception(self, func: Callable) -> Callable:
        """Decorator for handling exceptions in functions."""
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                return self._handle_function_exception(func, e, args, kwargs)
        
        return wrapper
    
    def _handle_function_exception(self, func: Callable, exception: Exception, args: tuple, kwargs: dict):
        """Handle exception in a function context."""
        func_name = f"{func.__module__}.{func.__name__}"
        
        # Convert to FinSightError if needed
        if not isinstance(exception, FinSightError):
            error = FinSightError(
                message=str(exception),
                error_code="FUNCTION_EXCEPTION",
                context={
                    'function': func_name,
                    'args': str(args)[:200],  # Truncate to prevent large logs
                    'kwargs': str(kwargs)[:200]
                },
                recoverable=True
            )
        else:
            error = exception
        
        # Log the error
        self.logger.error(
            f"Exception in {func_name}: {error.message}",
            extra={'error_context': error.to_dict()}
        )
        
        # Attempt recovery
        if self.config.get('enable_recovery', True):
            result = self._attempt_recovery(error, func, args, kwargs)
            if result is not None:
                return result
        
        # Re-raise if not recoverable or recovery failed
        if not error.recoverable:
            raise exception
        
        # For recoverable errors, return None or default value
        return None
    
    def register_recovery_strategy(self, error_type: type[FinSightError], strategy: Callable):
        """Register a recovery strategy for a specific error type."""
        self.recovery_strategies[error_type] = strategy
    
    def _attempt_recovery(self, error: FinSightError, func: Callable | None = None, 
                         args: tuple | None = None, kwargs: dict | None = None) -> Any:
        """Attempt to recover from an error."""
        if not error.recoverable:
            self.logger.warning(f"Error marked as non-recoverable: {error.error_code}")
            return None
        
        # Check circuit breaker
        if self._should_open_circuit_breaker(error):
            self.logger.warning("Circuit breaker is open, skipping recovery")
            return None
        
        # Get appropriate recovery strategy
        error_type = type(error)
        strategy = self.recovery_strategies.get(error_type, self._default_recovery_strategy)
        
        try:
            result = strategy(error, func, args, kwargs)
            self._reset_circuit_breaker()
            self.logger.info(f"Recovery successful for {error.error_code}")
            return result
        except Exception as recovery_error:
            self._record_failure(error, recovery_error)
            self.logger.error(f"Recovery failed for {error.error_code}: {recovery_error}")
            return None
    
    def _default_recovery_strategy(self, error: FinSightError, func: Callable | None = None,
                                  args: tuple | None = None, kwargs: dict | None = None):
        """Default recovery strategy with retry logic."""
        max_attempts = self.config.get('max_retry_attempts', 3)
        retry_delay = self.config.get('retry_delay', 1.0)
        
        for attempt in range(max_attempts):
            try:
                if func:
                    return func(*args, **kwargs)
                else:
                    # Wait before retry
                    import time
                    time.sleep(retry_delay * (2 ** attempt))  # Exponential backoff
                    raise error  # Re-raise for next attempt
            except Exception as e:
                if attempt == max_attempts - 1:
                    raise
                self.logger.warning(f"Recovery attempt {attempt + 1} failed: {e}")
    
    def _should_open_circuit_breaker(self, error: FinSightError) -> bool:
        """Check if circuit breaker should open based on error frequency."""
        error_type = type(error).__name__
        
        if error_type not in self.error_counters:
            self.error_counters[error_type] = []
        
        self.error_counters[error_type].append(datetime.now())
        
        # Remove old errors (older than timeout)
        timeout = self.config.get('circuit_breaker_timeout', 60)
        now = datetime.now()
        self.error_counters[error_type] = [
            timestamp for timestamp in self.error_counters[error_type]
            if (now - timestamp).seconds < timeout
        ]
        
        # Check if threshold exceeded
        threshold = self.config.get('circuit_breaker_threshold', 5)
        recent_errors = len(self.error_counters[error_type])
        
        if recent_errors >= threshold:
            if not self.is_circuit_breaker_open:
                self.is_circuit_breaker_open = True
                self.logger.warning(f"Circuit breaker opened for {error_type}")
            return True
        
        return False
    
    def _reset_circuit_breaker(self):
        """Reset the circuit breaker after successful operations."""
        self.is_circuit_breaker_open = False
        self.circuit_breaker_failures = 0
        self.error_counters.clear()
        self.logger.info("Circuit breaker reset")
    
    def _record_failure(self, error: FinSightError, recovery_error: Exception):
        """Record a recovery failure."""
        self.circuit_breaker_failures += 1
        self.logger.error(
            f"Recovery failure #{self.circuit_breaker_failures} for {error.error_code}: {recovery_error}"
        )


# Global instance
_global_handler = None

def get_global_handler() -> GlobalExceptionHandler:
    """Get the global exception handler instance."""
    global _global_handler
    if _global_handler is None:
        _global_handler = GlobalExceptionHandler()
    return _global_handler

def handle_exceptions(config: dict | None = None) -> Callable:
    """Decorator for automatic exception handling."""
    def decorator(func: Callable) -> Callable:
        handler = get_global_handler()
        if config:
            handler.config.update(config)
        return handler.handle_exception(func)
    return decorator


# Context manager for exception handling
class ExceptionHandlingContext:
    """Context manager for exception handling."""
    
    def __init__(self, context_name: str = "operation", config: dict | None = None):
        self.context_name = context_name
        self.config = config or {}
        self.handler = get_global_handler()
        
        if self.config:
            self.handler.config.update(self.config)
    
    def __enter__(self):
        self.logger = logging.getLogger(f"context.{self.context_name}")
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_val:
            error = exc_val
            if not isinstance(exc_val, FinSightError):
                error = FinSightError(
                    message=str(exc_val),
                    error_code="CONTEXT_EXCEPTION",
                    context={'context_name': self.context_name},
                    recoverable=True
                )
            
            self.logger.error(f"Exception in context '{self.context_name}': {error.message}")
            
            if self.config.get('enable_recovery', True):
                result = self.handler._attempt_recovery(error)
                if result is not None:
                    return True  # Suppress the exception
        
        return False


# Factory function for creating context-specific handlers
def create_error_handler(component_name: str, config: dict | None = None) -> GlobalExceptionHandler:
    """Create a component-specific error handler."""
    handler = GlobalExceptionHandler(config)
    handler.logger = logging.getLogger(f"{component_name}.error_handler")
    return handler