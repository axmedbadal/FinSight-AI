"""
Configuration management for the error handling system.
Provides centralized configuration loading and validation.
"""

import json
import logging
import yaml
from typing import Dict, Any, Optional, Union
from pathlib import Path
from dataclasses import dataclass, field


@dataclass
class ErrorHandlingConfig:
    """Complete error handling system configuration."""
    
    # Global exception handling
    global_exception_handling: Dict[str, Any] = field(default_factory=lambda: {
        'max_retry_attempts': 3,
        'retry_delay': 1.0,
        'circuit_breaker_threshold': 5,
        'circuit_breaker_timeout': 60,
        'enable_global_logging': True,
        'enable_recovery': True,
        'enable_monitoring': True,
        'log_level': 'ERROR'
    })
    
    # Agent recovery
    agent_recovery: Dict[str, Any] = field(default_factory=lambda: {
        'health_check_interval': 30,
        'failure_threshold': 3,
        'recovery_cooldown': 60,
        'enable_health_monitoring': True,
        'enable_circuit_breaker': True,
        'recovery_timeout': 300,
        'enable_fallback_agents': True
    })
    
    # API error handling
    api_error_handling: Dict[str, Any] = field(default_factory=lambda: {
        'default_timeout': 30.0,
        'default_max_retries': 3,
        'retry_delay': 1.0,
        'exponential_backoff': True,
        'circuit_breaker_enabled': True,
        'rate_limit_enabled': True,
        'quota_monitoring_enabled': True,
        'enable_async': True
    })
    
    # Data recovery
    data_recovery: Dict[str, Any] = field(default_factory=lambda: {
        'quality_checker': {
            'completeness_threshold': 0.95,
            'accuracy_threshold': 0.9,
            'consistency_threshold': 0.9,
            'timeliness_threshold': 0.8,
            'validity_threshold': 0.95,
            'uniqueness_threshold': 0.98,
            'overall_threshold': 0.8,
            'max_missing_percentage': 0.1,
            'backup_enabled': True,
            'backup_retention_days': 30
        },
        'missing_data_handler': {
            'missing_threshold': 0.05,
            'imputation_enabled': True,
            'drop_missing_threshold': 0.5,
            'validation_required': True,
            'backup_missing_data': True
        },
        'backup_manager': {
            'backup_location': './data_backups',
            'retention_days': 30,
            'compression_enabled': True,
            'checksum_validation': True,
            'max_backups_per_dataset': 10
        },
        'backup_enabled': True,
        'missing_data_handling': True
    })
    
    # Resource management
    resource_management: Dict[str, Any] = field(default_factory=lambda: {
        'monitoring_interval': 10,
        'history_size': 1000,
        'memory_leak_detection': True,
        'auto_recovery': True,
        'thresholds': {
            'memory': {'warning': 80, 'critical': 95},
            'cpu': {'warning': 70, 'critical': 90},
            'gpu': {'warning': 80, 'critical': 95},
            'disk': {'warning': 85, 'critical': 95}
        },
        'cleanup_interval': 3600,
        'max_memory_growth_rate': 10.0
    })
    
    # Persistence and recovery
    persistence_recovery: Dict[str, Any] = field(default_factory=lambda: {
        'storage_backend': 'file',
        'storage_path': './state_data',
        'auto_save_enabled': True,
        'auto_save_interval': 300,
        'max_versions': 10,
        'encryption_enabled': False,
        'compression_enabled': True,
        'backup_enabled': True,
        'integrity_checking': True,
        'cleanup_interval': 86400
    })
    
    # Monitoring and alerting
    monitoring_alerting: Dict[str, Any] = field(default_factory=lambda: {
        'alert_manager': {
            'history_size': 1000,
            'deduplication_window': 300,
            'email': {
                'enabled': False,
                'smtp_server': 'smtp.gmail.com',
                'smtp_port': 587,
                'username': '',
                'password': '',
                'recipients': [],
                'use_tls': True
            },
            'slack': {
                'enabled': False,
                'webhook_url': '',
                'channel': '#alerts',
                'username': 'System Monitor'
            },
            'log': {
                'enabled': True,
                'level': 'INFO'
            },
            'alert_rules': {
                'max_consecutive_errors': 5,
                'error_rate_threshold': 0.1,
                'memory_usage_threshold': 0.9,
                'cpu_usage_threshold': 0.8,
                'data_quality_threshold': 0.7
            }
        },
        'health_monitor': {
            'monitoring_interval': 30,
            'metrics_history_size': 1000,
            'performance_degradation_threshold': 0.2,
            'health_score_weights': {
                'resources': 0.3,
                'data_quality': 0.3,
                'error_rate': 0.2,
                'uptime': 0.1,
                'components': 0.1
            },
            'component_weights': {
                'agents': 0.4,
                'models': 0.3,
                'data_sources': 0.2,
                'apis': 0.1
            }
        }
    })
    
    # Logging configuration
    logging_config: Dict[str, Any] = field(default_factory=lambda: {
        'version': 1,
        'disable_existing_loggers': False,
        'formatters': {
            'standard': {
                'format': '%(asctime)s [%(levelname)s] %(name)s: %(message)s'
            },
            'detailed': {
                'format': '%(asctime)s [%(levelname)s] %(name)s:%(lineno)d - %(funcName)s() - %(message)s'
            }
        },
        'handlers': {
            'console': {
                'class': 'logging.StreamHandler',
                'level': 'INFO',
                'formatter': 'standard',
                'stream': 'ext://sys.stdout'
            },
            'file': {
                'class': 'logging.handlers.RotatingFileHandler',
                'level': 'DEBUG',
                'formatter': 'detailed',
                'filename': 'logs/error_handling.log',
                'maxBytes': 10485760,  # 10MB
                'backupCount': 5
            }
        },
        'root': {
            'level': 'INFO',
            'handlers': ['console', 'file']
        },
        'loggers': {
            'error_handling': {
                'level': 'DEBUG',
                'handlers': ['console', 'file'],
                'propagate': False
            }
        }
    })


