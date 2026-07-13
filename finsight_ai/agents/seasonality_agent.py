import logging
import numpy as np
import pandas as pd
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Any, Tuple
from .base_agent import TradingAgent, AgentSignal, AgentSignalType

logger = logging.getLogger(__name__)

SESSION_OVERLAPS = {
    "asia_open": (0, 2),
    "asia_london_overlap": (7, 9),
    "london_open": (8, 9),
    "london_ny_overlap": (13, 16),
    "ny_open": (14, 15),
    "ny_close": (21, 22),
}

WEEKLY_SEASONAL_BIAS = {
    0: 0.08, 1: 0.05, 2: 0.02, 3: -0.03, 4: 0.00, 5: 0.10, 6: 0.06,
}

FUNDING_RESET_HOURS = [0, 8, 16]

TOKEN_UNLOCK_CALENDAR: Dict[str, List[Dict]] = {
    "SOLUSDT": [
        {"date": "2026-07-01", "amount": "1.2M", "notes": "Monthly SERUM unlock"},
    ],
    "DOTUSDT": [
        {"date": "2026-07-07", "amount": "6.5M", "notes": "Monthly parachain vesting"},
    ],
    "ADAUSDT": [
        {"date": "2026-07-15", "amount": "2.8M", "notes": "Treasury unlock"},
    ],
    "XLMUSDT": [
        {"date": "2026-07-01", "amount": "1.5M", "notes": "SDF distribution"},
    ],
    "XRPUSDT": [
        {"date": "2026-07-01", "amount": "500M", "notes": "Monthly escrow unlock"},
    ],
    "SUIUSDT": [
        {"date": "2026-06-28", "amount": "3.2M", "notes": "Community sale unlock"},
        {"date": "2026-07-12", "amount": "2.1M", "notes": "Team vesting unlock"},
    ],
}


def get_active_session(hour: int) -> Optional[str]:
    for name, (start, end) in SESSION_OVERLAPS.items():
        if start <= hour < end:
            return name
    return None


def session_volatility_multiplier(session_name: Optional[str]) -> float:
    if session_name == "london_ny_overlap":
        return 1.4
    elif session_name in ("london_open", "ny_open"):
        return 1.2
    elif session_name == "asia_london_overlap":
        return 1.15
    elif session_name == "asia_open":
        return 0.9
    elif session_name == "ny_close":
        return 1.1
    return 1.0


def funding_rate_cycle_adjustment(current_time: datetime, funding_rate: float) -> Tuple[float, float, Optional[str]]:
    hour = current_time.hour
    nearest_reset = min(FUNDING_RESET_HOURS, key=lambda h: abs(h - hour))
    minutes_to_reset = abs((hour - nearest_reset) * 60 + current_time.minute)
    minutes_to_reset = min(minutes_to_reset, 480 - minutes_to_reset)

    near_reset = minutes_to_reset <= 30
    funding_adjustment = 0.0
    funding_note: Optional[str] = None

    if abs(funding_rate) > 0.005:
        if funding_rate > 0.005:
            funding_adjustment = -0.10
            funding_note = f"high funding {funding_rate:.4f}"
        elif funding_rate < -0.005:
            funding_adjustment = 0.08
            funding_note = f"neg funding {funding_rate:.4f}"

    reset_vol_boost = 1.15 if near_reset else 1.0

    return funding_adjustment, reset_vol_boost, funding_note


