"""
Advanced Alpha Filters — confidence adjustments applied after gate validation.

Filters:
  - Liquidation Cluster Gate: reduce confidence when liquidation heat is high
  - OFI Cross-Venue: adjust confidence based on order flow imbalance
  - Funding Convergence: reduce confidence when funding diverges from price trend

Feed Health Bypass:
  - If liquidation feed is stale > 2 min OR status != "LIVE", SKIP LiquidationCluster
  - If whale tracker is "DEGRADED", SKIP OFI filter
  - If macro is "STALE", SKIP FundingConvergence filter
  - Log every bypass
"""

import logging
import numpy as np
import pandas as pd
from typing import Dict, Any, Optional, Tuple

logger = logging.getLogger(__name__)


def liquidation_cluster_adjustment(
    confidence: float,
    direction: str,
    features: Optional[pd.DataFrame] = None,
    liquidation_heat: float = 0.0,
    market_price: float = 0.0,
    atr_value: float = 0.0,
    feed_health: Optional[Dict[str, Any]] = None,
    **kwargs,
) -> Tuple[float, Dict[str, Any]]:
    if confidence <= 0.0:
        return confidence, {"liquidation": "no_signal"}

    # Feed health bypass
    if feed_health:
        liq_feed = feed_health.get("liquidation_stream", {})
        liq_status = liq_feed.get("status", "UNKNOWN")
        if liq_status != "LIVE":
            logger.info("AlphaFilter bypassed: LiquidationCluster (feed status=%s)", liq_status)
            return confidence, {"liquidation": "bypassed", "reason": f"feed_{liq_status.lower()}"}

    liq_heat = liquidation_heat
    if features is not None and not features.empty and "liquidation_heat" in features.columns:
        liq_heat = max(liq_heat, float(features["liquidation_heat"].iloc[-1]))

    if liq_heat < 0.3:
        return confidence, {"liquidation_heat": liq_heat, "adjustment": "none"}

    reduction = 1.0 - min(0.30, liq_heat * 0.35)
    adjusted = confidence * reduction

    logger.debug("LiquidationCluster: heat=%.2f conf=%.3f->%.3f", liq_heat, confidence, adjusted)
    return adjusted, {"liquidation_heat": liq_heat, "reduction": reduction, "original_conf": confidence}


def ofi_cross_venue_adjustment(
    confidence: float,
    direction: str,
    features: Optional[pd.DataFrame] = None,
    ofi_score: float = 0.0,
    feed_health: Optional[Dict[str, Any]] = None,
    **kwargs,
) -> Tuple[float, Dict[str, Any]]:
    if confidence <= 0.0:
        return confidence, {"ofi": "no_signal"}

    # Feed health bypass
    if feed_health:
        whale_status = feed_health.get("whale_tracker", {}).get("status", "UNKNOWN")
        if whale_status == "DEGRADED":
            logger.info("AlphaFilter bypassed: OFI (whale tracker DEGRADED)")
            return confidence, {"ofi": "bypassed", "reason": "whale_degraded"}

    ofi = ofi_score
    if features is not None and not features.empty and "ofi_score" in features.columns:
        ofi = float(features["ofi_score"].iloc[-1])

    if abs(ofi) < 0.1:
        return confidence, {"ofi_score": ofi, "adjustment": "none"}

    sign = 1 if direction == "BUY" else -1 if direction == "SELL" else 0
    if sign == 0:
        return confidence, {"ofi_score": ofi, "adjustment": "none"}

    if (sign > 0 and ofi > 0) or (sign < 0 and ofi < 0):
        boost = min(0.15, abs(ofi) * 0.2)
        adjusted = min(1.0, confidence * (1.0 + boost))
    else:
        reduction = 1.0 - min(0.25, abs(ofi) * 0.3)
        adjusted = confidence * reduction

    logger.debug("OFI: score=%.3f conf=%.3f->%.3f", ofi, confidence, adjusted)
    return adjusted, {"ofi_score": ofi, "original_conf": confidence}


def funding_convergence_adjustment(
    confidence: float,
    direction: str,
    features: Optional[pd.DataFrame] = None,
    funding_rate: float = 0.0,
    feed_health: Optional[Dict[str, Any]] = None,
    **kwargs,
) -> Tuple[float, Dict[str, Any]]:
    if confidence <= 0.0:
        return confidence, {"funding": "no_signal"}

    # Feed health bypass
    if feed_health:
        macro_status = feed_health.get("macro_fred", {}).get("status", "UNKNOWN")
        if macro_status == "STALE":
            logger.info("AlphaFilter bypassed: FundingConvergence (macro STALE)")
            return confidence, {"funding": "bypassed", "reason": "macro_stale"}

    funding = funding_rate
    if features is not None and not features.empty:
        if "funding_rate" in features.columns:
            funding = float(features["funding_rate"].iloc[-1])
        elif "funding_proxy" in features.columns:
            funding = float(features["funding_proxy"].iloc[-1])

    if abs(funding) < 0.001:
        return confidence, {"funding_rate": funding, "adjustment": "none"}

    sign = 1 if direction == "BUY" else -1 if direction == "SELL" else 0
    if sign == 0:
        return confidence, {"funding_rate": funding, "adjustment": "none"}

    if (sign > 0 and funding < -0.005) or (sign < 0 and funding > 0.005):
        reduction = 1.0 - min(0.30, abs(funding) * 5.0)
        adjusted = confidence * reduction
    else:
        adjusted = confidence

    logger.debug("FundingConvergence: rate=%.4f conf=%.3f->%.3f", funding, confidence, adjusted)
    return adjusted, {"funding_rate": funding, "original_conf": confidence}


def apply_alpha_filters(
    confidence: float,
    direction: str,
    features: Optional[pd.DataFrame] = None,
    market_data: Any = None,
    feed_health: Optional[Dict[str, Any]] = None,
    **kwargs,
) -> Tuple[float, Dict[str, Any]]:
    meta: Dict[str, Any] = {"original_confidence": confidence}

    liq_heat = getattr(market_data, "liquidation_heat", 0.0) if market_data is not None else kwargs.get("liquidation_heat", 0.0)
    ofi_score = kwargs.get("ofi_score", 0.0)
    funding_rate = kwargs.get("funding_rate", 0.0)

    if "liquidation_heat" in kwargs:
        liq_heat = kwargs["liquidation_heat"]

    conf, liq_meta = liquidation_cluster_adjustment(confidence, direction, features, liquidation_heat=liq_heat, feed_health=feed_health)
    meta["liquidation"] = liq_meta

    conf, ofi_meta = ofi_cross_venue_adjustment(conf, direction, features, ofi_score=ofi_score, feed_health=feed_health)
    meta["ofi"] = ofi_meta

    conf, fund_meta = funding_convergence_adjustment(conf, direction, features, funding_rate=funding_rate, feed_health=feed_health)
    meta["funding"] = fund_meta

    final_conf = max(0.0, min(1.0, conf))
    meta["final_confidence"] = final_conf
    return final_conf, meta
