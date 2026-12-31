"""
Signal Integrity Gate — mandatory validation for all agent signals.

Every signal MUST pass this gate before reaching consensus. The gate
enforces multi-timeframe alignment, regime permissions, data freshness,
confidence calibration, meta-labeler probability, and independent
confirmation requirements. No exceptions.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class Regime(str, Enum):
    TRENDING_UP = "TRENDING_UP"
    TRENDING_DOWN = "TRENDING_DOWN"
    SIDEWAYS = "SIDEWAYS"
    VOLATILE = "VOLATILE"
    UNKNOWN = "UNKNOWN"


# ──────────────────────────────────────────────
# MTF alignment rules — single source of truth
# ──────────────────────────────────────────────

MTF_RULES: dict[str, dict[str, Any]] = {
    "5m":  {"confirm_tfs": ["15m", "1h", "4h"], "min_agreement": 3},
    "15m": {"confirm_tfs": ["1h", "4h"],  "min_agreement": 2},
    "1h":  {"confirm_tfs": ["4h", "1d"],  "min_agreement": 2},
    "4h":  {"confirm_tfs": ["1d"],        "min_agreement": 1},
    "1d":  {"confirm_tfs": [],            "min_agreement": 0},
}

ADAPTIVE_CONFIDENCE_THRESHOLDS: dict[str, float] = {
    "TRENDING_UP":   0.65,
    "TRENDING_DOWN": 0.65,
    "SIDEWAYS":      0.75,
    "VOLATILE":      0.85,
    "UNKNOWN":       0.80,
}

REGIME_PERMISSIONS: dict[str, list[str]] = {
    "MeanReversionAgent":  ["SIDEWAYS"],
    "PairsTradingAgent":   ["SIDEWAYS"],
    "MomentumAgent":       ["TRENDING_UP", "TRENDING_DOWN"],
    "VolBreakoutAgent":    ["VOLATILE", "TRENDING_UP", "TRENDING_DOWN"],
    "ScalperAgent":        ["VOLATILE"],
    "SeasonalityAgent":    ["TRENDING_UP", "TRENDING_DOWN", "SIDEWAYS", "VOLATILE"],
    "SmartRouterAgent":    ["TRENDING_UP", "TRENDING_DOWN", "SIDEWAYS", "VOLATILE"],
    "MarketMakerAgent":    ["SIDEWAYS"],
    "TWAPAgent":           ["TRENDING_UP", "TRENDING_DOWN", "SIDEWAYS", "VOLATILE"],
    "VWAPAgent":           ["TRENDING_UP", "TRENDING_DOWN", "SIDEWAYS", "VOLATILE"],
    "DLAnalysisAgent":     ["TRENDING_UP", "TRENDING_DOWN", "SIDEWAYS", "VOLATILE"],
    "PatternRecogAgent":   ["TRENDING_UP", "TRENDING_DOWN", "SIDEWAYS", "VOLATILE"],
    "SentimentAgent":      ["TRENDING_UP", "TRENDING_DOWN", "SIDEWAYS", "VOLATILE"],
    "DRLAgent":            ["TRENDING_UP", "TRENDING_DOWN", "SIDEWAYS", "VOLATILE"],
    "AdaptiveGAAgent":     ["TRENDING_UP", "TRENDING_DOWN", "SIDEWAYS", "VOLATILE"],
}


# ──────────────────────────────────────────────
# Check results
# ──────────────────────────────────────────────


@dataclass
class CheckResult:
    name: str
    passed: bool
    reason: str = ""
    details: dict[str, Any] | None = None


@dataclass
class SignalValidation:
    passed: bool
    check_results: list[CheckResult]
    rejected_by: str | None = None
    gate_timestamp: str = ""

    def __post_init__(self) -> None:
        if not self.gate_timestamp:
            self.gate_timestamp = datetime.now(timezone.utc).isoformat()


# ──────────────────────────────────────────────
# Individual gate checks
# ──────────────────────────────────────────────


class VolumeCheck:
    """Reject if signal volume < threshold × average volume."""

    def __init__(self, threshold: float = 2.0):
        self.threshold = threshold

    def check(self, signal_volume: float, avg_volume: float) -> CheckResult:
        if avg_volume <= 0:
            return CheckResult("volume", False, "No average volume data")
        ratio = signal_volume / avg_volume
        passed = ratio >= self.threshold
        return CheckResult(
            "volume",
            passed,
            f"Volume ratio {ratio:.2f}x {'≥' if passed else '<'} {self.threshold:.1f}x",
            {"ratio": ratio, "threshold": self.threshold},
        )


class VolatilityNormalizationCheck:
    """Ensure signal thresholds are sized appropriately for current volatility."""

    def check(self, atr: float, entry_price: float, stop_distance_pct: float) -> CheckResult:
        if entry_price <= 0 or atr <= 0:
            return CheckResult("vol_normalization", False, "Invalid price or ATR")
        atr_pct = atr / entry_price
        passed = stop_distance_pct >= atr_pct * 0.5
        return CheckResult(
            "vol_normalization",
            passed,
            f"Stop {stop_distance_pct:.4%} vs ATR {atr_pct:.4%}",
            {"stop_pct": stop_distance_pct, "atr_pct": atr_pct},
        )


class MTFAlignmentCheck:
    """Verify that higher timeframe trends align with the primary signal."""

    def __init__(self, rules: dict[str, dict[str, Any]] | None = None):
        self.rules = rules or MTF_RULES

    def check(
        self,
        primary_tf: str,
        tf_directions: dict[str, str],
    ) -> CheckResult:
        rule = self.rules.get(primary_tf, self.rules["15m"])
        confirm_tfs = rule["confirm_tfs"]
        min_agreement = rule["min_agreement"]

        if not confirm_tfs:
            return CheckResult("mtf_alignment", True, "No confirmation TFs required")

        agreements = 0
        details = {}
        for tf in confirm_tfs:
            direction = tf_directions.get(tf, "none")
            aligned = direction == tf_directions.get(primary_tf, "unknown")
            if aligned:
                agreements += 1
            details[tf] = {"direction": direction, "aligned": aligned}

        passed = agreements >= min_agreement
        return CheckResult(
            "mtf_alignment",
            passed,
            f"MTF agreement {agreements}/{len(confirm_tfs)} (need {min_agreement})",
            {"agreements": agreements, "required": min_agreement, "details": details},
        )


class RegimeConsistencyCheck:
    """Reject if agent type is not permitted in current regime."""

    def __init__(self, permissions: dict[str, list[str]] | None = None):
        self.permissions = permissions or REGIME_PERMISSIONS

    def check(self, agent_type: str, regime: str) -> CheckResult:
        allowed = self.permissions.get(agent_type, None)
        if allowed is None:
            return CheckResult("regime", True, f"No regime restrictions for {agent_type}")
        passed = regime in allowed
        return CheckResult(
            "regime",
            passed,
            f"Agent {agent_type} {'permitted' if passed else 'NOT permitted'} in {regime}",
            {"agent_type": agent_type, "regime": regime, "allowed_regimes": allowed},
        )


class FreshnessCheck:
    """Reject if market data is stale."""

    # A 5-minute candle snapshot legitimately reflects the most recent candle
    # (up to ~5 minutes old). The old 5-second limit made every REST-built 5m
    # snapshot fail the gate. Allow two 5m periods; other timeframes keep the
    # configured 60s limit (callers can override ``max_age_ms`` explicitly).
    TIMEFRAME_MAX_AGE_MS: dict[str, int] = {"5m": 600_000}

    def __init__(self, max_age_ms: int = 60000):
        self.max_age_ms = max_age_ms

    def check(self, data_timestamp: datetime, signal_tf: str = "15m") -> CheckResult:
        max_age = self.TIMEFRAME_MAX_AGE_MS.get(signal_tf, self.max_age_ms)
        if data_timestamp.tzinfo is None:
            ts = data_timestamp.replace(tzinfo=timezone.utc)
        else:
            ts = data_timestamp.astimezone(timezone.utc)
        age_ms = (datetime.now(timezone.utc) - ts).total_seconds() * 1000
        passed = age_ms <= max_age
        return CheckResult(
            "freshness",
            passed,
            f"Data age {age_ms:.0f}ms {'≤' if passed else '>'} {max_age}ms",
            {"age_ms": age_ms, "max_age_ms": max_age},
        )


class ConfidenceCalibrationCheck:
    """Reject if signal confidence is below regime-adaptive threshold."""

    def __init__(self, thresholds: dict[str, float] | None = None):
        self.thresholds = thresholds or ADAPTIVE_CONFIDENCE_THRESHOLDS

    def check(self, confidence: float, regime: str) -> CheckResult:
        min_confidence = self.thresholds.get(regime, 0.70)
        passed = confidence >= min_confidence
        return CheckResult(
            "confidence_calibration",
            passed,
            f"Confidence {confidence:.4f} {'≥' if passed else '<'} min {min_confidence:.2f} for {regime}",
            {"confidence": confidence, "min_confidence": min_confidence, "regime": regime},
        )


class MetaLabelerCheck:
    """Reject if meta-labeler probability of success is too low."""

    def __init__(self, min_prob: float = 0.75, bypass_on_none: bool = False):
        self.min_prob = min_prob
        self.bypass_on_none = bypass_on_none

    def check(self, meta_prob_success: float | None) -> CheckResult:
        if meta_prob_success is None:
            return CheckResult(
                "meta_labeler",
                False,
                "Meta-labeler not available — signal rejected",
            )
        passed = meta_prob_success >= self.min_prob
        return CheckResult(
            "meta_labeler",
            passed,
            f"Meta prob {meta_prob_success:.4f} {'≥' if passed else '<'} {self.min_prob}",
            {"meta_prob": meta_prob_success, "min_prob": self.min_prob},
        )


class IndependentConfirmationCheck:
    """Reject if fewer than N independent sources confirm the signal."""

    def __init__(self, min_sources: int = 2):
        self.min_sources = min_sources

    def check(self, confirmations: dict[str, Any]) -> CheckResult:
        active_sources = [
            src for src, data in confirmations.items()
            if isinstance(data, dict) and data.get("confirmed", False)
        ]
        passed = len(active_sources) >= self.min_sources
        return CheckResult(
            "independent_confirmation",
            passed,
            f"{len(active_sources)}/{self.min_sources} independent confirmations",
            {"active_sources": active_sources, "min_sources": self.min_sources},
        )


# ──────────────────────────────────────────────
# Signal Integrity Gate — unified interface
# ──────────────────────────────────────────────


class SignalIntegrityGate:
    """
    Mandatory signal validation gate. All agent signals must pass through
    this gate before reaching the HierarchicalConsensusManager.

    Usage:
        gate = SignalIntegrityGate()
        result = gate.validate(signal, market_data, regime, meta_prob)
        if result.passed:
            consensus.aggregate([signal])
        else:
            log_rejection(result)
    """

    def __init__(self) -> None:
        self.volume_check = VolumeCheck(threshold=2.0)
        self.vol_check = VolatilityNormalizationCheck()
        self.mtf_check = MTFAlignmentCheck()
        self.regime_check = RegimeConsistencyCheck()
        self.freshness_check = FreshnessCheck()
        self.confidence_check = ConfidenceCalibrationCheck()
        self.meta_check = MetaLabelerCheck()
        self.confirmation_check = IndependentConfirmationCheck()

    REQUIRED_SIGNAL_ATTRS = ["volume", "avg_volume", "entry_price", "timeframe", "agent_type", "confidence"]
    REQUIRED_MARKET_ATTRS = ["timestamp", "atr"]

    def validate(
        self,
        signal: Any,
        market_data: Any,
        regime: str,
        meta_labeler_prob: float | None = None,
    ) -> SignalValidation:
        """
        Run all 8 checks against a signal. Returns SignalValidation with
        individual check results and overall pass/fail.

        Parameters are duck-typed — the gate accesses attributes:
          signal.volume, signal.avg_volume, signal.entry_price, signal.stop_loss_pct,
          signal.timeframe, signal.tf_directions, signal.agent_type,
          signal.confidence, signal.confirmations
          market_data.timestamp, market_data.atr
        """
        try:
            results: list[CheckResult] = []
            checks: list[tuple[str, Callable]] = []

            # Null-attribute validation: reject if required attrs are missing
            missing = []
            for attr in self.REQUIRED_SIGNAL_ATTRS:
                if getattr(signal, attr, None) is None:
                    missing.append(f"signal.{attr}")
            for attr in self.REQUIRED_MARKET_ATTRS:
                if getattr(market_data, attr, None) is None:
                    missing.append(f"market_data.{attr}")
            if missing:
                reason = f"Missing required attributes: {', '.join(missing)}"
                return SignalValidation(
                    passed=False,
                    check_results=[CheckResult("null_attribute", False, reason)],
                    rejected_by="null_attribute",
                    gate_timestamp=datetime.now(timezone.utc).isoformat(),
                )

            # 1. Volume
            checks.append(("volume", lambda: self.volume_check.check(
                getattr(signal, "volume", 0),
                getattr(signal, "avg_volume", 1),
            )))

            # 2. Volatility normalization
            checks.append(("vol_normalization", lambda: self.vol_check.check(
                getattr(market_data, "atr", 0),
                getattr(market_data, "price", getattr(signal, "entry_price", 0)),
                getattr(signal, "stop_loss_pct", 0.02),
            )))

            # 3. MTF alignment
            checks.append(("mtf_alignment", lambda: self.mtf_check.check(
                getattr(signal, "timeframe", "15m"),
                getattr(signal, "tf_directions", {}),
            )))

            # 4. Regime consistency
            checks.append(("regime", lambda: self.regime_check.check(
                getattr(signal, "agent_type", "Unknown"),
                regime,
            )))

            # 5. Freshness
            checks.append(("freshness", lambda: self.freshness_check.check(
                getattr(market_data, "timestamp", datetime.now(timezone.utc)),
                getattr(signal, "timeframe", "15m"),
            )))

            # 6. Confidence calibration
            checks.append(("confidence", lambda: self.confidence_check.check(
                getattr(signal, "confidence", 0),
                regime,
            )))

            # 7. Meta-labeler
            checks.append(("meta_labeler", lambda: self.meta_check.check(
                meta_labeler_prob,
            )))

            # 8. Independent confirmation
            checks.append(("confirmations", lambda: self.confirmation_check.check(
                getattr(signal, "confirmations", {}),
            )))

            for name, check_fn in checks:
                result = check_fn()
                results.append(result)

            passed = all(r.passed for r in results)
            reject_reason = None
            if not passed:
                failed = [r for r in results if not r.passed]
                reject_reason = failed[0].name

            return SignalValidation(
                passed=passed,
                check_results=results,
                rejected_by=reject_reason,
            )

        except Exception as e:
            logger.exception("SignalIntegrityGate error")
            return SignalValidation(
                passed=False,
                check_results=[CheckResult("gate_error", False, str(e))],
                rejected_by="gate_error",
            )

    def batch_validate(
        self,
        signals: list[Any],
        market_data: Any,
        regime: str,
        meta_labeler_prob: float | None = None,
    ) -> list[SignalValidation]:
        """Validate multiple signals. Returns one result per signal."""
        return [
            self.validate(s, market_data, regime, meta_labeler_prob)
            for s in signals
        ]