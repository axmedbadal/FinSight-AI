"""
Pydantic-based configuration validation for FinSight AI.

Provides strict, fail-fast validation of config.json against the approved
schema. Invalid configurations produce clear error messages before runtime.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

# ──────────────────────────────────────────────
# Approved universe — single source of truth
# ──────────────────────────────────────────────

APPROVED_CRYPTO_PAIRS: list[str] = [
    "BTCUSDT", "SOLUSDT", "XRPUSDT", "SUIUSDT", "DOTUSDT", "ADAUSDT", "XLMUSDT",
]

APPROVED_TIMEFRAMES: list[str] = ["5m", "15m", "1h", "4h", "1d"]

DEFAULT_TIMEFRAME: str = "15m"


class MarketRegime(str, Enum):
    TRENDING_UP = "TRENDING_UP"
    TRENDING_DOWN = "TRENDING_DOWN"
    SIDEWAYS = "SIDEWAYS"
    VOLATILE = "VOLATILE"
    UNKNOWN = "UNKNOWN"


# ──────────────────────────────────────────────
# Config sub-models
# ──────────────────────────────────────────────


class WinDefinition(BaseModel):
    max_holding_candles: int = Field(default=24, ge=1, description="Max candles before forced close")
    expired_trades_count_as: str = Field(default="loss", pattern="^(loss|neutral)$")
    include_fees: bool = True
    include_slippage: bool = True
    include_partial_fills: bool = True


class MetaLabelerConfig(BaseModel):
    enabled: bool = True
    min_prob_success: float = Field(default=0.75, ge=0.0, le=1.0)
    retrain_interval_days: int = Field(default=7, ge=1)
    walk_forward_rounds: int = Field(default=30, ge=5)
    min_walk_forward_wr: float = Field(default=0.72, ge=0.0, le=1.0)
    max_walk_forward_std: float = Field(default=0.05, ge=0.0, le=1.0)


class RiskManagementConfig(BaseModel):
    max_risk_per_trade_pct: float = Field(default=0.005, ge=0.001, le=0.05)
    kelly_fraction: float = Field(default=0.5, ge=0.1, le=1.0)
    size_reduction_wr_threshold: float = Field(default=0.65, ge=0.0, le=1.0)
    size_reduction_lookback_trades: int = Field(default=30, ge=10)


class CircuitBreakerConfig(BaseModel):
    daily_loss_halt_pct: float = Field(default=0.03, ge=0.01, le=0.1)
    consecutive_losses_halt: int = Field(default=5, ge=2)
    trailing_50_trade_wr_halt: float = Field(default=0.55, ge=0.0, le=1.0)
    atr_spike_std_dev_halt: float = Field(default=2.0, ge=1.0, le=5.0)

    # Resume settings (hours)
    daily_loss_resume_hours: float = Field(default=24.0, ge=1.0)
    consecutive_loss_resume_hours: float = Field(default=4.0, ge=0.5)
    trailing_wr_resume_hours: float = Field(default=48.0, ge=1.0)
    atr_spike_resume_hours: float = Field(default=2.0, ge=0.5)


class AgentAutoDisableConfig(BaseModel):
    enabled: bool = True
    evaluation_interval_days: int = Field(default=7, ge=1)
    min_wr_threshold: float = Field(default=0.68, ge=0.0, le=1.0)


class PairBoostEntry(BaseModel):
    agent: str
    boost: float = Field(default=1.0, ge=0.5, le=3.0)
    pairs_trading: dict[str, Any] | None = None


class MTFAlignmentRule(BaseModel):
    confirm_tfs: list[str]
    min_agreement: int = Field(default=2, ge=0)


class MTFConfig(BaseModel):
    required: bool = True
    min_agreement: int = Field(default=2, ge=1)
    rules: dict[str, MTFAlignmentRule] = Field(default_factory=lambda: {
        "5m": MTFAlignmentRule(confirm_tfs=["15m", "1h", "4h"], min_agreement=3),
        "15m": MTFAlignmentRule(confirm_tfs=["1h", "4h"], min_agreement=2),
        "1h": MTFAlignmentRule(confirm_tfs=["4h", "1d"], min_agreement=2),
        "4h": MTFAlignmentRule(confirm_tfs=["1d"], min_agreement=1),
        "1d": MTFAlignmentRule(confirm_tfs=[], min_agreement=0),
    })


class NewsAPISettings(BaseModel):
    base_url: str = "https://newsapi.org/v2"
    rate_limit_requests_per_month: int = Field(default=1000, ge=1)
    min_interval_between_requests: float = Field(default=1.0, ge=0.1)
    default_language: str = "en"
    default_page_size: int = Field(default=100, ge=1, le=200)


class FinvizSettings(BaseModel):
    base_url: str = "https://finviz.com"
    rate_limit_interval: float = Field(default=2.0, ge=0.5)
    timeout_seconds: int = Field(default=10, ge=1)
    user_agent_rotation: bool = True


class ProcessingSettings(BaseModel):
    relevance_threshold: float = Field(default=0.3, ge=0.0, le=1.0)
    sentiment_threshold: float = Field(default=0.1, ge=0.0, le=1.0)
    max_articles_per_analysis: int = Field(default=1000, ge=1)
    duplicate_check_enabled: bool = True
    ticker_extraction_enabled: bool = True


class MonitoringSettings(BaseModel):
    background_monitoring_enabled: bool = False
    monitor_interval_minutes: int = Field(default=30, ge=1)
    auto_save_enabled: bool = True
    alert_thresholds: dict[str, float] = Field(default_factory=lambda: {
        "high_relevance_count": 50,
        "negative_sentiment_percentage": 0.7,
    })


class CouncilConfig(BaseModel):
    consensus_threshold: float = Field(default=0.3, ge=0.0, le=1.0)
    agreement_threshold: float = Field(default=0.6, ge=0.0, le=1.0)
    agent_weights: dict[str, float] = Field(default_factory=lambda: {
        "TrendAgent": 1.0,
        "MeanReversionAgent": 1.0,
        "VolatilityAgent": 1.0,
    })
    regime_boosts: dict[str, dict[str, float]] = Field(default_factory=lambda: {
        "TRENDING_UP": {"TrendAgent": 1.5},
        "TRENDING_DOWN": {"TrendAgent": 1.5},
        "SIDEWAYS": {"MeanReversionAgent": 1.5},
        "VOLATILE": {"VolatilityAgent": 1.5},
    })


class MacroSentimentConfig(BaseModel):
    enabled: bool = True
    weight: float = Field(default=0.15, ge=0.0, le=1.0)
    fed_rate_threshold: float = 4.0
    inflation_threshold: float = 3.0


class DynamicExitConfig(BaseModel):
    enabled: bool = True
    regime_multipliers: dict[str, float] = Field(default_factory=lambda: {
        "TRENDING_UP": 2.5,
        "TRENDING_DOWN": 2.5,
        "SIDEWAYS": 1.5,
        "VOLATILE": 3.0,
        "UNKNOWN": 2.0,
    })


# ──────────────────────────────────────────────
# Top-level config model
# ──────────────────────────────────────────────


class FinSightConfig(BaseModel):
    """
    Strict configuration model for FinSight AI v5.1.
    Validates all fields at load time with clear error messages.
    """

    # ── Approved universe ──
    crypto_spot_universe: list[str] = Field(
        default=APPROVED_CRYPTO_PAIRS,
        description="7 approved crypto spot pairs only",
    )
    timeframes: list[str] = Field(
        default=APPROVED_TIMEFRAMES,
        description="5 approved timeframes only",
    )
    default_timeframe: str = Field(default=DEFAULT_TIMEFRAME)
    mtf_alignment_required: bool = True
    mtf_min_agreement: int = Field(default=2, ge=1)
    signal_timeframe: str = Field(default="5m")
    min_confidence: float = Field(default=0.2, ge=0.0, le=1.0)
    data_source_priority: list[str] = Field(
        default_factory=lambda: ["binance", "yahoo", "alpha_vantage"],
        description="Data source failover priority (spec 2.1.A.7)",
    )

    # ── MTF alignment rules ──
    mtf_rules: MTFConfig = Field(default_factory=MTFConfig)

    # ── Win definition ──
    win_definition: WinDefinition = Field(default_factory=WinDefinition)

    # ── Meta-labeler ──
    meta_labeler: MetaLabelerConfig = Field(default_factory=MetaLabelerConfig)

    # ── Risk management ──
    risk_management: RiskManagementConfig = Field(default_factory=RiskManagementConfig)

    # ── Circuit breakers ──
    circuit_breakers: CircuitBreakerConfig = Field(default_factory=CircuitBreakerConfig)

    # ── Agent auto-disable ──
    agent_auto_disable: AgentAutoDisableConfig = Field(default_factory=AgentAutoDisableConfig)

    # ── Pair-specific strategy boosts ──
    pair_strategy_boosts: dict[str, dict[str, Any]] = Field(default_factory=lambda: {
        "SOLUSDT": {"MomentumAgent": 1.3, "PairsTradingAgent": {"enabled": True, "pair": "ADAUSDT"}},
        "XRPUSDT": {"MeanReversionAgent": 1.4, "SeasonalityAgent": 1.2},
        "SUIUSDT": {"MomentumAgent": 1.5, "VolBreakoutAgent": 1.3},
        "DOTUSDT": {"PairsTradingAgent": {"enabled": True, "pairs": ["ADAUSDT", "SOLUSDT"]}},
        "ADAUSDT": {"MeanReversionAgent": 1.5, "SeasonalityAgent": 1.3},
        "XLMUSDT": {"PairsTradingAgent": {"enabled": True, "pair": "XRPUSDT"}},
    })

    # ── Dynamic exits ──
    dynamic_exits: DynamicExitConfig = Field(default_factory=DynamicExitConfig)

    # ── Legacy / general settings ──
    newsapi_key: str | None = None
    data_dir: str = "data"
    logs_dir: str = "logs"
    models_dir: str = "models"
    output_dir: str = "output"
    log_level: str = "INFO"
    max_concurrent_requests: int = Field(default=5, ge=1)
    retry_attempts: int = Field(default=3, ge=0)

    # ── Model settings ──
    model_type: str = "lstm"
    sequence_length: int = Field(default=60, ge=10)
    prediction_horizon: int = Field(default=24, ge=1)
    initial_capital: float = Field(default=100000.0, gt=0)
    max_position_size: float = Field(default=0.1, gt=0, le=1.0)
    stop_loss: float = Field(default=0.02, gt=0, le=1.0)
    take_profit: float = Field(default=0.06, gt=0)
    max_drawdown: float = Field(default=0.15, gt=0, le=1.0)
    var_threshold: float = Field(default=0.05, gt=0, le=1.0)
    monitoring_interval: int = Field(default=30, ge=5)
    batch_size: int = Field(default=32, ge=1)
    cache_enabled: bool = True
    sentiment_weight: float = Field(default=0.15, ge=0.0, le=1.0)
    use_calibrated_confidence: bool = True
    base_bps: float = Field(default=5.0, ge=0)
    impact_factor_bps_per_percent: float = Field(default=10.0, ge=0)
    sentiment_off: bool = False
    trace_signals: bool = False
    test_mode: bool = False
    enable_yahoo_finance: bool = True

    # ── Sub-configs ──
    newsapi: NewsAPISettings = Field(default_factory=NewsAPISettings)
    finviz: FinvizSettings = Field(default_factory=FinvizSettings)
    processing: ProcessingSettings = Field(default_factory=ProcessingSettings)
    monitoring: MonitoringSettings = Field(default_factory=MonitoringSettings)
    council_of_experts: CouncilConfig = Field(default_factory=CouncilConfig)
    macro_sentiment: MacroSentimentConfig = Field(default_factory=MacroSentimentConfig)

    # ── Validators ──

    @field_validator("crypto_spot_universe")
    @classmethod
    def validate_crypto_universe(cls, v: list[str]) -> list[str]:
        for pair in v:
            if pair not in APPROVED_CRYPTO_PAIRS:
                raise ValueError(
                    f"Unauthorized pair '{pair}'. "
                    f"Approved pairs: {APPROVED_CRYPTO_PAIRS}"
                )
        return v

    @field_validator("timeframes")
    @classmethod
    def validate_timeframes(cls, v: list[str]) -> list[str]:
        for tf in v:
            if tf not in APPROVED_TIMEFRAMES:
                raise ValueError(
                    f"Unauthorized timeframe '{tf}'. "
                    f"Approved timeframes: {APPROVED_TIMEFRAMES}"
                )
        return v

    @field_validator("default_timeframe")
    @classmethod
    def validate_default_timeframe(cls, v: str) -> str:
        if v not in APPROVED_TIMEFRAMES:
            raise ValueError(
                f"Default timeframe '{v}' not in approved list: {APPROVED_TIMEFRAMES}"
            )
        return v

    @model_validator(mode="after")
    def validate_pair_boosts_match_universe(self) -> FinSightConfig:
        for pair in self.pair_strategy_boosts:
            if pair not in APPROVED_CRYPTO_PAIRS:
                raise ValueError(
                    f"Pair boost key '{pair}' is not in approved universe: {APPROVED_CRYPTO_PAIRS}"
                )
            # Also validate symbols referenced inside PairsTradingAgent entries
            boost_entry = self.pair_strategy_boosts[pair]
            pt = boost_entry.get("PairsTradingAgent", {})
            if isinstance(pt, dict):
                for ref_key in ("pair", "pairs"):
                    ref = pt.get(ref_key)
                    if isinstance(ref, str):
                        if ref not in APPROVED_CRYPTO_PAIRS:
                            raise ValueError(
                                f"Pair boost for '{pair}' references '{ref}' which is not in approved universe: {APPROVED_CRYPTO_PAIRS}"
                            )
                    elif isinstance(ref, list):
                        for s in ref:
                            if s not in APPROVED_CRYPTO_PAIRS:
                                raise ValueError(
                                    f"Pair boost for '{pair}' references '{s}' which is not in approved universe: {APPROVED_CRYPTO_PAIRS}"
                                )
        return self


# ──────────────────────────────────────────────
# Loader
# ──────────────────────────────────────────────

import json
from pathlib import Path


def load_and_validate_config(config_path: str = "config.json") -> FinSightConfig:
    """
    Load config.json and validate against FinSightConfig.
    Raises pydantic.ValidationError with clear messages on any violation.
    """
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(path, "r") as f:
        raw = json.load(f)

    config = FinSightConfig(**raw)
    return config


def validate_config_silently(config_path: str = "config.json") -> tuple[FinSightConfig | None, list[str]]:
    """
    Validate config and return (config, errors).
    If config is valid, errors list is empty.
    If config is invalid, config is None and errors contain human-readable messages.
    """
    try:
        cfg = load_and_validate_config(config_path)
        return cfg, []
    except FileNotFoundError as e:
        return None, [str(e)]
    except Exception as e:
        from pydantic import ValidationError
        if isinstance(e, ValidationError):
            errors = []
            for err in e.errors():
                loc = " → ".join(str(x) for x in err["loc"])
                errors.append(f"{loc}: {err['msg']} (input={err.get('input', '?')})")
            return None, errors
        return None, [str(e)]