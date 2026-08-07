# Error Handling and Recovery System

A comprehensive error handling and recovery system designed for robust AI/ML systems, providing automated error detection, recovery, monitoring, and alerting capabilities.

## Overview

This system provides enterprise-grade error handling capabilities including:

- **Global Exception Handling**: Centralized exception management with context-aware error propagation
- **Agent Failure Recovery**: Automatic agent restart mechanisms and fallback strategies  
- **API Error Handling**: Rate limiting, timeout management, and network failure recovery
- **Data Validation & Recovery**: Data quality checks, missing data handling, and correction procedures
- **Resource Management**: Memory leak detection, CPU/GPU monitoring, and resource exhaustion recovery
- **Persistence & Recovery**: Automatic state saving, system restart recovery, and data integrity checks
- **Monitoring & Alerting**: Real-time error detection, performance monitoring, and automated notifications
- **Recovery Procedures**: Automated recovery workflows and manual intervention procedures

## Architecture

The system is built with a modular architecture:

```
error_handling/
├── exceptions/           # Custom exception classes
├── recovery/            # Recovery mechanisms
│   ├── agent_recovery.py
│   ├── api_recovery.py
│   ├── data_recovery.py
│   ├── resource_management.py
│   └── persistence_recovery.py
├── monitoring/          # Monitoring and alerting
├── config/             # Configuration management
└── utils/              # Utility functions and decorators
```

## Features

### 1. Global Exception Handling

```python
from error_handling import handle_exceptions, get_global_handler

@handle_exceptions
def risky_operation():
    # Your code here
    pass

# Or use context manager
with ExceptionHandlingContext("my_operation"):
    # Your code here
    pass
```

**Features:**
- Automatic exception conversion to domain-specific errors
- Context-aware error logging and reporting
- Global exception handler registration
- Recovery strategy registration and execution

### 2. Agent Failure Recovery

```python
from error_handling.recovery import AgentRecoveryManager

recovery_manager = AgentRecoveryManager()
recovery_manager.register_agent("my_agent", agent_instance, health_check_func)

# The system automatically handles agent failures
result = agent_instance.process_data(data)
```

**Features:**
- Health monitoring and status tracking
- Automatic restart mechanisms
- Fallback agent strategies
- Circuit breaker patterns
- Recovery attempt tracking

### 3. API Error Handling

```python
from error_handling.recovery import APIErrorHandler

api_handler = APIErrorHandler()
result = api_handler.handle_api_call("market_api", "/prices", "GET")
```

**Features:**
- Rate limiting and quota management
- Circuit breaker patterns
- Timeout and retry logic
- Exponential backoff strategies
- Network failure recovery

### 4. Data Validation & Recovery

```python
from error_handling.recovery import DataRecoverySystem

data_recovery = DataRecoverySystem()
cleaned_data, quality_metrics = data_recovery.validate_and_recover_data(
    raw_data, "financial_data"
)
```

**Features:**
- Comprehensive data quality assessment
- Missing data detection and imputation
- Data corruption detection
- Automatic backup and recovery
- Quality metrics and reporting

### 5. Resource Management

```python
from error_handling.recovery import SystemResourceMonitor

resource_monitor = SystemResourceMonitor()
resource_monitor.start_monitoring()

# Check resource availability
if resource_monitor.check_resource_availability(ResourceType.MEMORY, 1000):  # 1GB
    # Proceed with memory-intensive operation
    pass
```

**Features:**
- Real-time resource monitoring (CPU, Memory, GPU, Disk)
- Memory leak detection
- Automatic resource cleanup
- Resource exhaustion recovery
- Performance baseline tracking

### 6. Persistence & Recovery

```python
from error_handling.recovery import StateManager, SystemRestartRecovery

state_manager = StateManager()
state_manager.save_state("model_config", model_config)

# System restart recovery
restart_recovery = SystemRestartRecovery(state_manager)
recovery_result = restart_recovery.perform_recovery()
```

**Features:**
- Automatic state saving and loading
- Data integrity checking
- System restart recovery
- Version management
- Backup and restore capabilities

### 7. Monitoring & Alerting

```python
from error_handling.monitoring import AlertManager, SystemHealthMonitor

alert_manager = AlertManager()
health_monitor = SystemHealthMonitor()
health_monitor.set_alert_manager(alert_manager)

# Create custom alerts
alert_manager.create_alert(
    AlertSeverity.WARNING,
    MonitoringEventType.PERFORMANCE_DEGRADATION,
    "High CPU Usage",
    "CPU usage exceeded 80%",
    "resource_monitor"
)
```

**Features:**
- Real-time system health monitoring
- Configurable alerting channels (email, Slack, log)
- Performance degradation detection
- Health score calculation
- Alert deduplication and management

### 8. Quick Integration

```python
from error_handling.utils import quick_setup

# Quick setup with default configuration
integrator = quick_setup()

# Wrap existing code with error handling
@integrator.create_component_health_check("my_component", my_health_check)
def my_function():
    # Your code with automatic error handling
    pass
```

**Features:**
- One-line system setup
- Decorators for easy integration
- Context managers for common patterns
- Performance monitoring utilities
- Health check endpoints

## Configuration

The system uses a centralized configuration system:

```python
from error_handling.config import create_config_manager

config_manager = create_config_manager("config.yaml")
config = config_manager.load_config()
```

### Sample Configuration (YAML)