class ConfigManager:
    """Manages configuration loading and validation for the error handling system."""
    
    def __init__(self, config_path: Optional[Union[str, Path]] = None):
        self.config_path = Path(config_path) if config_path else None
        self.config: Optional[ErrorHandlingConfig] = None
        self.logger = logging.getLogger('config_manager')
    
    def load_config(self, config_path: Optional[Union[str, Path]] = None) -> ErrorHandlingConfig:
        """Load configuration from file or create default."""
        if config_path:
            self.config_path = Path(config_path)
        
        if self.config_path and self.config_path.exists():
            self.logger.info(f"Loading configuration from {self.config_path}")
            self.config = self._load_from_file(self.config_path)
        else:
            self.logger.info("Using default configuration")
            self.config = ErrorHandlingConfig()
        
        # Validate configuration
        self._validate_config(self.config)
        
        return self.config
    
    def _load_from_file(self, config_path: Path) -> ErrorHandlingConfig:
        """Load configuration from file (JSON or YAML)."""
        try:
            with open(config_path, 'r') as f:
                if config_path.suffix.lower() in ['.yml', '.yaml']:
                    config_data = yaml.safe_load(f)
                else:
                    config_data = json.load(f)
            
            # Convert dictionary to ErrorHandlingConfig
            return self._dict_to_config(config_data)
            
        except Exception as e:
            self.logger.error(f"Failed to load configuration from {config_path}: {e}")
            self.logger.info("Falling back to default configuration")
            return ErrorHandlingConfig()
    
    def _dict_to_config(self, config_dict: Dict[str, Any]) -> ErrorHandlingConfig:
        """Convert dictionary to ErrorHandlingConfig."""
        return ErrorHandlingConfig(
            global_exception_handling=config_dict.get('global_exception_handling', {}),
            agent_recovery=config_dict.get('agent_recovery', {}),
            api_error_handling=config_dict.get('api_error_handling', {}),
            data_recovery=config_dict.get('data_recovery', {}),
            resource_management=config_dict.get('resource_management', {}),
            persistence_recovery=config_dict.get('persistence_recovery', {}),
            monitoring_alerting=config_dict.get('monitoring_alerting', {}),
            logging_config=config_dict.get('logging_config', {})
        )
    
    def _validate_config(self, config: ErrorHandlingConfig):
        """Validate configuration values."""
        # Validate global exception handling
        geh_config = config.global_exception_handling
        if not isinstance(geh_config.get('max_retry_attempts'), int) or geh_config.get('max_retry_attempts', 0) < 0:
            raise ValueError("max_retry_attempts must be a non-negative integer")
        
        if not isinstance(geh_config.get('retry_delay'), (int, float)) or geh_config.get('retry_delay', 0) < 0:
            raise ValueError("retry_delay must be a non-negative number")
        
        # Validate API error handling
        api_config = config.api_error_handling
        if not isinstance(api_config.get('default_timeout'), (int, float)) or api_config.get('default_timeout', 0) <= 0:
            raise ValueError("default_timeout must be a positive number")
        
        # Validate resource thresholds
        rm_config = config.resource_management
        thresholds = rm_config.get('thresholds', {})
        for resource, threshold_config in thresholds.items():
            warning = threshold_config.get('warning', 0)
            critical = threshold_config.get('critical', 0)
            
            if not (0 <= warning <= 100):
                raise ValueError(f"Warning threshold for {resource} must be between 0 and 100")
            if not (0 <= critical <= 100):
                raise ValueError(f"Critical threshold for {resource} must be between 0 and 100")
            if warning >= critical:
                raise ValueError(f"Warning threshold must be less than critical threshold for {resource}")
        
        self.logger.info("Configuration validation completed successfully")
    
    def save_config(self, config_path: Optional[Union[str, Path]] = None):
        """Save current configuration to file."""
        if config_path:
            self.config_path = Path(config_path)
        
        if not self.config_path:
            raise ValueError("No config path specified")
        
        if not self.config:
            raise ValueError("No configuration loaded")
        
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Convert config to dictionary
            config_dict = self._config_to_dict(self.config)
            
            with open(self.config_path, 'w') as f:
                if self.config_path.suffix.lower() in ['.yml', '.yaml']:
                    yaml.dump(config_dict, f, default_flow_style=False, indent=2)
                else:
                    json.dump(config_dict, f, indent=2)
            
            self.logger.info(f"Configuration saved to {self.config_path}")
            
        except Exception as e:
            self.logger.error(f"Failed to save configuration to {self.config_path}: {e}")
            raise
    
    def _config_to_dict(self, config: ErrorHandlingConfig) -> Dict[str, Any]:
        """Convert ErrorHandlingConfig to dictionary."""
        return {
            'global_exception_handling': config.global_exception_handling,
            'agent_recovery': config.agent_recovery,
            'api_error_handling': config.api_error_handling,
            'data_recovery': config.data_recovery,
            'resource_management': config.resource_management,
            'persistence_recovery': config.persistence_recovery,
            'monitoring_alerting': config.monitoring_alerting,
            'logging_config': config.logging_config
        }
    
    def get_config(self) -> Optional[ErrorHandlingConfig]:
        """Get current configuration."""
        return self.config
    
    def update_config(self, updates: Dict[str, Any]):
        """Update configuration with new values."""
        if not self.config:
            self.config = ErrorHandlingConfig()
        
        # Update configuration sections
        for section, values in updates.items():
            if hasattr(self.config, section):
                current_section = getattr(self.config, section)
                if isinstance(current_section, dict) and isinstance(values, dict):
                    current_section.update(values)
                else:
                    setattr(self.config, section, values)
            else:
                self.logger.warning(f"Unknown configuration section: {section}")
        
        # Re-validate after update
        self._validate_config(self.config)
    
    def create_sample_config(self, output_path: Union[str, Path]):
        """Create a sample configuration file."""
        sample_config = ErrorHandlingConfig()
        config_dict = self._config_to_dict(sample_config)
        
        # Add comments and descriptions
        enhanced_config = self._add_config_descriptions(config_dict)
        
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w') as f:
            if output_path.suffix.lower() in ['.yml', '.yaml']:
                yaml.dump(enhanced_config, f, default_flow_style=False, indent=2)
            else:
                json.dump(enhanced_config, f, indent=2)
        
        self.logger.info(f"Sample configuration created at {output_path}")
    
    def _add_config_descriptions(self, config_dict: Dict[str, Any]) -> Dict[str, Any]:
        """Add descriptions to configuration for better documentation."""
        # This would add detailed comments and descriptions
        # For simplicity, returning the config as-is
        return config_dict


# Factory function
def create_config_manager(config_path: Optional[Union[str, Path]] = None) -> ConfigManager:
    """Create a configured config manager."""
    return ConfigManager(config_path)


# Convenience functions
def load_error_handling_config(config_path: Optional[Union[str, Path]] = None) -> ErrorHandlingConfig:
    """Load error handling configuration."""
    config_manager = ConfigManager(config_path)
    return config_manager.load_config()


def create_sample_config(output_path: Union[str, Path]):
    """Create a sample configuration file."""
    config_manager = ConfigManager()
    config_manager.create_sample_config(output_path)