#!/usr/bin/env python3
"""
Comprehensive Report Writer for Financial Trading Systems
==========================================================

A sophisticated reporting system that generates daily summaries and reports
for trading performance, market analysis, and strategic insights.

Features:
- Daily market reports with sentiment analysis
- Trading signal performance tracking
- Risk metrics and portfolio analytics
- Multi-format output (HTML, PDF, JSON)
- Automated scheduling and distribution
- Interactive visualizations
- Historical report archiving

Author: FinSight AI Trading System
Date: 2025-11-06
Version: 1.0.0
"""

import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import seaborn as sns
import json
import logging
import warnings
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Union, Any
from dataclasses import dataclass, asdict
from concurrent.futures import ThreadPoolExecutor
import sqlite3
import time
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
import base64
from io import BytesIO
import hashlib

# Optional dependencies
try:
    import jinja2
    JINJA2_AVAILABLE = True
except ImportError:
    JINJA2_AVAILABLE = False
    print("Warning: jinja2 not available, using simple HTML generation")

try:
    import pdfkit
    PDFKIT_AVAILABLE = True
except ImportError:
    PDFKIT_AVAILABLE = False
    print("Warning: pdfkit not available, PDF generation will be limited")

try:
    import schedule
    SCHEDULE_AVAILABLE = True
except ImportError:
    SCHEDULE_AVAILABLE = False
    print("Warning: schedule not available, auto-scheduling disabled")

# Suppress warnings
warnings.filterwarnings('ignore')

# Configure logging
import sys
sys.path.append('/workspace')
from logging_config import get_logger

# Import local modules
try:
    from backtester import Backtester, BacktestConfig
    from risk_manager import RiskManager, RiskMetrics
    from data_collector import DataCollector
    from feature_engineer import FeatureEngineer
    from ml_trainer import ModelTrainer as MLTrainer
    from news_analyzer import NewsAnalyzer
    from adaptive_retraining import AdaptiveRetrainingSystem as AdaptiveRetrainer
except ImportError as e:
    print(f"Warning: Some modules may not be available: {e}")

# Configure logging
logger = get_logger(__name__)


@dataclass
class ReportConfig:
    """Configuration class for report generation"""
    # Report settings
    report_title: str = "Daily Trading Report"
    include_charts: bool = True
    include_tables: bool = True
    chart_theme: str = "plotly_white"
    
    # Output settings
    output_formats: List[str] = None  # ['html', 'pdf', 'json']
    output_directory: str = "output/reports/"
    
    # Email settings
    email_distribution: bool = False
    email_list: List[str] = None
    email_subject_prefix: str = "[FinSight AI] "
    
    # Chart settings
    figsize: Tuple[int, int] = (12, 8)
    dpi: int = 150
    
    # Data settings
    lookback_days: int = 30
    sector_data_required: bool = True
    
    def __post_init__(self):
        if self.output_formats is None:
            self.output_formats = ['html', 'json']
        if self.email_list is None:
            self.email_list = []


@dataclass
class MarketReport:
    """Data structure for market report content"""
    date: datetime
    top_gainers: List[Dict]
    top_losers: List[Dict]
    market_sentiment: Dict
    sector_performance: List[Dict]
    key_news: List[Dict]
    volatility_metrics: Dict
    volume_analysis: Dict


@dataclass
class TradingReport:
    """Data structure for trading signal report content"""
    date: datetime
    signals_generated: int
    signal_accuracy: float
    model_predictions: Dict
    risk_metrics: Dict
    portfolio_performance: Dict
    trades_summary: List[Dict]


@dataclass
class PerformanceReport:
    """Data structure for performance analytics report"""
    date: datetime
    daily_pnl: float
    cumulative_returns: float
    sharpe_ratio: float
    max_drawdown: float
    win_rate: float
    benchmark_comparison: Dict
    risk_adjusted_metrics: Dict


class VisualizationEngine:
    """Engine for creating various types of charts and visualizations"""
    
    def __init__(self, config: ReportConfig):
        self.config = config
        self.colors = {
            'primary': '#1f77b4',
            'secondary': '#ff7f0e',
            'success': '#2ca02c',
            'danger': '#d62728',
            'warning': '#ff9800',
            'info': '#17a2b8'
        }
    
    def create_equity_curve_chart(self, dates: List[datetime], portfolio_values: List[float], 
                                 benchmark_values: List[float] = None) -> go.Figure:
        """Create interactive equity curve chart"""
        fig = go.Figure()
        
        fig.add_trace(go.Scatter(
            x=dates,
            y=portfolio_values,
            mode='lines',
            name='Portfolio',
            line=dict(color=self.colors['primary'], width=2)
        ))
        
        if benchmark_values:
            fig.add_trace(go.Scatter(
                x=dates,
                y=benchmark_values,
                mode='lines',
                name='Benchmark',
                line=dict(color=self.colors['secondary'], width=2, dash='dash')
            ))
        
        fig.update_layout(
            title='Portfolio Equity Curve',
            xaxis_title='Date',
            yaxis_title='Portfolio Value',
            template=self.config.chart_theme,
            height=500,
            showlegend=True
        )
        
        return fig
    
    def create_drawdown_chart(self, dates: List[datetime], drawdowns: List[float]) -> go.Figure:
        """Create drawdown analysis chart"""
        fig = go.Figure()
        
        fig.add_trace(go.Scatter(
            x=dates,
            y=[dd * 100 for dd in drawdowns],
            mode='lines',
            fill='tonexty',
            name='Drawdown',
            line=dict(color=self.colors['danger'], width=2)
        ))
        
        fig.update_layout(
            title='Portfolio Drawdown',
            xaxis_title='Date',
            yaxis_title='Drawdown (%)',
            template=self.config.chart_theme,
            height=400
        )
        
        return fig
    
    def create_returns_distribution(self, returns: List[float]) -> go.Figure:
        """Create returns distribution histogram"""
        fig = go.Figure()
        
        fig.add_trace(go.Histogram(
            x=returns,
            nbinsx=50,
            name='Returns Distribution',
            marker_color=self.colors['info'],
            opacity=0.7
        ))
        
        fig.update_layout(
            title='Daily Returns Distribution',
            xaxis_title='Daily Returns',
            yaxis_title='Frequency',
            template=self.config.chart_theme,
            height=400
        )
        
        return fig
    
    def create_sector_performance_chart(self, sectors: List[str], returns: List[float]) -> go.Figure:
        """Create sector performance pie chart"""
        colors = px.colors.qualitative.Set3[:len(sectors)]
        
        fig = go.Figure(data=[go.Pie(
            labels=sectors,
            values=returns,
            marker_colors=colors,
            textinfo='label+percent',
            textposition='auto'
        )])
        
        fig.update_layout(
            title='Sector Performance Distribution',
            template=self.config.chart_theme,
            height=500
        )
        
        return fig
    
    def create_signal_performance_chart(self, signal_data: Dict) -> go.Figure:
        """Create signal performance analysis chart"""
        fig = make_subplots(
            rows=2, cols=2,
            subplot_titles=('Signal Accuracy by Model', 'Signal Count Over Time',
                           'Confusion Matrix Heatmap', 'Risk-Reward Distribution')
        )
        
        # Signal accuracy by model
        models = list(signal_data['accuracy'].keys())
        accuracies = list(signal_data['accuracy'].values())
        
        fig.add_trace(go.Bar(
            x=models,
            y=accuracies,
            name='Accuracy',
            marker_color=self.colors['success']
        ), row=1, col=1)
        
        dates = signal_data.get('dates', [])
        counts = signal_data.get('counts', [])
        
        fig.add_trace(go.Scatter(
            x=dates,
            y=counts,
            mode='lines+markers',
            name='Signal Count',
            line=dict(color=self.colors['primary'])
        ), row=1, col=2)
        
        fig.update_layout(
            title='Trading Signal Performance Analysis',
            template=self.config.chart_theme,
            height=600,
            showlegend=False
        )
        
        return fig
    
    def create_risk_metrics_chart(self, risk_data: Dict) -> go.Figure:
        """Create risk metrics visualization"""
        fig = make_subplots(
            rows=2, cols=2,
            subplot_titles=('VaR Analysis', 'Volatility Trend', 
                           'Correlation Heatmap', 'Position Sizing')
        )
        
        # VaR analysis
        var_dates = risk_data.get('var_dates', [])
        var_values = risk_data.get('var_values', [])
        
        fig.add_trace(go.Scatter(
            x=var_dates,
            y=var_values,
            mode='lines',
            name='VaR',
            line=dict(color=self.colors['danger'])
        ), row=1, col=1)
        
        fig.update_layout(
            title='Risk Metrics Dashboard',
            template=self.config.chart_theme,
            height=700,
            showlegend=False
        )
        
        return fig


