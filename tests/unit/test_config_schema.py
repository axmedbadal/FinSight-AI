"""Tests for config_schema.py — Pydantic config validation."""

import json
import os
import tempfile

import pytest
from pydantic import ValidationError

from config_schema import (
    APPROVED_CRYPTO_PAIRS,
    APPROVED_TIMEFRAMES,
    AgentAutoDisableConfig,
    CircuitBreakerConfig,
    FinSightConfig,
    MetaLabelerConfig,
    RiskManagementConfig,
    WinDefinition,
    load_and_validate_config,
    validate_config_silently,
)


class TestFinSightConfig:
    """Validates the top-level config schema."""

    VALID_CONFIG = {
        "crypto_spot_universe": ["BTCUSDT", "SOLUSDT", "XRPUSDT", "SUIUSDT", "DOTUSDT", "ADAUSDT", "XLMUSDT"],
        "timeframes": ["5m", "15m", "1h", "4h", "1d"],
        "default_timeframe": "15m",
    }

    def test_valid_minimal_config(self):
        """A minimal valid config should not raise."""
        config = FinSightConfig(**self.VALID_CONFIG)
        assert config.crypto_spot_universe == APPROVED_CRYPTO_PAIRS
        assert config.timeframes == APPROVED_TIMEFRAMES
        assert config.default_timeframe == "15m"

    def test_invalid_pair_rejected(self):
        """Any unauthorized pair must raise. (BTCUSDT was approved in the
        7-pair universe — PEPEUSDT is not.)"""
        with pytest.raises(ValidationError, match="Unauthorized pair"):
            FinSightConfig(crypto_spot_universe=["PEPEUSDT"])

    def test_invalid_timeframe_rejected(self):
        """Any unauthorized timeframe must raise."""
        with pytest.raises(ValidationError, match="Unauthorized timeframe"):
            FinSightConfig(timeframes=["2h"])

    def test_invalid_default_timeframe_rejected(self):
        """Default timeframe must be in approved list."""
        with pytest.raises(ValidationError, match="not in approved list"):
            FinSightConfig(default_timeframe="2h")

    def test_pair_boost_must_match_universe(self):
        """Pair boost keys must be in approved crypto universe."""
        with pytest.raises(ValidationError, match="not in approved universe"):
            FinSightConfig(
                **self.VALID_CONFIG,
                pair_strategy_boosts={"PEPEUSDT": {"MomentumAgent": 1.0}},
            )

    def test_full_valid_config_loads(self):
        """A full config with all optional fields should load."""
        config = FinSightConfig(
            **self.VALID_CONFIG,
            newsapi_key="test-key",
            initial_capital=50000.0,
            max_position_size=0.05,
            stop_loss=0.015,
            take_profit=0.04,
        )
        assert config.newsapi_key == "test-key"
        assert config.initial_capital == 50000.0


class TestSubModels:
    """Validates individual sub-models."""

    def test_win_definition_defaults(self):
        wd = WinDefinition()
        assert wd.max_holding_candles == 24
        assert wd.expired_trades_count_as == "loss"
        assert wd.include_fees is True

    def test_win_definition_invalid_expired_type(self):
        with pytest.raises(ValidationError):
            WinDefinition(expired_trades_count_as="win")

    def test_meta_labeler_defaults(self):
        ml = MetaLabelerConfig()
        assert ml.enabled is True
        assert ml.min_prob_success == 0.75
        assert ml.walk_forward_rounds == 30

    def test_risk_management_defaults(self):
        rm = RiskManagementConfig()
        assert rm.max_risk_per_trade_pct == 0.005
        assert rm.kelly_fraction == 0.5

    def test_circuit_breaker_defaults(self):
        cb = CircuitBreakerConfig()
        assert cb.daily_loss_halt_pct == 0.03
        assert cb.consecutive_losses_halt == 5

    def test_agent_auto_disable_defaults(self):
        ad = AgentAutoDisableConfig()
        assert ad.enabled is True
        assert ad.min_wr_threshold == 0.68


class TestLoadAndValidate:
    """Tests for file-based loading."""

    def test_load_valid_config(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(FinSightConfig().model_dump(), f)
            name = f.name
            f.flush()
            f.close()
            config = load_and_validate_config(name)
            assert config.default_timeframe == "15m"
            os.unlink(name)

    def test_load_missing_file(self):
        with pytest.raises(FileNotFoundError):
            load_and_validate_config("nonexistent.json")

    def test_load_invalid_file_content(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            f.write('{"crypto_spot_universe": ["PEPEUSDT"]}')
            name = f.name
            f.flush()
            f.close()
            with pytest.raises(ValidationError):
                load_and_validate_config(name)
            os.unlink(name)

    def test_validate_silently_valid(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(FinSightConfig().model_dump(), f)
            name = f.name
            f.flush()
            f.close()
            config, errors = validate_config_silently(name)
            assert config is not None
            assert errors == []
            os.unlink(name)

    def test_validate_silently_invalid(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            f.write('{"timeframes": ["13m"]}')
            name = f.name
            f.flush()
            f.close()
            config, errors = validate_config_silently(name)
            assert config is None
            assert len(errors) >= 1
            os.unlink(name)

    def test_validate_silently_missing_file(self):
        config, errors = validate_config_silently("nonexistent.json")
        assert config is None
        assert len(errors) == 1
        assert "not found" in errors[0]