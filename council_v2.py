"""
Council of Experts v2 — Hierarchical consensus with SignalIntegrityGate.

15 specialized agents organized into committees, all signals validated
through the mandatory integrity gate before reaching final council consensus.
Includes agent auto-disable based on trailing performance.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

import pandas as pd

from alpha_filters import apply_alpha_filters
from ensemble_diversity_tracker import EnsembleDiversityTracker
from hierarchical_consensus_manager import HierarchicalConsensusManager
from signal_integrity_gate import (
    REGIME_PERMISSIONS,
    SignalIntegrityGate,
)

logger = logging.getLogger(__name__)

# Sentinel distinguishing "meta probability not supplied" from an explicit
# ``None`` (which must fail closed at the gate).
_META_UNSET: Any = object()


class Committee(str, Enum):
    TECHNICAL = "technical"
    EXECUTION = "execution"
    ML = "ml"
    SENTIMENT = "sentiment"


COMMITTEE_MAP: dict[str, Committee] = {
    "MomentumAgent": Committee.TECHNICAL,
    "MeanReversionAgent": Committee.TECHNICAL,
    "VolBreakoutAgent": Committee.TECHNICAL,
    "ScalperAgent": Committee.TECHNICAL,
    "PatternRecogAgent": Committee.TECHNICAL,
    "SeasonalityAgent": Committee.TECHNICAL,
    "SmartRouterAgent": Committee.EXECUTION,
    "MarketMakerAgent": Committee.EXECUTION,
    "TWAPAgent": Committee.EXECUTION,
    "VWAPAgent": Committee.EXECUTION,
    "PairsTradingAgent": Committee.ML,
    "DLAnalysisAgent": Committee.ML,
    "DRLAgent": Committee.ML,
    "AdaptiveGAAgent": Committee.ML,
    "SentimentAgent": Committee.SENTIMENT,
}

COMMITTEE_WEIGHTS: dict[Committee, float] = {
    Committee.TECHNICAL: 1.0,
    Committee.EXECUTION: 0.8,
    Committee.ML: 0.9,
    Committee.SENTIMENT: 0.6,
}


@dataclass
class AgentPerformance:
    name: str
    committee: Committee
    total_signals: int = 0
    passed_gate: int = 0
    rejected_gate: int = 0
    consensus_agreed: int = 0
    consensus_disagreed: int = 0
    win_rate: float = 0.0
    disabled: bool = False
    disabled_at: str | None = None
    last_signal_at: str | None = None


@dataclass
class CouncilSignal:
    symbol: str
    direction: str
    confidence: float
    agreement_pct: float
    committee_votes: dict[str, dict[str, Any]]
    passed_gate_count: int
    total_agents: int
    rejected_agents: list[str]
    timestamp: str = ""
    diversity: dict[str, Any] | None = None
    # Per-agent attribution: agent_name -> {direction, confidence,
    # gate_passed, reason, ...}. Populated for every council member.
    agent_signals: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Snapshot of cumulative gate counters at evaluation time.
    gate_stats: dict[str, int] = field(default_factory=dict)
    meta_prob: float | None = None
    regime: str = ""


def _rsi_signal(close: pd.Series) -> tuple[str, float]:
    from finsight_ai.core import indicators
    from finsight_ai.core.config import settings as _cfg
    rsi = indicators.calculate_rsi(close)
    val = float(rsi.iloc[-1]) if not rsi.empty else 50
    if val < _cfg.RSI_OVERSOLD:
        return "BUY", max(0.5, 1.0 - val / 100)
    elif val > _cfg.RSI_OVERBOUGHT:
        return "SELL", max(0.5, val / 100)
    return "NEUTRAL", 0.0


def _macd_signal(close: pd.Series) -> tuple[str, float]:
    from finsight_ai.core import indicators
    result = indicators.calculate_macd(close)
    macd_line = result["macd"]
    signal_line = result["signal"]
    if len(macd_line) >= 2 and len(signal_line) >= 2:
        if macd_line.iloc[-1] > signal_line.iloc[-1] and macd_line.iloc[-2] <= signal_line.iloc[-2]:
            return "BUY", 0.65
        elif macd_line.iloc[-1] < signal_line.iloc[-1] and macd_line.iloc[-2] >= signal_line.iloc[-2]:
            return "SELL", 0.65
    return "NEUTRAL", 0.0


def _bb_signal(close: pd.Series, high: pd.Series, low: pd.Series) -> tuple[str, float]:
    from finsight_ai.core import indicators
    bands = indicators.calculate_bollinger_bands(close)
    price = float(close.iloc[-1]) if not close.empty else 0
    if price <= float(bands["bb_lower"].iloc[-1]):
        return "BUY", 0.7
    elif price >= float(bands["bb_upper"].iloc[-1]):
        return "SELL", 0.7
    return "NEUTRAL", 0.0


def _atr_volatility(high: pd.Series, low: pd.Series, close: pd.Series) -> float:
    from finsight_ai.core import indicators
    atr = indicators.calculate_atr(high, low, close)
    return float(atr.iloc[-1]) if not atr.empty else 0.0


class CouncilOrchestrator:
    """
    Orchestrates the 15-agent council with:
      - Per-agent signal generation via registered functions
      - SignalIntegrityGate validation on every signal
      - Committee-level aggregation
      - Council-level consensus
      - Agent auto-disable based on trailing performance
    """

    def __init__(
        self,
        symbols: list[str],
        timeframes: list[str],
        meta_labeler_fn: Callable | None = None,
        gate: SignalIntegrityGate | None = None,
        disable_threshold_wr: float = 0.68,
        disable_min_signals: int = 30,
    ):
        self.symbols = symbols
        self.timeframes = timeframes
        self.meta_labeler_fn = meta_labeler_fn
        self.gate = gate or SignalIntegrityGate()
        self.disable_threshold_wr = disable_threshold_wr
        self.disable_min_signals = disable_min_signals

        self.agents: dict[str, AgentPerformance] = {}
        self._init_agents()

        self._gate_stats = {"total": 0, "passed": 0, "rejected": 0}
        self._hcm = HierarchicalConsensusManager()
        self.diversity_tracker = EnsembleDiversityTracker()
        self._tls = threading.local()
        self._stats_lock = threading.Lock()

    @property
    def _current_symbol(self) -> str:
        return getattr(self._tls, "symbol", "UNKNOWN")

    @_current_symbol.setter
    def _current_symbol(self, value: str) -> None:
        self._tls.symbol = value

    @property
    def _current_timeframe(self) -> str:
        return getattr(self._tls, "timeframe", "1h")

    @_current_timeframe.setter
    def _current_timeframe(self, value: str) -> None:
        self._tls.timeframe = value

    def _init_agents(self):
        for name in REGIME_PERMISSIONS:
            committee = COMMITTEE_MAP.get(name, Committee.TECHNICAL)
            self.agents[name] = AgentPerformance(name=name, committee=committee)

    @property
    def active_agents(self) -> list[str]:
        return [n for n, a in self.agents.items() if not a.disabled]

    @property
    def disabled_agents(self) -> list[str]:
        return [n for n, a in self.agents.items() if a.disabled]

    def _get_signal_fn(self, agent_type: str) -> Callable:
        """Map agent_type to its signal generation function."""
        fns = {
            "MomentumAgent": self._momentum_signal,
            "MeanReversionAgent": self._mean_reversion_signal,
            "VolBreakoutAgent": self._vol_breakout_signal,
            "ScalperAgent": self._scalper_signal,
            "SeasonalityAgent": self._seasonality_signal,
            "SmartRouterAgent": self._smart_router_signal,
            "MarketMakerAgent": self._market_maker_signal,
            "TWAPAgent": self._twap_signal,
            "VWAPAgent": self._vwap_signal,
            "PairsTradingAgent": self._pairs_trading_signal,
            "DLAnalysisAgent": self._dl_analysis_signal,
            "PatternRecogAgent": self._pattern_recog_signal,
            "SentimentAgent": self._sentiment_signal,
            "DRLAgent": self._drl_signal,
            "AdaptiveGAAgent": self._adaptive_ga_signal,
        }
        return fns.get(agent_type, self._neutral_signal)

    def evaluate(
        self,
        symbol: str,
        timeframe: str,
        features: pd.DataFrame,
        regime: str,
        sentiment: float = 0.0,
        market_data: Any = None,
        tf_directions: dict[str, str] | None = None,
        meta_prob: float | None | object = _META_UNSET,
    ) -> CouncilSignal:
        """
        Full council evaluation: all agents → gate → committee → council.

        ``meta_prob`` may be supplied directly (per-call, thread-safe). When
        omitted, the configured ``meta_labeler_fn`` is consulted. Passing an
        explicit ``None`` means "no calibrated meta-label" and fails closed.
        """

        class _MarketData:
            def __init__(self, ts, atr_val, price):
                self.timestamp = ts
                self.atr = atr_val
                self.price = price

        if market_data is None:
            atr_val = _atr_volatility(features["high"], features["low"], features["close"]) if not features.empty else 0
            last_close = float(features["close"].iloc[-1]) if not features.empty else 0
            ts = datetime.now(timezone.utc)
            # Prefer the actual observation time carried by the feature frame
            # so the gate's freshness check validates the data, not the clock.
            if not features.empty:
                try:
                    if isinstance(features.index, pd.DatetimeIndex):
                        ts = features.index[-1].to_pydatetime()
                    elif "timestamp" in features.columns:
                        ts = pd.Timestamp(features["timestamp"].iloc[-1]).to_pydatetime()
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=timezone.utc)
                    else:
                        ts = ts.astimezone(timezone.utc)
                except Exception:
                    ts = datetime.now(timezone.utc)
            market_data = _MarketData(
                ts=ts,
                atr_val=atr_val,
                price=last_close,
            )

        if meta_prob is _META_UNSET:
            try:
                meta_prob = self.meta_labeler_fn() if self.meta_labeler_fn else None
            except Exception:
                # Missing/broken prediction metadata must reject at the gate,
                # not crash the council or be silently interpreted as a pass.
                logger.exception("Meta-labeler prediction failed")
                meta_prob = None
        elif meta_prob is not None:
            try:
                meta_prob = float(meta_prob)
            except (TypeError, ValueError):
                meta_prob = None

        # Mutable per-thread context (seasonality/pairs agents read these).
        self._current_symbol = symbol
        self._current_timeframe = timeframe
        tf_dirs = dict(tf_directions or {})
        close = features["close"] if not features.empty else pd.Series()
        high = features["high"] if not features.empty else pd.Series()
        low = features["low"] if not features.empty else pd.Series()
        volume = features["volume"] if not features.empty else pd.Series()

        agent_signal_details: dict[str, dict] = {}
        validated: dict[str, tuple[str, float]] = {}
        passed_count = 0
        rejected_list = []
        round_total = 0
        round_rejected = 0

        for agent_name in list(self.active_agents):
            perf = self.agents[agent_name]

            try:
                sig_fn = self._get_signal_fn(agent_name)
                direction, confidence = sig_fn(close, high, low, volume, features, sentiment, regime)
            except Exception:
                # A crashed agent is NOT the same as an agent that found no
                # signal. Record it distinctly and log the traceback so the
                # failure is attributable instead of silently becoming a
                # neutral vote.
                logger.exception("Agent %s failed during council evaluation", agent_name)
                agent_signal_details[agent_name] = {
                    "direction": "NEUTRAL",
                    "confidence": 0.0,
                    "gate_passed": False,
                    "reason": "agent_error",
                }
                continue

            if confidence == 0:
                agent_signal_details[agent_name] = {"direction": "NEUTRAL", "confidence": 0.0, "gate_passed": False, "reason": "no_signal"}
                continue

            vol = float(volume.iloc[-1]) if not volume.empty else 0
            avg_vol = float(volume.tail(50).mean()) if len(volume) >= 50 else vol

            is_non_neutral = direction != "NEUTRAL"
            signal_attrs = _SignalAttrs(
                volume=vol,
                avg_volume=max(avg_vol, 1),
                entry_price=market_data.price,
                stop_loss_pct=0.02,
                timeframe=timeframe,
                tf_directions=tf_dirs,
                agent_type=agent_name,
                confidence=min(confidence, 1.0),
                confirmations={
                    "technical": {"confirmed": is_non_neutral},
                    "signal_analysis": {"confirmed": is_non_neutral},
                },
            )

            validation = self.gate.validate(signal_attrs, market_data, regime, meta_prob)
            round_total += 1
            perf.last_signal_at = datetime.now(timezone.utc).isoformat()
            perf.total_signals += 1

            if validation.passed:
                perf.passed_gate += 1
                passed_count += 1
                adj_conf, alpha_meta = apply_alpha_filters(
                    confidence, direction, features, market_data,
                    liquidation_heat=float(features["liquidation_heat"].iloc[-1]) if not features.empty and "liquidation_heat" in features.columns else 0.0,
                    ofi_score=0.0, funding_rate=0.0,
                )
                validated[agent_name] = (direction, adj_conf)
                agent_signal_details[agent_name] = {
                    "direction": direction,
                    "confidence": adj_conf,
                    "gate_passed": True,
                    "reason": "",
                    "alpha_filters": alpha_meta,
                }
            else:
                perf.rejected_gate += 1
                round_rejected += 1
                rejected_list.append(agent_name)
                agent_signal_details[agent_name] = {
                    "direction": direction,
                    "confidence": confidence,
                    "gate_passed": False,
                    "reason": validation.rejected_by,
                }
                continue

        self._evaluate_auto_disable()

        diversity_snapshot = self.diversity_tracker.record(agent_signal_details)

        result = self._hcm.aggregate(validated, {})
        with self._stats_lock:
            self._gate_stats["total"] += round_total
            self._gate_stats["passed"] += passed_count
            self._gate_stats["rejected"] += round_rejected
            gate_stats_snapshot = dict(self._gate_stats)
        council = CouncilSignal(
            symbol=symbol,
            direction=result.direction,
            confidence=result.confidence,
            agreement_pct=result.agreement_pct,
            committee_votes={c: {"direction": v.direction, "confidence": v.confidence, "members": v.agent_count} for c, v in result.committee_votes.items()},
            passed_gate_count=passed_count,
            total_agents=len(self.agents),
            rejected_agents=rejected_list,
            timestamp=result.timestamp,
            diversity={
                "entropy": diversity_snapshot.entropy,
                "agreement_pct": diversity_snapshot.agreement_pct,
                "herding": diversity_snapshot.herding,
                "direction_counts": diversity_snapshot.direction_counts,
            },
            agent_signals=agent_signal_details,
            gate_stats=gate_stats_snapshot,
            meta_prob=meta_prob,
            regime=regime,
        )
        return council

    def _evaluate_auto_disable(self):
        for name, perf in self.agents.items():
            if perf.disabled:
                continue
            if perf.total_signals < self.disable_min_signals:
                continue
            wr = perf.passed_gate / max(perf.total_signals, 1)
            perf.win_rate = wr
            if wr < self.disable_threshold_wr:
                perf.disabled = True
                perf.disabled_at = datetime.now(timezone.utc).isoformat()
                logger.info("Agent %s auto-disabled (gate pass rate %.1f%% < %.1f%%)",
                            name, wr * 100, self.disable_threshold_wr * 100)

    # ─── Agent signal functions ───

    def _neutral_signal(self, *args, **kwargs) -> tuple[str, float]:
        return "NEUTRAL", 0.0

    def _momentum_signal(self, close, high, low, volume, features, sentiment, regime) -> tuple[str, float]:
        dir_rsi, conf_rsi = _rsi_signal(close)
        dir_macd, conf_macd = _macd_signal(close)
        # RSI divergence overrides when present: weakening momentum in the
        # opposite direction is a higher-quality signal than plain RSI/MACD.
        if len(close) >= 2 * 5:
            from finsight_ai.core import indicators
            div = indicators.detect_rsi_divergence(close, high, low)
            if div['bullish'].iloc[-1]:
                return "BUY", max(0.7, conf_rsi * 0.5)
            if div['bearish'].iloc[-1]:
                return "SELL", max(0.7, conf_rsi * 0.5)
        if dir_macd != "NEUTRAL":
            return dir_macd, max(conf_macd, conf_rsi * 0.5)
        return dir_rsi, conf_rsi * 0.5

    def _mean_reversion_signal(self, close, high, low, volume, features, sentiment, regime) -> tuple[str, float]:
        dir_bb, conf_bb = _bb_signal(close, high, low)
        if dir_bb != "NEUTRAL":
            return dir_bb, conf_bb
        dir_rsi, conf_rsi = _rsi_signal(close)
        if dir_rsi != "NEUTRAL":
            return "BUY" if dir_rsi == "BUY" else "SELL", conf_rsi * 0.6
        return "NEUTRAL", 0.0

    def _vol_breakout_signal(self, close, high, low, volume, features, sentiment, regime) -> tuple[str, float]:
        tr = pd.concat([high - low, abs(high - close.shift(1)), abs(low - close.shift(1))], axis=1).max(axis=1)
        atr = tr.rolling(14).mean()
        if atr.empty or len(close) < 2:
            return "NEUTRAL", 0.0
        breakout = close.iloc[-1] > (close.iloc[-2] + atr.iloc[-1])
        breakdown = close.iloc[-1] < (close.iloc[-2] - atr.iloc[-1])
        if breakout:
            return "BUY", 0.7
        elif breakdown:
            return "SELL", 0.7
        return "NEUTRAL", 0.0

    def _scalper_signal(self, close, high, low, volume, features, sentiment, regime) -> tuple[str, float]:
        if len(close) < 3:
            return "NEUTRAL", 0.0
        micro = close.diff().tail(3)
        if all(m > 0 for m in micro):
            return "BUY", 0.55
        elif all(m < 0 for m in micro):
            return "SELL", 0.55
        return "NEUTRAL", 0.0

    def _seasonality_signal(self, close, high, low, volume, features, sentiment, regime) -> tuple[str, float]:
        if features is None or features.empty:
            return "NEUTRAL", 0.0
        from finsight_ai.agents.seasonality_agent import (
            WEEKLY_SEASONAL_BIAS,
            compute_seasonality,
        )
        now = datetime.now(timezone.utc)
        price_trend = 0.0
        funding_rate = 0.0
        if not close.empty and len(close) >= 20:
            price_trend = float(close.pct_change().dropna().tail(20).mean())
        if "funding_rate" in features.columns:
            funding_rate = float(features["funding_rate"].iloc[-1])
        symbol = getattr(self, "_current_symbol", "UNKNOWN")
        direction, confidence, _ = compute_seasonality(now, WEEKLY_SEASONAL_BIAS, price_trend, funding_rate=funding_rate, symbol=symbol)
        return direction, round(confidence, 4)

    def _smart_router_signal(self, close, high, low, volume, features, sentiment, regime) -> tuple[str, float]:
        vol_ratio = volume.iloc[-1] / volume.tail(20).mean() if len(volume) >= 20 else 1.0
        if vol_ratio > 2.0:
            dir_rsi, conf = _rsi_signal(close)
            return dir_rsi, conf * 0.5
        return "NEUTRAL", 0.0

    def _market_maker_signal(self, close, high, low, volume, features, sentiment, regime) -> tuple[str, float]:
        spread = ((high - low) / close).tail(10).mean() if len(close) >= 10 else 0
        if spread > 0.005:
            dir_bb, conf = _bb_signal(close, high, low)
            return dir_bb, conf * 0.4
        return "NEUTRAL", 0.0

    def _twap_signal(self, close, high, low, volume, features, sentiment, regime) -> tuple[str, float]:
        return self._momentum_signal(close, high, low, volume, features, sentiment, regime)

    def _vwap_signal(self, close, high, low, volume, features, sentiment, regime) -> tuple[str, float]:
        vwap_val = (volume * (high + low + close) / 3).cumsum() / volume.cumsum() if volume.sum() > 0 else close
        if not vwap_val.empty and not close.empty:
            deviation = (close.iloc[-1] - vwap_val.iloc[-1]) / vwap_val.iloc[-1]
            if deviation > 0.02:
                return "SELL", 0.6
            elif deviation < -0.02:
                return "BUY", 0.6
        return "NEUTRAL", 0.0

    def _pairs_trading_signal(self, close, high, low, volume, features, sentiment, regime) -> tuple[str, float]:
        if features is None or features.empty or "close" not in features.columns:
            return "NEUTRAL", 0.0
        if regime not in ("SIDEWAYS", "UNKNOWN"):
            return "NEUTRAL", 0.0
        symbol = getattr(self, "_current_symbol", None) or "UNKNOWN"
        import finsight_ai.agents.pairs_trading_agent as pta
        paired_symbols = pta.PAIR_MAP.get(symbol, [])
        if not paired_symbols:
            return "NEUTRAL", 0.0
        primary_close = features["close"]
        best_dir, best_conf = "NEUTRAL", 0.0
        for ps in paired_symbols:
            paired_df = pta._load_latest_csv(ps, getattr(self, "_current_timeframe", "1h"))
            if paired_df is None or "close" not in paired_df.columns:
                continue
            pair_key = f"{symbol}:{ps}"
            direction, confidence, _ = pta.compute_pair_signal(
                primary_close, paired_df["close"], pair_key=pair_key,
            )
            if confidence > best_conf:
                best_conf = confidence
                best_dir = direction
        return best_dir, round(best_conf, 4)

    def _dl_analysis_signal(self, close, high, low, volume, features, sentiment, regime) -> tuple[str, float]:
        dir_rsi, conf_rsi = _rsi_signal(close)
        dir_macd, conf_macd = _macd_signal(close)
        if dir_rsi == dir_macd and dir_rsi != "NEUTRAL":
            return dir_rsi, min(conf_rsi + conf_macd, 1.0) * 0.7
        return dir_macd, conf_macd * 0.4

    def _pattern_recog_signal(self, close, high, low, volume, features, sentiment, regime) -> tuple[str, float]:
        dir_bb, conf_bb = _bb_signal(close, high, low)
        dir_rsi, conf_rsi = _rsi_signal(close)
        if dir_bb == dir_rsi and dir_bb != "NEUTRAL":
            return dir_bb, max(conf_bb, conf_rsi) * 0.8
        return "NEUTRAL", 0.0

    def _sentiment_signal(self, close, high, low, volume, features, sentiment, regime) -> tuple[str, float]:
        if sentiment > 0.3:
            return "BUY", min(sentiment, 0.8)
        elif sentiment < -0.3:
            return "SELL", min(abs(sentiment), 0.8)
        return "NEUTRAL", 0.0

    def _drl_signal(self, close, high, low, volume, features, sentiment, regime) -> tuple[str, float]:
        logger.warning("DRLAgent is a stub — delegates to MACD with halved confidence. No actual DRL model loaded.")
        dir_macd, conf = _macd_signal(close)
        return dir_macd, conf * 0.5

    def _adaptive_ga_signal(self, close, high, low, volume, features, sentiment, regime) -> tuple[str, float]:
        logger.warning("AdaptiveGAAgent is a stub — delegates to RSI/MACD with regime gating. No actual GA model loaded.")
        dir_rsi, conf = _rsi_signal(close)
        if regime in ("TRENDING_UP", "TRENDING_DOWN"):
            dir_macd, conf_macd = _macd_signal(close)
            if dir_macd != "NEUTRAL":
                return dir_macd, conf_macd * 0.6
        return dir_rsi, conf * 0.4

    def get_status(self) -> dict[str, Any]:
        return {
            "agents": {n: {
                "committee": p.committee.value,
                "total_signals": p.total_signals,
                "passed_gate": p.passed_gate,
                "rejected_gate": p.rejected_gate,
                "win_rate": p.win_rate,
                "disabled": p.disabled,
                "disabled_at": p.disabled_at,
            } for n, p in self.agents.items()},
            "active_count": len(self.active_agents),
            "disabled_count": len(self.disabled_agents),
            "gate_stats": self._gate_stats,
        }

    def reset_performance(self, agent_name: str | None = None):
        if agent_name:
            if agent_name in self.agents:
                self.agents[agent_name] = AgentPerformance(name=agent_name, committee=self.agents[agent_name].committee)
        else:
            self._init_agents()
            self._gate_stats = {"total": 0, "passed": 0, "rejected": 0}
            self._hcm.reset_stats()


class _SignalAttrs:
    """Duck-typed signal object for SignalIntegrityGate compatibility."""
    def __init__(self, volume=0, avg_volume=1, entry_price=0, stop_loss_pct=0.02,
                 timeframe="15m", tf_directions=None, agent_type="Unknown",
                 confidence=0.0, confirmations=None):
        self.volume = volume
        self.avg_volume = avg_volume
        self.entry_price = entry_price
        self.stop_loss_pct = stop_loss_pct
        self.timeframe = timeframe
        self.tf_directions = tf_directions or {}
        self.agent_type = agent_type
        self.confidence = confidence
        self.confirmations = confirmations or {}
