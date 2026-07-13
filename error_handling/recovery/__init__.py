"""
Agent failure recovery mechanisms and strategies.
Provides automated recovery for agent-based systems.
"""

import time
import random
import logging
from typing import Any, Callable, Dict, List, Optional, Type, Union
from dataclasses import dataclass
from datetime import datetime, timedelta
from ..exceptions import (
    AgentError, AgentNotFoundError, AgentInitializationError, 
    AgentExecutionError, FinSightError
)
from .. import get_global_handler


@dataclass
class AgentState:
    """Represents the state of an agent."""
    agent_id: str
    status: str  # 'healthy', 'degraded', 'failed', 'recovering'
    last_health_check: datetime
    failure_count: int
    last_failure_time: Optional[datetime] = None
    recovery_attempts: int = 0
    max_recovery_attempts: int = 5
    circuit_breaker_open: bool = False


@dataclass
class RecoveryAction:
    """Represents a recovery action."""
    action_type: str
    description: str
    estimated_duration: float
    success_probability: float = 0.8
    fallback_available: bool = True


class AgentRecoveryManager:
    """Manages agent failure detection and recovery."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or self._default_config()
        self.logger = logging.getLogger('agent_recovery')
        self.agent_states: Dict[str, AgentState] = {}
        self.recovery_strategies = {}
        self.health_check_interval = self.config.get('health_check_interval', 30)
        self.failure_threshold = self.config.get('failure_threshold', 3)
        self.recovery_cooldown = self.config.get('recovery_cooldown', 60)
        
        self._register_default_strategies()
    
    def _default_config(self) -> Dict:
        """Default configuration for agent recovery."""
        return {
            'health_check_interval': 30,  # seconds
            'failure_threshold': 3,
            'recovery_cooldown': 60,  # seconds
            'enable_health_monitoring': True,
            'enable_circuit_breaker': True,
            'recovery_timeout': 300,  # 5 minutes
            'enable_fallback_agents': True
        }
    
    def _register_default_strategies(self):
        """Register default recovery strategies."""
        self.register_recovery_strategy(
            AgentNotFoundError, self._handle_agent_not_found
        )
        self.register_recovery_strategy(
            AgentInitializationError, self._handle_initialization_failure
        )
        self.register_recovery_strategy(
            AgentExecutionError, self._handle_execution_failure
        )
    
    def register_recovery_strategy(self, error_type: Type[AgentError], strategy: Callable):
        """Register a recovery strategy for a specific error type."""
        self.recovery_strategies[error_type] = strategy
    
    def register_agent(self, agent_id: str, agent_instance: Any, 
                      health_check_func: Optional[Callable] = None):
        """Register an agent for monitoring and recovery."""
        self.agent_states[agent_id] = AgentState(
            agent_id=agent_id,
            status='healthy',
            last_health_check=datetime.now(),
            failure_count=0
        )
        
        self.logger.info(f"Registered agent: {agent_id}")
        
        if health_check_func:
            # Schedule health check
            self._schedule_health_check(agent_id, health_check_func)
    
    def _schedule_health_check(self, agent_id: str, health_check_func: Callable):
        """Schedule periodic health checks for an agent."""
        # In a real implementation, this would use a scheduler like APScheduler
        # For now, we'll just store the health check function
        if not hasattr(self, '_health_check_functions'):
            self._health_check_functions = {}
        self._health_check_functions[agent_id] = health_check_func
    
    def handle_agent_failure(self, agent_id: str, error: AgentError, 
                           context: Optional[Dict] = None) -> bool:
        """Handle agent failure and attempt recovery."""
        if agent_id not in self.agent_states:
            self.logger.error(f"Agent {agent_id} not registered")
            return False
        
        agent_state = self.agent_states[agent_id]
        agent_state.failure_count += 1
        agent_state.last_failure_time = datetime.now()
        agent_state.status = 'failed'
        
        self.logger.warning(f"Agent {agent_id} failed: {error.message}")
        
        # Check if we should attempt recovery
        if not self._should_attempt_recovery(agent_state):
            self.logger.error(f"Recovery not attempted for {agent_id} - too many failures")
            return False
        
        # Attempt recovery
        return self._attempt_recovery(agent_id, error, context)
    
    def _should_attempt_recovery(self, agent_state: AgentState) -> bool:
        """Determine if recovery should be attempted for an agent."""
        # Check cooldown period
        if agent_state.last_failure_time:
            cooldown_end = agent_state.last_failure_time + timedelta(seconds=self.recovery_cooldown)
            if datetime.now() < cooldown_end:
                return False
        
        # Check failure count
        if agent_state.failure_count > self.failure_threshold:
            return False
        
        # Check recovery attempts
        if agent_state.recovery_attempts >= agent_state.max_recovery_attempts:
            return False
        
        # Check circuit breaker
        if self.config.get('enable_circuit_breaker', True) and agent_state.circuit_breaker_open:
            return False
        
        return True
    
    def _attempt_recovery(self, agent_id: str, error: AgentError, 
                         context: Optional[Dict] = None) -> bool:
        """Attempt to recover an agent."""
        agent_state = self.agent_states[agent_id]
        agent_state.status = 'recovering'
        agent_state.recovery_attempts += 1
        
        self.logger.info(f"Attempting recovery for agent {agent_id} (attempt {agent_state.recovery_attempts})")
        
        try:
            # Get appropriate recovery strategy
            error_type = type(error)
            strategy = self.recovery_strategies.get(error_type, self._default_recovery_strategy)
            
            # Execute recovery strategy
            recovery_result = strategy(agent_id, error, context)
            
            if recovery_result:
                agent_state.status = 'healthy'
                agent_state.failure_count = 0
                agent_state.circuit_breaker_open = False
                self.logger.info(f"Recovery successful for agent {agent_id}")
                return True
            else:
                agent_state.status = 'failed'
                if self.config.get('enable_circuit_breaker', True):
                    agent_state.circuit_breaker_open = True
                self.logger.error(f"Recovery failed for agent {agent_id}")
                return False
                
        except Exception as e:
            self.logger.error(f"Recovery exception for agent {agent_id}: {e}")
            agent_state.status = 'failed'
            return False
    
    def _default_recovery_strategy(self, agent_id: str, error: AgentError, 
                                  context: Optional[Dict] = None) -> bool:
        """Default recovery strategy - restart agent."""
        self.logger.info(f"Applying default recovery strategy for {agent_id}")
        
        # Simulate restart process
        time.sleep(1)  # Simulate restart time
        
        # Check if agent is healthy after restart
        if self._is_agent_healthy(agent_id):
            return True
        
        return False
    
    def _handle_agent_not_found(self, agent_id: str, error: AgentNotFoundError, 
                               context: Optional[Dict] = None) -> bool:
        """Handle agent not found error."""
        self.logger.warning(f"Agent {agent_id} not found, attempting to recreate")
        
        # Attempt to recreate the agent
        # In a real implementation, this would involve:
        # 1. Getting agent configuration
        # 2. Initializing agent with configuration
        # 3. Registering the new agent
        
        return True  # Assume success for simulation
    
    def _handle_initialization_failure(self, agent_id: str, error: AgentInitializationError, 
                                      context: Optional[Dict] = None) -> bool:
        """Handle agent initialization failure."""
        self.logger.warning(f"Agent {agent_id} initialization failed, retrying")
        
        # Exponential backoff for retry
        retry_delay = min(2 ** self.agent_states[agent_id].recovery_attempts, 60)
        time.sleep(retry_delay)
        
        # In a real implementation, this would:
        # 1. Check configuration
        # 2. Validate dependencies
        # 3. Attempt re-initialization
        
        return True  # Assume success for simulation
    
    def _handle_execution_failure(self, agent_id: str, error: AgentExecutionError, 
                                 context: Optional[Dict] = None) -> bool:
        """Handle agent execution failure."""
        self.logger.warning(f"Agent {agent_id} execution failed, checking health")
        
        # Check if it's a temporary issue
        if self._is_agent_healthy(agent_id):
            return True
        
        # Attempt graceful restart
        return self._default_recovery_strategy(agent_id, error, context)
    
    def _is_agent_healthy(self, agent_id: str) -> bool:
        """Check if an agent is healthy."""
        if agent_id not in self.agent_states:
            return False
        
        agent_state = self.agent_states[agent_id]
        
        # Check if recently recovered
        if agent_state.last_failure_time:
            recovery_time = datetime.now() - agent_state.last_failure_time
            if recovery_time.total_seconds() < 5:  # 5 second grace period
                return True
        
        # Perform actual health check if function is available
        if hasattr(self, '_health_check_functions') and agent_id in self._health_check_functions:
            try:
                health_check_func = self._health_check_functions[agent_id]
                return health_check_func()
            except Exception as e:
                self.logger.error(f"Health check failed for {agent_id}: {e}")
                return False
        
        # Default: assume healthy
        return True
    
    def get_agent_status(self, agent_id: str) -> Optional[Dict]:
        """Get the current status of an agent."""
        if agent_id not in self.agent_states:
            return None
        
        agent_state = self.agent_states[agent_id]
        return {
            'agent_id': agent_state.agent_id,
            'status': agent_state.status,
            'failure_count': agent_state.failure_count,
            'recovery_attempts': agent_state.recovery_attempts,
            'last_failure_time': agent_state.last_failure_time.isoformat() if agent_state.last_failure_time else None,
            'circuit_breaker_open': agent_state.circuit_breaker_open
        }
    
    def get_all_agent_status(self) -> Dict[str, Dict]:
        """Get status of all registered agents."""
        return {agent_id: self.get_agent_status(agent_id) for agent_id in self.agent_states}
    
    def reset_agent(self, agent_id: str) -> bool:
        """Manually reset an agent."""
        if agent_id not in self.agent_states:
            return False
        
        agent_state = self.agent_states[agent_id]
        agent_state.status = 'healthy'
        agent_state.failure_count = 0
        agent_state.recovery_attempts = 0
        agent_state.circuit_breaker_open = False
        agent_state.last_failure_time = None
        
        self.logger.info(f"Agent {agent_id} manually reset")
        return True
    
    def unregister_agent(self, agent_id: str) -> bool:
        """Unregister an agent."""
        if agent_id in self.agent_states:
            del self.agent_states[agent_id]
            if hasattr(self, '_health_check_functions') and agent_id in self._health_check_functions:
                del self._health_check_functions[agent_id]
            self.logger.info(f"Unregistered agent: {agent_id}")
            return True
        return False


class FallbackAgentManager:
    """Manages fallback agents when primary agents fail."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.logger = logging.getLogger('fallback_agents')
        self.agent_pools: Dict[str, List[Any]] = {}  # component -> list of agents
        self.active_fallbacks: Dict[str, Any] = {}
    
    def register_agent_pool(self, component: str, agents: List[Any], 
                           priority_order: Optional[List[int]] = None):
        """Register a pool of fallback agents for a component."""
        self.agent_pools[component] = {
            'agents': agents,
            'priority_order': priority_order or list(range(len(agents))),
            'current_index': 0
        }
        self.logger.info(f"Registered agent pool for {component} with {len(agents)} agents")
    
    def get_fallback_agent(self, component: str) -> Optional[Any]:
        """Get a fallback agent for a component."""
        if component not in self.agent_pools:
            self.logger.warning(f"No fallback agents registered for {component}")
            return None
        
        pool = self.agent_pools[component]
        
        # Try each agent in priority order
        for index in pool['priority_order']:
            if 0 <= index < len(pool['agents']):
                agent = pool['agents'][index]
                if self._is_agent_available(agent):
                    self.active_fallbacks[component] = agent
                    self.logger.info(f"Using fallback agent for {component}")
                    return agent
        
        self.logger.error(f"No available fallback agents for {component}")
        return None
    
    def _is_agent_available(self, agent: Any) -> bool:
        """Check if an agent is available for use."""
        # In a real implementation, this would check agent status, health, etc.
        return True
    
    def release_fallback_agent(self, component: str):
        """Release a fallback agent after use."""
        if component in self.active_fallbacks:
            del self.active_fallbacks[component]
            self.logger.debug(f"Released fallback agent for {component}")


