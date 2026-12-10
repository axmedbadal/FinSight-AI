#!/usr/bin/env python3
"""
Consensus Manager
=================

Coordinates the "Council of Experts" by aggregating signals from 
multiple specialized agents. Uses weighted voting and regime-specific 
adjustments to reach a final trading decision.

Author: FinSight AI
Date: 2026-05-17
"""

import logging
from typing import Any

from .base_agent import AgentSignal, AgentSignalType, TradingAgent


class ConsensusManager:
    """
    Manages multi-agent consensus and voting.
    """
    
    def __init__(self, agents: list[TradingAgent], config: dict | None = None):
        self.agents = {agent.name: agent for agent in agents}
        self.logger = logging.getLogger('consensus_manager')
        self._load_regime_boosts(config)
        self._load_pair_boosts(config)
        
    @staticmethod
    def _alias_agent_keyword(keyword: str) -> str:
        """Normalize config agent names to the actual *Expert agent names.

        config.json historically used names like `TrendAgent` /
        `MeanReversionAgent` / `VolatilityAgent` / `MomentumAgent`, which never
        substring-matched the live agents (`TrendExpert`, `MeanReversionExpert`,
        ...). Without aliasing, every configured regime/pair boost was dead.
        """
        k = (keyword or '').strip()
        aliases = {
            'TrendAgent': 'Trend',
            'MeanReversionAgent': 'MeanReversion',
            'VolatilityAgent': 'Volatility',
            'PredictionAgent': 'Prediction',
            'RecommendationAgent': 'Recommendation',
            'AnalysisAgent': 'Analysis',
            'SeasonalityAgent': 'Seasonality',
            'PairsTradingAgent': 'PairsTrading',
            'MomentumAgent': 'Trend',   # closest live proxy for momentum
            'VolBreakoutAgent': 'Volatility',
        }
        return aliases.get(k, k)

    def _load_regime_boosts(self, config: dict | None = None) -> None:
        """Load regime-specific agent boosts from config, with hardcoded fallback."""
        self.regime_boosts = {
            "TRENDING_UP": {"Trend": 1.5, "MeanReversion": 0.7, "Prediction": 1.3, "Analysis": 1.2},
            "TRENDING_DOWN": {"Trend": 1.5, "MeanReversion": 0.7, "Prediction": 1.3, "Analysis": 1.2},
            "SIDEWAYS": {"MeanReversion": 1.5, "Trend": 0.7, "Analysis": 1.2, "Recommendation": 1.2},
            "VOLATILE": {"Volatility": 1.5, "Recommendation": 1.3},
        }
        if config and "council_of_experts" in config:
            cfg_boosts = config["council_of_experts"].get("regime_boosts", {})
            if cfg_boosts:
                for regime, agent_boosts in cfg_boosts.items():
                    aliased = {self._alias_agent_keyword(a): m for a, m in agent_boosts.items()}
                    if regime in self.regime_boosts:
                        self.regime_boosts[regime].update(aliased)
                    else:
                        self.regime_boosts[regime] = dict(aliased)
                self.logger.debug(f"Loaded regime boosts from config: {self.regime_boosts}")

    def _load_pair_boosts(self, config: dict | None = None) -> None:
        """Load per-pair strategy boosts from config (v5.1 Section 2D).

        Each entry maps a symbol to a dict of agent_name -> multiplier.
        Entries for PairsTradingAgent are dicts with 'enabled'/'pair'/'pairs'
        and are treated as a boost of 1.0 (enabled) or 0.0 (disabled) — the
        pair routing itself is handled by the PairsTradingAgent.
        """
        self.pair_boosts: dict[str, dict[str, float]] = {}
        if config and "pair_strategy_boosts" in config:
            for symbol, boosts in config["pair_strategy_boosts"].items():
                clean: dict[str, float] = {}
                for agent_name, value in boosts.items():
                    if isinstance(value, (int, float)):
                        clean[self._alias_agent_keyword(agent_name)] = float(value)
                    elif isinstance(value, dict):
                        # PairsTradingAgent entry — enabled/disabled
                        clean[self._alias_agent_keyword(agent_name)] = 1.0 if value.get("enabled", True) else 0.0
                self.pair_boosts[symbol] = clean
            self.logger.debug(f"Loaded pair boosts: {self.pair_boosts}")
        
    def aggregate_signals(self, 
                          signals: list[AgentSignal], 
                          market_regime: str = "UNKNOWN",
                          symbol: str | None = None) -> dict[str, Any]:
        """
        Aggregate signals from multiple agents and determine consensus.

        Applies both regime-specific boosts (Section 2C) and per-pair
        strategy boosts (Section 2D) to agent weights.
        """
        if not signals:
            return {'consensus': AgentSignalType.NEUTRAL, 'confidence': 0.0, 'agreement': 0.0}
            
        total_weight = 0.0
        weighted_score = 0.0
        agent_votes = {AgentSignalType.BUY: 0, AgentSignalType.SELL: 0, AgentSignalType.NEUTRAL: 0}
        
        # Calculate weighted consensus
        for signal in signals:
            agent = self.agents.get(signal.agent_name)
            if not agent:
                continue
                
            # Base weight from agent performance
            weight = agent.weight
            
            # Regime-specific weighting boosts (from config or hardcoded defaults)
            regime_rules = self.regime_boosts.get(market_regime, {})
            for keyword, multiplier in regime_rules.items():
                if keyword in agent.name:
                    weight *= multiplier
                    break

            # Per-pair strategy boosts (v5.1 Section 2D)
            if symbol and symbol in self.pair_boosts:
                pair_rules = self.pair_boosts[symbol]
                for agent_keyword, multiplier in pair_rules.items():
                    if agent_keyword in agent.name:
                        weight *= multiplier
                        break
            
            total_weight += weight
            weighted_score += signal.signal_type.value * signal.confidence * weight
            agent_votes[signal.signal_type] += 1
            
        # Determine final consensus
        normalized_score = weighted_score / total_weight if total_weight > 0 else 0
        
        # Calculate agreement level (percentage of agents agreeing on the direction)
        majority_votes = max(agent_votes[AgentSignalType.BUY], agent_votes[AgentSignalType.SELL])
        agreement_level = majority_votes / len(signals) if signals else 0
        
        # Determine consensus type
        consensus_type = AgentSignalType.NEUTRAL
        if normalized_score > 0.15 and agent_votes[AgentSignalType.BUY] > agent_votes[AgentSignalType.SELL]:
            consensus_type = AgentSignalType.BUY
        elif normalized_score < -0.15 and agent_votes[AgentSignalType.SELL] > agent_votes[AgentSignalType.BUY]:
            consensus_type = AgentSignalType.SELL

        # Agreement-weighted conviction (AUDIT_FIXES §18).
        # The old confidence — abs(mean score across ALL experts) — let NEUTRAL
        # votes dilute conviction into the denominator (1 confident voter out of
        # 6 -> ~0.23), which made the 0.5 execution gate unreachable. Confidence
        # is now the voting experts' own weighted mean, scaled by the share of
        # the council that actually voted: NEUTRAL abstentions no longer dilute
        # conviction, but a lone voter still cannot clear the gate.
        voting_signals = [s for s in signals if s.signal_type != AgentSignalType.NEUTRAL]
        voting_weight = 0.0
        voting_score = 0.0
        for signal in voting_signals:
            agent = self.agents.get(signal.agent_name)
            if not agent:
                continue
            weight = agent.weight
            regime_rules = self.regime_boosts.get(market_regime, {})
            for keyword, multiplier in regime_rules.items():
                if keyword in agent.name:
                    weight *= multiplier
                    break
            if symbol and symbol in self.pair_boosts:
                pair_rules = self.pair_boosts[symbol]
                for agent_keyword, multiplier in pair_rules.items():
                    if agent_keyword in agent.name:
                        weight *= multiplier
                        break
            voting_weight += weight
            voting_score += signal.signal_type.value * signal.confidence * weight
        voting_mean = voting_score / voting_weight if voting_weight > 0 else 0.0
        voting_share = len(voting_signals) / len(signals) if signals else 0.0
        conviction = abs(voting_mean) * voting_share

        self.logger.info(
            f"Consensus for {symbol or 'all'}: score={normalized_score:.3f} "
            f"BUY={agent_votes[AgentSignalType.BUY]} SELL={agent_votes[AgentSignalType.SELL]} "
            f"NEUTRAL={agent_votes[AgentSignalType.NEUTRAL]} -> {consensus_type.name}"
        )
            
        return {
            'consensus': consensus_type,
            # Agreement-weighted conviction (AUDIT_FIXES §18) — see block above.
            'confidence': conviction,
            'agreement': agreement_level,
            'votes': agent_votes,
            'weighted_score': normalized_score,
            'rationales': [f"{s.agent_name}: {s.rationale}" for s in signals if s.signal_type != AgentSignalType.NEUTRAL]
        }

    def get_agent_status(self) -> list[dict[str, Any]]:
        """Return status for all managed agents."""
        return [agent.get_status() for agent in self.agents.values()]
