"""
Usage examples for the logging configuration system

This file demonstrates how to use the logging system in real applications:
- Different component logging
- Error handling and logging
- Performance monitoring
- Signal tracking
- Custom log levels
"""

import time
import random
from logging_config import (
    setup_logging,
    get_logger,
    log_error,
    log_performance,
    log_signal,
    close_logging
)


def example_web_application():
    """Example: Web application logging"""
    print("Example: Web Application Logging")
    print("-" * 40)
    
    # Initialize logging
    logging_system = setup_logging("logs")
    
    # Get component loggers
    app_logger = get_logger('main')
    db_logger = get_logger('database')
    api_logger = get_logger('api')
    security_logger = get_logger('security')
    
    # Application startup
    app_logger.info("Web application starting...")
    app_logger.info("Loading configuration from config.yaml")
    
    # Database connection
    start_time = time.time()
    db_logger.info("Connecting to database...")
    time.sleep(0.1)  # Simulate DB connection
    db_duration = time.time() - start_time
    
    log_performance("database_connection", db_duration, component='database')
    db_logger.info("Database connection established successfully")
    
    # User authentication
    try:
        start_time = time.time()
        security_logger.info("Processing user authentication...")
        time.sleep(0.05)  # Simulate auth processing
        
        # Simulate authentication success
        auth_duration = time.time() - start_time
        log_performance("user_authentication", auth_duration, component='security')
        
        # Log authentication signal
        log_signal(
            "AUTH001", 
            "user_login", 
            {"user_id": "user123", "ip": "192.168.1.100", "success": True},
            component='security'
        )
        
        security_logger.info("User authentication successful")
        
    except Exception as e:
        log_error("Authentication failed", exception=e, component='security')
    
    # API request processing
    try:
        start_time = time.time()
        api_logger.info("Processing API request: GET /api/users")
        time.sleep(0.03)  # Simulate API processing
        
        # Log API performance
        api_duration = time.time() - start_time
        log_performance("api_request_get_users", api_duration, component='api')
        
        # Log API signal
        log_signal(
            "API001", 
            "api_request", 
            {"method": "GET", "endpoint": "/api/users", "status": 200},
            component='api'
        )
        
        api_logger.info("API request completed successfully")
        
    except Exception as e:
        log_error("API request failed", exception=e, component='api')
    
    # Error handling example
    try:
        # Simulate some business logic error
        raise ValueError("Invalid user input")
    except Exception as e:
        log_error("Business logic error in user registration", exception=e, component='main')
    
    print("✓ Web application logging example completed\n")


def example_data_processing():
    """Example: Data processing pipeline logging"""
    print("Example: Data Processing Pipeline Logging")
    print("-" * 40)
    
    logger = get_logger('main')
    
    # Data processing pipeline
    logger.info("Starting data processing pipeline...")
    
    # Step 1: Data extraction
    start_time = time.time()
    logger.info("Extracting data from source...")
    time.sleep(0.2)  # Simulate extraction
    extraction_time = time.time() - start_time
    log_performance("data_extraction", extraction_time, component='main')
    
    # Log extraction signal
    log_signal(
        "DATA001", 
        "data_extraction", 
        {"source": "api", "records": 1000, "duration": extraction_time},
        component='main'
    )
    
    # Step 2: Data validation
    start_time = time.time()
    logger.info("Validating extracted data...")
    time.sleep(0.1)  # Simulate validation
    validation_time = time.time() - start_time
    log_performance("data_validation", validation_time, component='main')
    
    # Log validation signal
    log_signal(
        "DATA002", 
        "data_validation", 
        {"valid_records": 980, "invalid_records": 20, "duration": validation_time},
        component='main'
    )
    
    # Step 3: Data transformation
    start_time = time.time()
    logger.info("Transforming data...")
    time.sleep(0.15)  # Simulate transformation
    transformation_time = time.time() - start_time
    log_performance("data_transformation", transformation_time, component='main')
    
    # Log transformation signal
    log_signal(
        "DATA003", 
        "data_transformation", 
        {"transformations_applied": 5, "duration": transformation_time},
        component='main'
    )
    
    # Step 4: Data loading
    start_time = time.time()
    logger.info("Loading data to destination...")
    time.sleep(0.3)  # Simulate loading
    loading_time = time.time() - start_time
    log_performance("data_loading", loading_time, component='main')
    
    # Log loading signal
    log_signal(
        "DATA004", 
        "data_loading", 
        {"destination": "database", "records_loaded": 980, "duration": loading_time},
        component='main'
    )
    
    # Overall pipeline performance
    total_time = extraction_time + validation_time + transformation_time + loading_time
    logger.info(f"Data processing pipeline completed in {total_time:.3f}s")
    
    print("✓ Data processing pipeline logging example completed\n")


