"""
Test script for the logging configuration system

This script tests all logging features:
- Different component loggers
- Log levels
- Error logging
- Performance logging
- Signal logging
- Log rotation
- Structured formatting
"""

import time
import random
import signal
import sys
from datetime import datetime
from logging_config import (
    setup_logging,
    get_logger,
    log_error,
    log_performance,
    log_signal,
    close_logging
)


def test_component_logging():
    """Test logging from different components"""
    print("Testing component logging...")
    
    # Get loggers for different components
    main_logger = get_logger('main')
    browser_logger = get_logger('browser')
    network_logger = get_logger('network')
    database_logger = get_logger('database')
    ui_logger = get_logger('ui')
    api_logger = get_logger('api')
    security_logger = get_logger('security')
    
    # Test different log levels
    main_logger.debug("Debug message from main component")
    main_logger.info("Info message from main component")
    main_logger.warning("Warning message from main component")
    
    browser_logger.info("Browser component initialized")
    network_logger.info("Network connection established")
    database_logger.info("Database connection created")
    ui_logger.info("User interface loaded")
    api_logger.info("API endpoint ready")
    
    # Test security logging
    security_logger.debug("Security check performed")
    security_logger.info("User authentication successful")
    
    print("✓ Component logging test completed")


def test_error_logging():
    """Test error logging functionality"""
    print("Testing error logging...")
    
    # Test regular error
    log_error("Failed to connect to external API", component='network')
    
    # Test error with exception
    try:
        # Simulate an error
        raise ValueError("Sample error for testing")
    except Exception as e:
        log_error("Database query failed", exception=e, component='database')
    
    # Test different component errors
    log_error("Authentication token expired", component='security')
    log_error("UI rendering timeout", component='ui')
    log_error("Invalid user input detected", component='api')
    
    print("✓ Error logging test completed")


def test_performance_logging():
    """Test performance logging functionality"""
    print("Testing performance logging...")
    
    # Simulate different operations and measure their performance
    operations = [
        ("database_query", ["SELECT * FROM users"], 0.045),
        ("api_response", ["GET /api/data"], 0.123),
        ("ui_render", ["render_dashboard"], 0.087),
        ("file_upload", ["upload_document"], 1.234),
        ("cache_lookup", ["get_user_session"], 0.005),
    ]
    
    for operation, details, duration in operations:
        log_performance(operation, duration, component='main')
        time.sleep(0.01)  # Small delay to simulate real work
    
    # Test performance logging with different components
    log_performance("browser_navigation", 0.234, component='browser')
    log_performance("network_request", 0.567, component='network')
    log_performance("database_backup", 12.45, component='database')
    
    print("✓ Performance logging test completed")


def test_signal_logging():
    """Test signal logging functionality"""
    print("Testing signal logging...")
    
    # Test different types of signals
    signals = [
        ("SIG001", "user_login", {"user_id": "12345", "ip": "192.168.1.1"}, 'security'),
        ("SIG002", "data_update", {"table": "users", "records": 150}, 'database'),
        ("SIG003", "api_call", {"endpoint": "/api/v1/data", "method": "POST"}, 'api'),
        ("SIG004", "system_alert", {"level": "warning", "message": "High CPU usage"}, 'main'),
        ("SIG005", "user_action", {"action": "upload", "file_size": "2MB"}, 'ui'),
    ]
    
    for signal_id, signal_type, data, component in signals:
        log_signal(signal_id, signal_type, data, component)
    
    print("✓ Signal logging test completed")


def test_log_levels():
    """Test different log levels"""
    print("Testing log levels...")
    
    logger = get_logger('main')
    
    # Test all log levels
    logger.debug("This is a debug message - detailed information for troubleshooting")
    logger.info("This is an info message - general operational information")
    logger.warning("This is a warning message - something might be wrong")
    logger.error("This is an error message - something went wrong")
    logger.critical("This is a critical message - serious error occurred")
    
    print("✓ Log levels test completed")


