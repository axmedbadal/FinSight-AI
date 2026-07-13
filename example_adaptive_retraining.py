#!/usr/bin/env python3
"""
Example usage of the Adaptive Retraining System

This script demonstrates how to use the adaptive_retraining.py system
for continuous model improvement and monitoring.

Author: Claude
Date: 2025-11-06
"""

import sys
import time
import logging
import numpy as np
import pandas as pd
from adaptive_retraining import (
    AdaptiveRetrainingSystem, 
    RetrainingConfig,
    ModelMetrics,
    PerformanceMonitor,
    DriftDetector,
    DataManager
)

def create_sample_data():
    """Create sample training data"""
    np.random.seed(42)
    n_samples = 1500
    
    # Generate features
    data = {
        'feature_1': np.random.normal(0, 1, n_samples),
        'feature_2': np.random.normal(5, 2, n_samples),
        'feature_3': np.random.exponential(2, n_samples),
        'feature_4': np.random.uniform(-10, 10, n_samples),
        'feature_5': np.random.gamma(2, 2, n_samples),
        'categorical_1': np.random.choice(['A', 'B', 'C'], n_samples),
        'categorical_2': np.random.choice(['X', 'Y', 'Z'], n_samples),
    }
    
    # Create target based on features with some noise
    target = (
        0.3 * np.array(data['feature_1']) + 
        0.2 * np.array(data['feature_2']) + 
        0.1 * np.array(data['feature_3']) +
        np.random.normal(0, 0.5, n_samples)
    )
    data['target'] = (target > np.median(target)).astype(int)
    
    return pd.DataFrame(data)

def demonstrate_basic_usage():
    """Demonstrate basic usage of the adaptive retraining system"""
    
    print("=== Adaptive Retraining System Demo ===\n")
    
    # Create configuration
    config = RetrainingConfig(
        performance_threshold=0.80,  # Lower threshold for demo
        drift_threshold=0.15,
        min_data_points=500,
        retraining_frequency_hours=1,  # More frequent for demo
        max_retraining_time_hours=2,
        rollback_on_failure=True,
        enable_ab_testing=True,
        ab_test_size=0.2,
        memory_limit_gb=4.0,
        cpu_threshold=0.7,
        gpu_threshold=0.8
    )
    
    print("1. Initializing Adaptive Retraining System...")
    
    # Initialize the system
    system = AdaptiveRetrainingSystem(config)
    
    print("2. Starting monitoring...")
    system.start_monitoring()
    
    try:
        # Generate initial training data
        print("3. Generating initial training data...")
        initial_data = create_sample_data()
        
        # Save initial data to data manager
        data_manager = DataManager()
        initial_version = data_manager.collect_new_data("training_data", {})
        print(f"   - Initial data version: {initial_version}")
        
        # Simulate some predictions for performance monitoring
        print("4. Simulating predictions for performance monitoring...")
        for i in range(20):
            true_label = np.random.choice([0, 1])
            predicted_label = np.random.choice([0, 1])
            confidence = np.random.uniform(0.6, 0.95)
            
            # Add prediction to system
            system.add_prediction(true_label, predicted_label, confidence, pd.DataFrame())
            
            if i % 5 == 0:
                print(f"   - Added prediction {i+1}/20")
            
            time.sleep(0.5)  # Small delay
        
        # Get system status
        print("\n5. Checking system status...")
        status = system.get_system_status()
        print(f"   - System Status: {status['system_status']}")
        print(f"   - Active Model Version: {status['active_model_version']}")
        print(f"   - Prediction Count: {status.get('prediction_count', 0)}")
        print(f"   - Model Count: {status['model_count']}")
        
        # Trigger retraining
        print("\n6. Triggering retraining...")
        retraining_id = system.trigger_retraining("Demo retraining")
        print(f"   - Retraining ID: {retraining_id}")
        
        # Wait for retraining to complete
        print("   - Waiting for retraining to complete...")
        time.sleep(5)
        
        # Check status again
        print("\n7. Checking status after retraining...")
        new_status = system.get_system_status()
        print(f"   - Active Model Version: {new_status['active_model_version']}")
        print(f"   - Retraining Count: {new_status['retraining_count']}")
        
        # Generate comprehensive report
        print("\n8. Generating comprehensive report...")
        report = system.generate_report()
        
        print(f"   - Report sections: {len(report)}")
        print(f"   - Model ensemble models: {report['model_ensemble']['model_count']}")
        print(f"   - Recent retrainings: {len(report['retraining_history'])}")
        print(f"   - Available data versions: {report['data_management']['total_versions']}")
        
        print("\n9. System demonstration completed successfully!")
        
    except Exception as e:
        print(f"Error during demonstration: {str(e)}")
        logging.error(f"Demo error: {str(e)}")
        
    finally:
        print("\n10. Stopping system...")
        system.stop_monitoring()
        print("System stopped.")

def demonstrate_individual_components():
    """Demonstrate individual components"""
    
    print("\n=== Individual Component Demonstration ===\n")
    
    # Performance Monitor Demo
    print("1. Performance Monitor Demo:")
    monitor = PerformanceMonitor()
    
    # Simulate predictions
    for i in range(15):
        true_label = np.random.choice([0, 1])
        predicted_label = np.random.choice([0, 1])
        confidence = np.random.uniform(0.5, 0.95)
        
        monitor.add_prediction(true_label, predicted_label, confidence)
    
    current_metrics = monitor.calculate_current_metrics()
    print(f"   - Current Accuracy: {current_metrics.accuracy:.3f}")
    print(f"   - Current F1 Score: {current_metrics.f1_score:.3f}")
    
    # Drift Detector Demo
    print("\n2. Drift Detector Demo:")
    # Create reference and current data
    reference_data = create_sample_data()
    
    # Create slightly shifted current data
    current_data = create_sample_data()
    current_data['feature_1'] += 0.5  # Add drift
    
    drift_detector = DriftDetector(reference_data)
    drift_scores = drift_detector.detect_feature_drift(current_data)
    
    max_drift = max(drift_scores.values()) if drift_scores else 0
    print(f"   - Maximum feature drift: {max_drift:.4f}")
    
    # Data Manager Demo
    print("\n3. Data Manager Demo:")
    data_manager = DataManager()
    
    # Collect new data
    version_id = data_manager.collect_new_data("demo_source", {})
    print(f"   - New data version: {version_id}")
    
    # List versions
    versions = data_manager.list_data_versions(limit=3)
    print(f"   - Total versions: {len(versions)}")
    
    print("\nComponent demonstration completed!")

if __name__ == "__main__":
    try:
        # Run basic usage demonstration
        demonstrate_basic_usage()
        
        # Run component demonstrations
        demonstrate_individual_components()
        
        print("\n=== All Demonstrations Completed Successfully ===")
        
    except KeyboardInterrupt:
        print("\nDemonstration interrupted by user.")
    except Exception as e:
        print(f"\nDemonstration failed: {str(e)}")
        logging.error(f"Demo failed: {str(e)}")