def example_realtime_system():
    """Example: Real-time system monitoring"""
    print("Example: Real-time System Monitoring")
    print("-" * 40)
    
    logger = get_logger('main')
    perf_logger = get_logger('performance')
    
    # Simulate system metrics collection
    for i in range(5):
        timestamp = time.time()
        
        # Simulate different system metrics
        cpu_usage = random.uniform(20, 80)
        memory_usage = random.uniform(30, 70)
        response_time = random.uniform(0.05, 0.2)
        
        # Log metrics
        log_signal(
            f"METRIC_{i:03d}", 
            "system_metrics", 
            {
                "timestamp": timestamp,
                "cpu_usage": cpu_usage,
                "memory_usage": memory_usage,
                "response_time": response_time
            },
            component='main'
        )
        
        # Check for alerts
        if cpu_usage > 75:
            logger.warning(f"High CPU usage detected: {cpu_usage:.1f}%")
            log_error(f"CPU usage alert: {cpu_usage:.1f}%", component='main')
        
        if memory_usage > 65:
            logger.warning(f"High memory usage detected: {memory_usage:.1f}%")
            log_signal(
                "ALERT001", 
                "memory_alert", 
                {"memory_usage": memory_usage, "threshold": 65},
                component='main'
            )
        
        time.sleep(0.1)  # Small delay
    
    # Log performance summary
    log_performance("metrics_collection", 0.5, component='main')
    
    print("✓ Real-time system monitoring example completed\n")


def example_security_monitoring():
    """Example: Security event monitoring"""
    print("Example: Security Event Monitoring")
    print("-" * 40)
    
    security_logger = get_logger('security')
    
    # Simulate security events
    security_events = [
        ("LOGIN001", "user_login", {"user_id": "admin", "ip": "192.168.1.1", "success": True}),
        ("LOGIN002", "user_login", {"user_id": "user123", "ip": "10.0.0.5", "success": True}),
        ("ACCESS001", "file_access", {"file": "/sensitive/data.txt", "user": "user456", "action": "read"}),
        ("LOGIN003", "user_login", {"user_id": "unknown", "ip": "203.0.113.1", "success": False}),
        ("ACCESS002", "file_access", {"file": "/admin/config.ini", "user": "admin", "action": "write"}),
    ]
    
    for event_id, event_type, event_data in security_events:
        log_signal(event_id, event_type, event_data, component='security')
        
        # Check for suspicious activities
        if event_type == "user_login" and not event_data.get("success", True):
            security_logger.warning(f"Failed login attempt for user: {event_data['user_id']}")
            log_error(f"Failed login attempt from IP: {event_data['ip']}", component='security')
        
        if event_type == "file_access" and event_data.get("file", "").startswith("/sensitive/"):
            security_logger.info(f"Sensitive file access: {event_data['file']} by {event_data['user']}")
    
    print("✓ Security event monitoring example completed\n")


def example_error_handling():
    """Example: Comprehensive error handling and logging"""
    print("Example: Comprehensive Error Handling")
    print("-" * 40)
    
    logger = get_logger('main')
    
    def risky_operation(operation_name: str, should_fail: bool = False):
        """Simulate a risky operation that might fail"""
        try:
            logger.info(f"Starting operation: {operation_name}")
            start_time = time.time()
            
            # Simulate work
            time.sleep(0.1)
            
            if should_fail:
                raise ConnectionError(f"Network error in {operation_name}")
            
            duration = time.time() - start_time
            log_performance(operation_name, duration, component='main')
            logger.info(f"Operation {operation_name} completed successfully")
            
            return True
            
        except Exception as e:
            log_error(f"Operation {operation_name} failed", exception=e, component='main')
            logger.error(f"Operation {operation_name} failed: {str(e)}")
            return False
    
    # Test successful operations
    risky_operation("backup_database")
    risky_operation("sync_data")
    
    # Test failed operations
    risky_operation("upload_file", should_fail=True)
    risky_operation("send_email", should_fail=True)
    
    print("✓ Comprehensive error handling example completed\n")


def run_all_examples():
    """Run all logging examples"""
    print("=" * 60)
    print("LOGGING SYSTEM USAGE EXAMPLES")
    print("=" * 60)
    print()
    
    try:
        example_web_application()
        example_data_processing()
        example_realtime_system()
        example_security_monitoring()
        example_error_handling()
        
        print("=" * 60)
        print("ALL EXAMPLES COMPLETED SUCCESSFULLY!")
        print("=" * 60)
        print()
        print("Check the 'logs/' directory for detailed structured logs")
        print("Each component has its own log file with JSON formatted entries")
        
    finally:
        # Cleanup
        close_logging()
        print("\nLogging system closed successfully")


if __name__ == "__main__":
    run_all_examples()