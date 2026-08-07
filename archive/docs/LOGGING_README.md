# Logging Configuration System

A comprehensive, production-ready logging system for Python applications with structured logging, log rotation, and specialized logging for different types of events.

## Features

### ✅ Different Log Levels for Components
- **DEBUG**: Detailed information for troubleshooting
- **INFO**: General operational information  
- **WARNING**: Something might be wrong
- **ERROR**: Something went wrong
- **CRITICAL**: Serious error occurred

### ✅ Component-Based Logging
Individual loggers for different system components:
- `main` - Main application logic
- `browser` - Browser-related operations
- `network` - Network communications
- `database` - Database operations
- `ui` - User interface events
- `api` - API requests and responses
- `security` - Security events and authentication
- `cache` - Cache operations

### ✅ Log Rotation and File Management
- **Automatic rotation**: 10MB per file with 5-10 backup files
- **Multiple formats**: JSON for files, colored for console
- **Organized storage**: Separate files for each component and event type

### ✅ Specialized Logging Types

#### Error Logging
- Structured error logs with exception details
- Component-based error tracking
- Automatic exception stack traces

#### Performance Logging
- Operation timing and duration tracking
- Performance metrics collection
- Component-based performance monitoring

#### Signal Logging
- Event tracking with custom signals
- Structured signal data
- Signal type categorization

### ✅ Structured Logging Format
```json
{
    "timestamp": "2025-11-06T05:37:35.223503",
    "level": "INFO",
    "logger": "main",
    "module": "test_logging",
    "function": "test_component_logging",
    "line": 43,
    "message": "Debug message from main component",
    "component": "main",
    "event_type": "error",
    "duration": 0.123
}
```

### ✅ Timestamps and Source Information
- ISO 8601 timestamps for all log entries
- Module and function name tracking
- Line number information
- Source logger identification

### ✅ Centralized Setup Function
Simple initialization with automatic configuration:
```python
from logging_config import setup_logging
logging_system = setup_logging("logs")
```

## Quick Start

### Basic Usage
```python
from logging_config import setup_logging, get_logger, log_error, log_performance, log_signal

# Initialize logging system
setup_logging("logs")

# Get a logger for a component
logger = get_logger('main')
logger.info("Application started")

# Log errors with details
try:
    risky_operation()
except Exception as e:
    log_error("Operation failed", exception=e, component='main')

# Log performance metrics
start_time = time.time()
operation()
duration = time.time() - start_time
log_performance("operation_name", duration, component='main')

# Log signals and events
log_signal("SIG001", "user_login", {"user_id": "123", "ip": "192.168.1.1"}, component='security')
```

### Running Tests
```bash
# Test the logging system
python test_logging.py

# Run usage examples
python logging_examples.py
```

## Log Files Structure

```
logs/
├── main.log          # Main application logs
├── browser.log       # Browser component logs
├── network.log       # Network operations logs
├── database.log      # Database operations logs
├── ui.log           # User interface logs
├── api.log          # API request/response logs
├── security.log     # Security events logs
├── cache.log        # Cache operations logs
├── errors.log       # All error messages
├── performance.log  # Performance metrics
└── signals.log      # Signal and event logs
```

## Advanced Features

### Custom Log Levels
```python
# Set log level for specific component
logging_system.set_component_level('network', logging.DEBUG)

# Adjust console output level
# (Only WARNING and above shown in console by default)
```

### Structured Data Logging
```python
# Add custom fields to log entries
extra = {
    'component': 'custom',
    'event_type': 'custom_event',
    'request_id': 'req_12345',
    'user_id': 'user_67890'
}
logger.info("Custom structured message", extra=extra)
```

### Error Handling Integration
```python
import logging

def handle_error(error_type, message, exception=None):
    log_error(message, exception=exception, component='main')
    logger.error(f"Error handling: {error_type}")
```

## Best Practices

### 1. Component Organization
Use appropriate component names:
- `main` for core application logic
- `database` for DB operations
- `api` for REST endpoints
- `security` for auth/authorization
- `ui` for frontend interactions
- `network` for external communications

### 2. Error Logging
- Always include context when logging errors
- Use `component` parameter to specify the source
- Include exceptions with `exc_info=True` or pass exception objects

### 3. Performance Monitoring
- Use consistent operation names
- Include timing for critical operations
- Set appropriate log levels (usually INFO for performance)

### 4. Signal Logging
- Use descriptive signal types
- Include relevant data in signal payloads
- Use meaningful signal IDs

### 5. Log Level Guidelines
- **DEBUG**: Detailed technical information, variable values
- **INFO**: Normal operational events, user actions
- **WARNING**: Unexpected but recoverable situations
- **ERROR**: Errors that don't stop the application
- **CRITICAL**: Serious errors that may stop the application

## Configuration Options

### Log Rotation Settings
```python
# Default rotation settings
file_handler = logging.handlers.RotatingFileHandler(
    "logs/component.log",
    maxBytes=10*1024*1024,  # 10MB
    backupCount=5,
    encoding='utf-8'
)
```

### Custom Formatters
The system includes two built-in formatters:
- `StructuredFormatter`: JSON output for files
- `ColoredFormatter`: Colored console output

## Cleanup
```python
from logging_config import close_logging

# Close all logging handlers
close_logging()
```

The system automatically closes handlers on program exit.

## Testing

The included test suite (`test_logging.py`) validates:
- ✅ Component-based logging
- ✅ Different log levels
- ✅ Error logging with exceptions
- ✅ Performance logging
- ✅ Signal logging
- ✅ Structured formatting
- ✅ Log file creation
- ✅ Real-world usage scenarios

## Examples

See `logging_examples.py` for comprehensive usage examples including:
- Web application logging
- Data processing pipeline logging
- Real-time system monitoring
- Security event monitoring
- Error handling patterns

## Requirements

- Python 3.6+
- Standard library modules only (no external dependencies)

## Integration

To integrate into existing applications:

1. Replace existing logging setup with:
```python
from logging_config import setup_logging
setup_logging("logs")
```

2. Update logging calls to use the new system:
```python
from logging_config import get_logger, log_error, log_performance

# Old way
import logging
logger = logging.getLogger(__name__)
logger.error("Something went wrong")

# New way
logger = get_logger('component_name')
log_error("Something went wrong", component='component_name')
```

3. Add performance monitoring to critical operations:
```python
import time
from logging_config import log_performance

start_time = time.time()
# ... operation ...
log_performance("operation_name", time.time() - start_time)
```

This logging system provides enterprise-grade logging capabilities while maintaining simplicity and ease of use.