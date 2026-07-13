"""
Centralized Logging Configuration System

This module provides comprehensive logging setup with:
- Different log levels for different components
- Log rotation and file management
- Structured logging for different event types
- Error, performance, and signal logging
- Timestamps and source information
"""

import logging
import logging.handlers
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, Any
import json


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
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(exist_ok=True)
        
        # Main loggers dictionary
        self.loggers: Dict[str, logging.Logger] = {}
        
        # Specific loggers
        self.error_logger: Optional[logging.Logger] = None
        self.performance_logger: Optional[logging.Logger] = None
        self.signal_logger: Optional[logging.Logger] = None
        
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
    
    def log_error(self, message: str, exception: Optional[Exception] = None, component: str = 'main') -> None:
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
    
    def log_signal(self, signal_id: str, signal_type: str, data: Dict, component: str = 'main') -> None:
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
_logging_instance: Optional[ComponentLogger] = None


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


def log_error(message: str, exception: Optional[Exception] = None, component: str = 'main') -> None:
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


def log_signal(signal_id: str, signal_type: str, data: Dict, component: str = 'main') -> None:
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


# Cleanup on exit
import atexit
atexit.register(close_logging)