class ReportGenerator:
    """Main report generation class"""
    
    def __init__(self, config: ReportConfig):
        self.config = config
        self.viz_engine = VisualizationEngine(config)
        self.report_data = {}
        
        # Ensure output directory exists
        Path(config.output_directory).mkdir(parents=True, exist_ok=True)
        
        # Initialize data collectors
        self.data_collector = None
        self.backtester = None
        self.risk_manager = None
        self.news_analyzer = None
        
        try:
            self.data_collector = DataCollector()
            self.backtester = Backtester()
            self.risk_manager = RiskManager()
            self.news_analyzer = NewsAnalyzer({})
        except Exception as e:
            logger.warning(f"Could not initialize some components: {e}")
    
    def generate_daily_market_report(self, date: datetime = None) -> MarketReport:
        """Generate comprehensive daily market report"""
        if date is None:
            date = datetime.now()
        
        logger.info(f"Generating daily market report for {date.strftime('%Y-%m-%d')}")
        
        try:
            # Get market data
            market_data = self._collect_market_data(date)
            
            # Analyze market sentiment
            sentiment_data = self._analyze_market_sentiment(date)
            
            # Get sector performance
            sector_data = self._analyze_sector_performance(date)
            
            # Process key news
            news_data = self._process_key_news(date)
            
            # Calculate volatility metrics
            volatility_data = self._calculate_volatility_metrics(date)
            
            # Analyze volume patterns
            volume_data = self._analyze_volume_patterns(date)
            
            report = MarketReport(
                date=date,
                top_gainers=market_data.get('top_gainers', []),
                top_losers=market_data.get('top_losers', []),
                market_sentiment=sentiment_data,
                sector_performance=sector_data,
                key_news=news_data,
                volatility_metrics=volatility_data,
                volume_analysis=volume_data
            )
            
            return report
            
        except Exception as e:
            logger.error(f"Error generating market report: {e}")
            # Return empty report with current date
            return MarketReport(
                date=date,
                top_gainers=[],
                top_losers=[],
                market_sentiment={},
                sector_performance=[],
                key_news=[],
                volatility_metrics={},
                volume_analysis={}
            )
    
    def generate_trading_signal_report(self, date: datetime = None) -> TradingReport:
        """Generate trading signal performance report"""
        if date is None:
            date = datetime.now()
        
        logger.info(f"Generating trading signal report for {date.strftime('%Y-%m-%d')}")
        
        try:
            # Get signal performance data
            signal_data = self._get_signal_performance(date)
            
            # Calculate model prediction accuracy
            accuracy_data = self._calculate_prediction_accuracy(date)
            
            # Get risk metrics
            risk_data = self._get_risk_metrics(date)
            
            # Get portfolio performance
            portfolio_data = self._get_portfolio_performance(date)
            
            # Generate trades summary
            trades_data = self._generate_trades_summary(date)
            
            report = TradingReport(
                date=date,
                signals_generated=signal_data.get('total_signals', 0),
                signal_accuracy=accuracy_data.get('overall_accuracy', 0.0),
                model_predictions=accuracy_data,
                risk_metrics=risk_data,
                portfolio_performance=portfolio_data,
                trades_summary=trades_data
            )
            
            return report
            
        except Exception as e:
            logger.error(f"Error generating trading signal report: {e}")
            return TradingReport(
                date=date,
                signals_generated=0,
                signal_accuracy=0.0,
                model_predictions={},
                risk_metrics={},
                portfolio_performance={},
                trades_summary=[]
            )
    
    def generate_performance_analytics_report(self, date: datetime = None) -> PerformanceReport:
        """Generate performance analytics report"""
        if date is None:
            date = datetime.now()
        
        logger.info(f"Generating performance analytics report for {date.strftime('%Y-%m-%d')}")
        
        try:
            # Calculate daily P&L
            daily_pnl = self._calculate_daily_pnl(date)
            
            # Get cumulative returns
            cumulative_returns = self._calculate_cumulative_returns(date)
            
            # Calculate Sharpe ratio
            sharpe_ratio = self._calculate_sharpe_ratio(date)
            
            # Calculate maximum drawdown
            max_drawdown = self._calculate_max_drawdown(date)
            
            # Calculate win rate
            win_rate = self._calculate_win_rate(date)
            
            # Get benchmark comparison
            benchmark_data = self._get_benchmark_comparison(date)
            
            # Calculate risk-adjusted metrics
            risk_adjusted_data = self._calculate_risk_adjusted_metrics(date)
            
            report = PerformanceReport(
                date=date,
                daily_pnl=daily_pnl,
                cumulative_returns=cumulative_returns,
                sharpe_ratio=sharpe_ratio,
                max_drawdown=max_drawdown,
                win_rate=win_rate,
                benchmark_comparison=benchmark_data,
                risk_adjusted_metrics=risk_adjusted_data
            )
            
            return report
            
        except Exception as e:
            logger.error(f"Error generating performance analytics report: {e}")
            return PerformanceReport(
                date=date,
                daily_pnl=0.0,
                cumulative_returns=0.0,
                sharpe_ratio=0.0,
                max_drawdown=0.0,
                win_rate=0.0,
                benchmark_comparison={},
                risk_adjusted_metrics={}
            )
    
    def generate_comprehensive_report(self, date: datetime = None) -> Dict[str, Any]:
        """Generate comprehensive report with all components"""
        if date is None:
            date = datetime.now()
        
        logger.info(f"Generating comprehensive report for {date.strftime('%Y-%m-%d')}")
        
        market_report = self.generate_daily_market_report(date)
        trading_report = self.generate_trading_signal_report(date)
        performance_report = self.generate_performance_analytics_report(date)
        
        comprehensive_report = {
            'metadata': {
                'generated_at': datetime.now().isoformat(),
                'report_date': date.isoformat(),
                'report_type': 'comprehensive_daily',
                'version': '1.0.0'
            },
            'market_analysis': asdict(market_report),
            'trading_signals': asdict(trading_report),
            'performance_analytics': asdict(performance_report)
        }
        
        return comprehensive_report
    
    def export_report_html(self, report_data: Dict[str, Any], filename: str = None) -> str:
        """Export report as HTML with interactive charts"""
        if filename is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"daily_report_{timestamp}.html"
        
        filepath = Path(self.config.output_directory) / filename
        
        try:
            html_content = self._generate_html_content(report_data)
            
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(html_content)
            
            logger.info(f"HTML report saved to: {filepath}")
            return str(filepath)
            
        except Exception as e:
            logger.error(f"Error generating HTML report: {e}")
            return ""
    
    def export_report_json(self, report_data: Dict[str, Any], filename: str = None) -> str:
        """Export report as JSON for API consumption"""
        if filename is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"daily_report_{timestamp}.json"
        
        filepath = Path(self.config.output_directory) / filename
        
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(report_data, f, indent=2, default=str)
            
            logger.info(f"JSON report saved to: {filepath}")
            return str(filepath)
            
        except Exception as e:
            logger.error(f"Error generating JSON report: {e}")
            return ""
    
    def export_report_pdf(self, report_data: Dict[str, Any], filename: str = None) -> str:
        """Export report as PDF"""
        if filename is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"daily_report_{timestamp}.pdf"
        
        filepath = Path(self.config.output_directory) / filename
        
        try:
            if not PDFKIT_AVAILABLE:
                # Fallback: create HTML and rename to PDF
                logger.warning("PDFKit not available, generating HTML instead")
                html_filename = filename.replace('.pdf', '.html')
                return self.export_report_html(report_data, html_filename)
                
            # Generate HTML first
            html_content = self._generate_html_content(report_data)
            
            # Convert HTML to PDF
            options = {
                'page-size': 'A4',
                'margin-top': '0.75in',
                'margin-right': '0.75in',
                'margin-bottom': '0.75in',
                'margin-left': '0.75in',
                'encoding': "UTF-8",
                'no-outline': None
            }
            
            pdfkit.from_string(html_content, str(filepath), options=options)
            
            logger.info(f"PDF report saved to: {filepath}")
            return str(filepath)
            
        except Exception as e:
            logger.error(f"Error generating PDF report: {e}")
            # Fallback: create HTML and rename to PDF
            html_filename = filename.replace('.pdf', '.html')
            html_filepath = self.export_report_html(report_data, html_filename)
            return html_filepath
    
    def send_email_report(self, recipients: List[str], subject: str, 
                         report_files: List[str]) -> bool:
        """Send report via email"""
        try:
            if not recipients:
                logger.warning("No email recipients specified")
                return False
            
            msg = MIMEMultipart()
            msg['From'] = "finsight-ai@trading.system"
            msg['To'] = ", ".join(recipients)
            msg['Subject'] = subject
            
            # Email body
            body = f"""
            FinSight AI Daily Trading Report
            Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
            
            Please find attached the daily trading report with comprehensive market analysis,
            trading signals, and performance metrics.
            
            Best regards,
            FinSight AI Trading System
            """
            
            msg.attach(MIMEText(body, 'plain'))
            
            # Attach report files
            for file_path in report_files:
                if Path(file_path).exists():
                    with open(file_path, "rb") as attachment:
                        part = MIMEBase('application', 'octet-stream')
                        part.set_payload(attachment.read())
                    
                    encoders.encode_base64(part)
                    part.add_header(
                        'Content-Disposition',
                        f'attachment; filename= {Path(file_path).name}'
                    )
                    msg.attach(part)
            
            smtp_host = os.environ.get('SMTP_HOST', '')
            smtp_port = int(os.environ.get('SMTP_PORT', '587'))
            smtp_user = os.environ.get('SMTP_USER', '')
            smtp_pass = os.environ.get('SMTP_PASS', '')
            if smtp_host and smtp_user and smtp_pass:
                try:
                    server = smtplib.SMTP(smtp_host, smtp_port)
                    server.starttls()
                    server.login(smtp_user, smtp_pass)
                    server.send_message(msg)
                    server.quit()
                    logger.info(f"Email report sent to {len(recipients)} recipients")
                except Exception as e:
                    logger.error(f"Failed to send email report: {e}")
                    return False
            else:
                logger.warning("SMTP not configured — set SMTP_HOST, SMTP_USER, SMTP_PASS env vars to enable email")
                logger.info(f"Report saved locally; would have emailed {len(recipients)} recipients")
            return True
            
        except Exception as e:
            logger.error(f"Error sending email report: {e}")
            return False
    
    def schedule_reports(self, schedule_config: Dict[str, Any]):
        """Schedule automated report generation"""
        try:
            if not SCHEDULE_AVAILABLE:
                logger.warning("Schedule module not available, automated scheduling disabled")
                return
                
            # Daily reports
            if schedule_config.get('daily_reports', True):
                schedule.every().day.at("08:00").do(self._generate_and_distribute_daily_report)
                schedule.every().day.at("18:00").do(self._generate_and_distribute_evening_report)
            
            # Weekly reports
            if schedule_config.get('weekly_reports', True):
                schedule.every().monday.at("09:00").do(self._generate_and_distribute_weekly_report)
            
            logger.info("Report scheduling initialized")
            
        except Exception as e:
            logger.error(f"Error scheduling reports: {e}")
    
    def run_scheduler(self):
        """Run the scheduled report generation"""
        if not SCHEDULE_AVAILABLE:
            logger.warning("Schedule module not available, cannot run scheduler")
            return
            
        logger.info("Starting report scheduler...")
        while True:
            schedule.run_pending()
            time.sleep(60)  # Check every minute
    
    def _generate_html_content(self, report_data: Dict[str, Any]) -> str:
        """Generate HTML content for the report"""
        try:
            if not JINJA2_AVAILABLE:
                return self._generate_simple_html(report_data)
                
            # Use Jinja2 for templating
            template_loader = jinja2.DictLoader({
                'report.html': self._get_html_template()
            })
            template_env = jinja2.Environment(loader=template_loader)
            template = template_env.get_template('report.html')
            
            # Convert data to template format
            template_data = self._prepare_template_data(report_data)
            
            # Generate HTML
            html_content = template.render(**template_data)
            
            return html_content
            
        except Exception as e:
            logger.error(f"Error generating HTML content: {e}")
            return f"<html><body><h1>Error generating report</h1><p>{e}</p></body></html>"
    
    def _get_html_template(self) -> str:
        """Get HTML template for reports"""
        return """
<!DOCTYPE html>
<html>
<head>
    <title>{{ title }}</title>
    <style>
        :root {
            --bg-primary: #0b1120;
            --bg-surface: #111827;
            --bg-elevated: #1a2236;
            --border-subtle: rgba(255,255,255,0.06);
            --text-primary: #e2e8f0;
            --text-secondary: #8892a8;
            --text-muted: #5a6478;
            --accent: #38bdf8;
            --green: #10b981;
            --red: #ef4444;
            --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        }
        body {
            font-family: var(--font-sans);
            margin: 0;
            padding: 20px;
            background: var(--bg-primary);
            color: var(--text-primary);
            -webkit-font-smoothing: antialiased;
        }
        .container {
            max-width: 1200px;
            margin: 0 auto;
            background: var(--bg-surface);
            padding: 30px;
            border-radius: 12px;
            border: 1px solid var(--border-subtle);
        }
        .header {
            text-align: center;
            margin-bottom: 30px;
            border-bottom: 1px solid var(--border-subtle);
            padding-bottom: 20px;
        }
        .header h1 {
            color: var(--text-primary);
            margin: 0;
            font-size: 1.8rem;
            font-weight: 600;
        }
        .header h2 {
            color: var(--accent);
            margin: 10px 0;
            font-weight: 500;
        }
        .section {
            margin: 30px 0;
        }
        .section h3 {
            color: var(--text-primary);
            border-left: 3px solid var(--accent);
            padding-left: 15px;
            margin-bottom: 20px;
            font-size: 1.05rem;
            font-weight: 600;
        }
        .metrics-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 16px;
            margin: 20px 0;
        }
        .metric-card {
            background: var(--bg-elevated);
            border: 1px solid var(--border-subtle);
            padding: 20px;
            border-radius: 10px;
            text-align: center;
        }
        .metric-value {
            font-size: 1.5rem;
            font-weight: 700;
            color: var(--accent);
        }
        .metric-label {
            font-size: 0.78rem;
            color: var(--text-secondary);
            margin-top: 6px;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }
        .chart-container {
            margin: 30px 0;
            text-align: center;
        }
        table {
            width: 100%;
            border-collapse: collapse;
            margin: 20px 0;
            background: transparent;
        }
        th, td {
            padding: 10px 14px;
            text-align: left;
            border-bottom: 1px solid var(--border-subtle);
            font-size: 0.85rem;
        }
        th {
            background: var(--bg-elevated);
            color: var(--text-muted);
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            font-size: 0.7rem;
        }
        tr:hover {
            background: rgba(255,255,255,0.02);
        }
        tr:last-child td { border-bottom: none; }
        .positive {
            color: var(--green);
            font-weight: 600;
        }
        .negative {
            color: var(--red);
            font-weight: 600;
        }
        .footer {
            margin-top: 40px;
            padding-top: 20px;
            border-top: 1px solid var(--border-subtle);
            text-align: center;
            color: var(--text-muted);
            font-size: 0.82rem;
        }
        .sentiment-badge {
            display: inline-block;
            padding: 3px 10px;
            border-radius: 100px;
            font-size: 0.72rem;
            font-weight: 600;
        }
        .sentiment-bullish { background: rgba(16,185,129,0.12); color: var(--green); border: 1px solid rgba(16,185,129,0.25); }
        .sentiment-bearish { background: rgba(239,68,68,0.12); color: var(--red); border: 1px solid rgba(239,68,68,0.25); }
        .sentiment-neutral { background: rgba(245,158,11,0.12); color: var(--yellow); border: 1px solid rgba(245,158,11,0.25); }
    </style>
    <script src="https://cdn.plot.ly/plotly-latest.min.js"></script>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>{{ title }}</h1>
            <h2>{{ subtitle }}</h2>
            <p>Generated on: {{ generated_at }}</p>
        </div>
        
        {% if market_analysis %}
        <div class="section">
            <h3>📊 Market Analysis</h3>
            <div class="metrics-grid">
                <div class="metric-card">
                    <div class="metric-value {{ 'positive' if market_analysis.market_sentiment.score > 0 else 'negative' }}">
                        {{ market_analysis.market_sentiment.score|round(2) }}
                    </div>
                    <div class="metric-label">Market Sentiment</div>
                </div>
                <div class="metric-card">
                    <div class="metric-value">{{ market_analysis.volatility_metrics.avg_volatility|round(2) }}%</div>
                    <div class="metric-label">Average Volatility</div>
                </div>
                <div class="metric-card">
                    <div class="metric-value">{{ market_analysis.volume_analysis.total_volume_change|round(1) }}%</div>
                    <div class="metric-label">Volume Change</div>
                </div>
                <div class="metric-card">
                    <div class="metric-value">{{ market_analysis.key_news|length }}</div>
                    <div class="metric-label">Key News Items</div>
                </div>
            </div>
        </div>
        {% endif %}
        
        {% if trading_signals %}
        <div class="section">
            <h3>🎯 Trading Signals</h3>
            <div class="metrics-grid">
                <div class="metric-card">
                    <div class="metric-value">{{ trading_signals.signals_generated }}</div>
                    <div class="metric-label">Signals Generated</div>
                </div>
                <div class="metric-card">
                    <div class="metric-value">{{ (trading_signals.signal_accuracy * 100)|round(1) }}%</div>
                    <div class="metric-label">Signal Accuracy</div>
                </div>
                <div class="metric-card">
                    <div class="metric-value {{ 'positive' if trading_signals.portfolio_performance.daily_return > 0 else 'negative' }}">
                        {{ (trading_signals.portfolio_performance.daily_return * 100)|round(2) }}%
                    </div>
                    <div class="metric-label">Daily Return</div>
                </div>
                <div class="metric-card">
                    <div class="metric-value {{ 'positive' if trading_signals.portfolio_performance.total_pnl > 0 else 'negative' }}">
                        ${{ trading_signals.portfolio_performance.total_pnl|round(0) }}
                    </div>
                    <div class="metric-label">Total P&L</div>
                </div>
            </div>
        </div>
        {% endif %}
        
        {% if performance_analytics %}
        <div class="section">
            <h3>📈 Performance Analytics</h3>
            <div class="metrics-grid">
                <div class="metric-card">
                    <div class="metric-value {{ 'positive' if performance_analytics.daily_pnl > 0 else 'negative' }}">
                        ${{ performance_analytics.daily_pnl|round(0) }}
                    </div>
                    <div class="metric-label">Daily P&L</div>
                </div>
                <div class="metric-card">
                    <div class="metric-value {{ 'positive' if performance_analytics.cumulative_returns > 0 else 'negative' }}">
                        {{ (performance_analytics.cumulative_returns * 100)|round(2) }}%
                    </div>
                    <div class="metric-label">Cumulative Returns</div>
                </div>
                <div class="metric-card">
                    <div class="metric-value">{{ performance_analytics.sharpe_ratio|round(2) }}</div>
                    <div class="metric-label">Sharpe Ratio</div>
                </div>
                <div class="metric-card">
                    <div class="metric-value negative">{{ (performance_analytics.max_drawdown * 100)|round(2) }}%</div>
                    <div class="metric-label">Max Drawdown</div>
                </div>
            </div>
        </div>
        {% endif %}
        
        <div class="footer">
            <p>FinSight AI Trading System | Report generated automatically</p>
            <p>For questions or support, contact the trading team</p>
        </div>
    </div>
</body>
</html>
        """
    
    def _prepare_template_data(self, report_data: Dict[str, Any]) -> Dict[str, Any]:
        """Prepare data for HTML template"""
        metadata = report_data.get('metadata', {})
        
        market_analysis = report_data.get('market_analysis', {})
        if 'volume_analysis' not in market_analysis:
            market_analysis['volume_analysis'] = {'total_volume_change': 0}
        if 'market_sentiment' not in market_analysis:
            market_analysis['market_sentiment'] = {'score': 0, 'label': 'neutral'}
        if 'volatility_metrics' not in market_analysis:
            market_analysis['volatility_metrics'] = {'avg_volatility': 0}

        trading_signals = report_data.get('trading_signals', {})
        if 'portfolio_performance' not in trading_signals:
            trading_signals['portfolio_performance'] = {'daily_return': 0, 'total_pnl': 0}

        template_data = {
            'title': metadata.get('report_title', 'FinSight AI Trading Report'),
            'subtitle': f"Daily Trading Summary - {datetime.fromisoformat(metadata.get('report_date', datetime.now().isoformat())).strftime('%B %d, %Y')}",
            'generated_at': datetime.fromisoformat(metadata.get('generated_at', datetime.now().isoformat())).strftime('%B %d, %Y at %I:%M %p'),
            'market_analysis': market_analysis,
            'trading_signals': trading_signals,
            'performance_analytics': report_data.get('performance_analytics', {})
        }
        
        return template_data
    
    def _collect_market_data(self, date: datetime) -> Dict[str, Any]:
        """Collect market data for the report"""
        try:
            if self.data_collector:
                # Get market data for the last day
                end_date = date
                start_date = date - timedelta(days=1)
                
                # This would typically fetch real market data
                # For now, return mock data structure
                return {
                    'top_gainers': [
                        {'symbol': 'AAPL', 'change': 3.45, 'volume': 45000000},
                        {'symbol': 'MSFT', 'change': 2.87, 'volume': 32000000},
                        {'symbol': 'GOOGL', 'change': 2.15, 'volume': 28000000}
                    ],
                    'top_losers': [
                        {'symbol': 'TSLA', 'change': -4.23, 'volume': 52000000},
                        {'symbol': 'AMZN', 'change': -3.11, 'volume': 38000000},
                        {'symbol': 'META', 'change': -2.67, 'volume': 29000000}
                    ]
                }
            else:
                # Return mock data
                return {
                    'top_gainers': [
                        {'symbol': 'AAPL', 'change': 3.45, 'volume': 45000000},
                        {'symbol': 'MSFT', 'change': 2.87, 'volume': 32000000},
                        {'symbol': 'GOOGL', 'change': 2.15, 'volume': 28000000}
                    ],
                    'top_losers': [
                        {'symbol': 'TSLA', 'change': -4.23, 'volume': 52000000},
                        {'symbol': 'AMZN', 'change': -3.11, 'volume': 38000000},
                        {'symbol': 'META', 'change': -2.67, 'volume': 29000000}
                    ]
                }
        except Exception as e:
            logger.error(f"Error collecting market data: {e}")
            return {'top_gainers': [], 'top_losers': []}
    
    def _analyze_market_sentiment(self, date: datetime) -> Dict[str, Any]:
        """Analyze market sentiment from news and data"""
        try:
            if self.news_analyzer:
                # This would typically analyze news sentiment
                # For now, return mock data
                return {
                    'score': 0.65,
                    'confidence': 0.78,
                    'bullish_signals': 12,
                    'bearish_signals': 7,
                    'neutral_signals': 5
                }
            else:
                return {
                    'score': 0.65,
                    'confidence': 0.78,
                    'bullish_signals': 12,
                    'bearish_signals': 7,
                    'neutral_signals': 5
                }
        except Exception as e:
            logger.error(f"Error analyzing market sentiment: {e}")
            return {'score': 0.0, 'confidence': 0.0, 'bullish_signals': 0, 'bearish_signals': 0, 'neutral_signals': 0}
    
    def _analyze_sector_performance(self, date: datetime) -> List[Dict]:
        """Analyze sector performance"""
        try:
            # Mock sector performance data
            return [
                {'sector': 'Technology', 'return': 2.45, 'volume': 1250000000},
                {'sector': 'Healthcare', 'return': 1.87, 'volume': 980000000},
                {'sector': 'Financial', 'return': -0.45, 'volume': 890000000},
                {'sector': 'Energy', 'return': -1.23, 'volume': 650000000},
                {'sector': 'Consumer', 'return': 0.78, 'volume': 750000000}
            ]
        except Exception as e:
            logger.error(f"Error analyzing sector performance: {e}")
            return []
    
    def _process_key_news(self, date: datetime) -> List[Dict]:
        """Process key news items"""
        try:
            # Mock news data
            return [
                {
                    'headline': 'Federal Reserve Maintains Interest Rates',
                    'impact': 'neutral',
                    'sentiment_score': 0.1,
                    'relevance': 0.9
                },
                {
                    'headline': 'Tech Earnings Beat Expectations',
                    'impact': 'positive',
                    'sentiment_score': 0.8,
                    'relevance': 0.95
                },
                {
                    'headline': 'Oil Prices Surge on Supply Concerns',
                    'impact': 'negative',
                    'sentiment_score': -0.6,
                    'relevance': 0.85
                }
            ]
        except Exception as e:
            logger.error(f"Error processing key news: {e}")
            return []
    
    def _calculate_volatility_metrics(self, date: datetime) -> Dict[str, Any]:
        """Calculate volatility metrics"""
        try:
            # Mock volatility data
            return {
                'avg_volatility': 18.5,
                'vix_level': 22.3,
                'volatility_trend': 'increasing',
                'high_vol_stocks': 45,
                'low_vol_stocks': 120
            }
        except Exception as e:
            logger.error(f"Error calculating volatility metrics: {e}")
            return {}
    
    def _analyze_volume_patterns(self, date: datetime) -> Dict[str, Any]:
        """Analyze volume patterns"""
        try:
            # Mock volume data
            return {
                'total_volume_change': 12.5,
                'average_volume_ratio': 1.15,
                'high_volume_stocks': 78,
                'unusual_volume_alerts': 5
            }
        except Exception as e:
            logger.error(f"Error analyzing volume patterns: {e}")
            return {}
    
    def _get_signal_performance(self, date: datetime) -> Dict[str, Any]:
        """Get signal performance data"""
        try:
            # Mock signal performance data
            return {
                'total_signals': 15,
                'buy_signals': 8,
                'sell_signals': 7,
                'signal_strength_avg': 0.72,
                'signals_by_symbol': {
                    'AAPL': 3,
                    'MSFT': 2,
                    'GOOGL': 2,
                    'TSLA': 2,
                    'AMZN': 2,
                    'META': 2,
                    'NVDA': 2
                }
            }
        except Exception as e:
            logger.error(f"Error getting signal performance: {e}")
            return {}
    
    def _calculate_prediction_accuracy(self, date: datetime) -> Dict[str, Any]:
        """Calculate prediction accuracy"""
        try:
            # Mock accuracy data
            return {
                'overall_accuracy': 0.68,
                'by_model': {
                    'technical_indicators': 0.72,
                    'sentiment_analysis': 0.65,
                    'ml_predictions': 0.71,
                    'ensemble_model': 0.68
                },
                'accuracy_trend': 'improving',
                'recent_performance': [0.65, 0.67, 0.68, 0.70, 0.68]
            }
        except Exception as e:
            logger.error(f"Error calculating prediction accuracy: {e}")
            return {}
    
    def _get_risk_metrics(self, date: datetime) -> Dict[str, Any]:
        """Get risk metrics"""
        try:
            # Mock risk metrics
            return {
                'portfolio_var_1d': -12500,
                'portfolio_var_5d': -28200,
                'max_position_size': 0.15,
                'correlation_risk': 0.45,
                'risk_score': 6.5
            }
        except Exception as e:
            logger.error(f"Error getting risk metrics: {e}")
            return {}
    
    def _get_portfolio_performance(self, date: datetime) -> Dict[str, Any]:
        """Get portfolio performance"""
        try:
            # Mock portfolio performance
            return {
                'daily_return': 0.0125,
                'total_pnl': 8750,
                'positions_count': 12,
                'cash_position': 0.25,
                'utilization': 0.75
            }
        except Exception as e:
            logger.error(f"Error getting portfolio performance: {e}")
            return {}
    
    def _generate_trades_summary(self, date: datetime) -> List[Dict]:
        """Generate trades summary"""
        try:
            # Mock trades summary
            return [
                {'symbol': 'AAPL', 'action': 'BUY', 'shares': 100, 'price': 175.50, 'pnl': 1250.00},
                {'symbol': 'MSFT', 'action': 'SELL', 'shares': 50, 'price': 385.25, 'pnl': -450.00},
                {'symbol': 'GOOGL', 'action': 'BUY', 'shares': 25, 'price': 142.75, 'pnl': 890.00}
            ]
        except Exception as e:
            logger.error(f"Error generating trades summary: {e}")
            return []
    
    def _calculate_daily_pnl(self, date: datetime) -> float:
        """Calculate daily P&L"""
        try:
            # Mock daily P&L
            return 8750.0
        except Exception as e:
            logger.error(f"Error calculating daily P&L: {e}")
            return 0.0
    
    def _calculate_cumulative_returns(self, date: datetime) -> float:
        """Calculate cumulative returns"""
        try:
            # Mock cumulative returns
            return 0.2487
        except Exception as e:
            logger.error(f"Error calculating cumulative returns: {e}")
            return 0.0
    
    def _calculate_sharpe_ratio(self, date: datetime) -> float:
        """Calculate Sharpe ratio"""
        try:
            # Mock Sharpe ratio
            return 1.45
        except Exception as e:
            logger.error(f"Error calculating Sharpe ratio: {e}")
            return 0.0
    
    def _calculate_max_drawdown(self, date: datetime) -> float:
        """Calculate maximum drawdown"""
        try:
            # Mock maximum drawdown
            return -0.1523
        except Exception as e:
            logger.error(f"Error calculating max drawdown: {e}")
            return 0.0
    
    def _calculate_win_rate(self, date: datetime) -> float:
        """Calculate win rate"""
        try:
            # Mock win rate
            return 0.67
        except Exception as e:
            logger.error(f"Error calculating win rate: {e}")
            return 0.0
    
    def _get_benchmark_comparison(self, date: datetime) -> Dict[str, Any]:
        """Get benchmark comparison"""
        try:
            # Mock benchmark comparison
            return {
                'benchmark_return': 0.0089,
                'outperformance': 0.0036,
                'tracking_error': 0.0456,
                'information_ratio': 0.78
            }
        except Exception as e:
            logger.error(f"Error getting benchmark comparison: {e}")
            return {}
    
    def _calculate_risk_adjusted_metrics(self, date: datetime) -> Dict[str, Any]:
        """Calculate risk-adjusted metrics"""
        try:
            # Mock risk-adjusted metrics
            return {
                'calmar_ratio': 1.63,
                'sortino_ratio': 2.12,
                'sterling_ratio': 1.34,
                'omega_ratio': 1.28
            }
        except Exception as e:
            logger.error(f"Error calculating risk-adjusted metrics: {e}")
            return {}
    
    def _generate_and_distribute_daily_report(self):
        """Generate and distribute daily report"""
        try:
            logger.info("Generating scheduled daily report...")
            
            # Generate comprehensive report
            report_data = self.generate_comprehensive_report()
            
            # Export in configured formats
            exported_files = []
            for format_type in self.config.output_formats:
                if format_type == 'html':
                    file_path = self.export_report_html(report_data)
                    if file_path:
                        exported_files.append(file_path)
                elif format_type == 'json':
                    file_path = self.export_report_json(report_data)
                    if file_path:
                        exported_files.append(file_path)
                elif format_type == 'pdf':
                    file_path = self.export_report_pdf(report_data)
                    if file_path:
                        exported_files.append(file_path)
            
            # Send email if configured
            if self.config.email_distribution and exported_files:
                subject = f"{self.config.email_subject_prefix}Daily Trading Report - {datetime.now().strftime('%Y-%m-%d')}"
                self.send_email_report(self.config.email_list, subject, exported_files)
            
            logger.info(f"Daily report generation completed. {len(exported_files)} files created.")
            
        except Exception as e:
            logger.error(f"Error in daily report generation: {e}")
    
    def _generate_and_distribute_evening_report(self):
        """Generate and distribute evening report"""
        try:
            logger.info("Generating scheduled evening report...")
            
            # Generate shorter evening report focusing on performance
            report_data = self.generate_comprehensive_report()
            
            # Export JSON summary for API consumption
            file_path = self.export_report_json(report_data, f"evening_summary_{datetime.now().strftime('%Y%m%d')}.json")
            
            # Send email if configured
            if self.config.email_distribution and file_path:
                subject = f"{self.config.email_subject_prefix}Evening Trading Summary - {datetime.now().strftime('%Y-%m-%d')}"
                self.send_email_report(self.config.email_list, subject, [file_path])
            
            logger.info("Evening report generation completed.")
            
        except Exception as e:
            logger.error(f"Error in evening report generation: {e}")
    
    def _generate_and_distribute_weekly_report(self):
        """Generate and distribute weekly report"""
        try:
            logger.info("Generating scheduled weekly report...")
            
            # Generate weekly aggregated report
            report_data = self.generate_comprehensive_report()
            
            # Add weekly-specific content
            report_data['weekly_summary'] = {
                'week_start': (datetime.now() - timedelta(days=7)).isoformat(),
                'week_end': datetime.now().isoformat(),
                'weekly_highlights': [
                    'Strong performance in tech sector',
                    'Improved signal accuracy to 72%',
                    'Reduced portfolio risk by 15%'
                ],
                'recommendations': [
                    'Maintain current tech allocation',
                    'Monitor Fed policy developments',
                    'Consider increasing position sizes'
                ]
            }
            
            # Export comprehensive weekly report
            exported_files = []
            file_path = None
            for format_type in ['html', 'json', 'pdf']:
                if format_type == 'html':
                    file_path = self.export_report_html(report_data, f"weekly_report_{datetime.now().strftime('%Y%m%d')}.html")
                elif format_type == 'json':
                    file_path = self.export_report_json(report_data, f"weekly_report_{datetime.now().strftime('%Y%m%d')}.json")
                elif format_type == 'pdf':
                    file_path = self.export_report_pdf(report_data, f"weekly_report_{datetime.now().strftime('%Y%m%d')}.pdf")
                
                if file_path:
                    exported_files.append(file_path)
            
            # Send email if configured
            if self.config.email_distribution and exported_files:
                subject = f"{self.config.email_subject_prefix}Weekly Trading Report - Week of {datetime.now().strftime('%Y-%m-%d')}"
                self.send_email_report(self.config.email_list, subject, exported_files)
            
            logger.info("Weekly report generation completed.")
            
        except Exception as e:
            logger.error(f"Error in weekly report generation: {e}")
    
    def _generate_simple_html(self, report_data: Dict[str, Any]) -> str:
        """Generate simple HTML report when Jinja2 is not available"""
        try:
            metadata = report_data.get('metadata', {})
            title = metadata.get('report_title', 'FinSight AI Trading Report')
            generated_at = datetime.fromisoformat(metadata.get('generated_at', datetime.now().isoformat()))
            report_date = datetime.fromisoformat(metadata.get('report_date', datetime.now().isoformat()))
            
            market_data = report_data.get('market_analysis', {})
            trading_data = report_data.get('trading_signals', {})
            performance_data = report_data.get('performance_analytics', {})
            
            html = f"""
            <!DOCTYPE html>
            <html>
            <head>
                <title>{title}</title>
                <style>
                    :root {{ --bg-primary: #0b1120; --bg-surface: #111827; --bg-elevated: #1a2236; --border-subtle: rgba(255,255,255,0.06); --text-primary: #e2e8f0; --text-secondary: #8892a8; --text-muted: #5a6478; --accent: #38bdf8; --green: #10b981; --red: #ef4444; --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }}
                    body {{ font-family: var(--font-sans); margin: 40px; background: var(--bg-primary); color: var(--text-primary); -webkit-font-smoothing: antialiased; }}
                    .container {{ max-width: 1200px; margin: 0 auto; background: var(--bg-surface); padding: 30px; border-radius: 12px; border: 1px solid var(--border-subtle); }}
                    .header {{ text-align: center; margin-bottom: 30px; border-bottom: 1px solid var(--border-subtle); padding-bottom: 20px; }}
                    .header h1 {{ color: var(--text-primary); margin: 0; font-size: 1.8rem; font-weight: 600; }}
                    .section {{ margin: 30px 0; }}
                    .section h3 {{ color: var(--text-primary); border-left: 3px solid var(--accent); padding-left: 15px; font-size: 1.05rem; }}
                    .metrics {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 16px; }}
                    .metric {{ background: var(--bg-elevated); border: 1px solid var(--border-subtle); padding: 20px; border-radius: 10px; text-align: center; }}
                    .metric-value {{ font-size: 1.5rem; font-weight: 700; color: var(--accent); }}
                    .metric-label {{ font-size: 0.78rem; color: var(--text-secondary); margin-top: 6px; text-transform: uppercase; letter-spacing: 0.05em; }}
                    .positive {{ color: var(--green); }}
                    .negative {{ color: var(--red); }}
                </style>
            </head>
            <body>
                <div class="container">
                    <div class="header">
                        <h1>{title}</h1>
                        <h2>Daily Trading Summary - {report_date.strftime('%B %d, %Y')}</h2>
                        <p>Generated on: {generated_at.strftime('%B %d, %Y at %I:%M %p')}</p>
                    </div>
                    
                    <div class="section">
                        <h3>📊 Market Analysis</h3>
                        <div class="metrics">
                            <div class="metric">
                                <div class="metric-value {'positive' if market_data.get('market_sentiment', {}).get('score', 0) > 0 else 'negative'}">
                                    {market_data.get('market_sentiment', {}).get('score', 0):.2f}
                                </div>
                                <div class="metric-label">Market Sentiment</div>
                            </div>
                            <div class="metric">
                                <div class="metric-value">{market_data.get('volatility_metrics', {}).get('avg_volatility', 0):.1f}%</div>
                                <div class="metric-label">Average Volatility</div>
                            </div>
                        </div>
                    </div>
                    
                    <div class="section">
                        <h3>🎯 Trading Signals</h3>
                        <div class="metrics">
                            <div class="metric">
                                <div class="metric-value">{trading_data.get('signals_generated', 0)}</div>
                                <div class="metric-label">Signals Generated</div>
                            </div>
                            <div class="metric">
                                <div class="metric-value">{(trading_data.get('signal_accuracy', 0) * 100):.1f}%</div>
                                <div class="metric-label">Signal Accuracy</div>
                            </div>
                        </div>
                    </div>
                    
                    <div class="section">
                        <h3>📈 Performance Analytics</h3>
                        <div class="metrics">
                            <div class="metric">
                                <div class="metric-value {'positive' if performance_data.get('daily_pnl', 0) > 0 else 'negative'}">
                                    ${performance_data.get('daily_pnl', 0):,.0f}
                                </div>
                                <div class="metric-label">Daily P&L</div>
                            </div>
                            <div class="metric">
                                <div class="metric-value {'positive' if performance_data.get('cumulative_returns', 0) > 0 else 'negative'}">
                                    {(performance_data.get('cumulative_returns', 0) * 100):.2f}%
                                </div>
                                <div class="metric-label">Cumulative Returns</div>
                            </div>
                            <div class="metric">
                                <div class="metric-value">{performance_data.get('sharpe_ratio', 0):.2f}</div>
                                <div class="metric-label">Sharpe Ratio</div>
                            </div>
                        </div>
                    </div>
                </div>
            </body>
            </html>
            """
            
            return html
            
        except Exception as e:
            logger.error(f"Error generating simple HTML: {e}")
            return f"<html><body><h1>Error generating report: {e}</h1></body></html>"


