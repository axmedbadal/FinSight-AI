"""Tests for SlippageModel — Deliverable 2."""

import json
import os
import tempfile

import pytest
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from slippage_model import SlippageModel, DEFAULT_REGIME_MULTIPLIERS


@pytest.fixture
def tmp_db():
    fd, path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    yield path
    try:
        os.unlink(path)
    except PermissionError:
        pass


@pytest.fixture
def tmp_config():
    fd, path = tempfile.mkstemp(suffix='.json')
    os.close(fd)
    with open(path, 'w') as f:
        json.dump({}, f)
    yield path
    try:
        os.unlink(path)
    except PermissionError:
        pass


@pytest.fixture
def model(tmp_db, tmp_config):
    m = SlippageModel(db_path=tmp_db, config_path=tmp_config)
    yield m
    m.close()


class TestSlippageModel:
    def test_default_slippage_trending(self, model):
        assert model.get("SOLUSDT", "TRENDING_UP") == 0.0005
        assert model.get("SOLUSDT", "TRENDING_DOWN") == 0.0005

    def test_default_slippage_sideways(self, model):
        assert model.get("SOLUSDT", "SIDEWAYS") == 0.0007

    def test_default_slippage_volatile_sol(self, model):
        assert model.get("SOLUSDT", "VOLATILE") == 0.0015

    def test_default_slippage_volatile_xrp(self, model):
        assert model.get("XRPUSDT", "VOLATILE") == 0.0010

    def test_unknown_symbol_uses_default(self, model):
        assert model.get("BTCUSDT", "TRENDING_UP") == 0.0005

    def test_unknown_regime_uses_default(self, model):
        assert model.get("SOLUSDT", "UNKNOWN") == 0.0005

    def test_record_observation(self, model):
        model.record_observation("SOLUSDT", "VOLATILE", predicted=0.0015, actual=0.0012)
        stats = model.get_observation_stats()
        assert stats["total_observations"] == 1

    def test_retrain_updates_multipliers(self, model):
        for _ in range(5):
            model.record_observation("SOLUSDT", "VOLATILE", predicted=0.0015, actual=0.0020)
        result = model.retrain()
        assert result["success"] is True
        assert result["updated"] >= 1
        new_val = model.get("SOLUSDT", "VOLATILE")
        assert new_val != 0.0015  # Should have changed

    def test_retrain_clamps_values(self, model):
        for _ in range(5):
            model.record_observation("SOLUSDT", "VOLATILE", predicted=0.0015, actual=0.01)
        model.retrain()
        val = model.get("SOLUSDT", "VOLATILE")
        assert val <= 0.005  # Max clamp

    def test_is_stale_default(self, model):
        assert model.is_stale() is True  # No retrain yet

    def test_get_status(self, model):
        status = model.get_status()
        assert "multipliers" in status
        assert "is_stale" in status
        assert status["is_stale"] is True

    def test_config_load(self, tmp_db, tmp_config):
        config = {
            "slippage_regime_multipliers": {
                "SOLUSDT": {"VOLATILE": 0.0020}
            }
        }
        with open(tmp_config, 'w') as f:
            json.dump(config, f)
        m = SlippageModel(db_path=tmp_db, config_path=tmp_config)
        assert m.get("SOLUSDT", "VOLATILE") == 0.0020
        m.close()
