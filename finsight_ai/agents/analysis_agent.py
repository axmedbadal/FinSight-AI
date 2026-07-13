"""
Financial Data Analysis Agent
"""

import pandas as pd
import numpy as np
from typing import Dict, Any


class AnalysisAgent:
    """Agent responsible for analyzing financial data"""

    def __init__(self):
        self.name = "Analysis Agent"
        self.status = "initialized"

    def analyze_market_data(self, data: pd.DataFrame) -> Dict[str, Any]:
        """Analyze market data and generate insights"""
        if data is None or data.empty:
            return {"error": "No data provided", "insights": []}

        insights = {}

        if 'close' in data.columns:
            closes = data['close'].dropna()
            returns = closes.pct_change().dropna()
            insights['volatility'] = float(returns.std() * np.sqrt(252))
            insights['total_return'] = float((closes.iloc[-1] / closes.iloc[0] - 1) if len(closes) > 1 else 0.0)
            insights['max_drawdown'] = float((closes / closes.cummax() - 1).min())
            insights['avg_daily_return'] = float(returns.mean())
            insights['current_price'] = float(closes.iloc[-1])
            insights['sma_20'] = float(closes.rolling(20).mean().iloc[-1]) if len(closes) >= 20 else None
            insights['sma_50'] = float(closes.rolling(50).mean().iloc[-1]) if len(closes) >= 50 else None

        if 'volume' in data.columns:
            volumes = data['volume'].dropna()
            insights['avg_volume'] = float(volumes.mean())
            insights['volume_trend'] = 'increasing' if len(volumes) >= 20 and volumes.tail(20).mean() > volumes.head(20).mean() else 'decreasing'

        return {
            "symbol": data.get('symbol', 'UNKNOWN') if hasattr(data, 'get') else 'UNKNOWN',
            "metrics": insights,
            "data_points": len(data),
            "status": "success"
        }

    def analyze_portfolio(self, portfolio: Dict[str, Any]) -> Dict[str, Any]:
        """Analyze portfolio performance"""
        if not portfolio:
            return {"error": "No portfolio data provided"}

        positions = portfolio.get('positions', [])
        cash = portfolio.get('cash', 0.0)
        total_value = cash

        if positions:
            total_value += sum(p.get('value', 0.0) for p in positions)

        concentration = {}
        if positions:
            for p in positions:
                symbol = p.get('symbol', 'UNKNOWN')
                val = p.get('value', 0.0)
                concentration[symbol] = (val / total_value * 100) if total_value > 0 else 0.0

        return {
            "total_value": total_value,
            "cash": cash,
            "cash_ratio": cash / total_value if total_value > 0 else 1.0,
            "position_count": len(positions),
            "concentration": concentration,
            "diversification_score": 1.0 - max(concentration.values()) / 100 if concentration else 0.0,
            "status": "success"
        }
