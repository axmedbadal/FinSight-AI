#!/usr/bin/env python3
"""
Trend Following Agent
=====================

Specialized agent focusing on momentum and trend-following strategies.
Excels in trending market regimes (Bull/Bear).

Author: FinSight AI
Date: 2026-05-17
"""


import pandas as pd

from finsight_ai.core.config import settings as _cfg

from .base_agent import AgentSignal, AgentSignalType, TradingAgent


class TrendAgent(TradingAgent):
    """
    Expert in identifying and following price momentum.
    """
    
    def __init__(self, config: dict | None = None):
        super().__init__(name="TrendExpert", config=config)
        
    def generate_signal(self, 
                        features_df: pd.DataFrame, 
                        sentiment_score: float = 0.0,
                        market_regime: str = "UNKNOWN",
                        ml_score: float = 0.0) -> AgentSignal:
        """
        Analyze trends using EMA and MACD.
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
        
        # We need technical indicators. If they aren't in features_df, we'd calculate them.
        # Assuming they are pre-calculated by FeatureEngineer
        
        # 1. EMA Crossover check (e.g., EMA20 vs EMA50)
        ema_fast = features_df['ema_20'].iloc[-1] if 'ema_20' in features_df.columns else 0
        ema_slow = features_df['ema_50'].iloc[-1] if 'ema_50' in features_df.columns else 0
        
        # 2. MACD check
        macd = features_df['macd'].iloc[-1] if 'macd' in features_df.columns else 0
        macd_signal = features_df['signal'].iloc[-1] if 'signal' in features_df.columns else 0
        
        # Determine Signal
        signal_type = AgentSignalType.NEUTRAL
        confidence = 0.0
        rationale_parts = []
        
        # Logic: Fast EMA > Slow EMA and MACD > Signal = Bullish
        if ema_fast > ema_slow and macd > macd_signal:
            signal_type = AgentSignalType.BUY
            confidence = 0.7 + (0.1 if sentiment_score > 0 else -0.1)
            rationale_parts.append("Golden crossover with bullish MACD")
        elif ema_fast < ema_slow and macd < macd_signal:
            signal_type = AgentSignalType.SELL
            confidence = 0.7 + (0.1 if sentiment_score < 0 else -0.1)
            rationale_parts.append("Death crossover with bearish MACD")
            
        # Boost confidence if it matches the regime
        if (signal_type == AgentSignalType.BUY and market_regime == _cfg.REGIME_TRENDING_UP) or \
           (signal_type == AgentSignalType.SELL and market_regime == _cfg.REGIME_TRENDING_DOWN):
            confidence = min(1.0, confidence + 0.15)
            rationale_parts.append(f"Aligned with {market_regime} regime")
            
        return AgentSignal(
            agent_name=self.name,
            symbol=symbol,
            signal_type=signal_type,
            confidence=max(0.0, min(1.0, confidence)),
            rationale="; ".join(rationale_parts) if rationale_parts else "No clear trend detected",
            metadata={
                'ema_fast': ema_fast,
                'ema_slow': ema_slow,
                'macd': macd,
                'regime_alignment': market_regime in [_cfg.REGIME_TRENDING_UP, _cfg.REGIME_TRENDING_DOWN]
            }
        )