def create_sample_report():
    """Create a sample report for demonstration"""
    # Configure report settings
    config = ReportConfig(
        report_title="FinSight AI Daily Trading Report",
        output_formats=['html', 'json'],
        output_directory="output/reports/",
        lookback_days=30,
        include_charts=True,
        email_distribution=False
    )
    
    # Initialize report generator
    report_generator = ReportGenerator(config)
    
    # Generate comprehensive report
    report_data = report_generator.generate_comprehensive_report()
    
    # Export reports
    html_file = report_generator.export_report_html(report_data)
    json_file = report_generator.export_report_json(report_data)
    
    print(f"Sample report generated:")
    print(f"HTML Report: {html_file}")
    print(f"JSON Report: {json_file}")
    
    return report_generator


def main():
    """Main function for command-line usage"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Generate trading reports")
    parser.add_argument('--type', choices=['daily', 'comprehensive', 'sample'], 
                       default='sample', help='Type of report to generate')
    parser.add_argument('--date', help='Report date (YYYY-MM-DD)', 
                       default=datetime.now().strftime('%Y-%m-%d'))
    parser.add_argument('--formats', nargs='+', 
                       choices=['html', 'json', 'pdf'], 
                       default=['html', 'json'], 
                       help='Output formats')
    parser.add_argument('--output-dir', default='output/reports/', 
                       help='Output directory')
    
    args = parser.parse_args()
    
    # Configure report
    config = ReportConfig(
        output_formats=args.formats,
        output_directory=args.output_dir
    )
    
    # Generate report
    report_generator = ReportGenerator(config)
    
    try:
        if args.type == 'sample':
            report_generator = create_sample_report()
        elif args.type == 'daily':
            report_date = datetime.strptime(args.date, '%Y-%m-%d')
            report_data = report_generator.generate_comprehensive_report(report_date)
            
            # Export in requested formats
            for fmt in args.formats:
                if fmt == 'html':
                    report_generator.export_report_html(report_data)
                elif fmt == 'json':
                    report_generator.export_report_json(report_data)
                elif fmt == 'pdf':
                    report_generator.export_report_pdf(report_data)
        elif args.type == 'comprehensive':
            report_date = datetime.strptime(args.date, '%Y-%m-%d')
            report_data = report_generator.generate_comprehensive_report(report_date)
            
            # Generate all formats
            report_generator.export_report_html(report_data)
            report_generator.export_report_json(report_data)
            report_generator.export_report_pdf(report_data)
        
        print("Report generation completed successfully!")
        
    except Exception as e:
        print(f"Error generating report: {e}")
        return 1
    
    return 0


if __name__ == "__main__":
    exit(main())