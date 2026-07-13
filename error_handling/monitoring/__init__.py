"""
Comprehensive monitoring and alerting system.
Provides system health monitoring, error detection, and automated notifications.
"""

import logging
import threading
import time
import json
import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Dict, List, Optional, Callable, Any, Union
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import deque, defaultdict
from enum import Enum
from pathlib import Path

from ..exceptions import FinSightError
from ..recovery.resource_management import ResourceType, ResourceStatus
from ..recovery.data_recovery import DataQualityLevel


class AlertSeverity(Enum):
    """Alert severity levels."""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class MonitoringEventType(Enum):
    """Types of monitoring events."""
    ERROR_OCCURRED = "error_occurred"
    RESOURCE_THRESHOLD = "resource_threshold"
    DATA_QUALITY = "data_quality"
    AGENT_FAILURE = "agent_failure"
    API_FAILURE = "api_failure"
    SYSTEM_RESTART = "system_restart"
    PERFORMANCE_DEGRADATION = "performance_degradation"
    SECURITY_ALERT = "security_alert"


@dataclass
class Alert:
    """Represents a system alert."""
    alert_id: str
    severity: AlertSeverity
    event_type: MonitoringEventType
    title: str
    message: str
    timestamp: datetime
    source: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    resolved: bool = False
    resolved_at: Optional[datetime] = None
    acknowledged: bool = False
    acknowledged_at: Optional[datetime] = None


@dataclass
class SystemHealthMetrics:
    """System health metrics."""
    timestamp: datetime
    overall_health_score: float  # 0-1
    resource_health: Dict[ResourceType, float]
    data_quality_health: float
    error_rate: float
    uptime_seconds: float
    component_health: Dict[str, float]
    alerts_active: int
    alerts_critical: int


