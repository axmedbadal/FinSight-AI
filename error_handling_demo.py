#!/usr/bin/env python3
"""
Comprehensive demonstration of the error handling and recovery system.
This script demonstrates all major features of the system.
"""

import sys
import time
import random
import logging
import pandas as pd
import numpy as np
from typing import Any, Dict, List
from datetime import datetime, timedelta
import threading

# Add the error_handling module to the path
sys.path.append('/workspace')

from error_handling import (
    quick_setup, demo_setup,
    handle_exceptions, ExceptionHandlingContext,
    monitor_performance, safe_execute, cache_result
)
from error_handling.exceptions import (
    FinSightError, AgentError, APIError, DataError, 
    ModelError, RateLimitError, MemoryExhaustionError
)
from error_handling.monitoring import AlertSeverity, MonitoringEventType
from error_handling.recovery.resource_management import ResourceType


class MockAgent:
    """Mock agent for demonstration purposes."""
    
    def __init__(self, agent_name: str, failure_rate: float = 0.1):
        self.agent_name = agent_name
        self.failure_rate = failure_rate
        self.status = "healthy"
        self.request_count = 0
        
    def process_request(self, data: Any) -> Dict[str, Any]:
        """Process a request (may fail randomly)."""
        self.request_count += 1
        
        # Simulate random failures
        if random.random() < self.failure_rate:
            if random.random() < 0.3:
                raise AgentError(
                    f"Agent {self.agent_name} initialization failed",
                    error_code="AGENT_INIT_FAILED",
                    context={'agent_name': self.agent_name}
                )
            else:
                raise AgentError(
                    f"Agent {self.agent_name} execution failed",
                    error_code="AGENT_EXECUTION_FAILED",
                    context={'agent_name': self.agent_name, 'operation': 'process_request'}
                )
        
        # Simulate processing time
        time.sleep(random.uniform(0.1, 0.5))
        
        return {
            'agent': self.agent_name,
            'status': 'success',
            'data_processed': str(data)[:100],
            'request_id': self.request_count
        }
    
    def health_check(self) -> bool:
        """Health check for the agent."""
        return random.random() > 0.1  # 90% chance of being healthy


class MockDataSource:
    """Mock data source with quality issues."""
    
    def __init__(self, source_name: str, quality_issues: List[str] = None):
        self.source_name = source_name
        self.quality_issues = quality_issues or []
        self.call_count = 0
    
    def fetch_data(self) -> pd.DataFrame:
        """Fetch data with potential quality issues."""
        self.call_count += 1
        
        # Create sample data
        data = pd.DataFrame({
            'timestamp': pd.date_range('2024-01-01', periods=100, freq='H'),
            'value1': np.random.normal(100, 15, 100),
            'value2': np.random.exponential(2, 100),
            'category': np.random.choice(['A', 'B', 'C'], 100)
        })
        
        # Introduce quality issues
        if 'missing_data' in self.quality_issues:
            # Add missing values
            missing_indices = random.sample(range(len(data)), 10)
            data.loc[missing_indices, 'value1'] = np.nan
        
        if 'outliers' in self.quality_issues:
            # Add outliers
            outlier_indices = random.sample(range(len(data)), 5)
            data.loc[outlier_indices, 'value2'] = np.random.normal(1000, 100, 5)
        
        if 'duplicates' in self.quality_issues:
            # Add duplicate rows
            duplicate_rows = data.iloc[:5].copy()
            data = pd.concat([data, duplicate_rows], ignore_index=True)
        
        return data
    
    def get_status(self) -> Dict[str, Any]:
        """Get data source status."""
        return {
            'source_name': self.source_name,
            'call_count': self.call_count,
            'quality_issues': self.quality_issues,
            'last_updated': datetime.now().isoformat()
        }


class MockModel:
    """Mock ML model for demonstration."""
    
    def __init__(self, model_name: str, accuracy: float = 0.85):
        self.model_name = model_name
        self.accuracy = accuracy
        self.prediction_count = 0
    
    def predict(self, data: pd.DataFrame) -> np.ndarray:
        """Make predictions (may fail randomly)."""
        self.prediction_count += 1
        
        # Simulate random failures
        if random.random() < 0.05:  # 5% failure rate
            raise ModelError(
                f"Model {self.model_name} prediction failed",
                error_code="MODEL_PREDICTION_FAILED",
                context={'model_name': self.model_name}
            )
        
        # Simulate prediction time
        time.sleep(random.uniform(0.05, 0.2))
        
        # Return random predictions
        return np.random.choice([0, 1], size=len(data))
    
    def get_model_info(self) -> Dict[str, Any]:
        """Get model information."""
        return {
            'model_name': self.model_name,
            'accuracy': self.accuracy,
            'prediction_count': self.prediction_count,
            'last_trained': '2024-01-01'
        }


