"""
Centralized Logging Configuration System

This module provides comprehensive logging setup with:
- Different log levels for different components
- Log rotation and file management
- Structured logging for different event types
- Error, performance, and signal logging
- Timestamps and source information
"""

import json
import logging
import logging.handlers
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any


def _log_env() -> str:
    """Return 'test' when running under pytest, otherwise 'production'."""
    if os.getenv("PYTEST_CURRENT_TEST") or os.getenv("FINIGHT_TEST_MODE") \
            or os.getenv("FINSIGHT_TEST_MODE"):
        return "test"
    return "production"


def _log_root(log_dir: str) -> Path:
    """Logs are split between logs/production/ and logs/test/ (spec 2.5.A.4)."""
    base = Path(log_dir)
    env_dir = base / _log_env()
    env_dir.mkdir(parents=True, exist_ok=True)
    return env_dir


class StructuredFormatter(logging.Formatter):
    """Custom formatter for structured logging with JSON output"""
    
    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            'timestamp': datetime.fromtimestamp(record.created).isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno,
            'message': record.getMessage(),
        }
        
        # Add extra fields if present
        if hasattr(record, 'component'):
            log_entry['component'] = record.component
        
        if hasattr(record, 'event_type'):
            log_entry['event_type'] = record.event_type
        
        if hasattr(record, 'duration'):
            log_entry['duration'] = record.duration
        
        if hasattr(record, 'signal_id'):
            log_entry['signal_id'] = record.signal_id
        
        if record.exc_info:
            log_entry['exception'] = self.formatException(record.exc_info)
        
        return json.dumps(log_entry, default=str)


class ColoredFormatter(logging.Formatter):
    """Custom colored formatter for console output"""
    
    # Color codes
    COLORS = {
        'DEBUG': '\033[36m',      # Cyan
        'INFO': '\033[32m',       # Green
        'WARNING': '\033[33m',    # Yellow
        'ERROR': '\033[31m',      # Red
        'CRITICAL': '\033[35m',   # Magenta
        'RESET': '\033[0m'        # Reset
    }
    
    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelname, self.COLORS['RESET'])
        reset = self.COLORS['RESET']
        
        # Add timestamp
        timestamp = datetime.fromtimestamp(record.created).strftime('%Y-%m-%d %H:%M:%S')
        
        # Format the message
        formatted = f"{color}[{timestamp}] {record.levelname:8} {record.name:20} {record.module}:{record.lineno}{reset} - {record.getMessage()}"
        
        return formatted


class ComponentLogger:
    """Container for loggers of different components"""
    
    def __init__(self, log_dir: str = "logs"):
        self.log_dir = _log_root(log_dir)
        self.log_dir.mkdir(exist_ok=True)
        
        # Main loggers dictionary
        self.loggers: dict[str, logging.Logger] = {}
        
        # Specific loggers
        self.error_logger: logging.Logger | None = None
        self.performance_logger: logging.Logger | None = None
        self.signal_logger: logging.Logger | None = None
        
        # Setup loggers
        self._setup_main_loggers()
        self._setup_specialized_loggers()
    
    def _setup_main_loggers(self) -> None:
        """Setup main component loggers"""
        
        # Define components and their log levels
        components = {
            'main': logging.DEBUG,
            'browser': logging.INFO,
            'network': logging.INFO,
            'database': logging.INFO,
            'ui': logging.INFO,
            'api': logging.INFO,
            'cache': logging.WARNING,
            'security': logging.DEBUG,
        }
        
        for component, level in components.items():
            logger = logging.getLogger(component)
            logger.setLevel(level)
            
            # Avoid duplicate handlers
            if logger.handlers:
                logger.handlers.clear()
            
            # File handler with rotation
            file_handler = logging.handlers.RotatingFileHandler(
                self.log_dir / f"{component}.log",
                maxBytes=10*1024*1024,  # 10MB
                backupCount=5,
                encoding='utf-8'
            )
            
            # Console handler with colors
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setLevel(logging.WARNING)  # Only show warnings and above in console
            
            # File formatter (structured)
            file_formatter = StructuredFormatter()
            file_handler.setFormatter(file_formatter)
            
            # Console formatter (colored)
            console_formatter = ColoredFormatter()
            console_handler.setFormatter(console_formatter)
            
            # Add handlers
            logger.addHandler(file_handler)
            logger.addHandler(console_handler)
            
            # Store logger
            self.loggers[component] = logger
    
    def _setup_specialized_loggers(self) -> None:
        """Setup specialized loggers for specific purposes"""
        
        # Error logger
        self.error_logger = logging.getLogger('error')
        self.error_logger.setLevel(logging.ERROR)
        
        if self.error_logger.handlers:
            self.error_logger.handlers.clear()
        
        error_handler = logging.handlers.RotatingFileHandler(
            self.log_dir / "errors.log",
            maxBytes=10*1024*1024,  # 10MB
            backupCount=10,
            encoding='utf-8'
        )
        
        error_formatter = StructuredFormatter()
        error_handler.setFormatter(error_formatter)
        
        self.error_logger.addHandler(error_handler)
        
        # Performance logger
        self.performance_logger = logging.getLogger('performance')
        self.performance_logger.setLevel(logging.INFO)
        
        if self.performance_logger.handlers:
            self.performance_logger.handlers.clear()
        
        performance_handler = logging.handlers.RotatingFileHandler(
            self.log_dir / "performance.log",
            maxBytes=20*1024*1024,  # 20MB
            backupCount=5,
            encoding='utf-8'
        )
        
        performance_formatter = StructuredFormatter()
        performance_handler.setFormatter(performance_formatter)
        
        self.performance_logger.addHandler(performance_handler)
        
        # Signal logger
        self.signal_logger = logging.getLogger('signals')
        self.signal_logger.setLevel(logging.INFO)
        
        if self.signal_logger.handlers:
            self.signal_logger.handlers.clear()
        
        signal_handler = logging.handlers.RotatingFileHandler(
            self.log_dir / "signals.log",
            maxBytes=10*1024*1024,  # 10MB
            backupCount=5,
            encoding='utf-8'
        )
        
        signal_formatter = StructuredFormatter()
        signal_handler.setFormatter(signal_formatter)
        
        self.signal_logger.addHandler(signal_handler)
    
    def get_logger(self, component: str) -> logging.Logger:
        """Get a logger for a specific component"""
        return self.loggers.get(component, logging.getLogger(component))
    
    def log_error(self, message: str, exception: Exception | None = None, component: str = 'main') -> None:
        """Log an error message"""
        extra = {'component': component, 'event_type': 'error'}
        if self.error_logger:
            if exception:
                self.error_logger.error(message, exc_info=exception, extra=extra)
            else:
                self.error_logger.error(message, extra=extra)
    
    def log_performance(self, operation: str, duration: float, component: str = 'main') -> None:
        """Log performance metrics"""
        extra = {
            'component': component,
            'event_type': 'performance',
            'duration': duration
        }
        message = f"Operation '{operation}' completed in {duration:.3f}s"
        if self.performance_logger:
            self.performance_logger.info(message, extra=extra)
    
    def log_signal(self, signal_id: str, signal_type: str, data: dict, component: str = 'main') -> None:
        """Log signal information"""
        extra = {
            'component': component,
            'event_type': 'signal',
            'signal_id': signal_id,
            'signal_type': signal_type,
            'data': data
        }
        message = f"Signal {signal_type} (ID: {signal_id})"
        if self.signal_logger:
            self.signal_logger.info(message, extra=extra)
    
    def set_component_level(self, component: str, level: int) -> None:
        """Set log level for a specific component"""
        if component in self.loggers:
            self.loggers[component].setLevel(level)
    
    def close_all_handlers(self) -> None:
        """Close all logging handlers"""
        all_loggers = list(self.loggers.values()) + [
            self.error_logger, self.performance_logger, self.signal_logger
        ]
        
        for logger in all_loggers:
            if logger:
                for handler in logger.handlers:
                    handler.close()
                logger.handlers.clear()