class AlertManager:
    """Manages system alerts and notifications."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or self._default_config()
        self.logger = logging.getLogger('alert_manager')
        
        # Alert storage
        self.active_alerts: Dict[str, Alert] = {}
        self.alert_history: deque = deque(maxlen=self.config.get('history_size', 1000))
        self.alert_rules: Dict[str, Callable] = {}
        
        # Notification channels
        self.notification_channels: Dict[str, Callable] = {}
        self.email_config = self.config.get('email', {})
        self.slack_config = self.config.get('slack', {})
        
        # Alert deduplication
        self.alert_deduplication_window = self.config.get('deduplication_window', 300)  # 5 minutes
        self.recent_alerts: Dict[str, datetime] = {}
        
        # Threading
        self.alert_processing_thread: Optional[threading.Thread] = None
        self.alert_queue: List[Alert] = []
        self.alert_queue_lock = threading.Lock()
        
        # Start alert processing
        self._start_alert_processing()
        
        # Register default notification channels
        self._register_default_channels()
    
    def _default_config(self) -> Dict:
        """Default configuration for alert manager."""
        return {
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
                'error_rate_threshold': 0.1,  # 10% error rate
                'memory_usage_threshold': 0.9,
                'cpu_usage_threshold': 0.8,
                'data_quality_threshold': 0.7
            }
        }
    
    def _register_default_channels(self):
        """Register default notification channels."""
        if self.config.get('email', {}).get('enabled', False):
            self.register_notification_channel('email', self._send_email_alert)
        
        if self.config.get('slack', {}).get('enabled', False):
            self.register_notification_channel('slack', self._send_slack_alert)
        
        if self.config.get('log', {}).get('enabled', True):
            self.register_notification_channel('log', self._send_log_alert)
    
    def register_notification_channel(self, channel_name: str, callback: Callable):
        """Register a notification channel."""
        self.notification_channels[channel_name] = callback
    
    def register_alert_rule(self, rule_name: str, rule_func: Callable):
        """Register an alert rule."""
        self.alert_rules[rule_name] = rule_func
    
    def create_alert(self, severity: AlertSeverity, event_type: MonitoringEventType,
                    title: str, message: str, source: str,
                    metadata: Optional[Dict[str, Any]] = None) -> Alert:
        """Create a new alert."""
        alert_id = f"{event_type.value}_{int(time.time())}_{hash(message) % 10000}"
        
        alert = Alert(
            alert_id=alert_id,
            severity=severity,
            event_type=event_type,
            title=title,
            message=message,
            timestamp=datetime.now(),
            source=source,
            metadata=metadata or {}
        )
        
        # Add to processing queue
        self._queue_alert(alert)
        
        return alert
    
    def resolve_alert(self, alert_id: str, resolution_message: Optional[str] = None) -> bool:
        """Resolve an active alert."""
        if alert_id not in self.active_alerts:
            return False
        
        alert = self.active_alerts[alert_id]
        alert.resolved = True
        alert.resolved_at = datetime.now()
        
        # Move to history
        self.alert_history.append(alert)
        del self.active_alerts[alert_id]
        
        self.logger.info(f"Alert resolved: {alert.title}")
        
        # Send resolution notification
        resolution_alert = self.create_alert(
            AlertSeverity.INFO,
            MonitoringEventType.PERFORMANCE_DEGRADATION,
            f"Alert Resolved: {alert.title}",
            resolution_message or f"Alert {alert_id} has been resolved",
            "alert_manager"
        )
        
        return True
    
    def acknowledge_alert(self, alert_id: str, acknowledged_by: str) -> bool:
        """Acknowledge an alert."""
        if alert_id not in self.active_alerts:
            return False
        
        alert = self.active_alerts[alert_id]
        alert.acknowledged = True
        alert.acknowledged_at = datetime.now()
        
        self.logger.info(f"Alert acknowledged by {acknowledged_by}: {alert.title}")
        return True
    
    def get_active_alerts(self, severity: Optional[AlertSeverity] = None) -> List[Alert]:
        """Get list of active alerts."""
        alerts = list(self.active_alerts.values())
        
        if severity:
            alerts = [alert for alert in alerts if alert.severity == severity]
        
        return sorted(alerts, key=lambda x: x.timestamp, reverse=True)
    
    def get_alert_summary(self) -> Dict[str, Any]:
        """Get summary of current alerts."""
        active_alerts = self.get_active_alerts()
        
        severity_counts = defaultdict(int)
        event_type_counts = defaultdict(int)
        
        for alert in active_alerts:
            severity_counts[alert.severity.value] += 1
            event_type_counts[alert.event_type.value] += 1
        
        return {
            'total_active': len(active_alerts),
            'severity_breakdown': dict(severity_counts),
            'event_type_breakdown': dict(event_type_counts),
            'critical_alerts': [alert for alert in active_alerts if alert.severity == AlertSeverity.CRITICAL],
            'timestamp': datetime.now().isoformat()
        }
    
    def _start_alert_processing(self):
        """Start alert processing thread."""
        self.alert_processing_thread = threading.Thread(target=self._alert_processing_loop, daemon=True)
        self.alert_processing_thread.start()
    
    def _alert_processing_loop(self):
        """Main alert processing loop."""
        while True:
            try:
                # Process queued alerts
                alerts_to_process = []
                
                with self.alert_queue_lock:
                    alerts_to_process = self.alert_queue.copy()
                    self.alert_queue.clear()
                
                for alert in alerts_to_process:
                    self._process_alert(alert)
                
                time.sleep(1)  # Process alerts every second
                
            except Exception as e:
                self.logger.error(f"Error in alert processing loop: {e}")
                time.sleep(5)
    
    def _queue_alert(self, alert: Alert):
        """Queue an alert for processing."""
        with self.alert_queue_lock:
            self.alert_queue.append(alert)
    
    def _process_alert(self, alert: Alert):
        """Process a single alert."""
        try:
            # Check for deduplication
            if self._should_deduplicate_alert(alert):
                return
            
            # Check alert rules
            if not self._evaluate_alert_rules(alert):
                return
            
            # Add to active alerts
            self.active_alerts[alert.alert_id] = alert
            
            # Send notifications
            self._send_notifications(alert)
            
            # Log alert
            self.logger.info(f"Alert created: {alert.title} ({alert.severity.value})")
            
        except Exception as e:
            self.logger.error(f"Error processing alert {alert.alert_id}: {e}")
    
    def _should_deduplicate_alert(self, alert: Alert) -> bool:
        """Check if alert should be deduplicated."""
        # Create key for deduplication
        dedup_key = f"{alert.event_type.value}_{alert.source}_{alert.title}"
        
        current_time = datetime.now()
        
        # Check if similar alert was recently created
        if dedup_key in self.recent_alerts:
            last_alert_time = self.recent_alerts[dedup_key]
            if (current_time - last_alert_time).total_seconds() < self.alert_deduplication_window:
                return True
        
        # Update recent alerts
        self.recent_alerts[dedup_key] = current_time
        
        return False
    
    def _evaluate_alert_rules(self, alert: Alert) -> bool:
        """Evaluate alert against registered rules."""
        # For now, always pass - rules can be implemented as needed
        return True
    
    def _send_notifications(self, alert: Alert):
        """Send alert through all configured channels."""
        for channel_name, channel_func in self.notification_channels.items():
            try:
                channel_func(alert)
            except Exception as e:
                self.logger.error(f"Failed to send alert through {channel_name}: {e}")
    
    def _send_email_alert(self, alert: Alert):
        """Send alert via email."""
        email_config = self.email_config
        
        if not email_config.get('enabled', False) or not email_config.get('recipients'):
            return
        
        try:
            # Create email
            msg = MIMEMultipart()
            msg['From'] = email_config['username']
            msg['To'] = ", ".join(email_config['recipients'])
            msg['Subject'] = f"[{alert.severity.value.upper()}] {alert.title}"
            
            # Email body
            body = f"""
