"""
Investment Recommendation Agent
"""

from typing import Dict, Any, List


class RecommendationAgent:
    """Agent responsible for generating investment recommendations"""

    def __init__(self):
        self.name = "Recommendation Agent"
        self.status = "initialized"

    def recommend_investments(self, risk_profile: str, goals: Dict[str, Any]) -> List[Dict[str, Any]]:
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

    def recommend_portfolio_rebalancing(self, current_portfolio: Dict[str, Any]) -> List[Dict[str, Any]]:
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
