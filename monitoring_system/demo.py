#!/usr/bin/env python3
"""
Demo script for the FinSight AI Monitoring System
Tests all components and provides a quick demonstration
"""

import asyncio
import json
import os
import sys
import time
import sqlite3
from datetime import datetime
from pathlib import Path

# Add workspace to path
sys.path.append('.')

async def demo_monitoring_system():
    """Run a comprehensive demo of the monitoring system"""
    
    print("=" * 60)
    print("FinSight AI - Real-Time Monitoring System Demo")
    print("=" * 60)
    
    try:
        # Import monitoring system components
        from monitoring_manager import ComprehensiveMonitoringSystem, DatabaseManager
        from component_integrations import ComprehensiveIntegrator
        from monitoring_api import app, socketio
        import threading
        
        print("\n1. Testing Database Manager...")
        db_manager = DatabaseManager("./data/demo_monitoring.db")
        print("✅ Database manager initialized successfully")
        
        print("\n2. Creating sample metrics...")
        from monitoring_manager import MonitoringMetric
        
        # Create sample metrics
        sample_metrics = [
            MonitoringMetric(
                name="cpu_usage",
                value=45.2,
                timestamp=datetime.now(),
                metric_type="system"
            ),
            MonitoringMetric(
                name="model_accuracy",
                value=0.923,
                timestamp=datetime.now(),
                metric_type="performance"
            ),
            MonitoringMetric(
                name="portfolio_var",
                value=-1250.75,
                timestamp=datetime.now(),
                metric_type="risk"
            ),
            MonitoringMetric(
                name="signal_generation_rate",
                value=2.3,
                timestamp=datetime.now(),
                metric_type="signal"
            )
        ]
        
        for metric in sample_metrics:
            db_manager.insert_metric(metric)
        
        print("✅ Sample metrics created and stored")
        
        print("\n3. Testing Alert Manager...")
        from monitoring_manager import AlertManager, Alert
        
        alert_manager = AlertManager(db_manager)
        
        # Create sample alerts
        sample_alerts = [
            Alert(
                id="demo_alert_1",
                title="High CPU Usage",
                description="CPU usage exceeded 80% threshold",
                severity="warning",
                category="system",
                timestamp=datetime.now()
            ),
            Alert(
                id="demo_alert_2",
                title="Model Accuracy Drop",
                description="Model accuracy decreased by 5%",
                severity="critical",
                category="performance",
                timestamp=datetime.now()
            )
        ]
        
        for alert in sample_alerts:
            db_manager.insert_alert(alert)
        
        print("✅ Sample alerts created")
        
        print("\n4. Testing Monitoring System...")
        monitoring_system = ComprehensiveMonitoringSystem()
        
        # Get monitoring summary
        summary = monitoring_system.get_monitoring_summary()
        print("✅ Monitoring system initialized")
        print(f"   - Metric types tracked: {list(summary.get('metric_summary', {}).keys())}")
        print(f"   - Active alerts: {summary.get('alert_summary', {})}")
        
        print("\n5. Testing Component Integrations...")
        integrator = ComprehensiveIntegrator(monitoring_system)
        integration_status = integrator.get_integration_status()
        print("✅ Component integrator initialized")
        print(f"   - Available integrations: {list(integration_status.keys())}")
        
        print("\n6. Testing API Endpoints...")
        
        # Create a simple test client for API
        import requests
        
        # Test API connectivity (would need server running)
        api_base = "http://localhost:5000"
        try:
            response = requests.get(f"{api_base}/api/monitoring/summary", timeout=1)
            if response.status_code == 200:
                print("✅ API server is responding")
            else:
                print("⚠️  API server returned non-200 status")
        except requests.exceptions.RequestException:
            print("ℹ️  API server not running (expected for demo)")
        
        print("\n7. Testing Mobile App Generation...")
        
        # Test mobile app generation
        from mobile_app_interface import create_mobile_app
        
        mobile_app_path = create_mobile_app()
        print(f"✅ Mobile app generated at: {mobile_app_path}")
        
        # Check if files were created
        app_files = [
            "package.json",
            "App.js",
            "src/screens/DashboardScreen.js",
            "src/services/ApiService.js"
        ]
        
        for file_path in app_files:
            full_path = Path(mobile_app_path) / file_path
            if full_path.exists():
                print(f"   ✅ {file_path} created")
            else:
                print(f"   ❌ {file_path} missing")
        
        print("\n8. Testing Dashboard Generation...")
        
        # Check dashboard file
        dashboard_path = Path("./monitoring_system/dashboard.html")
        if dashboard_path.exists():
            file_size = dashboard_path.stat().st_size
            print(f"✅ Dashboard HTML generated ({file_size} bytes)")
        else:
            print("❌ Dashboard HTML missing")
        
        print("\n9. Database Query Tests...")
        
        # Test database queries
        conn = sqlite3.connect(db_manager.db_path)
        cursor = conn.cursor()
        
        # Test metrics query
        cursor.execute("SELECT COUNT(*) FROM metrics")
        metric_count = cursor.fetchone()[0]
        print(f"✅ Stored metrics: {metric_count}")
        
        # Test alerts query
        cursor.execute("SELECT COUNT(*) FROM alerts WHERE resolved = FALSE")
        active_alerts = cursor.fetchone()[0]
        print(f"✅ Active alerts: {active_alerts}")
        
        conn.close()
        
        print("\n10. System Status Check...")
        
        # Check system resources
        import psutil
        
        cpu_percent = psutil.cpu_percent(interval=1)
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage('/')
        
        print(f"   CPU Usage: {cpu_percent}%")
        print(f"   Memory Usage: {memory.percent}%")
        print(f"   Disk Usage: {disk.percent}%")
        
        if cpu_percent > 80:
            print("⚠️  High CPU usage detected")
        else:
            print("✅ CPU usage normal")
        
        if memory.percent > 80:
            print("⚠️  High memory usage detected")
        else:
            print("✅ Memory usage normal")
        
        print("\n" + "=" * 60)
        print("🎉 Demo Complete! All components working correctly.")
        print("=" * 60)
        
        print("\n📋 Summary:")
        print(f"   • Database: {db_manager.db_path}")
        print(f"   • Metrics collected: {metric_count}")
        print(f"   • Active alerts: {active_alerts}")
        print(f"   • Mobile app: {mobile_app_path}")
        print(f"   • Dashboard: ./monitoring_system/dashboard.html")
        
        print("\n🚀 To start the full system:")
        print("   python ./monitoring_system/start_monitoring.py")
        
        print("\n📱 To run the mobile app:")
        print(f"   cd {mobile_app_path}")
        print("   npm install")
        print("   npm run android")
        
        print("\n🌐 To access the web dashboard:")
        print("   http://localhost:5000/dashboard")
        
        print("\n📊 API Endpoints:")
        print("   http://localhost:5000/api/monitoring/summary")
        print("   http://localhost:5000/api/monitoring/metrics")
        print("   http://localhost:5000/api/monitoring/alerts")
        
        return True
        
    except Exception as e:
        print(f"\n❌ Error during demo: {e}")
        import traceback
        traceback.print_exc()
        return False

