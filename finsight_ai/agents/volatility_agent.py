#!/usr/bin/env python3
"""
Volatility & Breakout Agent
===========================

Specialized agent focusing on volatility spikes and price breakouts.
Excels in Volatile regimes or when transitions occur.

Author: FinSight AI
Date: 2026-05-17
"""


import pandas as pd

from finsight_ai.core.config import settings as _cfg

from .base_agent import AgentSignal, AgentSignalType, TradingAgent


class VolatilityAgent(TradingAgent):
    """
    Expert in identifying volatility patterns and breakouts.
    """
    
    def __init__(self, config: dict | None = None):
        super().__init__(name="VolatilityExpert", config=config)
        
    def generate_signal(self, 
                        features_df: pd.DataFrame, 
                        sentiment_score: float = 0.0,
                        market_regime: str = "UNKNOWN",
                        ml_score: float = 0.0) -> AgentSignal:
        """
        Analyze volatility using ATR and volume.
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
        
        # 1. ATR / Volatility check
        atr = features_df['atr'].iloc[-1] if 'atr' in features_df.columns else 0
        avg_atr = features_df['atr'].tail(20).mean() if 'atr' in features_df.columns else 0
        
        # 2. Volume Spike check
        volume = features_df['volume'].iloc[-1] if 'volume' in features_df.columns else 0
        avg_volume = features_df['volume'].tail(20).mean() if 'volume' in features_df.columns else 0
        
        # 3. Price change
        price_change = 0.0
        if 'close' in features_df.columns and len(features_df) >= 2:
            prev_close = features_df['close'].iloc[-2]
            curr_close = features_df['close'].iloc[-1]
            if prev_close != 0:
                price_change = curr_close / prev_close - 1
        
        # Determine Signal
        signal_type = AgentSignalType.NEUTRAL
        confidence = 0.0
        rationale_parts = []
        
        curr_close_val = features_df['close'].iloc[-1] if 'close' in features_df.columns else 0
        
        # Logic: Volatility Breakout (Price change > 1.5 * ATR and Volume Spike)
        if avg_volume > 0 and curr_close_val > 0 and volume > 1.5 * avg_volume and abs(price_change) > (atr / curr_close_val):
            signal_type = AgentSignalType.BUY if price_change > 0 else AgentSignalType.SELL
            confidence = 0.75
            rationale_parts.append(f"Volatility breakout with volume spike ({volume/avg_volume:.1f}x avg)")
        # Logic: Volatility Squeeze (Low ATR relative to average)
        elif atr < 0.7 * avg_atr:
            rationale_parts.append("Volatility squeeze detected - preparing for breakout")
            # Don't give a signal yet, just monitor
            
        # Boost confidence if regime is Volatile
        if market_regime == _cfg.REGIME_VOLATILE:
            confidence = min(1.0, confidence + 0.1)
            rationale_parts.append("Confirmed by high volatility environment")
            
        return AgentSignal(
            agent_name=self.name,
            symbol=symbol,
            signal_type=signal_type,
            confidence=max(0.0, min(1.0, confidence)),
            rationale="; ".join(rationale_parts) if rationale_parts else "Volatility within normal range",
            metadata={
                'atr_ratio': atr / avg_atr if avg_atr != 0 else 1.0,
                'volume_ratio': volume / avg_volume if avg_volume != 0 else 1.0,
                'regime_alignment': market_regime == _cfg.REGIME_VOLATILE
            }
        )
