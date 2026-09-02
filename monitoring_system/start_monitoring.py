"""
Main launcher for the comprehensive monitoring system
Starts all monitoring components and provides unified interface
"""

import asyncio
import json
import logging
import os
import signal
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

_HERE = Path(__file__).resolve().parent

# Add the workspace to Python path
sys.path.append('.')
sys.path.insert(0, str(_HERE.parent))

from component_integrations import ComprehensiveIntegrator
from mobile_app_interface import create_mobile_app
from monitoring_manager import ComprehensiveMonitoringSystem, DatabaseManager

from db_layer import get_sync_connection as _db_get_sync_connection

# Ensure logs directory exists before setting up logging
Path('./logs').mkdir(parents=True, exist_ok=True)

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('./logs/monitoring_system.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class MonitoringSystemLauncher:
    """Main launcher for the comprehensive monitoring system"""
    
    def __init__(self, config_path: str = "./config.json"):
        self.config_path = config_path
        self.config = self.load_config()
        self.monitoring_system = None
        self.integrator = None
        self.running = False
        
        # Create necessary directories
        self.create_directories()
        
    def create_directories(self):
        """Create necessary directories for the monitoring system"""
        directories = [
            "./logs",
            "./data",
            "./monitoring_system",
            "./monitoring_system/mobile_app/src",
            "./monitoring_system/mobile_app/src/screens",
            "./monitoring_system/mobile_app/src/components",
            "./monitoring_system/mobile_app/src/services",
            "./monitoring_system/mobile_app/src/styles",
        ]
        
        for directory in directories:
            Path(directory).mkdir(parents=True, exist_ok=True)
    
    def load_config(self) -> dict:
        """Load monitoring system configuration"""
        default_config = {
            "monitoring": {
                "enabled": True,
                "api_port": 5000,
                "dashboard_port": 5000,
                "websocket_enabled": True,
                "database_path": str(_HERE.parent / "data" / "monitoring.db"),
                "log_level": "INFO",
                "refresh_interval": 30
            },
            "alerts": {
                "email_enabled": False,
                "webhook_enabled": False,
                "sms_enabled": False,
                "escalation_levels": {
                    "warning": 1,
                    "critical": 3
                },
                "auto_acknowledge": False
            },
            "components": {
                "data_collector": {"enabled": True, "interval": 60},
                "ml_trainer": {"enabled": True, "interval": 300},
                "risk_manager": {"enabled": True, "interval": 120},
                "signal_generator": {"enabled": True, "interval": 30},
                "news_analyzer": {"enabled": True, "interval": 300}
            },
            "dashboard": {
                "theme": "light",
                "refresh_rate": 1000,
                "chart_retention": 100,
                "show_trends": True
            },
            "mobile_app": {
                "enabled": True,
                "generate_app": True,
                "api_endpoint": "http://localhost:5000"
            }
        }
        
        try:
            if os.path.exists(self.config_path):
                with open(self.config_path, 'r') as f:
                    config = json.load(f)
                    # Merge with default config
                    return self.merge_configs(default_config, config)
            else:
                # Create default config file
                with open(self.config_path, 'w') as f:
                    json.dump(default_config, f, indent=2)
                logger.info(f"Created default configuration file: {self.config_path}")
                return default_config
        except Exception as e:
            logger.error(f"Error loading config: {e}. Using defaults.")
            return default_config
    
    def merge_configs(self, default: dict, user: dict) -> dict:
        """Recursively merge user config with defaults"""
        result = default.copy()
        for key, value in user.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self.merge_configs(result[key], value)
            else:
                result[key] = value
        return result
    
    async def start_monitoring_system(self):
        """Start the comprehensive monitoring system"""
        logger.info("Starting comprehensive monitoring system...")
        
        try:
            # Initialize monitoring system
            self.monitoring_system = ComprehensiveMonitoringSystem()
            
            # Start component integrations
            self.integrator = ComprehensiveIntegrator(self.monitoring_system)
            self.integrator.start_all_integrations()
            
            # Start API server in a separate thread
            api_thread = threading.Thread(
                target=self.start_api_server, 
                daemon=True
            )
            api_thread.start()
            
            # Wait a moment for API to start
            await asyncio.sleep(2)
            
            # Generate mobile app if enabled
            if self.config.get('mobile_app', {}).get('enabled', True):
                await self.generate_mobile_app()
            
            self.running = True
            logger.info("Monitoring system started successfully!")
            logger.info(f"API Server: http://localhost:{self.config['monitoring']['api_port']}")
            logger.info(f"Dashboard: http://localhost:{self.config['monitoring']['dashboard_port']}/dashboard")
            
            # Keep the system running
            await self.monitoring_system.start_all_monitoring()
            
        except Exception as e:
            import traceback
            logger.error(f"Error starting monitoring system: {e}\n{traceback.format_exc()}")
            await self.stop_monitoring_system()
    
    def start_api_server(self):
        """Start the API server in a separate thread"""
        try:
            logger.info("Starting API server...")

            # Start the monitoring API endpoints using our instance
            import monitoring_api
            from monitoring_api import _inject_socketio_callbacks, app, socketio
            # Set the shared instance and wire up real-time metric push
            monitoring_api.monitoring_system = self.monitoring_system
            _inject_socketio_callbacks()

            # Run socketio server (this blocks the thread, which is fine since we are in api_thread)
            socketio.run(app, host='0.0.0.0', port=self.config['monitoring']['api_port'], debug=False, allow_unsafe_werkzeug=True)

        except Exception as e:
            logger.error(f"Error starting API server: {e}")

    
    async def generate_mobile_app(self):
        """Generate mobile app if enabled"""
        try:
            if self.config.get('mobile_app', {}).get('generate_app', True):
                logger.info("Generating mobile app...")
                mobile_app_path = create_mobile_app()
                logger.info(f"Mobile app generated at: {mobile_app_path}")
        except Exception as e:
            logger.error(f"Error generating mobile app: {e}")
    
    async def stop_monitoring_system(self):
        """Stop the monitoring system"""
        logger.info("Stopping monitoring system...")
        
        self.running = False
        
        try:
            if self.integrator:
                self.integrator.stop_all_integrations()
            
            if self.monitoring_system:
                for monitor in self.monitoring_system.monitors.values():
                    await monitor.stop()
            
            logger.info("Monitoring system stopped successfully")
            
        except Exception as e:
            logger.error(f"Error stopping monitoring system: {e}")
    
    def create_sample_data(self):
        """Create sample data for demonstration — only if DB is empty"""
        logger.info("Creating sample monitoring data...")
        
        try:
            db_manager = DatabaseManager()
            
            # Check if data already exists — skip if so
            conn = _db_get_sync_connection(db_manager.db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM metrics")
            count = cursor.fetchone()[0]
            conn.close()
            if count > 0:
                logger.info(f"Database already has {count} metrics, skipping sample data creation")
                return
            
            # Create sample metrics
            import random

            from monitoring_manager import MonitoringMetric
            
            current_time = datetime.now()
            symbols = ['SOLUSDT', 'XRPUSDT', 'SUIUSDT', 'DOTUSDT', 'ADAUSDT', 'XLMUSDT']
            
            from datetime import timedelta
            
            for i in range(10):
                timestamp = current_time - timedelta(minutes=i)  # Every minute for last 10 minutes
                
                # System metrics
                for metric_name, value in [
                    ('cpu_usage', random.uniform(20, 80)),
                    ('memory_usage', random.uniform(30, 70)),
                    ('disk_usage', random.uniform(40, 60))
                ]:
                    metric = MonitoringMetric(
                        name=metric_name,
                        value=value,
                        timestamp=timestamp,
                        metric_type="system"
                    )
                    db_manager.insert_metric(metric)
                
                # Data quality metrics
                for symbol in symbols:
                    metric = MonitoringMetric(
                        name=f"price_data_freshness_{symbol}",
                        value=timestamp.isoformat(),
                        timestamp=timestamp,
                        metric_type="data"
                    )
                    db_manager.insert_metric(metric)
                
                # Performance metrics
                metric = MonitoringMetric(
                    name="model_accuracy",
                    value=random.uniform(0.85, 0.95),
                    timestamp=timestamp,
                    metric_type="performance"
                )
                db_manager.insert_metric(metric)

                # Equity metrics
                metric = MonitoringMetric(
                    name="portfolio_equity",
                    value=100000 + (i * random.uniform(10, 100)),
                    timestamp=timestamp,
                    metric_type="equity"
                )
                db_manager.insert_metric(metric)
            
            # Create sample alerts
            from monitoring_manager import Alert
            
            alerts_data = [
                {
                    'title': 'High CPU Usage',
                    'description': 'CPU usage exceeded 80%',
                    'severity': 'warning',
                    'category': 'system'
                },
                {
                    'title': 'Model Accuracy Drop',
                    'description': 'Model accuracy decreased by 5%',
                    'severity': 'warning',
                    'category': 'performance'
                },
                {
                    'title': 'Critical Risk Alert',
                    'description': 'VaR threshold exceeded',
                    'severity': 'critical',
                    'category': 'risk'
                }
            ]
            
            for i, alert_data in enumerate(alerts_data):
                alert = Alert(
                    id=f"sample_alert_{i+1}_{int(time.time())}",
                    timestamp=current_time,
                    **alert_data
                )
                db_manager.insert_alert(alert)
            
            logger.info("Sample data created successfully")
            
        except Exception as e:
            logger.error(f"Error creating sample data: {e}")
    
    def update_config(self, updates: dict):
        """Update configuration and save to file"""
        try:
            self.config.update(updates)
            
            with open(self.config_path, 'w') as f:
                json.dump(self.config, f, indent=2)
            
            logger.info("Configuration updated successfully")
            return True
            
        except Exception as e:
            logger.error(f"Error updating configuration: {e}")
            return False
    
    def get_system_status(self) -> dict:
        """Get current system status"""
        status = {
            'timestamp': datetime.now().isoformat(),
            'running': self.running,
            'components': {},
            'database_status': 'unknown'
        }
        
        try:
            # Check database
            db_path = self.config['monitoring']['database_path']
            status['database_status'] = 'connected' if os.path.exists(db_path) else 'not_found'
            
            # Check components
            if self.integrator:
                status['components'] = self.integrator.get_integration_status()
            
        except Exception as e:
            logger.error(f"Error getting system status: {e}")
            status['error'] = str(e)
        
        return status

async def main():
    """Main function"""
    launcher = MonitoringSystemLauncher()
    
    # Handle shutdown gracefully
    def signal_handler(sig, frame):
        print("\\nShutting down monitoring system...")
        # Flush state before shutdown
        try:
            from monitoring_system.execution_engine import PaperTradingEngine
            engine = PaperTradingEngine()
            # Final PnL update for all open positions
            positions = engine.get_active_positions()
            for pos in positions:
                try:
                    engine.update_unrealized_pnl(pos['symbol'], pos['current_price'])
                except Exception:
                    pass
            # Final equity snapshot
            engine.record_equity_snapshot()
            # Write shutdown metric
            from monitoring_system.monitoring_manager import MonitoringManager
            mm = MonitoringManager()
            mm.record_metric('system_shutdown', '1', 'system', 'info')
        except Exception as e:
            print(f"Shutdown flush error: {e}")
        asyncio.create_task(launcher.stop_monitoring_system())
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        # Create sample data for demonstration
        launcher.create_sample_data()
        
        # Start the monitoring system
        await launcher.start_monitoring_system()
        
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt")
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
    finally:
        await launcher.stop_monitoring_system()

if __name__ == "__main__":
    # Print startup banner
    print("=" * 60)
    print("FinSight AI - Comprehensive Real-Time Monitoring System")
    print("=" * 60)
    print("Features:")
    print("• Real-time market data monitoring")
    print("• Model performance tracking")
    print("• Risk management monitoring")
    print("• Signal generation tracking")
    print("• System health monitoring")
    print("• Web dashboard with live updates")
    print("• Mobile app support")
    print("• Alert management system")
    print("• API endpoints for integration")
    print("=" * 60)
    
    # Run the main function
    asyncio.run(main())