# Recovery orchestration
class RecoveryOrchestrator:
    """Orchestrates recovery across multiple components."""
    
    def __init__(self):
        self.logger = logging.getLogger('recovery_orchestrator')
        self.agent_recovery = AgentRecoveryManager()
        self.fallback_manager = FallbackAgentManager()
        self.recovery_log: List[Dict] = []
    
    def execute_recovery_workflow(self, error: FinSightError, context: Optional[Dict] = None) -> bool:
        """Execute a comprehensive recovery workflow."""
        workflow_start = datetime.now()
        recovery_actions = []
        
        self.logger.info(f"Starting recovery workflow for error: {error.error_code}")
        
        try:
            # Step 1: Identify affected components
            affected_components = self._identify_affected_components(error, context)
            
            # Step 2: Attempt agent recovery
            for component in affected_components:
                if 'agent' in component.lower():
                    agent_recovery_result = self._attempt_agent_recovery(component, error, context)
                    recovery_actions.append({
                        'component': component,
                        'action': 'agent_recovery',
                        'result': agent_recovery_result
                    })
            
            # Step 3: Attempt fallback strategies if needed
            for component in affected_components:
                if component in self.active_fallbacks or self.fallback_manager.get_fallback_agent(component):
                    recovery_actions.append({
                        'component': component,
                        'action': 'fallback_activation',
                        'result': True
                    })
            
            # Step 4: Validate recovery
            recovery_success = self._validate_recovery(affected_components, recovery_actions)
            
            # Log recovery attempt
            self._log_recovery_attempt(workflow_start, error, recovery_actions, recovery_success)
            
            return recovery_success
            
        except Exception as e:
            self.logger.error(f"Recovery workflow failed: {e}")
            self._log_recovery_attempt(workflow_start, error, recovery_actions, False)
            return False
    
    def _identify_affected_components(self, error: FinSightError, context: Optional[Dict] = None) -> List[str]:
        """Identify which components are affected by the error."""
        components = []
        
        if isinstance(error, AgentError):
            # Extract component from agent error context
            agent_name = context.get('agent_name') if context else None
            if agent_name:
                components.append(agent_name)
            else:
                components.append('default_agent')
        
        # Add more identification logic based on error type and context
        return components
    
    def _attempt_agent_recovery(self, component: str, error: FinSightError, context: Optional[Dict] = None) -> bool:
        """Attempt to recover an agent component."""
        if isinstance(error, AgentError):
            return self.agent_recovery.handle_agent_failure(component, error, context)
        return False
    
    def _validate_recovery(self, components: List[str], actions: List[Dict]) -> bool:
        """Validate that recovery was successful."""
        # Check if all critical components are operational
        for component in components:
            if 'agent' in component.lower():
                status = self.agent_recovery.get_agent_status(component)
                if status and status['status'] != 'healthy':
                    return False
        
        return True
    
    def _log_recovery_attempt(self, start_time: datetime, error: FinSightError, 
                             actions: List[Dict], success: bool):
        """Log the recovery attempt for analysis."""
        self.recovery_log.append({
            'timestamp': start_time.isoformat(),
            'error_code': error.error_code,
            'error_message': error.message,
            'recovery_actions': actions,
            'success': success,
            'duration_seconds': (datetime.now() - start_time).total_seconds()
        })


# Factory functions
def create_agent_recovery_system(config: Optional[Dict] = None) -> AgentRecoveryManager:
    """Create a configured agent recovery system."""
    return AgentRecoveryManager(config)


def create_recovery_orchestrator() -> RecoveryOrchestrator:
    """Create a recovery orchestrator with default configuration."""
    return RecoveryOrchestrator()