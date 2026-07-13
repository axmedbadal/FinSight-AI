#!/usr/bin/env python3
"""
Voice Insights Engine
=====================

Provides natural language analysis of the trading system status.

Author: FinSight AI
Date: 2026-05-17
"""

import logging
from typing import Dict, Any, Optional

class VoiceInsightsEngine:
    """
    Translates system telemetry into natural language insights.
    """
    
    def __init__(self, monitoring_system: Any):
        self.monitoring_system = monitoring_system
        self.logger = logging.getLogger('voice_insights')

    def process_query(self, query: str, symbol: str = 'SOLUSDT') -> str:
        """
        Process a natural language query and return an insight.
        """
        query_lower = query.lower()
        
        if "risk" in query_lower:
            return self._get_risk_insight()
        elif any(word in query_lower for word in ["sol", "xrp", "sui", "ada", "dot", "xlm"]):
            return self._get_asset_insight(symbol)
        elif "performance" in query_lower or "profit" in query_lower:
            return self._get_performance_insight()
        elif "asset" in query_lower or "stock" in query_lower or "market" in query_lower:
            return self._get_asset_insight(symbol)
        else:
            return f"I can help with risk analysis, asset insights for {symbol}, and overall portfolio performance. What would you like to know?"

    def _get_risk_insight(self) -> str:
        summary = self.monitoring_system.get_monitoring_summary()
        var = summary.get('risk_metrics', {}).get('var_1d', 0.0)
        drawdown = summary.get('risk_metrics', {}).get('max_drawdown', 0.0)
        
        insight = f"Your current 1-day Value at Risk is {var:.2f}. "
        if drawdown > 0.1:
            insight += f"Caution: You are in a significant drawdown of {drawdown*100:.1f}%."
        else:
            insight += "Portfolio risk levels are currently within normal operating parameters."
        return insight

    def _get_asset_insight(self, symbol: str) -> str:
        # Mocking asset insight based on regime
        regime = "TRENDING_UP" # In real use, fetch from RegimeDetector
        insight = f"Analysis for {symbol}: The market is currently in a {regime} regime. "
        insight += "The Council of Experts suggests a cautious BUY stance based on momentum indicators."
        return insight

    def _get_performance_insight(self) -> str:
        summary = self.monitoring_system.get_monitoring_summary()
        accuracy = summary.get('performance_metrics', {}).get('accuracy', 0.0)
        sharpe = summary.get('performance_metrics', {}).get('sharpe_ratio', 0.0)
        
        return f"System performance is stable with a model accuracy of {accuracy*100:.1f}% and a Sharpe ratio of {sharpe:.2f}."
