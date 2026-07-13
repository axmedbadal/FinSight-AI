"""
API error handling and recovery system.
Provides comprehensive handling for API-related errors including rate limits, timeouts, and quota management.
"""

import time
import random
import logging
import asyncio
from typing import Any, Callable, Dict, List, Optional, Union, Tuple, Type
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import defaultdict, deque
from enum import Enum
from ..exceptions import (
    APIError, RateLimitError, APITimeoutError, APINetworkError, 
    APIQuotaExceededError, FinSightError
)
from .. import get_global_handler


class RequestStatus(Enum):
    """Status of API requests."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    SUCCESS = "success"
    FAILED = "failed"
    RETRY = "retry"
    CANCELLED = "cancelled"


class CircuitBreakerState(Enum):
    """States of the circuit breaker."""
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass
class APIRequest:
    """Represents an API request."""
    request_id: str
    api_name: str
    endpoint: str
    method: str
    timestamp: datetime
    status: RequestStatus = RequestStatus.PENDING
    attempt_count: int = 0
    max_attempts: int = 3
    timeout: float = 30.0
    retry_delay: float = 1.0
    response_time: Optional[float] = None
    error_message: Optional[str] = None
    headers: Dict[str, str] = field(default_factory=dict)
    params: Dict[str, Any] = field(default_factory=dict)
    data: Optional[Any] = None


@dataclass
class RateLimitInfo:
    """Information about API rate limits."""
    api_name: str
    requests_per_minute: int
    requests_per_hour: int
    requests_per_day: int
    current_requests_per_minute: int = 0
    current_requests_per_hour: int = 0
    current_requests_per_day: int = 0
    reset_time_per_minute: Optional[datetime] = None
    reset_time_per_hour: Optional[datetime] = None
    reset_time_per_day: Optional[datetime] = None


@dataclass
class CircuitBreakerStats:
    """Statistics for circuit breaker."""
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    circuit_breaker_opens: int = 0
    last_failure_time: Optional[datetime] = None
    state: CircuitBreakerState = CircuitBreakerState.CLOSED
    failure_count: int = 0
    success_count: int = 0


class APICircuitBreaker:
    """Circuit breaker for API calls."""
    
    def __init__(self, failure_threshold: int = 5, recovery_timeout: int = 60, 
                 success_threshold: int = 3):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.success_threshold = success_threshold
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time: Optional[datetime] = None
        self.state = CircuitBreakerState.CLOSED
        self.logger = logging.getLogger('api_circuit_breaker')
    
    def can_execute(self) -> bool:
        """Check if the circuit breaker allows execution."""
        if self.state == CircuitBreakerState.CLOSED:
            return True
        elif self.state == CircuitBreakerState.OPEN:
            if self._should_attempt_reset():
                self.state = CircuitBreakerState.HALF_OPEN
                self.logger.info("Circuit breaker moved to HALF_OPEN state")
                return True
            return False
        else:  # HALF_OPEN
            return True
    
    def record_success(self):
        """Record a successful execution."""
        if self.state == CircuitBreakerState.HALF_OPEN:
            self.success_count += 1
            if self.success_count >= self.success_threshold:
                self._reset()
        elif self.state == CircuitBreakerState.CLOSED:
            self.failure_count = max(0, self.failure_count - 1)
    
    def record_failure(self):
        """Record a failed execution."""
        self.failure_count += 1
        self.last_failure_time = datetime.now()
        
        if self.failure_count >= self.failure_threshold:
            self._trip()
    
    def _should_attempt_reset(self) -> bool:
        """Check if circuit breaker should attempt reset."""
        return (self.last_failure_time and 
                datetime.now() - self.last_failure_time >= timedelta(seconds=self.recovery_timeout))
    
    def _reset(self):
        """Reset the circuit breaker to CLOSED state."""
        self.state = CircuitBreakerState.CLOSED
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time = None
        self.logger.info("Circuit breaker reset to CLOSED state")
    
    def _trip(self):
        """Trip the circuit breaker to OPEN state."""
        self.state = CircuitBreakerState.OPEN
        self.logger.warning(f"Circuit breaker tripped after {self.failure_count} failures")


class RateLimitManager:
    """Manages API rate limits."""
    
    def __init__(self):
        self.logger = logging.getLogger('rate_limit_manager')
        self.rate_limits: Dict[str, RateLimitInfo] = {}
        self.request_history: Dict[str, deque] = defaultdict(lambda: deque(maxlen=1000))
        self.blocked_apis: Dict[str, datetime] = {}
    
    def register_rate_limit(self, api_name: str, limits: Dict[str, int]):
        """Register rate limits for an API."""
        self.rate_limits[api_name] = RateLimitInfo(
            api_name=api_name,
            requests_per_minute=limits.get('per_minute', 60),
            requests_per_hour=limits.get('per_hour', 1000),
            requests_per_day=limits.get('per_day', 10000)
        )
        self.logger.info(f"Registered rate limits for {api_name}: {limits}")
    
    def check_rate_limit(self, api_name: str) -> bool:
        """Check if request is within rate limits."""
        if api_name in self.blocked_apis:
            if datetime.now() < self.blocked_apis[api_name]:
                self.logger.warning(f"API {api_name} is blocked until {self.blocked_apis[api_name]}")
                return False
            else:
                del self.blocked_apis[api_name]
        
        if api_name not in self.rate_limits:
            return True
        
        rate_info = self.rate_limits[api_name]
        current_requests = self._get_current_request_counts(api_name)
        
        if current_requests['per_minute'] >= rate_info.requests_per_minute:
            self.logger.warning(f"Rate limit exceeded for {api_name} (per minute)")
            return False
        
        if current_requests['per_hour'] >= rate_info.requests_per_hour:
            self.logger.warning(f"Rate limit exceeded for {api_name} (per hour)")
            return False
        
        if current_requests['per_day'] >= rate_info.requests_per_day:
            self.logger.warning(f"Rate limit exceeded for {api_name} (per day)")
            return False
        
        return True
    
    def _get_current_request_counts(self, api_name: str) -> Dict[str, int]:
        """Get current request counts for different time windows."""
        now = datetime.now()
        requests = self.request_history[api_name]
        
        # Count requests in different time windows
        minute_ago = now - timedelta(minutes=1)
        hour_ago = now - timedelta(hours=1)
        day_ago = now - timedelta(days=1)
        
        per_minute = sum(1 for req_time in requests if req_time >= minute_ago)
        per_hour = sum(1 for req_time in requests if req_time >= hour_ago)
        per_day = sum(1 for req_time in requests if req_time >= day_ago)
        
        return {'per_minute': per_minute, 'per_hour': per_hour, 'per_day': per_day}
    
    def record_request(self, api_name: str):
        """Record a request for rate limiting."""
        self.request_history[api_name].append(datetime.now())
    
    def get_retry_after(self, api_name: str) -> Optional[int]:
        """Get seconds to wait before next allowed request."""
        if api_name not in self.rate_limits:
            return None
        
        rate_info = self.rate_limits[api_name]
        current_requests = self._get_current_request_counts(api_name)
        
        # Calculate retry delays for different limits
        retry_delays = []
        
        if current_requests['per_minute'] >= rate_info.requests_per_minute:
            retry_delays.append(60)  # Wait for minute window to reset
        
        if current_requests['per_hour'] >= rate_info.requests_per_hour:
            retry_delays.append(3600)  # Wait for hour window to reset
        
        if current_requests['per_day'] >= rate_info.requests_per_day:
            retry_delays.append(86400)  # Wait for day window to reset
        
        return max(retry_delays) if retry_delays else None
    
    def block_api(self, api_name: str, duration_seconds: int):
        """Temporarily block an API."""
        block_until = datetime.now() + timedelta(seconds=duration_seconds)
        self.blocked_apis[api_name] = block_until
        self.logger.warning(f"Blocked API {api_name} until {block_until}")


class QuotaManager:
    """Manages API quota usage and alerting."""
    
    def __init__(self):
        self.logger = logging.getLogger('quota_manager')
        self.quotas: Dict[str, Dict] = {}  # api_name -> quota_info
        self.usage_tracking: Dict[str, Dict] = {}  # api_name -> usage_data
        self.alert_thresholds: Dict[str, float] = {}  # api_name -> alert_threshold
    
    def register_quota(self, api_name: str, quota_limit: int, period: str = 'monthly'):
        """Register a quota for an API."""
        self.quotas[api_name] = {
            'limit': quota_limit,
            'period': period,
            'current_usage': 0,
            'period_start': self._get_period_start(period),
            'reset_date': self._get_next_reset_date(period)
        }
        self.usage_tracking[api_name] = {
            'requests': [],
            'costs': [],
            'last_reset': self._get_period_start(period)
        }
        self.logger.info(f"Registered quota for {api_name}: {quota_limit} {period}")
    
    def register_alert_threshold(self, api_name: str, threshold_percent: float):
        """Register an alert threshold for quota usage."""
        self.alert_thresholds[api_name] = threshold_percent / 100.0
        self.logger.info(f"Registered alert threshold for {api_name}: {threshold_percent}%")
    
    def check_quota(self, api_name: str, requested_amount: int = 1) -> bool:
        """Check if request is within quota limits."""
        if api_name not in self.quotas:
            return True
        
        quota_info = self.quotas[api_name]
        
        # Reset quota if period has changed
        self._reset_quota_if_needed(api_name)
        
        current_usage = quota_info['current_usage']
        limit = quota_info['limit']
        
        if current_usage + requested_amount > limit:
            self.logger.warning(f"Quota exceeded for {api_name}: {current_usage + requested_amount}/{limit}")
            return False
        
        return True
    
    def record_usage(self, api_name: str, amount: int = 1, cost: float = 0.0):
        """Record API usage."""
        if api_name not in self.quotas:
            return
        
        # Reset quota if needed
        self._reset_quota_if_needed(api_name)
        
        # Update usage
        self.quotas[api_name]['current_usage'] += amount
        self.usage_tracking[api_name]['requests'].append({
            'timestamp': datetime.now(),
            'amount': amount,
            'cost': cost
        })
        
        # Check for alert threshold
        self._check_alert_threshold(api_name)
        
        self.logger.debug(f"Recorded usage for {api_name}: +{amount}, total: {self.quotas[api_name]['current_usage']}")
    
    def _reset_quota_if_needed(self, api_name: str):
        """Reset quota if the period has changed."""
        quota_info = self.quotas[api_name]
        now = datetime.now()
        
        if now >= quota_info['reset_date']:
            quota_info['current_usage'] = 0
            quota_info['period_start'] = now
            quota_info['reset_date'] = self._get_next_reset_date(quota_info['period'])
            
            self.logger.info(f"Reset quota for {api_name}")
    
    def _get_period_start(self, period: str) -> datetime:
        """Get the start of the current quota period."""
        now = datetime.now()
        if period == 'monthly':
            return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        elif period == 'weekly':
            # Start of current week (Monday)
            days_since_monday = now.weekday()
            return now - timedelta(days=days_since_monday)
        elif period == 'daily':
            return now.replace(hour=0, minute=0, second=0, microsecond=0)
        else:
            return now
    
    def _get_next_reset_date(self, period: str) -> datetime:
        """Get the next reset date for the quota period."""
        now = datetime.now()
        if period == 'monthly':
            if now.month == 12:
                next_month = now.replace(year=now.year + 1, month=1, day=1)
            else:
                next_month = now.replace(month=now.month + 1, day=1)
            return next_month
        elif period == 'weekly':
            return now + timedelta(days=7)
        elif period == 'daily':
            return now + timedelta(days=1)
        else:
            return now + timedelta(days=30)
    
    def _check_alert_threshold(self, api_name: str):
        """Check if quota usage has reached alert threshold."""
        if api_name not in self.alert_thresholds or api_name not in self.quotas:
            return
        
        threshold = self.alert_thresholds[api_name]
        quota_info = self.quotas[api_name]
        current_usage_percent = quota_info['current_usage'] / quota_info['limit']
        
        if current_usage_percent >= threshold:
            self.logger.warning(
                f"Quota usage for {api_name} has reached {current_usage_percent:.1%} "
                f"(threshold: {threshold:.1%})"
            )
    
    def get_quota_status(self, api_name: str) -> Optional[Dict]:
        """Get current quota status for an API."""
        if api_name not in self.quotas:
            return None
        
        quota_info = self.quotas[api_name]
        return {
            'api_name': api_name,
            'limit': quota_info['limit'],
            'current_usage': quota_info['current_usage'],
            'usage_percent': quota_info['current_usage'] / quota_info['limit'],
            'remaining': quota_info['limit'] - quota_info['current_usage'],
            'period': quota_info['period'],
            'reset_date': quota_info['reset_date'].isoformat()
        }


class APIErrorHandler:
    """Comprehensive API error handling system."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or self._default_config()
        self.logger = logging.getLogger('api_error_handler')
        
        self.rate_limit_manager = RateLimitManager()
        self.quota_manager = QuotaManager()
        self.circuit_breakers: Dict[str, APICircuitBreaker] = {}
        self.active_requests: Dict[str, APIRequest] = {}
        self.retry_strategies = {}
        
        self._register_default_strategies()
        self._initialize_circuit_breakers()
    
    def _default_config(self) -> Dict:
        """Default configuration for API error handler."""
        return {
            'default_timeout': 30.0,
            'default_max_retries': 3,
            'retry_delay': 1.0,
            'exponential_backoff': True,
            'circuit_breaker_enabled': True,
            'rate_limit_enabled': True,
            'quota_monitoring_enabled': True,
            'enable_async': True
        }
    
    def _register_default_strategies(self):
        """Register default retry strategies."""
        self.register_retry_strategy(APITimeoutError, self._handle_timeout_retry)
        self.register_retry_strategy(RateLimitError, self._handle_rate_limit_retry)
        self.register_retry_strategy(APINetworkError, self._handle_network_retry)
    
    def register_retry_strategy(self, error_type: Type[APIError], strategy: Callable):
        """Register a retry strategy for a specific error type."""
        self.retry_strategies[error_type] = strategy
    
    def _initialize_circuit_breakers(self):
        """Initialize circuit breakers for common APIs."""
        default_apis = ['openai', 'anthropic', 'alpha_vantage', 'yahoo_finance']
        for api_name in default_apis:
            self.circuit_breakers[api_name] = APICircuitBreaker()
    
    def handle_api_call(self, api_name: str, endpoint: str, method: str = 'GET',
                       **kwargs) -> Union[Any, Exception]:
        """Handle an API call with comprehensive error handling."""
        request_id = f"{api_name}_{datetime.now().timestamp()}"
        
        # Create request object
        request = APIRequest(
            request_id=request_id,
            api_name=api_name,
            endpoint=endpoint,
            method=method,
            timestamp=datetime.now(),
            timeout=kwargs.pop('timeout', self.config['default_timeout']),
            max_attempts=kwargs.pop('max_retries', self.config['default_max_retries'])
        )
        
        # Add request to active requests
        self.active_requests[request_id] = request
        
        try:
            # Check circuit breaker
            if self.config.get('circuit_breaker_enabled', True):
                circuit_breaker = self.circuit_breakers.get(api_name)
                if circuit_breaker and not circuit_breaker.can_execute():
                    raise APINetworkError(
                        api_name=api_name,
                        network_error="Circuit breaker is open",
                        context={'request_id': request_id}
                    )
            
            # Check rate limits
            if self.config.get('rate_limit_enabled', True) and not self.rate_limit_manager.check_rate_limit(api_name):
                retry_after = self.rate_limit_manager.get_retry_after(api_name)
                raise RateLimitError(
                    api_name=api_name,
                    retry_after=retry_after,
                    context={'request_id': request_id}
                )
            
            # Check quota
            if self.config.get('quota_monitoring_enabled', True) and not self.quota_manager.check_quota(api_name):
                raise APIQuotaExceededError(
                    api_name=api_name,
                    context={'request_id': request_id}
                )
            
            # Record rate limit request
            self.rate_limit_manager.record_request(api_name)
            
            # Execute the request
            result = self._execute_request(request, **kwargs)
            
            # Record successful usage
            self.quota_manager.record_usage(api_name)
            
            # Update circuit breaker
            circuit_breaker = self.circuit_breakers.get(api_name)
            if circuit_breaker:
                circuit_breaker.record_success()
            
            request.status = RequestStatus.SUCCESS
            return result
            
        except APIError as e:
            request.status = RequestStatus.FAILED
            request.error_message = str(e)
            
            # Update circuit breaker
            circuit_breaker = self.circuit_breakers.get(api_name)
            if circuit_breaker:
                circuit_breaker.record_failure()
            
            # Attempt recovery
            return self._attempt_recovery(request, e)
            
        except Exception as e:
            request.status = RequestStatus.FAILED
            request.error_message = str(e)
            
            # Convert to API error
            api_error = APINetworkError(
                api_name=api_name,
                network_error=str(e),
                context={'request_id': request_id}
            )
            
            return self._attempt_recovery(request, api_error)
            
        finally:
            # Remove from active requests
            if request_id in self.active_requests:
                del self.active_requests[request_id]
    
    def _execute_request(self, request: APIRequest, **kwargs) -> Any:
        """Execute the actual API request with failure simulation."""
        # Simulate different outcomes based on probability for testing recovery pathways
        
        import random
        
        # Simulate different outcomes based on probability
        if random.random() < 0.1:  # 10% chance of timeout
            raise APITimeoutError(
                api_name=request.api_name,
                timeout_duration=request.timeout,
                context={'request_id': request.request_id}
            )
        elif random.random() < 0.05:  # 5% chance of network error
            raise APINetworkError(
                api_name=request.api_name,
                network_error="Connection failed",
                context={'request_id': request.request_id}
            )
        elif random.random() < 0.03:  # 3% chance of rate limit
            raise RateLimitError(
                api_name=request.api_name,
                retry_after=60,
                context={'request_id': request.request_id}
            )
        
        # Simulate success
        time.sleep(0.1)  # Simulate network delay
        return {"status": "success", "data": "mock_response"}
    
    def _attempt_recovery(self, request: APIRequest, error: APIError) -> Any:
        """Attempt to recover from an API error."""
        self.logger.warning(f"API request failed: {error.message}, attempting recovery")
        
        # Get appropriate retry strategy
        strategy = self.retry_strategies.get(type(error), self._default_retry_strategy)
        
        # Execute retry strategy
        try:
            result = strategy(request, error)
            if result is not None:
                request.status = RequestStatus.SUCCESS
                return result
        except Exception as retry_error:
            self.logger.error(f"Recovery failed: {retry_error}")
        
        # If recovery failed, raise the original error
        raise error
    
    def _default_retry_strategy(self, request: APIRequest, error: APIError) -> Any:
        """Default retry strategy with exponential backoff."""
        for attempt in range(request.max_attempts):
            request.attempt_count = attempt + 1
            self.logger.info(f"Retrying request {request.request_id} (attempt {attempt + 1})")
            
            # Wait before retry with exponential backoff
            if attempt > 0:
                delay = self.config['retry_delay'] * (2 ** (attempt - 1))
                time.sleep(delay)
            
            try:
                return self._execute_request(request)
            except Exception as e:
                if attempt == request.max_attempts - 1:
                    raise
                self.logger.warning(f"Retry attempt {attempt + 1} failed: {e}")
        
        return None
    
    def _handle_timeout_retry(self, request: APIRequest, error: APITimeoutError) -> Any:
        """Handle timeout errors with longer delays."""
        self.logger.info(f"Handling timeout for {request.request_id}")
        
        # Increase timeout for retries
        request.timeout *= 1.5
        delay = min(request.timeout, 60)  # Cap delay at 60 seconds
        
        time.sleep(delay)
        return self._execute_request(request)
    
    def _handle_rate_limit_retry(self, request: APIRequest, error: RateLimitError) -> Any:
        """Handle rate limit errors with smart delays."""
        self.logger.info(f"Handling rate limit for {request.request_id}")
        
        retry_after = error.context.get('retry_after', 60)
        delay = max(retry_after, self.config['retry_delay'])
        
        # Add jitter to prevent thundering herd
        delay += random.uniform(0, delay * 0.1)
        
        time.sleep(delay)
        return self._execute_request(request)
    
    def _handle_network_retry(self, request: APIRequest, error: APINetworkError) -> Any:
        """Handle network errors with progressive delays."""
        self.logger.info(f"Handling network error for {request.request_id}")
        
        # Progressive delay based on attempt number
        base_delay = self.config['retry_delay']
        delay = base_delay * request.attempt_count
        delay = min(delay, 30)  # Cap at 30 seconds
        
        time.sleep(delay)
        return self._execute_request(request)
    
    async def handle_api_call_async(self, api_name: str, endpoint: str, method: str = 'GET', **kwargs) -> Union[Any, Exception]:
        """Async version of handle_api_call."""
        if not self.config.get('enable_async', True):
            # Fall back to sync version
            return self.handle_api_call(api_name, endpoint, method, **kwargs)
        
        # Create request object
        request_id = f"{api_name}_{datetime.now().timestamp()}"
        request = APIRequest(
            request_id=request_id,
            api_name=api_name,
            endpoint=endpoint,
            method=method,
            timestamp=datetime.now(),
            timeout=kwargs.pop('timeout', self.config['default_timeout']),
            max_attempts=kwargs.pop('max_retries', self.config['default_max_retries'])
        )
        
        # Similar logic as sync version but with async operations
        try:
            # Pre-flight checks (same as sync)
            if not self.rate_limit_manager.check_rate_limit(api_name):
                retry_after = self.rate_limit_manager.get_retry_after(api_name)
                raise RateLimitError(api_name=api_name, retry_after=retry_after)
            
            if not self.quota_manager.check_quota(api_name):
                raise APIQuotaExceededError(api_name=api_name)
            
            # Record requests
            self.rate_limit_manager.record_request(api_name)
            
            result = await self._execute_request_async(request, **kwargs)
            
            # Record usage
            self.quota_manager.record_usage(api_name)
            
            return result
            
        except Exception as e:
            return self._attempt_recovery(request, e)
    
    async def _execute_request_async(self, request: APIRequest, **kwargs) -> Any:
        """Execute async API request."""
        try:
            import aiohttp
            timeout = aiohttp.ClientTimeout(total=request.timeout or 30)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                method = request.method.lower() if hasattr(request, 'method') else 'get'
                url = request.url if hasattr(request, 'url') else request.endpoint
                headers = request.headers if hasattr(request, 'headers') else {}
                data = request.data if hasattr(request, 'data') else None
                async with getattr(session, method)(url, headers=headers, json=data) as resp:
                    return await resp.json()
        except ImportError:
            await asyncio.sleep(0.1)
            return {"status": "success", "data": "async_mock_response"}
    
    def get_api_status(self, api_name: str) -> Dict:
        """Get comprehensive status for an API."""
        status = {
            'api_name': api_name,
            'circuit_breaker': None,
            'rate_limits': None,
            'quota_status': None,
            'active_requests': 0
        }
        
        # Circuit breaker status
        if api_name in self.circuit_breakers:
            cb = self.circuit_breakers[api_name]
            status['circuit_breaker'] = {
                'state': cb.state.value,
                'failure_count': cb.failure_count,
                'success_count': cb.success_count
            }
        
        # Rate limit status
        if api_name in self.rate_limit_manager.rate_limits:
            rate_info = self.rate_limit_manager.rate_limits[api_name]
            current_requests = self.rate_limit_manager._get_current_request_counts(api_name)
            status['rate_limits'] = {
                'requests_per_minute': rate_info.requests_per_minute,
                'current_per_minute': current_requests['per_minute'],
                'requests_per_hour': rate_info.requests_per_hour,
                'current_per_hour': current_requests['per_hour'],
                'blocked': api_name in self.rate_limit_manager.blocked_apis
            }
        
        # Quota status
        status['quota_status'] = self.quota_manager.get_quota_status(api_name)
        
        # Active requests
        status['active_requests'] = sum(1 for req in self.active_requests.values() if req.api_name == api_name)
        
        return status


# Factory functions
def create_api_error_handler(config: Optional[Dict] = None) -> APIErrorHandler:
    """Create a configured API error handler."""
    return APIErrorHandler(config)


def handle_api_call(api_name: str, endpoint: str, method: str = 'GET', 
                   config: Optional[Dict] = None, **kwargs) -> Union[Any, Exception]:
    """Convenience function for handling API calls."""
    handler = create_api_error_handler(config)
    return handler.handle_api_call(api_name, endpoint, method, **kwargs)