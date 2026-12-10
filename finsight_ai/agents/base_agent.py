#!/usr/bin/env python3
"""
Base Trading Agent
==================

Abstract base class for all specialized trading experts in the 
Council of Experts architecture.

Author: FinSight AI
Date: 2026-05-17
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Any

import pandas as pd


class AgentSignalType(Enum):
    BUY = 1
    SELL = -1
    NEUTRAL = 0

@dataclass
class AgentSignal:
    agent_name: str
    symbol: str
    signal_type: AgentSignalType
    confidence: float  # 0.0 to 1.0
    rationale: str
    metadata: dict[str, Any]

class TradingAgent(ABC):
    """
    Abstract base class for specialized trading agents.
    """
    
    def __init__(self, name: str, config: dict | None = None):
        self.name = name
        self.config = config or {}
        self.performance_history: list[dict[str, Any]] = []
        self.weight = 1.0  # Base weight
        # Apply configured base weight (config.json `agent_weights`) so the
        # council weights are actually configurable. Keys may use either the
        # `*Agent` or `*Expert` naming; we match on the shared stem.
        try:
            weights = self.config.get('agent_weights') or {}
            if isinstance(weights, dict) and weights:
                stem = name.replace('Expert', '').replace('Agent', '')
                for key, w in weights.items():
                    k_stem = str(key).replace('Expert', '').replace('Agent', '')
                    if k_stem == stem and isinstance(w, (int, float)):
                        self.weight = float(w)
                        break
        except Exception:
            pass
        
    @abstractmethod
    def generate_signal(self, 
                        features_df: pd.DataFrame, 
                        sentiment_score: float = 0.0,
                        market_regime: str = "UNKNOWN",
                        ml_score: float = 0.0) -> AgentSignal:
        """
        Generate a trading signal based on data and context.
        """

    def update_performance(self, success: bool, impact: float = 1.0) -> None:
        """
        Update agent performance metrics.
        """
        self.performance_history.append({
            'success': success,
            'impact': impact,
            'timestamp': pd.Timestamp.now()
        })
        
        # Keep only last 100 entries
        self.performance_history = self.performance_history[-100:]
        
        # Update weight based on win rate
        if len(self.performance_history) >= 10:
            win_rate = sum(1 for p in self.performance_history if p['success']) / len(self.performance_history)
            # Adjust weight: base 1.0, scales with win rate
            self.weight = 0.5 + win_rate

    def get_status(self) -> dict[str, Any]:
        """Return agent health and performance status."""
        win_rate = 0.0
        if self.performance_history:
            win_rate = sum(1 for p in self.performance_history if p['success']) / len(self.performance_history)
            
        return {
            'name': self.name,
            'weight': self.weight,
            'win_rate': win_rate,
            'signals_count': len(self.performance_history)
        }
