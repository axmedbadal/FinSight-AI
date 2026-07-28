"""
Financial Data Analysis Agent
"""

from typing import Any

import numpy as np
import pandas as pd

from .base_agent import AgentSignal, AgentSignalType, TradingAgent


class AnalysisAgent(TradingAgent):
    """Agent responsible for analyzing financial data"""

    def __init__(self, config: dict | None = None):
        super().__init__(name="AnalysisExpert", config=config)
        self.status = "initialized"

    def analyze_market_data(self, data: pd.DataFrame) -> dict[str, Any]:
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

    def analyze_portfolio(self, portfolio: dict[str, Any]) -> dict[str, Any]:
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

    def _analyze_confluence(self, features_df: pd.DataFrame) -> dict[str, Any]:
        closes = features_df.get("close")
        if closes is None or closes.empty or len(closes.dropna()) < 20:
            return {"confluence": "none", "signals": 0, "details": {}}

        close_series = closes.dropna()
        returns = close_series.pct_change().dropna()
        volume = features_df.get("volume")
        details = {}

        sma20 = close_series.rolling(20).mean()
        sma50 = close_series.rolling(50).mean() if len(close_series) >= 50 else None

        trend_bullish = sma20.iloc[-1] > sma50.iloc[-1] if sma50 is not None and not pd.isna(sma50.iloc[-1]) else None
        details["sma_trend"] = "bullish" if trend_bullish else ("bearish" if trend_bullish is False else "unknown")

        vol = float(returns.std() * np.sqrt(252))
        details["volatility"] = round(vol, 4)

        drawdown = float((close_series / close_series.cummax() - 1).min())
        details["drawdown"] = round(drawdown, 4)

        recent_return = float((close_series.iloc[-1] / close_series.iloc[-20] - 1)) if len(close_series) >= 20 else 0
        details["return_20"] = round(recent_return, 4)

        rsi_period = 14
        if len(close_series) > rsi_period:
            delta = close_series.diff()
            gain = delta.where(delta > 0, 0).rolling(rsi_period).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(rsi_period).mean()
            rs = gain / loss.replace(0, 1e-10)
            rsi = 100 - (100 / (1 + rs))
            current_rsi = float(rsi.iloc[-1])
        else:
            current_rsi = 50.0
        details["rsi"] = round(current_rsi, 2)

        volume_confirms = True
        if volume is not None and not volume.empty:
            vol_series = volume.dropna()
            if len(vol_series) >= 20:
                volume_confirms = vol_series.tail(5).mean() > vol_series.head(15).mean()
        details["volume_confirms"] = volume_confirms

        bullish_signals = 0
        bearish_signals = 0
        total_signals = 0

        if trend_bullish is True:
            bullish_signals += 1
        elif trend_bullish is False:
            bearish_signals += 1
        total_signals += 1

        if current_rsi < 35:
            bullish_signals += 1
        elif current_rsi > 65:
            bearish_signals += 1
        total_signals += 1

        if recent_return > 0.05:
            bullish_signals += 1
        elif recent_return < -0.05:
            bearish_signals += 1
        total_signals += 1

        if volume_confirms and trend_bullish:
            bullish_signals += 1
        elif volume_confirms and trend_bullish is False:
            bearish_signals += 1
        total_signals += 1

        details["bullish_signals"] = bullish_signals
        details["bearish_signals"] = bearish_signals
        details["total_signals"] = total_signals

        return {"confluence": "bullish" if bullish_signals > bearish_signals else ("bearish" if bearish_signals > bullish_signals else "mixed"), "signals": total_signals, "details": details}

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
                rationale="No data for analysis", metadata={},
            )

        confluence = self._analyze_confluence(features_df)
        details = confluence["details"]
        bullish = details.get("bullish_signals", 0)
        bearish = details.get("bearish_signals", 0)
        total = max(details.get("total_signals", 1), 1)

        agreement = max(bullish, bearish) / total

        if bullish > bearish and agreement >= 0.5:
            signal_type = AgentSignalType.BUY
            confidence = min(agreement * 0.9, 0.85)
            rationale = f"Bullish confluence: {bullish}/{total} signals (RSI={details['rsi']}, SMA={details['sma_trend']})"
        elif bearish > bullish and agreement >= 0.5:
            signal_type = AgentSignalType.SELL
            confidence = min(agreement * 0.9, 0.85)
            rationale = f"Bearish confluence: {bearish}/{total} signals (RSI={details['rsi']}, SMA={details['sma_trend']})"
        else:
            signal_type = AgentSignalType.NEUTRAL
            confidence = 0.0
            rationale = f"Mixed signals: {bullish}B/{bearish}S (RSI={details['rsi']})"

        return AgentSignal(
            agent_name=self.name, symbol=symbol,
            signal_type=signal_type, confidence=round(confidence, 4),
            rationale=rationale, metadata=confluence,
        )