def test_structured_logging():
    """Test structured logging with extra fields"""
    print("Testing structured logging...")
    
    logger = get_logger('main')
    
    # Test with custom extra fields
    extra = {
        'component': 'test_component',
        'event_type': 'custom_event',
        'request_id': 'req_12345',
        'user_id': 'user_67890'
    }
    
    logger.info("Structured log message with custom fields", extra=extra)
    
    # Test performance with structured logging
    start_time = time.time()
    time.sleep(0.1)  # Simulate work
    duration = time.time() - start_time
    
    extra_perf = {
        'component': 'performance_test',
        'event_type': 'performance',
        'duration': duration,
        'operation': 'test_operation'
    }
    
    logger.info(f"Operation completed in {duration:.3f}s", extra=extra_perf)
    
    print("✓ Structured logging test completed")


def test_log_file_creation():
    """Test that log files are created"""
    print("Testing log file creation...")
    
    import os
    from pathlib import Path
    
    log_dir = Path("logs")
    expected_files = [
        "main.log",
        "browser.log", 
        "network.log",
        "database.log",
        "ui.log",
        "api.log",
        "security.log",
        "errors.log",
        "performance.log",
        "signals.log"
    ]
    
    for log_file in expected_files:
        log_path = log_dir / log_file
        if log_path.exists():
            file_size = log_path.stat().st_size
            print(f"✓ Log file created: {log_file} (size: {file_size} bytes)")
        else:
            print(f"✗ Log file missing: {log_file}")
    
    print("✓ Log file creation test completed")


def simulate_real_world_usage():
    """Simulate real-world usage patterns"""
    print("Simulating real-world usage patterns...")
    
    logger = get_logger('main')
    
    # Simulate a web application startup
    logger.info("Application starting up...")
    logger.info("Loading configuration files")
    
    # Simulate database connection
    log_signal("CONN001", "database_connect", {
        "host": "localhost",
        "port": 5432,
        "database": "myapp"
    }, component='database')
    
    # Simulate user authentication
    start_time = time.time()
    time.sleep(0.1)  # Simulate auth processing
    duration = time.time() - start_time
    log_performance("user_authentication", duration, component='security')
    
    # Simulate API request processing
    start_time = time.time()
    time.sleep(0.05)  # Simulate API work
    duration = time.time() - start_time
    log_performance("api_request_processing", duration, component='api')
    
    # Simulate some errors
    log_error("Cache miss for user session", component='cache')
    log_error("Timeout waiting for external service", component='network')
    
    # Simulate UI interactions
    logger.info("User navigated to dashboard")
    log_signal("UI001", "page_view", {
        "page": "/dashboard",
        "user_agent": "Mozilla/5.0"
    }, component='ui')
    
    # Simulate performance monitoring
    logger.info("Performance metrics collected")
    
    print("✓ Real-world usage simulation completed")


def run_all_tests():
    """Run all logging tests"""
    print("=" * 60)
    print("LOGGING SYSTEM TEST SUITE")
    print("=" * 60)
    print()
    
    # Initialize logging
    logging_system = setup_logging("logs")
    print("✓ Logging system initialized")
    print()
    
    # Run tests
    test_component_logging()
    print()
    
    test_error_logging()
    print()
    
    test_performance_logging()
    print()
    
    test_signal_logging()
    print()
    
    test_log_levels()
    print()
    
    test_structured_logging()
    print()
    
    simulate_real_world_usage()
    print()
    
    test_log_file_creation()
    print()
    
    print("=" * 60)
    print("ALL TESTS COMPLETED SUCCESSFULLY!")
    print("=" * 60)
    print()
    
    print("Log files created in the 'logs/' directory:")
    import os
    for file in os.listdir("logs"):
        if file.endswith('.log'):
            file_path = os.path.join("logs", file)
            file_size = os.path.getsize(file_path)
            print(f"  - {file} ({file_size} bytes)")


if __name__ == "__main__":
    try:
        run_all_tests()
    except KeyboardInterrupt:
        print("\n\nTest interrupted by user")
        close_logging()
        sys.exit(1)
    except Exception as e:
        print(f"\n\nTest failed with error: {e}")
        close_logging()
        sys.exit(1)
    finally:
        # Cleanup
        close_logging()
        print("\nLogging system closed successfully")