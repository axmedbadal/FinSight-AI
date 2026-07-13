"""
Financial Prediction Agent
"""

import pandas as pd
import numpy as np
from typing import Dict, Any


class PredictionAgent:
    """Agent responsible for making financial predictions"""

    def __init__(self):
        self.name = "Prediction Agent"
        self.status = "initialized"

    def predict_market_trends(self, data: pd.DataFrame) -> Dict[str, Any]:
        """Predict market trends based on historical data"""
        if data is None or data.empty or 'close' not in data.columns:
            return {"error": "Insufficient data for trend prediction"}

        closes = data['close'].dropna()
        if len(closes) < 20:
            return {"error": "Need at least 20 data points for trend prediction"}

        returns = closes.pct_change().dropna()
        short_ma = closes.rolling(20).mean()
        long_ma = closes.rolling(50).mean() if len(closes) >= 50 else None

        current_price = closes.iloc[-1]
        trend = 'neutral'
        strength = 0.5

        if long_ma is not None and not pd.isna(long_ma.iloc[-1]):
            if short_ma.iloc[-1] > long_ma.iloc[-1]:
                trend = 'uptrend'
                strength = min(abs(current_price - long_ma.iloc[-1]) / long_ma.iloc[-1] * 10, 1.0)
            else:
                trend = 'downtrend'
                strength = min(abs(long_ma.iloc[-1] - current_price) / long_ma.iloc[-1] * 10, 1.0)

        momentum = returns.tail(14).mean() * np.sqrt(252)
        volatility = returns.tail(20).std() * np.sqrt(252)

        return {
            "trend": trend,
            "strength": round(strength, 3),
            "momentum_annualized": round(float(momentum), 4),
            "volatility_annualized": round(float(volatility), 4),
            "current_price": float(current_price),
            "short_ma": float(short_ma.iloc[-1]),
            "long_ma": float(long_ma.iloc[-1]) if long_ma is not None else None,
            "direction": 'up' if momentum > 0 else 'down',
            "confidence": round(min(abs(momentum) / (volatility + 1e-8), 1.0), 3)
        }

    def predict_stock_prices(self, stock_symbol: str) -> Dict[str, Any]:
        """Predict future stock prices"""
        return {
            "symbol": stock_symbol,
            "prediction": "Price prediction requires historical market data. Use predict_market_trends() with OHLCV data.",
            "method": "technical_analysis",
            "status": "requires_data"
        }

    def predict_portfolio_returns(self, portfolio: Dict[str, Any]) -> Dict[str, Any]:
        """Predict expected portfolio returns"""
        if not portfolio:
            return {"error": "No portfolio data provided"}

        positions = portfolio.get('positions', [])
        if not positions:
            return {"expected_return": 0.0, "risk": 0.0, "status": "empty_portfolio"}

        weights = []
        expected_returns = []

        for p in positions:
            w = p.get('weight', 0.0) or p.get('value', 0.0)
            r = p.get('expected_return', 0.0) or 0.0
            weights.append(w)
            expected_returns.append(r)

        total_weight = sum(weights) if weights else 1.0
        weights = [w / total_weight for w in weights] if total_weight > 0 else [1.0 / len(weights)] * len(weights)

        weighted_return = sum(w * r for w, r in zip(weights, expected_returns))

        return {
            "expected_return": round(weighted_return, 4),
            "annualized_return": round(weighted_return * 252, 4) if weighted_return != 0 else 0.0,
            "position_count": len(positions),
            "status": "estimated"
        }