```yaml
global_exception_handling:
  max_retry_attempts: 3
  retry_delay: 1.0
  circuit_breaker_threshold: 5
  enable_recovery: true

api_error_handling:
  default_timeout: 30.0
  default_max_retries: 3
  circuit_breaker_enabled: true
  rate_limit_enabled: true

resource_management:
  monitoring_interval: 10
  thresholds:
    memory: { warning: 80, critical: 95 }
    cpu: { warning: 70, critical: 90 }
    disk: { warning: 85, critical: 95 }

monitoring_alerting:
  alert_manager:
    log: { enabled: true, level: INFO }
    email:
      enabled: false
      recipients: ["admin@example.com"]
```

## Usage Examples

### Basic Setup

```python
from error_handling import quick_setup

# Quick setup with all components
integrator = quick_setup()

# Your application code with automatic error handling
# ...
```

### Agent Integration

```python
# Wrap an existing agent with error handling
class MyAgent:
    def process_data(self, data):
        # Your agent logic
        return processed_data

# Create agent and wrap it
agent = MyAgent()
integrator.wrap_agent("my_agent", agent, health_check_func=agent.health_check)

# Use the agent - failures are automatically handled
result = agent.process_data(data)
```

### Data Pipeline Integration

```python
# Wrap data processing with validation and recovery
@integrator.setup_data_validation("financial_data")
def load_financial_data():
    # Your data loading logic
    return raw_data

clean_data = load_financial_data()  # Automatic validation and cleaning
```

### API Integration

```python
# Wrap API calls with error handling
api_wrapper = integrator.wrap_api_call("market_data")

@api_wrapper
def fetch_market_data():
    # Your API call logic
    return market_data

data = fetch_market_data()  # Automatic retry and circuit breaker
```

### Performance Monitoring

```python
from error_handling.utils import PerformanceMonitor

perf_monitor = PerformanceMonitor(integrator)

def business_operation():
    # Your operation
    return result

# Automatic performance tracking
result = business_operation()
perf_monitor.record_operation("business_operation", duration, success=True)
```

## Error Types

The system provides comprehensive error types:

- **AgentError**: Agent-related failures
- **APIError**: API and network failures
- **DataError**: Data quality and validation issues
- **ModelError**: ML model operation failures
- **ResourceError**: System resource exhaustion
- **PersistenceError**: State management failures
- **CriticalSystemError**: Critical system failures

Each error type includes:
- Detailed error messages and codes
- Context information
- Recovery recommendations
- Severity classification

## Monitoring Dashboard

The system provides real-time monitoring capabilities:

### Health Metrics
- Overall system health score
- Component-specific health status
- Resource utilization tracking
- Performance trend analysis

### Alert Management
- Active alert dashboard
- Alert history and analytics
- Configurable notification channels
- Alert escalation procedures

### Recovery Tracking
- Recovery attempt statistics
- Success/failure rates
- Recovery time analytics
- System restart procedures

## Best Practices

### 1. Graceful Degradation
```python
# Design systems to degrade gracefully
def process_with_fallbacks(data):
    try:
        return primary_processor.process(data)
    except PrimaryProcessorError:
        logger.warning("Primary processor failed, using fallback")
        return fallback_processor.process(data)
```

### 2. Circuit Breakers
```python
# Use circuit breakers for external dependencies
api_handler = APIErrorHandler()
result = api_handler.handle_api_call("external_service", "/data")
```

### 3. Health Checks
```python
# Implement meaningful health checks
def system_health_check():
    return {
        'database_connected': check_database(),
        'external_apis_responsive': check_external_apis(),
        'memory_available': check_memory() > 0.1,
        'disk_space_available': check_disk_space() > 0.1
    }
```

### 4. State Management
```python
# Save critical state regularly
def save_critical_state():
    integrator.save_system_state("critical_state", {
        'current_batch': batch_id,
        'processed_items': processed_count,
        'last_checkpoint': datetime.now()
    })
```

### 5. Resource Monitoring
```python
# Monitor resource usage before heavy operations
def prepare_for_heavy_operation():
    if not integrator.check_resource_availability("memory", 2000):  # 2GB
        raise ResourceError("Insufficient memory for operation")
```

## Installation

```bash
# Clone or download the error handling system
# Install dependencies
pip install pandas numpy psutil

# Optional dependencies for full functionality
pip install GPUtil  # For GPU monitoring
```

## Demo

Run the comprehensive demonstration:

```bash
python error_handling_demo.py
```

This demonstrates all system features including:
- Exception handling and recovery
- Agent failure scenarios
- API error handling
- Data validation and recovery
- Resource monitoring
- System persistence
- Alert generation
- Performance monitoring

## Performance Impact

The system is designed to minimize performance impact:

- **Low Overhead**: Sub-millisecond overhead for most operations
- **Async Support**: Non-blocking monitoring and alerting
- **Configurable**: Adjustable monitoring intervals and thresholds
- **Efficient**: Circular buffers for metrics storage
- **Smart**: Deduplication and intelligent sampling

## Support

### Documentation
- Comprehensive inline documentation
- Configuration examples
- Best practices guide
- Troubleshooting procedures

### Monitoring
- Real-time health dashboards
- Performance metrics
- Error analytics
- Recovery statistics

### Maintenance
- Automatic cleanup procedures
- Log rotation and archival
- Configuration validation
- Health check automation

## License

This error handling and recovery system is provided as-is for educational and commercial use.

## Contributing

To extend or customize the system:

1. **Custom Exception Types**: Add domain-specific exceptions
2. **Recovery Strategies**: Implement custom recovery logic
3. **Monitoring Hooks**: Add custom monitoring callbacks
4. **Notification Channels**: Create new alert delivery methods
5. **Health Checks**: Implement component-specific health checks

The system is designed to be extensible and customizable for different use cases and environments.