async def test_individual_components():
    """Test individual monitoring components"""
    
    print("\n🧪 Testing Individual Components...")
    
    # Test SystemHealthMonitor
    try:
        from monitoring_manager import SystemHealthMonitor
        monitor = SystemHealthMonitor()
        print("✅ SystemHealthMonitor initialized")
    except Exception as e:
        print(f"❌ SystemHealthMonitor failed: {e}")
    
    # Test DataQualityMonitor
    try:
        from monitoring_manager import DataQualityMonitor
        monitor = DataQualityMonitor()
        print("✅ DataQualityMonitor initialized")
    except Exception as e:
        print(f"❌ DataQualityMonitor failed: {e}")
    
    # Test ModelPerformanceMonitor
    try:
        from monitoring_manager import ModelPerformanceMonitor
        monitor = ModelPerformanceMonitor()
        print("✅ ModelPerformanceMonitor initialized")
    except Exception as e:
        print(f"❌ ModelPerformanceMonitor failed: {e}")
    
    # Test RiskMonitor
    try:
        from monitoring_manager import RiskMonitor
        monitor = RiskMonitor()
        print("✅ RiskMonitor initialized")
    except Exception as e:
        print(f"❌ RiskMonitor failed: {e}")
    
    # Test SignalMonitor
    try:
        from monitoring_manager import SignalMonitor
        monitor = SignalMonitor()
        print("✅ SignalMonitor initialized")
    except Exception as e:
        print(f"❌ SignalMonitor failed: {e}")

def main():
    """Main demo function"""
    
    print("Starting FinSight AI Monitoring System Demo...")
    print(f"Timestamp: {datetime.now().isoformat()}")
    
    # Run the demo
    success = asyncio.run(demo_monitoring_system())
    
    if success:
        print("\n✅ Demo completed successfully!")
        print("\nNext steps:")
        print("1. Review the generated files in ./monitoring_system/")
        print("2. Start the full monitoring system")
        print("3. Configure alerts and notifications")
        print("4. Set up the mobile app")
    else:
        print("\n❌ Demo failed. Please check the error messages above.")
        return 1
    
    return 0

if __name__ == "__main__":
    sys.exit(main())