# Global logging instance
_logging_instance: ComponentLogger | None = None


def setup_logging(log_dir: str = "logs") -> ComponentLogger:
    """
    Initialize and configure the centralized logging system
    
    Args:
        log_dir: Directory to store log files
        
    Returns:
        ComponentLogger instance
    """
    global _logging_instance
    
    if _logging_instance is None:
        _logging_instance = ComponentLogger(log_dir)
    
    return _logging_instance


def get_logger(component: str) -> logging.Logger:
    """
    Get a logger for a specific component
    
    Args:
        component: Component name
        
    Returns:
        Logger instance
    """
    global _logging_instance
    
    if _logging_instance is None:
        _logging_instance = ComponentLogger("logs")
    
    return _logging_instance.get_logger(component)


def log_error(message: str, exception: Exception | None = None, component: str = 'main') -> None:
    """Log an error message"""
    global _logging_instance
    
    if _logging_instance is None:
        _logging_instance = ComponentLogger("logs")
    
    _logging_instance.log_error(message, exception, component)


def log_performance(operation: str, duration: float, component: str = 'main') -> None:
    """Log performance metrics"""
    global _logging_instance
    
    if _logging_instance is None:
        _logging_instance = ComponentLogger("logs")
    
    _logging_instance.log_performance(operation, duration, component)


def log_signal(signal_id: str, signal_type: str, data: dict, component: str = 'main') -> None:
    """Log signal information"""
    global _logging_instance
    
    if _logging_instance is None:
        _logging_instance = ComponentLogger("logs")
    
    _logging_instance.log_signal(signal_id, signal_type, data, component)


def close_logging() -> None:
    """Close all logging handlers"""
    global _logging_instance
    
    if _logging_instance is not None:
        _logging_instance.close_all_handlers()
        _logging_instance = None


def cleanup_old_logs(log_dir: str = "logs", max_age_days: int = 30) -> int:
    """Delete .log files older than ``max_age_days`` (spec 2.5.A.3).

    Returns the number of files deleted.
    """
    base = Path(log_dir)
    if not base.exists():
        return 0
    cutoff = datetime.now() - timedelta(days=max_age_days)
    removed = 0
    for log_file in base.rglob("*.log"):
        try:
            mtime = datetime.fromtimestamp(log_file.stat().st_mtime)
            if mtime < cutoff:
                log_file.unlink()
                removed += 1
        except OSError:
            continue
    if removed:
        _logger = logging.getLogger("main")
        _logger.info(f"Log cleanup removed {removed} file(s) older than {max_age_days} days")
    return removed


def log_disk_usage(log_dir: str = "logs") -> dict[str, Any]:
    """Return per-log-file size info for the System Health view (spec 2.5.A.5)."""
    base = Path(log_dir)
    usage: dict[str, Any] = {"total_bytes": 0, "files": []}
    if not base.exists():
        return usage
    for log_file in sorted(base.rglob("*.log")):
        try:
            size = log_file.stat().st_size
        except OSError:
            continue
        usage["files"].append({
            "path": str(log_file),
            "bytes": size,
            "kb": round(size / 1024, 1),
        })
        usage["total_bytes"] += size
    usage["total_kb"] = round(usage["total_bytes"] / 1024, 1)
    return usage


# Cleanup on exit
import atexit

atexit.register(close_logging)