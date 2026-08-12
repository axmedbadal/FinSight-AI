"""
Financial Prediction Agent
"""

from typing import Any

import numpy as np
import pandas as pd

from .base_agent import AgentSignal, AgentSignalType, TradingAgent


class PredictionAgent(TradingAgent):
    """Agent responsible for making financial predictions"""

    def __init__(self, config: dict | None = None):
        super().__init__(name="PredictionExpert", config=config)
        self.status = "initialized"

    def predict_market_trends(self, data: pd.DataFrame) -> dict[str, Any]:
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

    def predict_stock_prices(self, stock_symbol: str) -> dict[str, Any]:
        """Predict future stock prices"""
        return {
            "symbol": stock_symbol,
            "prediction": "Price prediction requires historical market data. Use predict_market_trends() with OHLCV data.",
            "method": "technical_analysis",
            "status": "requires_data"
        }

    def predict_portfolio_returns(self, portfolio: dict[str, Any]) -> dict[str, Any]:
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

    def generate_signal(
        self,
        features_df: pd.DataFrame,
        sentiment_score: float = 0.0,
        market_regime: str = "UNKNOWN",
        ml_score: float = 0.0,
    ) -> AgentSignal:
        symbol = features_df.get("symbol", [None]).iloc[0] if "symbol" in features_df.columns else "UNKNOWN"
        if features_df is None or features_df.empty or 'close' not in features_df.columns:
            return AgentSignal(
                agent_name=self.name, symbol=symbol,
                signal_type=AgentSignalType.NEUTRAL, confidence=0.0,
                rationale="No close price data", metadata={},
            )

        prediction = self.predict_market_trends(features_df)
        if "error" in prediction:
            return AgentSignal(
                agent_name=self.name, symbol=symbol,
                signal_type=AgentSignalType.NEUTRAL, confidence=0.0,
                rationale=prediction["error"], metadata={},
            )

        trend = prediction["trend"]
        strength = prediction["strength"]
        conf = prediction["confidence"]
        momentum = prediction.get("momentum_annualized", 0)

        # Incorporate the trained ensemble ML score when it is meaningful.
        # The ensemble output (trained LSTM/XGBoost/TabNet) is a stronger signal
        # than the simple moving-average heuristic, so it overrides the heuristic
        # when the model is confident enough to take a directional view.
        if ml_score is not None and abs(ml_score) >= 0.2:
            trend = "uptrend" if ml_score > 0 else "downtrend"
            conf = min(abs(ml_score), 0.95)
            strength = max(abs(ml_score), 0.3)
            momentum = ml_score

        if trend == "uptrend" and conf > 0.3:
            signal_type = AgentSignalType.BUY
            confidence = min(conf * strength * 1.2, 0.9)
            rationale = f"Uptrend strength={strength:.2f} momentum={momentum:.4f}"
        elif trend == "downtrend" and conf > 0.3:
            signal_type = AgentSignalType.SELL
            confidence = min(conf * strength * 1.2, 0.9)
            rationale = f"Downtrend strength={strength:.2f} momentum={momentum:.4f}"
        else:
            signal_type = AgentSignalType.NEUTRAL
            confidence = 0.0
            rationale = "No clear trend direction"

        return AgentSignal(
            agent_name=self.name, symbol=symbol,
            signal_type=signal_type, confidence=round(confidence, 4),
            rationale=rationale, metadata=prediction,
        )
