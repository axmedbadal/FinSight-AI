# FinSight AI - Comprehensive Real-Time Monitoring System

## Overview

The FinSight AI Real-Time Monitoring System provides comprehensive monitoring and alerting for all components of your AI trading platform. It includes real-time data monitoring, model performance tracking, risk management oversight, signal analysis, system health monitoring, and alert management with web dashboard and mobile app support.

## Features

### 🔍 Real-Time Data Monitoring
- **Market Data Tracking**: Continuous monitoring of market data availability and quality
- **News Sentiment Analysis**: Real-time news monitoring with sentiment scoring
- **Price Movement Alerts**: Automatic alerts for significant price movements
- **Data Quality Metrics**: Track data completeness, freshness, and accuracy

### 🧠 Model Performance Monitoring
- **Real-time Prediction Tracking**: Monitor ML model predictions in real-time
- **Accuracy Monitoring**: Track model accuracy and performance metrics
- **Drift Detection**: Automatic detection of model drift and performance degradation
- **Training Performance**: Monitor training metrics and model updates

### ⚠️ Risk Monitoring
- **Live Portfolio Risk Tracking**: Real-time portfolio risk assessment
- **VaR Calculations**: Value-at-Risk calculations (1-day and 5-day)
- **Position Exposure Monitoring**: Track individual position weights and concentration risk
- **Risk Threshold Alerts**: Configurable risk thresholds with automatic alerts

### 📊 Signal Monitoring
- **Live Signal Generation Tracking**: Monitor signal generation rate and distribution
- **Signal Accuracy Monitoring**: Track signal performance and accuracy
- **Signal Performance Alerts**: Alerts for signal quality issues
- **Distribution Analysis**: Analyze signal type distribution and trends

### 💻 System Health Monitoring
- **Agent Status Monitoring**: Track all system agents and components
- **Resource Usage Tracking**: CPU, memory, disk, and network monitoring
- **Database Connection Health**: Monitor database connectivity and performance
- **API Endpoint Monitoring**: Track API response times and error rates

### 🚨 Alert System
- **Configurable Alert Thresholds**: Customize alert sensitivity for different metrics
- **Multiple Notification Channels**: Email, SMS, webhook, and in-app notifications
- **Alert Escalation Procedures**: Automatic escalation based on severity and time
- **Alert Acknowledgment System**: Track alert acknowledgments and resolutions

### 📱 Dashboard Integration
- **Real-time Dashboard Updates**: Live web dashboard with real-time data
- **Interactive Charts**: Visualize trends, performance, and system metrics
- **Mobile App Integration**: Native mobile app for iOS and Android
- **API Endpoints**: RESTful API for external integrations