def demonstrate_global_exception_handling():
    """Demonstrate global exception handling."""
    print("\n=== Global Exception Handling Demo ===")
    
    @handle_exceptions
    def problematic_function():
        """A function that may throw exceptions."""
        if random.random() < 0.5:
            raise ValueError("Random error occurred")
        return "Success!"
    
    # Test the function multiple times
    for i in range(5):
        try:
            result = problematic_function()
            print(f"Attempt {i+1}: {result}")
        except Exception as e:
            print(f"Attempt {i+1}: Exception handled - {e}")


def demonstrate_agent_recovery():
    """Demonstrate agent failure recovery."""
    print("\n=== Agent Recovery Demo ===")
    
    # Setup
    integrator = demo_setup()
    
    # Create and wrap agents
    agents = [
        MockAgent("data_processor", failure_rate=0.3),
        MockAgent("signal_generator", failure_rate=0.2),
        MockAgent("risk_calculator", failure_rate=0.1)
    ]
    
    for agent in agents:
        integrator.wrap_agent(agent.agent_name, agent, agent.health_check)
    
    # Test agent operations with recovery
    print("Testing agent operations with recovery...")
    
    for i in range(3):
        for agent in agents:
            try:
                print(f"Processing with {agent.agent_name}...")
                result = agent.process_request(f"data_batch_{i}")
                print(f"  ✓ {agent.agent_name}: {result['status']}")
            except AgentError as e:
                print(f"  ✗ {agent.agent_name}: {e.message}")
            except Exception as e:
                print(f"  ✗ {agent.agent_name}: Unexpected error - {e}")
    
    # Check agent status
    print("\nAgent Status:")
    for agent in agents:
        status = integrator.agent_recovery.get_agent_status(agent.agent_name)
        print(f"  {agent.agent_name}: {status}")


def demonstrate_api_error_handling():
    """Demonstrate API error handling and recovery."""
    print("\n=== API Error Handling Demo ===")
    
    integrator = demo_setup()
    
    # Simulate API calls with various failures
    apis = ['market_data', 'news_api', 'social_sentiment']
    
    for api_name in apis:
        print(f"\nTesting API: {api_name}")
        
        for i in range(3):
            try:
                # Simulate API call with error handling
                result = integrator.api_handler.handle_api_call(
                    api_name, 
                    f"/api/v1/data/{i}",
                    timeout=10.0
                )
                print(f"  ✓ Call {i+1}: Success")
            except APIError as e:
                print(f"  ✗ Call {i+1}: {e.message}")
            except Exception as e:
                print(f"  ✗ Call {i+1}: Unexpected error - {e}")
    
    # Check API status
    print("\nAPI Status Summary:")
    for api_name in apis:
        status = integrator.api_handler.get_api_status(api_name)
        print(f"  {api_name}: {status}")


def demonstrate_data_validation_and_recovery():
    """Demonstrate data validation and recovery."""
    print("\n=== Data Validation and Recovery Demo ===")
    
    integrator = demo_setup()
    
    # Create mock data sources with different quality issues
    data_sources = [
        MockDataSource("market_feed", ['missing_data']),
        MockDataSource("news_feed", ['outliers']),
        MockDataSource("social_feed", ['duplicates']),
        MockDataSource("clean_data", [])  # Clean data
    ]
    
    # Test data validation and recovery
    for data_source in data_sources:
        print(f"\nTesting data source: {data_source.source_name}")
        
        try:
            # Fetch raw data
            raw_data = data_source.fetch_data()
            print(f"  Raw data shape: {raw_data.shape}")
            
            # Validate and recover
            processed_data, quality_metrics = integrator.data_recovery.validate_and_recover_data(
                raw_data, 
                data_source.source_name,
                "financial_data"
            )
            
            print(f"  ✓ Quality score: {quality_metrics.overall_score:.2f}")
            print(f"  ✓ Quality level: {quality_metrics.quality_level.value}")
            print(f"  ✓ Issues found: {len(quality_metrics.issues)}")
            
            if quality_metrics.issues:
                for issue in quality_metrics.issues:
                    print(f"    - {issue}")
            
        except Exception as e:
            print(f"  ✗ Data validation failed: {e}")


