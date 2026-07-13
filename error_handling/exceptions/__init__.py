"""
Custom exception classes for comprehensive error handling system.
"""

class FinSightError(Exception):
    """Base exception for all FinSight system errors."""
    
    def __init__(self, message, error_code=None, context=None, recoverable=True):
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.context = context or {}
        self.recoverable = recoverable
        self.timestamp = self._get_timestamp()
        
    def _get_timestamp(self):
        """Get current timestamp for error logging."""
        from datetime import datetime
        return datetime.now().isoformat()
    
    def to_dict(self):
        """Convert exception to dictionary for logging."""
        return {
            'error_type': self.__class__.__name__,
            'message': self.message,
            'error_code': self.error_code,
            'context': self.context,
            'recoverable': self.recoverable,
            'timestamp': self.timestamp
        }


# Agent-specific exceptions
class AgentError(FinSightError):
    """Base exception for agent-related errors."""
    pass


class AgentNotFoundError(AgentError):
    """Raised when an agent cannot be found."""
    
    def __init__(self, agent_name, context=None):
        super().__init__(
            f"Agent '{agent_name}' not found",
            error_code="AGENT_NOT_FOUND",
            context={'agent_name': agent_name, **(context or {})},
            recoverable=True
        )


class AgentInitializationError(AgentError):
    """Raised when an agent fails to initialize."""
    
    def __init__(self, agent_name, reason=None, context=None):
        super().__init__(
            f"Failed to initialize agent '{agent_name}': {reason}",
            error_code="AGENT_INIT_FAILED",
            context={'agent_name': agent_name, 'reason': reason, **(context or {})},
            recoverable=True
        )


class AgentExecutionError(AgentError):
    """Raised when an agent fails during execution."""
    
    def __init__(self, agent_name, operation, reason=None, context=None):
        super().__init__(
            f"Agent '{agent_name}' failed during {operation}: {reason}",
            error_code="AGENT_EXECUTION_FAILED",
            context={
                'agent_name': agent_name,
                'operation': operation,
                'reason': reason,
                **(context or {})
            },
            recoverable=True
        )


# API-specific exceptions
class APIError(FinSightError):
    """Base exception for API-related errors."""
    pass


class RateLimitError(APIError):
    """Raised when API rate limit is exceeded."""
    
    def __init__(self, api_name, retry_after=None, context=None):
        super().__init__(
            f"Rate limit exceeded for API '{api_name}'",
            error_code="RATE_LIMIT_EXCEEDED",
            context={'api_name': api_name, 'retry_after': retry_after, **(context or {})},
            recoverable=True
        )


class APITimeoutError(APIError):
    """Raised when API request times out."""
    
    def __init__(self, api_name, timeout_duration=None, context=None):
        super().__init__(
            f"API request to '{api_name}' timed out after {timeout_duration}s",
            error_code="API_TIMEOUT",
            context={'api_name': api_name, 'timeout': timeout_duration, **(context or {})},
            recoverable=True
        )


class APINetworkError(APIError):
    """Raised when network-related API errors occur."""
    
    def __init__(self, api_name, network_error=None, context=None):
        super().__init__(
            f"Network error occurred with API '{api_name}': {network_error}",
            error_code="API_NETWORK_ERROR",
            context={'api_name': api_name, 'network_error': network_error, **(context or {})},
            recoverable=True
        )


class APIQuotaExceededError(APIError):
    """Raised when API quota is exceeded."""
    
    def __init__(self, api_name, quota_info=None, context=None):
        super().__init__(
            f"API quota exceeded for '{api_name}'",
            error_code="API_QUOTA_EXCEEDED",
            context={'api_name': api_name, 'quota_info': quota_info, **(context or {})},
            recoverable=True
        )


# Data-related exceptions
class DataError(FinSightError):
    """Base exception for data-related errors."""
    pass


class DataValidationError(DataError):
    """Raised when data validation fails."""
    
    def __init__(self, data_type, validation_rule, invalid_value=None, context=None):
        super().__init__(
            f"Data validation failed for {data_type}: {validation_rule}",
            error_code="DATA_VALIDATION_FAILED",
            context={
                'data_type': data_type,
                'validation_rule': validation_rule,
                'invalid_value': invalid_value,
                **(context or {})
            },
            recoverable=True
        )


class MissingDataError(DataError):
    """Raised when required data is missing."""
    
    def __init__(self, data_source, data_type, context=None):
        super().__init__(
            f"Missing {data_type} from {data_source}",
            error_code="DATA_MISSING",
            context={'data_source': data_source, 'data_type': data_type, **(context or {})},
            recoverable=True
        )


class DataCorruptionError(DataError):
    """Raised when data corruption is detected."""
    
    def __init__(self, data_source, corruption_type=None, context=None):
        super().__init__(
            f"Data corruption detected in {data_source}: {corruption_type}",
            error_code="DATA_CORRUPTION",
            context={'data_source': data_source, 'corruption_type': corruption_type, **(context or {})},
            recoverable=False
        )