def token_unlock_adjustment(current_time: datetime, symbol: str) -> Tuple[float, Optional[str]]:
    events = TOKEN_UNLOCK_CALENDAR.get(symbol, [])
    if not events:
        return 0.0, None

    for event in events:
        unlock_date = datetime.strptime(event["date"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        days_until = (unlock_date - current_time).days
        if 0 <= days_until <= 3:
            reduction = -0.15 * (1.0 - days_until / 3.0)
            note = f"unlock {event['amount']} in {days_until}d"
            return reduction, note
        elif days_until < 0 and -3 <= days_until <= -1:
            reduction = -0.08
            note = f"recent unlock {event['amount']}"
            return reduction, note

    return 0.0, None


def compute_seasonality(
    current_time: datetime,
    weekly_bias: Dict[int, float],
    price_trend: float = 0.0,
    volatility: float = 0.0,
    funding_rate: float = 0.0,
    symbol: str = "",
) -> Tuple[str, float, Dict[str, Any]]:
    hour = current_time.hour
    weekday = current_time.weekday()
    session = get_active_session(hour)
    vol_mult = session_volatility_multiplier(session)
    day_bias = weekly_bias.get(weekday, 0.0)
    direction = "NEUTRAL"
    conf = 0.0
    reasons = []

    fund_adj, reset_vol_boost, fund_note = funding_rate_cycle_adjustment(current_time, funding_rate)
    unlock_adj, unlock_note = token_unlock_adjustment(current_time, symbol)
    net_adj = fund_adj + unlock_adj

    meta = {
        "hour": hour,
        "weekday": weekday,
        "weekday_name": current_time.strftime("%A"),
        "session": session,
        "session_vol_mult": vol_mult,
        "reset_vol_boost": reset_vol_boost,
        "day_bias": day_bias,
        "funding_rate": funding_rate,
        "funding_adjustment": fund_adj,
        "unlock_adjustment": unlock_adj,
    }

    if fund_note:
        reasons.append(fund_note)
    if unlock_note:
        reasons.append(unlock_note)

    combined_bias = day_bias + net_adj

    if combined_bias > 0.05 and vol_mult > 1.0:
        direction = "BUY"
        conf = min(0.65, 0.3 + abs(combined_bias) + (vol_mult * reset_vol_boost - 1.0) * 0.3)
        reasons.append(f"bullish {current_time.strftime('%A')} + {session}")
    elif combined_bias < -0.02 and vol_mult > 1.0:
        direction = "SELL"
        conf = min(0.6, 0.3 + abs(combined_bias) + (vol_mult * reset_vol_boost - 1.0) * 0.25)
        reasons.append(f"bearish {current_time.strftime('%A')} + {session}")
    elif vol_mult * reset_vol_boost > 1.2:
        direction = "BUY" if price_trend > 0 else "SELL"
        conf = 0.35 + abs(price_trend) * 0.2 if abs(price_trend) > 0.01 else 0.3
        reasons.append(f"high vol session {session}")
    elif combined_bias > 0.05:
        direction = "BUY"
        conf = 0.3 + abs(combined_bias)
        reasons.append(f"seasonal bullish {current_time.strftime('%A')}")

    meta["direction"] = direction
    meta["confidence"] = conf
    meta["reasons"] = reasons

    return direction, min(conf, 1.0), meta


class SeasonalityAgent(TradingAgent):
    def __init__(self, config: Optional[Dict] = None):
        super().__init__(name="SeasonalityExpert", config=config)
        self.timezone = timezone.utc

    def generate_signal(
        self,
        features_df: pd.DataFrame,
        sentiment_score: float = 0.0,
        market_regime: str = "UNKNOWN",
        ml_score: float = 0.0,
    ) -> AgentSignal:
        if features_df is None or features_df.empty:
            return AgentSignal(
                agent_name=self.name,
                symbol="UNKNOWN",
                signal_type=AgentSignalType.NEUTRAL,
                confidence=0.0,
                rationale="No features available",
                metadata={},
            )

        symbol = features_df.get("symbol", [None]).iloc[0] if "symbol" in features_df.columns else "UNKNOWN"

        now = datetime.now(self.timezone)
        close = features_df.get("close", pd.Series())
        price_trend = 0.0
        vol = 0.0
        funding_rate = 0.0

        if not close.empty and len(close) >= 20:
            returns = close.pct_change().dropna()
            price_trend = float(returns.tail(20).mean())
            vol = float(returns.tail(20).std())

        if "funding_rate" in features_df.columns:
            funding_rate = float(features_df["funding_rate"].iloc[-1])
        elif "funding_proxy" in features_df.columns:
            funding_rate = float(features_df["funding_proxy"].iloc[-1])

        direction, confidence, meta = compute_seasonality(
            now, WEEKLY_SEASONAL_BIAS, price_trend, vol,
            funding_rate=funding_rate, symbol=symbol,
        )

        if confidence == 0.0:
            return AgentSignal(
                agent_name=self.name,
                symbol=symbol,
                signal_type=AgentSignalType.NEUTRAL,
                confidence=0.0,
                rationale="No seasonal pattern detected",
                metadata=meta,
            )

        if direction == "BUY":
            st = AgentSignalType.BUY
        elif direction == "SELL":
            st = AgentSignalType.SELL
        else:
            st = AgentSignalType.NEUTRAL

        return AgentSignal(
            agent_name=self.name,
            symbol=symbol,
            signal_type=st,
            confidence=round(confidence, 4),
            rationale="; ".join(meta.get("reasons", [])),
            metadata=meta,
        )