def demonstrate_resource_monitoring():
    """Demonstrate resource monitoring and auto-recovery."""
    print("\n=== Resource Monitoring Demo ===")
    
    integrator = demo_setup()
    
    print("Starting resource monitoring...")
    print("Current resource status:")
    
    # Show initial status
    status = integrator.resource_monitor.get_resource_status_summary()
    for resource, metrics in status['resources'].items():
        print(f"  {resource}: {metrics['status']} ({metrics['usage_percent']:.1f}%)")
    
    # Simulate resource-intensive operations
    print("\nSimulating resource-intensive operations...")
    
    for i in range(3):
        print(f"\nOperation {i+1}:")
        
        # Create memory pressure
        if i == 1:  # Second operation creates memory pressure
            print("  Creating memory pressure...")
            large_data = [random.random() for _ in range(100000)]
            time.sleep(1)
        
        # Check resource status
        status = integrator.resource_monitor.get_resource_status_summary()
        for resource, metrics in status['resources'].items():
            if metrics['usage_percent'] > 80:
                print(f"  ⚠ {resource}: {metrics['status']} ({metrics['usage_percent']:.1f}%)")
            else:
                print(f"  ✓ {resource}: {metrics['status']} ({metrics['usage_percent']:.1f}%)")
        
        time.sleep(2)


def demonstrate_persistence_and_recovery():
    """Demonstrate state persistence and system recovery."""
    print("\n=== Persistence and Recovery Demo ===")
    
    integrator = demo_setup()
    
    # Save system state
    print("Saving system state...")
    
    system_state = {
        'start_time': datetime.now().isoformat(),
        'components': ['data_processor', 'signal_generator', 'risk_calculator'],
        'configuration': {
            'retention_days': 30,
            'backup_enabled': True,
            'auto_save': True
        },
        'metrics': {
            'total_requests': 1000,
            'success_rate': 0.95,
            'avg_response_time': 0.15
        }
    }
    
    integrator.save_system_state("main_system", system_state)
    print("  ✓ System state saved")
    
    # Simulate some additional state changes
    print("\nSaving additional states...")
    
    agent_states = {
        'agent_1': {'status': 'healthy', 'requests': 150},
        'agent_2': {'status': 'healthy', 'requests': 120},
        'agent_3': {'status': 'degraded', 'requests': 80}
    }
    
    integrator.save_system_state("agent_states", agent_states)
    print("  ✓ Agent states saved")
    
    # Load states back
    print("\nLoading system states...")
    
    loaded_main_state = integrator.load_system_state("main_system")
    if loaded_main_state:
        print(f"  ✓ Main system state loaded: {len(loaded_main_state)} components")
    
    loaded_agent_state = integrator.load_system_state("agent_states")
    if loaded_agent_state:
        print(f"  ✓ Agent states loaded: {len(loaded_agent_state)} agents")
    
    # Show all saved states
    print("\nAll saved states:")
    all_states = integrator.state_manager.list_states()
    for state in all_states:
        print(f"  {state['state_id']}: {state['state_type']} (v{state['version']})")


def demonstrate_monitoring_and_alerting():
    """Demonstrate monitoring and alerting system."""
    print("\n=== Monitoring and Alerting Demo ===")
    
    integrator = demo_setup()
    
    # Create some alerts
    print("Creating test alerts...")
    
    # Information alert
    integrator.alert_manager.create_alert(
        AlertSeverity.INFO,
        MonitoringEventType.SYSTEM_RESTART,
        "System Started",
        "Error handling system has been started successfully",
        "system_startup"
    )
    
    # Warning alert
    integrator.alert_manager.create_alert(
        AlertSeverity.WARNING,
        MonitoringEventType.RESOURCE_THRESHOLD,
        "High Memory Usage",
        "Memory usage has exceeded 80% threshold",
        "resource_monitor",
        {'memory_usage': 85.5, 'threshold': 80.0}
    )
    
    # Error alert
    integrator.alert_manager.create_alert(
        AlertSeverity.ERROR,
        MonitoringEventType.AGENT_FAILURE,
        "Agent Communication Failed",
        "Unable to communicate with data processor agent",
        "agent_health_check"
    )
    
    # Critical alert
    integrator.alert_manager.create_alert(
        AlertSeverity.CRITICAL,
        MonitoringEventType.DATA_QUALITY,
        "Critical Data Quality Issues",
        "Multiple data sources showing poor quality",
        "data_validation",
        {'sources_affected': 3, 'quality_score': 0.3}
    )
    
    # Show alert summary
    print("\nAlert Summary:")
    alert_summary = integrator.alert_manager.get_alert_summary()
    print(f"  Total active alerts: {alert_summary['total_active']}")
    print(f"  Severity breakdown: {alert_summary['severity_breakdown']}")
    print(f"  Critical alerts: {len(alert_summary['critical_alerts'])}")
    
    # Show individual alerts
    print("\nActive Alerts:")
    active_alerts = integrator.alert_manager.get_active_alerts()
    for alert in active_alerts:
        print(f"  {alert.severity.value.upper()}: {alert.title}")
        print(f"    {alert.message}")
        print(f"    Source: {alert.source}")
    
    # System health status
    print("\nSystem Health:")
    health_status = integrator.health_monitor.get_health_summary()
    print(f"  Status: {health_status['status']}")
    print(f"  Health Score: {health_status['overall_health_score']:.2f}")
    print(f"  Active Alerts: {health_status['alerts_active']}")
    print(f"  Critical Alerts: {health_status['alerts_critical']}")


