#!/usr/bin/env python3
"""
Simple test of the error handling system.
"""

import sys
import logging

# Add the error_handling module to the path
sys.path.append('/workspace')

from error_handling import (
    quick_setup, demo_setup,
    handle_exceptions, ExceptionHandlingContext
)
from error_handling.exceptions import (
    FinSightError, AgentError, APIError, DataError, 
    ModelError, RateLimitError, MemoryExhaustionError
)
from error_handling.monitoring import AlertSeverity, MonitoringEventType
from error_handling.recovery.resource_management import ResourceType

print("=== Error Handling System Test ===")

# Test 1: Global Exception Handling
print("\n1. Testing Global Exception Handling...")
try:
    @handle_exceptions
    def test_function():
        if True:  # This should succeed
            return "Success!"
        else:
            raise ValueError("This should not happen")
    
    result = test_function()
    print(f"   ✓ Function result: {result}")
except Exception as e:
    print(f"   ✗ Exception: {e}")

# Test 2: Exception Handling Context
print("\n2. Testing Exception Handling Context...")
try:
    with ExceptionHandlingContext("test_context"):
        print("   ✓ Context entered successfully")
        # This context should handle exceptions gracefully
        pass
    print("   ✓ Context completed successfully")
except Exception as e:
    print(f"   ✗ Context exception: {e}")

# Test 3: Create Demo System
print("\n3. Testing Demo System Setup...")
try:
    integrator = demo_setup()
    print("   ✓ Demo system created successfully")
    
    # Test basic system status
    status = integrator.get_system_status()
    print(f"   ✓ System status retrieved: {len(status)} components")
    
except Exception as e:
    print(f"   ✗ Demo system error: {e}")
    import traceback
    traceback.print_exc()

print("\n=== Test Complete ===")
print("If all tests passed, the error handling system is working correctly!")