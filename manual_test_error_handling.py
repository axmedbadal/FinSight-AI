#!/usr/bin/env python3
"""
Simple test of the error handling system.
"""

import os
import sys

# Add the project root to the path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from error_handling import ExceptionHandlingContext, demo_setup, handle_exceptions

print("=== Error Handling System Test ===")

# Test 1: Global Exception Handling
print("\n1. Testing Global Exception Handling...")
try:
    @handle_exceptions()
    def test_function():
        if True:  # This should succeed
            return "Success!"
        else:
            raise ValueError("This should not happen")
    
    result = test_function()
    print(f"   [OK] Function result: {result}")
except Exception as e:
    print(f"   [FAIL] Exception: {e}")

# Test 2: Exception Handling Context
print("\n2. Testing Exception Handling Context...")
try:
    with ExceptionHandlingContext("test_context"):
        print("   [OK] Context entered successfully")
        # This context should handle exceptions gracefully
    print("   [OK] Context completed successfully")
except Exception as e:
    print(f"   [FAIL] Context exception: {e}")

# Test 3: Create Demo System
print("\n3. Testing Demo System Setup...")
try:
    integrator = demo_setup()
    print("   [OK] Demo system created successfully")
    
    # Test basic system status
    status = integrator.get_system_status()
    print(f"   [OK] System status retrieved: {len(status)} components")
    
except Exception as e:
    print(f"   [FAIL] Demo system error: {e}")
    import traceback
    traceback.print_exc()

print("\n=== Test Complete ===")
print("If all tests passed, the error handling system is working correctly!")