def demonstrate_performance_monitoring():
    """Demonstrate performance monitoring."""
    print("\n=== Performance Monitoring Demo ===")
    
    integrator = demo_setup()
    
    # Create performance monitor
    from error_handling.utils import PerformanceMonitor
    perf_monitor = PerformanceMonitor(integrator)
    
    # Simulate various operations with performance tracking
    operations = ['data_processing', 'model_prediction', 'risk_calculation']
    
    for operation in operations:
        print(f"\nTesting {operation} operations...")
        
        for i in range(5):
            start_time = time.time()
            
            try:
                # Simulate operation
                if operation == 'data_processing':
                    # Simulate data processing
                    data = pd.DataFrame({'values': np.random.random(1000)})
                    time.sleep(random.uniform(0.01, 0.1))
                elif operation == 'model_prediction':
                    # Simulate model prediction
                    data = np.random.random((100, 10))
                    time.sleep(random.uniform(0.05, 0.2))
                elif operation == 'risk_calculation':
                    # Simulate risk calculation
                    time.sleep(random.uniform(0.1, 0.3))
                
                duration = time.time() - start_time
                perf_monitor.record_operation(operation, duration, success=True)
                
                print(f"  ✓ Operation {i+1}: {duration:.3f}s")
                
            except Exception as e:
                duration = time.time() - start_time
                perf_monitor.record_operation(operation, duration, success=False)
                print(f"  ✗ Operation {i+1}: Failed after {duration:.3f}s - {e}")
    
    # Show performance summary
    print("\nPerformance Summary:")
    for operation in operations:
        recent_ops = [op for op in perf_monitor.performance_history 
                     if op['operation'] == operation and 
                     (datetime.now() - op['timestamp']).seconds < 300]
        
        if recent_ops:
            avg_duration = sum(op['duration'] for op in recent_ops) / len(recent_ops)
            success_rate = sum(1 for op in recent_ops if op['success']) / len(recent_ops)
            print(f"  {operation}:")
            print(f"    Average duration: {avg_duration:.3f}s")
            print(f"    Success rate: {success_rate:.1%}")
            print(f"    Operations: {len(recent_ops)}")