System Alert Notification

Severity: {alert.severity.value.upper()}
Event Type: {alert.event_type.value}
Source: {alert.source}
Timestamp: {alert.timestamp.isoformat()}

Message:
{alert.message}

Alert ID: {alert.alert_id}

This is an automated notification from the FinSight monitoring system.
            """
            
            msg.attach(MIMEText(body, 'plain'))
            
            # Send email
            server = smtplib.SMTP(email_config['smtp_server'], email_config['smtp_port'])
            if email_config.get('use_tls', True):
                server.starttls()
            
            server.login(email_config['username'], email_config['password'])
            server.send_message(msg)
            server.quit()
            
            self.logger.info(f"Email alert sent for {alert.alert_id}")
            
        except Exception as e:
            self.logger.error(f"Failed to send email alert: {e}")
    
    def _send_slack_alert(self, alert: Alert):
        """Send alert via Slack."""
        slack_config = self.slack_config
        
        if not slack_config.get('enabled', False) or not slack_config.get('webhook_url'):
            return
        
        try:
            import requests
            
            # Color based on severity
            color_map = {
                AlertSeverity.INFO: "good",
                AlertSeverity.WARNING: "warning",
                AlertSeverity.ERROR: "danger",
                AlertSeverity.CRITICAL: "danger"
            }
            
            payload = {
                "channel": slack_config.get('channel', '#alerts'),
                "username": slack_config.get('username', 'System Monitor'),
                "attachments": [
                    {
                        "color": color_map.get(alert.severity, "warning"),
                        "title": alert.title,
                        "text": alert.message,
                        "fields": [
                            {"title": "Severity", "value": alert.severity.value, "short": True},
                            {"title": "Event Type", "value": alert.event_type.value, "short": True},
                            {"title": "Source", "value": alert.source, "short": True}
                        ],
                        "ts": int(alert.timestamp.timestamp())
                    }
                ]
            }
            
            response = requests.post(slack_config['webhook_url'], json=payload)
            response.raise_for_status()
            
            self.logger.info(f"Slack alert sent for {alert.alert_id}")
            
        except Exception as e:
            self.logger.error(f"Failed to send Slack alert: {e}")
    
    def _send_log_alert(self, alert: Alert):
        """Send alert to logging system."""
        log_level_map = {
            AlertSeverity.INFO: logging.INFO,
            AlertSeverity.WARNING: logging.WARNING,
            AlertSeverity.ERROR: logging.ERROR,
            AlertSeverity.CRITICAL: logging.CRITICAL
        }
        
        log_level = log_level_map.get(alert.severity, logging.INFO)
        
        self.logger.log(
            log_level,
            f"ALERT: {alert.title} - {alert.message} (Source: {alert.source}, ID: {alert.alert_id})"
        )


class SystemHealthMonitor:
    """Comprehensive system health monitoring."""
    
    def __init__(self, config: Optional[Dict] = None):
        self.config = config or self._default_config()
        self.logger = logging.getLogger('system_health_monitor')
        
        # Components to monitor
        self.monitored_components: Dict[str, Any] = {}
        self.health_checkers: Dict[str, Callable] = {}
        self.performance_baselines: Dict[str, float] = {}
        
        # Health metrics storage
        self.health_metrics_history: deque = deque(maxlen=self.config.get('metrics_history_size', 1000))
        self.current_health: Optional[SystemHealthMetrics] = None
        
        # Monitoring configuration
        self.monitoring_interval = self.config.get('monitoring_interval', 30)
        self.performance_degradation_threshold = self.config.get('performance_degradation_threshold', 0.2)
        
        # Threading
        self.monitoring_active = False
        self.monitoring_thread: Optional[threading.Thread] = None
        
        # Alert integration
        self.alert_manager: Optional[AlertManager] = None
        
        self._register_default_health_checkers()
    
    def _default_config(self) -> Dict:
        """Default configuration for system health monitor."""
        return {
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
    
    def set_alert_manager(self, alert_manager: AlertManager):
        """Set the alert manager for health monitoring."""
        self.alert_manager = alert_manager
    
    def register_component(self, component_name: str, component_instance: Any,
                          health_checker: Optional[Callable] = None):
        """Register a component for monitoring."""
        self.monitored_components[component_name] = component_instance
        
        if health_checker:
            self.health_checkers[component_name] = health_checker
        
        self.logger.info(f"Registered component for monitoring: {component_name}")
    
    def register_health_checker(self, component_name: str, health_checker: Callable):
        """Register a health checker for a component."""
        self.health_checkers[component_name] = health_checker
    
    def start_monitoring(self):
        """Start continuous system health monitoring."""
        if self.monitoring_active:
            self.logger.warning("System health monitoring is already active")
            return
        
        self.monitoring_active = True
        self.monitoring_thread = threading.Thread(target=self._monitoring_loop, daemon=True)
        self.monitoring_thread.start()
        
        self.logger.info("System health monitoring started")
    
    def stop_monitoring(self):
        """Stop system health monitoring."""
        self.monitoring_active = False
        
        if self.monitoring_thread and self.monitoring_thread.is_alive():
            self.monitoring_thread.join(timeout=5)
        
        self.logger.info("System health monitoring stopped")
    
    def _monitoring_loop(self):
        """Main health monitoring loop."""
        while self.monitoring_active:
            try:
                # Collect health metrics
                health_metrics = self._collect_health_metrics()
                
                # Store metrics
                self.current_health = health_metrics
                self.health_metrics_history.append(health_metrics)
                
                # Check for performance degradation
                self._check_performance_degradation(health_metrics)
                
                # Check for critical health issues
                self._check_critical_issues(health_metrics)
                
                time.sleep(self.monitoring_interval)
                
            except Exception as e:
                self.logger.error(f"Error in health monitoring loop: {e}")
                time.sleep(5)
    
    def _collect_health_metrics(self) -> SystemHealthMetrics:
        """Collect comprehensive system health metrics."""
        timestamp = datetime.now()
        
        # Resource health
        resource_health = self._assess_resource_health()
        
        # Data quality health
        data_quality_health = self._assess_data_quality_health()
        
        # Error rate
        error_rate = self._calculate_error_rate()
        
        # Uptime (simplified calculation)
        uptime_seconds = self._calculate_uptime()
        
        # Component health
        component_health = self._assess_component_health()
        
        # Overall health score
        overall_health_score = self._calculate_overall_health_score(
            resource_health, data_quality_health, error_rate, uptime_seconds, component_health
        )
        
        # Alert counts
        alerts_active = len(self.alert_manager.get_active_alerts()) if self.alert_manager else 0
        alerts_critical = len(self.alert_manager.get_active_alerts(AlertSeverity.CRITICAL)) if self.alert_manager else 0
        
        return SystemHealthMetrics(
            timestamp=timestamp,
            overall_health_score=overall_health_score,
            resource_health=resource_health,
            data_quality_health=data_quality_health,
            error_rate=error_rate,
            uptime_seconds=uptime_seconds,
            component_health=component_health,
            alerts_active=alerts_active,
            alerts_critical=alerts_critical
        )
    
    def _assess_resource_health(self) -> Dict[ResourceType, float]:
        """Assess health of system resources."""
        resource_health = {}
        
        try:
            import psutil
            
            # Memory health
            memory = psutil.virtual_memory()
            memory_health = 1.0 - (memory.percent / 100)
            resource_health[ResourceType.MEMORY] = memory_health
            
            # CPU health
            cpu_percent = psutil.cpu_percent(interval=1)
            cpu_health = 1.0 - (cpu_percent / 100)
            resource_health[ResourceType.CPU] = cpu_health
            
            # Disk health
            disk = psutil.disk_usage('/')
            disk_percent = (disk.used / disk.total) * 100
            disk_health = 1.0 - (disk_percent / 100)
            resource_health[ResourceType.DISK] = disk_health
            
        except Exception as e:
            self.logger.warning(f"Failed to assess resource health: {e}")
            # Default to medium health
            for resource_type in [ResourceType.MEMORY, ResourceType.CPU, ResourceType.DISK]:
                resource_health[resource_type] = 0.5
        
        return resource_health
    
    def _assess_data_quality_health(self) -> float:
        """Assess data quality health from registered quality metrics."""
        if not hasattr(self, '_quality_metrics'):
            self._quality_metrics = {'total_checks': 0, 'failed_checks': 0, 'last_score': 0.8}
        if self._quality_metrics['total_checks'] == 0:
            return 0.8
        return max(0.0, min(1.0, 1.0 - self._quality_metrics['failed_checks'] / max(self._quality_metrics['total_checks'], 1)))
    
    def _calculate_error_rate(self) -> float:
        """Calculate system error rate from registered error log."""
        if not hasattr(self, '_error_counts'):
            self._error_counts = {'total': 0, 'errors': 0}
        if self._error_counts['total'] == 0:
            return 0.0
        return round(self._error_counts['errors'] / max(self._error_counts['total'], 1), 4)
    
    def _calculate_uptime(self) -> float:
        """Calculate system uptime from stored start time."""
        if not hasattr(self, '_start_time'):
            self._start_time = datetime.datetime.now()
        delta = datetime.datetime.now() - self._start_time
        return int(delta.total_seconds())
    
    def _assess_component_health(self) -> Dict[str, float]:
        """Assess health of registered components."""
        component_health = {}
        
        for component_name, checker in self.health_checkers.items():
            try:
                # Call health checker (should return 0-1 score)
                health_score = checker()
                component_health[component_name] = health_score
            except Exception as e:
                self.logger.warning(f"Health check failed for {component_name}: {e}")
                component_health[component_name] = 0.0
        
        return component_health
    
    def _calculate_overall_health_score(self, resource_health: Dict[ResourceType, float],
                                      data_quality_health: float, error_rate: float,
                                      uptime_seconds: float, component_health: Dict[str, float]) -> float:
        """Calculate overall system health score."""
        weights = self.config.get('health_score_weights', {})
        
        # Resource health score (average of all resources)
        resource_score = sum(resource_health.values()) / len(resource_health) if resource_health else 0.5
        
        # Component health score (weighted average)
        component_weights = self.config.get('component_weights', {})
        component_score = 0
        total_weight = 0
        
        for component_name, health_score in component_health.items():
            weight = component_weights.get(component_name, 0.1)
            component_score += health_score * weight
            total_weight += weight
        
        if total_weight > 0:
            component_score /= total_weight
        else:
            component_score = 0.5
        
        # Uptime score (normalized, assuming 24 hours as full score)
        uptime_score = min(uptime_seconds / 86400, 1.0)  # 24 hours = 100%
        
        # Error rate score (1 - error_rate, normalized)
        error_score = max(0, 1.0 - error_rate)
        
        # Calculate weighted overall score
        overall_score = (
            resource_score * weights.get('resources', 0.3) +
            data_quality_health * weights.get('data_quality', 0.3) +
            error_score * weights.get('error_rate', 0.2) +
            uptime_score * weights.get('uptime', 0.1) +
            component_score * weights.get('components', 0.1)
        )
        
        return max(0, min(1, overall_score))  # Ensure 0-1 range
    
    def _check_performance_degradation(self, health_metrics: SystemHealthMetrics):
        """Check for performance degradation."""
        if len(self.health_metrics_history) < 2:
            return
        
        previous_metrics = self.health_metrics_history[-2]
        
        # Check overall health score degradation
        health_drop = previous_metrics.overall_health_score - health_metrics.overall_health_score
        
        if health_drop > self.performance_degradation_threshold:
            # Create performance degradation alert
            if self.alert_manager:
                self.alert_manager.create_alert(
                    severity=AlertSeverity.WARNING,
                    event_type=MonitoringEventType.PERFORMANCE_DEGRADATION,
                    title="Performance Degradation Detected",
                    message=f"Overall health score dropped by {health_drop:.2f} points "
                           f"(from {previous_metrics.overall_health_score:.2f} to "
                           f"{health_metrics.overall_health_score:.2f})",
                    source="system_health_monitor",
                    metadata={
                        'health_drop': health_drop,
                        'previous_score': previous_metrics.overall_health_score,
                        'current_score': health_metrics.overall_health_score
                    }
                )
    
    def _check_critical_issues(self, health_metrics: SystemHealthMetrics):
        """Check for critical health issues."""
        # Check for low overall health
        if health_metrics.overall_health_score < 0.3:
            if self.alert_manager:
                self.alert_manager.create_alert(
                    severity=AlertSeverity.CRITICAL,
                    event_type=MonitoringEventType.PERFORMANCE_DEGRADATION,
                    title="Critical System Health",
                    message=f"Overall system health is critically low: {health_metrics.overall_health_score:.2f}",
                    source="system_health_monitor",
                    metadata={'health_score': health_metrics.overall_health_score}
                )
        
        # Check for critical resource usage
        for resource_type, health_score in health_metrics.resource_health.items():
            if health_score < 0.1:  # Less than 10% available
                if self.alert_manager:
                    self.alert_manager.create_alert(
                        severity=AlertSeverity.CRITICAL,
                        event_type=MonitoringEventType.RESOURCE_THRESHOLD,
                        title=f"Critical {resource_type.value} Usage",
                        message=f"{resource_type.value} usage is critically high. Available: {health_score:.1%}",
                        source="resource_monitor",
                        metadata={
                            'resource_type': resource_type.value,
                            'available_percent': health_score * 100
                        }
                    )
    
    def _register_default_health_checkers(self):
        """Register default health checkers."""
        # Default health checkers would be registered by components
        pass
    
    def get_current_health(self) -> Optional[SystemHealthMetrics]:
        """Get current system health metrics."""
        return self.current_health
    
    def get_health_history(self, duration_minutes: int = 60) -> List[SystemHealthMetrics]:
        """Get health metrics history for specified duration."""
        cutoff_time = datetime.now() - timedelta(minutes=duration_minutes)
        
        return [
            metrics for metrics in self.health_metrics_history
            if metrics.timestamp >= cutoff_time
        ]
    
    def get_health_summary(self) -> Dict[str, Any]:
        """Get comprehensive health summary."""
        current_health = self.get_current_health()
        
        if not current_health:
            return {
                'status': 'unknown',
                'message': 'No health data available'
            }
        
        # Determine overall status
        if current_health.overall_health_score >= 0.8:
            status = 'healthy'
        elif current_health.overall_health_score >= 0.6:
            status = 'fair'
        elif current_health.overall_health_score >= 0.4:
            status = 'poor'
        else:
            status = 'critical'
        
        return {
            'status': status,
            'overall_health_score': current_health.overall_health_score,
            'resource_health': {rt.value: score for rt, score in current_health.resource_health.items()},
            'data_quality_health': current_health.data_quality_health,
            'error_rate': current_health.error_rate,
            'uptime_hours': current_health.uptime_seconds / 3600,
            'component_health': current_health.component_health,
            'alerts_active': current_health.alerts_active,
            'alerts_critical': current_health.alerts_critical,
            'timestamp': current_health.timestamp.isoformat()
        }


# Factory functions
def create_alert_manager(config: Optional[Dict] = None) -> AlertManager:
    """Create a configured alert manager."""
    return AlertManager(config)


def create_system_health_monitor(config: Optional[Dict] = None) -> SystemHealthMonitor:
    """Create a configured system health monitor."""
    return SystemHealthMonitor(config)