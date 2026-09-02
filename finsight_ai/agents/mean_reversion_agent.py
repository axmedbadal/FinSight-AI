#!/usr/bin/env python3
"""
Mean Reversion Agent
====================

Specialized agent focusing on overbought/oversold levels and mean reversion.
Excels in ranging (Sideways) market regimes.

Author: FinSight AI
Date: 2026-05-17
"""


import pandas as pd

from finsight_ai.core.config import settings as app_settings

from .base_agent import AgentSignal, AgentSignalType, TradingAgent


class MeanReversionAgent(TradingAgent):
    """
    Expert in identifying price extremes and reversal points.
    """
    
    def __init__(self, config: dict | None = None):
        super().__init__(name="MeanReversionExpert", config=config)
        
    def generate_signal(self, 
                        features_df: pd.DataFrame, 
                        sentiment_score: float = 0.0,
                        market_regime: str = "UNKNOWN",
                        ml_score: float = 0.0) -> AgentSignal:
        """
        Analyze price levels using RSI and Bollinger Bands.
        """
        if features_df is None or features_df.empty:
            return AgentSignal(
                agent_name=self.name,
                symbol="UNKNOWN",
                signal_type=AgentSignalType.NEUTRAL,
                confidence=0.0,
                rationale="No technical features available",
                metadata={'regime_alignment': False}
            )
            
        symbol = features_df.get('symbol', ['UNKNOWN'])[0]
        
        # 1. RSI check
        rsi = features_df['rsi'].iloc[-1] if 'rsi' in features_df.columns else 50
        
        # 2. Bollinger Bands check
        close = features_df['close'].iloc[-1] if 'close' in features_df.columns else 0.0
        bb_upper = features_df['bb_upper'].iloc[-1] if 'bb_upper' in features_df.columns else close * 1.1
        bb_lower = features_df['bb_lower'].iloc[-1] if 'bb_lower' in features_df.columns else close * 0.9
        
        # Determine Signal
        signal_type = AgentSignalType.NEUTRAL
        confidence = 0.0
        rationale_parts = []
        
        is_oversold = rsi < app_settings.RSI_OVERSOLD_SOFT
        is_overbought = rsi > app_settings.RSI_OVERBOUGHT_SOFT
        below_lower_bb = close < bb_lower
        above_upper_bb = close > bb_upper

        # BUY conditions (oversold)
        if is_oversold and below_lower_bb:
            signal_type = AgentSignalType.BUY
            confidence = 0.7
            rationale_parts.append(f"Oversold: RSI={rsi:.1f} + below lower BB")
        elif is_oversold:
            signal_type = AgentSignalType.BUY
            confidence = 0.6
            rationale_parts.append(f"Oversold: RSI={rsi:.1f}")
        # SELL conditions (overbought) — checked before pure-BB buy to prevent
        # RSI-overbought + price-below-BB from incorrectly firing BUY
        elif is_overbought and above_upper_bb:
            signal_type = AgentSignalType.SELL
            confidence = 0.7
            rationale_parts.append(f"Overbought: RSI={rsi:.1f} + above upper BB")
        elif is_overbought:
            signal_type = AgentSignalType.SELL
            confidence = 0.6
            rationale_parts.append(f"Overbought: RSI={rsi:.1f}")
        elif below_lower_bb:
            signal_type = AgentSignalType.BUY
            confidence = 0.5
            rationale_parts.append(f"Below lower Bollinger Band (RSI={rsi:.1f})")
        elif above_upper_bb:
            signal_type = AgentSignalType.SELL
            confidence = 0.5
            rationale_parts.append(f"Above upper Bollinger Band (RSI={rsi:.1f})")
            
        # Boost confidence if it's a sideways market
        if market_regime == app_settings.REGIME_SIDEWAYS:
            confidence = min(1.0, confidence + 0.2)
            rationale_parts.append("High confidence reversal in sideways market")
        elif market_regime in [app_settings.REGIME_TRENDING_UP, app_settings.REGIME_TRENDING_DOWN]:
            if signal_type != AgentSignalType.NEUTRAL:
                confidence *= 0.7
                rationale_parts.append(f"Warning: Counter-trend in {market_regime}")
            
        return AgentSignal(
            agent_name=self.name,
            symbol=symbol,
            signal_type=signal_type,
            confidence=max(0.0, min(1.0, confidence)),
            rationale="; ".join(rationale_parts) if rationale_parts else "Price within normal bounds",
            metadata={
                'rsi': rsi,
                'bb_position': (close - bb_lower) / (bb_upper - bb_lower) if (bb_upper - bb_lower) != 0 else 0.5,
                'regime_alignment': market_regime == "SIDEWAYS"
            }
        )