def demonstrate_system_integration():
    """Demonstrate full system integration."""
    print("\n=== System Integration Demo ===")
    
    # Create complete system with all components
    integrator = demo_setup()
    
    # Register components
    agents = [MockAgent(f"agent_{i}", failure_rate=0.1) for i in range(3)]
    for agent in agents:
        integrator.wrap_agent(agent.agent_name, agent, agent.health_check)
    
    models = [MockModel(f"model_{i}", accuracy=0.9) for i in range(2)]
    data_sources = [MockDataSource(f"source_{i}") for i in range(2)]
    
    # Create health check functions
    def agent_health_check():
        healthy_agents = sum(1 for agent in agents if random.random() > 0.1)
        return healthy_agents / len(agents)
    
    def model_health_check():
        healthy_models = sum(1 for model in models if random.random() > 0.05)
        return healthy_models / len(models)
    
    # Register health checks
    integrator.health_monitor.register_health_checker('agents', agent_health_check)
    integrator.health_monitor.register_health_checker('models', model_health_check)
    
    print("Running integrated system simulation...")
    
    # Simulate a complete workflow
    for round_num in range(3):
        print(f"\n--- Round {round_num + 1} ---")
        
        # 1. Data collection
        print("1. Data Collection:")
        for source in data_sources:
            try:
                data = source.fetch_data()
                print(f"   ✓ {source.source_name}: {data.shape}")
            except Exception as e:
                print(f"   ✗ {source.source_name}: {e}")
        
        # 2. Data processing with agents
        print("2. Data Processing:")
        for agent in agents:
            try:
                result = agent.process_request(f"batch_{round_num}")
                print(f"   ✓ {agent.agent_name}: {result['status']}")
            except Exception as e:
                print(f"   ✗ {agent.agent_name}: {e}")
        
        # 3. Model predictions
        print("3. Model Predictions:")
        for model in models:
            try:
                test_data = np.random.random((50, 10))
                predictions = model.predict(pd.DataFrame(test_data))
                print(f"   ✓ {model.model_name}: {len(predictions)} predictions")
            except Exception as e:
                print(f"   ✗ {model.model_name}: {e}")
        
        # 4. Check system status
        print("4. System Status:")
        status = integrator.get_system_status()
        print(f"   Alerts: {status['components']['alert_manager']['total_active']}")
        print(f"   Health: {status['components']['health_monitor']['status']}")
        
        # Brief pause between rounds
        time.sleep(2)
    
    # Final system report
    print("\n=== Final System Report ===")
    
    # Agent status
    print("Agent Status:")
    for agent in agents:
        status = integrator.agent_recovery.get_agent_status(agent.agent_name)
        if status:
            print(f"  {agent.agent_name}: {status['status']} "
                  f"(failures: {status['failure_count']}, "
                  f"recoveries: {status['recovery_attempts']})")
    
    # Resource usage
    resource_status = integrator.resource_monitor.get_resource_status_summary()
    print(f"\nResource Usage:")
    for resource, metrics in resource_status['resources'].items():
        print(f"  {resource}: {metrics['usage_percent']:.1f}% "
              f"({metrics['status']})")
    
    # Active alerts
    active_alerts = integrator.alert_manager.get_active_alerts()
    if active_alerts:
        print(f"\nActive Alerts: {len(active_alerts)}")
        for alert in active_alerts[-3:]:  # Show last 3 alerts
            print(f"  {alert.severity.value.upper()}: {alert.title}")
    else:
        print("\nNo active alerts!")
    
    # System health
    health_summary = integrator.health_monitor.get_health_summary()
    print(f"\nSystem Health: {health_summary['status']} "
          f"(score: {health_summary['overall_health_score']:.2f})")


def main():
    """Main demonstration function."""
    print("=" * 60)
    print("ERROR HANDLING AND RECOVERY SYSTEM DEMONSTRATION")
    print("=" * 60)
    
    try:
        # 1. Global Exception Handling
        demonstrate_global_exception_handling()
        
        # 2. Agent Recovery
        demonstrate_agent_recovery()
        
        # 3. API Error Handling
        demonstrate_api_error_handling()
        
        # 4. Data Validation and Recovery
        demonstrate_data_validation_and_recovery()
        
        # 5. Resource Monitoring
        demonstrate_resource_monitoring()
        
        # 6. Persistence and Recovery
        demonstrate_persistence_and_recovery()
        
        # 7. Monitoring and Alerting
        demonstrate_monitoring_and_alerting()
        
        # 8. Performance Monitoring
        demonstrate_performance_monitoring()
        
        # 9. System Integration
        demonstrate_system_integration()
        
        print("\n" + "=" * 60)
        print("DEMONSTRATION COMPLETED SUCCESSFULLY")
        print("=" * 60)
        print("\nThe error handling and recovery system demonstrates:")
        print("✓ Comprehensive exception handling and recovery")
        print("✓ Agent failure detection and auto-recovery")
        print("✓ API error handling with circuit breakers")
        print("✓ Data quality validation and recovery")
        print("✓ Resource monitoring and auto-recovery")
        print("✓ State persistence and system restart recovery")
        print("✓ Monitoring, alerting, and health tracking")
        print("✓ Performance monitoring and degradation detection")
        print("✓ Full system integration and orchestration")
        
    except Exception as e:
        print(f"\nDemonstration failed with error: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        print("\nCleaning up resources...")
        # Note: In a real application, you would properly cleanup
        # the integrator resources here


if __name__ == "__main__":
    main()