# Resource-related exceptions
class ResourceError(FinSightError):
    """Base exception for resource-related errors."""
    pass


class MemoryExhaustionError(ResourceError):
    """Raised when system memory is exhausted."""
    
    def __init__(self, memory_usage=None, threshold=None, context=None):
        super().__init__(
            f"System memory exhaustion detected",
            error_code="MEMORY_EXHAUSTION",
            context={'memory_usage': memory_usage, 'threshold': threshold, **(context or {})},
            recoverable=True
        )


class CPUOverloadError(ResourceError):
    """Raised when CPU usage is critically high."""
    
    def __init__(self, cpu_usage=None, threshold=None, context=None):
        super().__init__(
            f"CPU overload detected: {cpu_usage}%",
            error_code="CPU_OVERLOAD",
            context={'cpu_usage': cpu_usage, 'threshold': threshold, **(context or {})},
            recoverable=True
        )


class GPUError(ResourceError):
    """Base exception for GPU-related errors."""
    pass


class GPUOutOfMemoryError(GPUError):
    """Raised when GPU memory is exhausted."""
    
    def __init__(self, gpu_id=None, memory_usage=None, context=None):
        super().__init__(
            f"GPU memory exhausted on device {gpu_id}",
            error_code="GPU_OOM",
            context={'gpu_id': gpu_id, 'memory_usage': memory_usage, **(context or {})},
            recoverable=True
        )


# Model-related exceptions
class ModelError(FinSightError):
    """Base exception for model-related errors."""
    pass


class ModelLoadingError(ModelError):
    """Raised when model loading fails."""
    
    def __init__(self, model_path, reason=None, context=None):
        super().__init__(
            f"Failed to load model from {model_path}: {reason}",
            error_code="MODEL_LOADING_FAILED",
            context={'model_path': model_path, 'reason': reason, **(context or {})},
            recoverable=True
        )


class ModelPredictionError(ModelError):
    """Raised when model prediction fails."""
    
    def __init__(self, model_name, input_shape=None, error=None, context=None):
        super().__init__(
            f"Model '{model_name}' prediction failed",
            error_code="MODEL_PREDICTION_FAILED",
            context={'model_name': model_name, 'input_shape': input_shape, 'error': error, **(context or {})},
            recoverable=True
        )


# Configuration exceptions
class ConfigurationError(FinSightError):
    """Raised when configuration issues occur."""
    pass


class ConfigValidationError(ConfigurationError):
    """Raised when configuration validation fails."""
    
    def __init__(self, config_key, expected_type=None, actual_value=None, context=None):
        super().__init__(
            f"Configuration validation failed for '{config_key}'",
            error_code="CONFIG_VALIDATION_FAILED",
            context={
                'config_key': config_key,
                'expected_type': expected_type,
                'actual_value': actual_value,
                **(context or {})
            },
            recoverable=False
        )


# Persistence exceptions
class PersistenceError(FinSightError):
    """Base exception for persistence-related errors."""
    pass


class StateSaveError(PersistenceError):
    """Raised when state saving fails."""
    
    def __init__(self, state_type, storage_location=None, error=None, context=None):
        super().__init__(
            f"Failed to save {state_type} state",
            error_code="STATE_SAVE_FAILED",
            context={
                'state_type': state_type,
                'storage_location': storage_location,
                'error': error,
                **(context or {})
            },
            recoverable=True
        )


class StateLoadError(PersistenceError):
    """Raised when state loading fails."""
    
    def __init__(self, state_type, storage_location=None, error=None, context=None):
        super().__init__(
            f"Failed to load {state_type} state",
            error_code="STATE_LOAD_FAILED",
            context={
                'state_type': state_type,
                'storage_location': storage_location,
                'error': error,
                **(context or {})
            },
            recoverable=True
        )


# Critical system exceptions
class CriticalSystemError(FinSightError):
    """Base exception for critical system errors."""
    
    def __init__(self, message, error_code=None, context=None):
        super().__init__(
            message,
            error_code=error_code or "CRITICAL_SYSTEM_ERROR",
            context=context,
            recoverable=False
        )


class SystemCorruptionError(CriticalSystemError):
    """Raised when critical system corruption is detected."""
    
    def __init__(self, corruption_details=None, context=None):
        super().__init__(
            "Critical system corruption detected",
            error_code="SYSTEM_CORRUPTION",
            context={'corruption_details': corruption_details, **(context or {})},
            recoverable=False
        )


class SecurityViolationError(CriticalSystemError):
    """Raised when security violations are detected."""
    
    def __init__(self, violation_type, details=None, context=None):
        super().__init__(
            f"Security violation detected: {violation_type}",
            error_code="SECURITY_VIOLATION",
            context={'violation_type': violation_type, 'details': details, **(context or {})},
            recoverable=False
        )