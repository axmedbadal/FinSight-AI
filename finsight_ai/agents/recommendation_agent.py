"""
Investment Recommendation Agent
"""

from typing import Any

import numpy as np
import pandas as pd

from .base_agent import AgentSignal, AgentSignalType, TradingAgent


class RecommendationAgent(TradingAgent):
    """Agent responsible for generating investment recommendations"""

    def __init__(self, config: dict | None = None):
        super().__init__(name="RecommendationExpert", config=config)
        self.status = "initialized"

    def _assess_market_health(self, features_df: pd.DataFrame) -> dict[str, Any]:
        closes = features_df.get("close")
        if closes is None or closes.empty or len(closes.dropna()) < 20:
            return {"health": "unknown", "volatility_regime": "unknown", "drawdown": 0}

        close_series = closes.dropna()
        returns = close_series.pct_change().dropna()
        volatility = float(returns.std() * np.sqrt(252))
        drawdown = float((close_series / close_series.cummax() - 1).min())
        recent_return = float((close_series.iloc[-1] / close_series.iloc[-min(20, len(close_series))] - 1))

        if volatility < 0.3:
            vol_regime = "low"
        elif volatility < 0.6:
            vol_regime = "moderate"
        else:
            vol_regime = "high"

        return {
            "volatility": round(volatility, 4),
            "volatility_regime": vol_regime,
            "max_drawdown": round(drawdown, 4),
            "recent_return_20c": round(recent_return, 4),
            "health": "good" if vol_regime in ("low", "moderate") and drawdown > -0.15 else "caution",
        }

    def recommend_investments(self, risk_profile: str, goals: dict[str, Any]) -> list[dict[str, Any]]:
        """Generate investment recommendations based on user profile"""
        profile_allocations = {
            'conservative': {'bonds': 0.60, 'stocks': 0.20, 'cash': 0.15, 'alternatives': 0.05},
            'moderate': {'bonds': 0.35, 'stocks': 0.50, 'cash': 0.10, 'alternatives': 0.05},
            'aggressive': {'bonds': 0.10, 'stocks': 0.75, 'cash': 0.05, 'alternatives': 0.10},
        }

        risk_profile = risk_profile.lower() if risk_profile else 'moderate'
        if risk_profile not in profile_allocations:
            risk_profile = 'moderate'

        allocation = profile_allocations[risk_profile]
        horizon = goals.get('time_horizon_years', 5)

        recommendations = []
        for asset_class, weight in allocation.items():
            rec = {
                "asset_class": asset_class,
                "allocation_pct": round(weight * 100, 1),
                "suitability": "high" if weight >= 0.3 else ("medium" if weight >= 0.1 else "low"),
                "notes": self._get_asset_note(asset_class, risk_profile, horizon)
            }
            recommendations.append(rec)

        return recommendations

    def recommend_portfolio_rebalancing(self, current_portfolio: dict[str, Any]) -> list[dict[str, Any]]:
        """Recommend portfolio rebalancing strategies"""
        if not current_portfolio:
            return [{"action": "No portfolio data available", "priority": "none"}]

        positions = current_portfolio.get('positions', [])
        target_allocation = current_portfolio.get('target_allocation', {})

        if not positions or not target_allocation:
            return [{"action": "Set target allocation to enable rebalancing recommendations", "priority": "info"}]

        total_value = sum(p.get('value', 0.0) for p in positions) + current_portfolio.get('cash', 0.0)
        if total_value <= 0:
            return [{"action": "Portfolio value is zero or negative", "priority": "warning"}]

        recommendations = []
        for p in positions:
            symbol = p.get('symbol', 'UNKNOWN')
            current_val = p.get('value', 0.0)
            current_pct = current_val / total_value * 100
            target_pct = target_allocation.get(symbol, current_pct)
            deviation = current_pct - target_pct

            if abs(deviation) > 5.0:
                action = "sell" if deviation > 0 else "buy"
                recommendations.append({
                    "symbol": symbol,
                    "action": action,
                    "current_allocation_pct": round(current_pct, 1),
                    "target_allocation_pct": round(target_pct, 1),
                    "deviation_pct": round(abs(deviation), 1),
                    "priority": "high" if abs(deviation) > 10 else "medium"
                })

        if not recommendations:
            recommendations.append({"action": "Portfolio is within target allocation", "priority": "none"})

        return recommendations

    def _get_asset_note(self, asset_class: str, risk_profile: str, horizon: int) -> str:
        notes = {
            'bonds': f"Fixed income for stability ({'short-term' if horizon < 3 else 'intermediate' if horizon < 7 else 'long-term'} horizon)",
            'stocks': f"Equity exposure for growth ({'broad market ETFs recommended' if risk_profile == 'conservative' else 'mix of growth and value'})",
            'cash': "Liquidity reserve and opportunistic deployment",
            'alternatives': "Diversification through REITs, commodities, or crypto (small allocation)"
        }
        return notes.get(asset_class, "")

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
                rationale="No data for market health assessment", metadata={},
            )

        health = self._assess_market_health(features_df)
        vol_regime = health["volatility_regime"]
        drawdown = health["max_drawdown"]
        recent_return = health["recent_return_20c"]

        if vol_regime == "high":
            signal_type = AgentSignalType.NEUTRAL
            confidence = 0.0
            rationale = f"Risk-off: high volatility ({health['volatility']:.2f})"
        elif drawdown < -0.20:
            signal_type = AgentSignalType.BUY
            confidence = min(abs(drawdown) * 2.0, 0.75)
            rationale = f"Contrarian BUY: deep drawdown ({drawdown:.2%})"
        elif vol_regime == "low" and recent_return > 0.02:
            signal_type = AgentSignalType.BUY
            confidence = min(recent_return * 5.0, 0.6)
            rationale = f"Favorable: low vol ({health['volatility']:.2f}) + positive return"
        elif vol_regime == "low" and recent_return < -0.02:
            signal_type = AgentSignalType.SELL
            confidence = min(abs(recent_return) * 3.0, 0.55)
            rationale = f"Caution: low vol but negative return ({recent_return:.2%})"
        else:
            signal_type = AgentSignalType.NEUTRAL
            confidence = 0.0
            rationale = "No actionable recommendation"

        return AgentSignal(
            agent_name=self.name, symbol=symbol,
            signal_type=signal_type, confidence=round(confidence, 4),
            rationale=rationale, metadata=health,
        )