### 💾 Data Persistence
- **Monitoring Data Storage**: SQLite database for all monitoring data
- **Historical Tracking**: Long-term storage and analysis of trends
- **Performance Benchmarking**: Compare current performance against historical data

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    FinSight AI Monitoring System               │
├─────────────────────────────────────────────────────────────────┤
│  Web Dashboard (Port 5000)                                     │
│  ├── Real-time Charts & Metrics                                │
│  ├── Alert Management Interface                                │
│  ├── System Status Overview                                    │
│  └── Configuration Management                                  │
├─────────────────────────────────────────────────────────────────┤
│  REST API Endpoints                                            │
│  ├── /api/monitoring/summary                                   │
│  ├── /api/monitoring/metrics                                   │
│  ├── /api/monitoring/alerts                                    │
│  ├── /api/monitoring/system/health                             │
│  └── /api/monitoring/performance                               │
├─────────────────────────────────────────────────────────────────┤
│  WebSocket Real-time Updates                                   │
│  ├── Live Metric Streaming                                     │
│  ├── Alert Broadcasting                                        │
│  └── System Status Updates                                     │
├─────────────────────────────────────────────────────────────────┤
│  Monitoring Components                                         │
│  ├── SystemHealthMonitor (15s)                                 │
│  ├── DataQualityMonitor (60s)                                  │
│  ├── ModelPerformanceMonitor (300s)                            │
│  ├── RiskMonitor (120s)                                        │
│  └── SignalMonitor (30s)                                       │
├─────────────────────────────────────────────────────────────────┤
│  Component Integrations                                        │
│  ├── Data Collector Integration                                │
│  ├── ML Trainer Integration                                    │
│  ├── Risk Manager Integration                                  │
│  ├── Signal Generator Integration                              │
│  └── News Analyzer Integration                                 │
├─────────────────────────────────────────────────────────────────┤
│  Database Layer                                                │
│  ├── Metrics Storage                                           │
│  ├── Alert Storage                                             │
│  ├── System Health Records                                     │
│  ├── Model Performance History                                 │
│  ├── Risk Metrics Archive                                      │
│  └── Signal Performance Data                                   │
└─────────────────────────────────────────────────────────────────┘
```

## Installation & Setup

### Prerequisites
- Python 3.8+
- Node.js 14+ (for mobile app development)
- Required Python packages (see requirements.txt)

### Quick Start

1. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **Start the Monitoring System**:
   ```bash
   cd /workspace
   python monitoring_system/start_monitoring.py
   ```

3. **Access the Dashboard**:
   - Web Dashboard: http://localhost:5000/dashboard
   - API Documentation: http://localhost:5000
   - Mobile App: See mobile_app directory

### Configuration

The system uses a JSON configuration file (`monitoring_system/config.json`):

```json
{
  "monitoring": {
    "enabled": true,
    "api_port": 5000,
    "dashboard_port": 5000,
    "refresh_interval": 30
  },
  "alerts": {
    "email_enabled": false,
    "webhook_enabled": false,
    "escalation_levels": {
      "warning": 1,
      "critical": 3
    }
  },
  "components": {
    "data_collector": {"enabled": true, "interval": 60},
    "ml_trainer": {"enabled": true, "interval": 300},
    "risk_manager": {"enabled": true, "interval": 120},
    "signal_generator": {"enabled": true, "interval": 30},
    "news_analyzer": {"enabled": true, "interval": 300}
  }
}
```

## API Endpoints

### Monitoring Summary
```
GET /api/monitoring/summary
```
Returns overall system monitoring summary including metrics counts and active alerts.

### Metrics
```
GET /api/monitoring/metrics?type=system&hours=1&limit=100
```
Returns metrics with optional filtering by type, time range, and limit.

### Alerts
```
GET /api/monitoring/alerts?severity=warning&resolved=false&limit=50
```
Returns alerts with filtering by severity, resolution status, and limit.

### System Health
```
GET /api/monitoring/system/health
```
Returns detailed system health information including CPU, memory, and component status.

### Performance Metrics
```
GET /api/monitoring/performance?hours=24
```
Returns model performance metrics and historical data.

### Risk Metrics
```
GET /api/monitoring/risk?hours=24
```
Returns portfolio risk metrics including VaR and position data.

### Alert Management
```
POST /api/monitoring/alerts/{alert_id}/acknowledge
POST /api/monitoring/alerts/{alert_id}/resolve
```
Acknowledge or resolve specific alerts.

## WebSocket Events

The system provides real-time updates via WebSocket:

- `metric`: New monitoring metrics
- `alert`: New alerts
- `system_status`: System health updates

## Mobile App

The system includes a React Native mobile app for iOS and Android:

### Features
- Real-time dashboard with live metrics
- Alert notifications and management
- Interactive charts and analytics
- System status monitoring
- Settings and configuration

### Setup
```bash
cd monitoring_system/mobile_app
npm install
npm run android  # or npm run ios
```

## Alert Configuration

### Severity Levels
- **Normal**: Informational messages
- **Warning**: Attention required
- **Critical**: Immediate action required

### Alert Categories
- `system`: System health and performance
- `data`: Data quality and availability
- `performance`: Model and algorithm performance
- `risk`: Portfolio and trading risk
- `signals`: Signal generation and accuracy

### Notification Channels
- **Email**: SMTP-based email notifications
- **Webhook**: HTTP POST to configured endpoints
- **SMS**: SMS notifications via third-party service
- **Push**: Mobile app push notifications

## Component Integration

### Data Collector Integration
- Monitors data availability and quality
- Tracks data processing pipeline status
- Alerts on data anomalies and missing information

### ML Trainer Integration
- Monitors model training performance
- Tracks model accuracy and drift
- Alerts on model degradation

### Risk Manager Integration
- Monitors portfolio risk metrics
- Tracks position exposure and concentration
- Alerts on risk threshold violations

### Signal Generator Integration
- Monitors signal generation rate and accuracy
- Tracks signal performance and distribution
- Alerts on signal quality issues

### News Analyzer Integration
- Monitors news processing pipeline
- Tracks sentiment analysis quality
- Alerts on extreme sentiment events

## Database Schema

### Metrics Table
```sql
CREATE TABLE metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    value TEXT NOT NULL,
    timestamp DATETIME NOT NULL,
    metric_type TEXT NOT NULL,
    severity TEXT DEFAULT 'normal',
    metadata TEXT
);
```

### Alerts Table
```sql
CREATE TABLE alerts (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    severity TEXT NOT NULL,
    category TEXT NOT NULL,
    timestamp DATETIME NOT NULL,
    acknowledged BOOLEAN DEFAULT FALSE,
    acknowledged_by TEXT,
    acknowledged_at DATETIME,
    escalation_level INTEGER DEFAULT 0,
    resolved BOOLEAN DEFAULT FALSE,
    metadata TEXT
);
```

### System Health Table
```sql
CREATE TABLE system_health (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    component TEXT NOT NULL,
    status TEXT NOT NULL,
    timestamp DATETIME NOT NULL,
    response_time REAL,
    error_count INTEGER DEFAULT 0,
    metadata TEXT
);
```

## Troubleshooting

### Common Issues

1. **API Server Not Starting**
   - Check if port 5000 is available
   - Verify all dependencies are installed
   - Check logs for error messages

2. **Database Connection Errors**
   - Ensure write permissions to data directory
   - Check SQLite installation
   - Verify database file permissions

3. **Mobile App Connection Issues**
   - Verify API server is running
   - Check network connectivity
   - Ensure correct API endpoint configuration

4. **Alert Notifications Not Working**
   - Check notification service configuration
   - Verify email/SMS service credentials
   - Test webhook endpoints

### Logging

The system provides comprehensive logging:
- Console output for real-time monitoring
- File logging at `/workspace/logs/monitoring_system.log`
- Different log levels (DEBUG, INFO, WARNING, ERROR)

## Performance Optimization

### Recommended Settings
- **Monitoring Intervals**: Adjust based on system load
  - System health: 15-30 seconds
  - Data quality: 60-120 seconds
  - Model performance: 300-600 seconds
  - Risk monitoring: 60-120 seconds
  - Signal monitoring: 30-60 seconds

### Database Optimization
- Regular cleanup of old data
- Index optimization for query performance
- Backup and archival procedures

## Security Considerations

- API authentication for sensitive endpoints
- Secure WebSocket connections
- Input validation and sanitization
- Access control for dashboard and mobile app
- Secure storage of credentials and API keys

## Support & Maintenance

### Regular Tasks
- Monitor disk space usage
- Review and tune alert thresholds
- Update monitoring configurations
- Backup monitoring database
- Review system performance metrics

### Health Checks
- Monitor API response times
- Check WebSocket connectivity
- Verify alert delivery
- Review component integration status

## Contributing

To extend the monitoring system:

1. **Add New Monitoring Components**:
   ```python
   class CustomMonitor(RealTimeMonitor):
       async def monitor(self):
           # Implementation here
           pass
   ```

2. **Create New Alert Types**:
   ```python
   await self.alert_manager.create_alert(
       title="Custom Alert",
       description="Custom alert description",
       severity="warning",
       category="custom"
   )
   ```

3. **Extend API Endpoints**:
   Add new routes in `monitoring_api.py`

## License

This monitoring system is part of the FinSight AI trading platform and follows the same license terms.

---

**FinSight AI - Real-Time Monitoring System**
*Comprehensive monitoring and alerting for AI-powered trading systems*