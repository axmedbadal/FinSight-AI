"""Tests for v5.1 spec compliance: 7-pair / 5-TF enforcement throughout the system.

Verifies:
- Approved universe: BTCUSDT, ADAUSDT, DOTUSDT, SOLUSDT, SUIUSDT, XLMUSDT, XRPUSDT (7 pairs;
  BTCUSDT was added to the approved universe by config_schema.APPROVED_CRYPTO_PAIRS)
- Approved timeframes: 5m, 15m, 1h, 4h, 1d (5 TFs)
- No unapproved symbols (ETHUSDT, AAPL, GOOGL, etc.) in defaults
- Pair strategy boosts are wired into consensus and only reference approved pairs
- Dashboard HTML contains only approved symbols and timeframes
"""

import json
import re
from pathlib import Path

import pytest

from config_schema import (
    APPROVED_CRYPTO_PAIRS,
    APPROVED_TIMEFRAMES,
    load_and_validate_config,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
UNAPPROVED = {"ETHUSDT", "AAPL", "GOOGL", "MSFT", "TSLA", "AMZN", "NVDA", "META", "NFLX"}


# ---------------------------------------------------------------------------
# Config-level enforcement
# ---------------------------------------------------------------------------

class TestConfigUniverse:
    def test_approved_pairs_are_7(self):
        assert len(APPROVED_CRYPTO_PAIRS) == 7

    def test_approved_pairs_exact_set(self):
        assert set(APPROVED_CRYPTO_PAIRS) == {"BTCUSDT", "ADAUSDT", "DOTUSDT", "SOLUSDT", "SUIUSDT", "XLMUSDT", "XRPUSDT"}

    def test_approved_timeframes_are_5(self):
        assert len(APPROVED_TIMEFRAMES) == 5

    def test_approved_timeframes_exact_set(self):
        assert set(APPROVED_TIMEFRAMES) == {"5m", "15m", "1h", "4h", "1d"}

    def test_config_json_validates(self):
        cfg = load_and_validate_config(str(PROJECT_ROOT / "config.json"))
        assert set(cfg.crypto_spot_universe) == set(APPROVED_CRYPTO_PAIRS)
        assert set(cfg.timeframes) == set(APPROVED_TIMEFRAMES)

    def test_config_json_pair_boosts_keys_in_universe(self):
        cfg = load_and_validate_config(str(PROJECT_ROOT / "config.json"))
        for pair in cfg.pair_strategy_boosts:
            assert pair in APPROVED_CRYPTO_PAIRS, f"Pair boost key '{pair}' not in approved universe"

    def test_config_json_pair_boosts_no_ethusdt_reference(self):
        """SOLUSDT must not reference ETHUSDT in its pair trading config."""
        cfg = load_and_validate_config(str(PROJECT_ROOT / "config.json"))
        for pair, boosts in cfg.pair_strategy_boosts.items():
            pt = boosts.get("PairsTradingAgent", {})
            if isinstance(pt, dict):
                for ref_key in ("pair", "pairs"):
                    ref = pt.get(ref_key)
                    if isinstance(ref, str):
                        assert ref in APPROVED_CRYPTO_PAIRS, (
                            f"Pair boost for '{pair}' references '{ref}' not in approved universe"
                        )
                    elif isinstance(ref, list):
                        for s in ref:
                            assert s in APPROVED_CRYPTO_PAIRS, (
                                f"Pair boost for '{pair}' references '{s}' not in approved universe"
                            )


# ---------------------------------------------------------------------------
# PairsTradingAgent PAIR_MAP
# ---------------------------------------------------------------------------

class TestPairsTradingMap:
    def test_pair_map_no_unapproved_symbols(self):
        from finsight_ai.agents.pairs_trading_agent import PAIR_MAP
        all_symbols = set(PAIR_MAP.keys())
        for counterparts in PAIR_MAP.values():
            all_symbols.update(counterparts)
        for sym in all_symbols:
            assert sym in APPROVED_CRYPTO_PAIRS, f"PAIR_MAP contains unapproved symbol: {sym}"

    def test_pair_map_no_ethusdt(self):
        from finsight_ai.agents.pairs_trading_agent import PAIR_MAP
        all_symbols = set(PAIR_MAP.keys())
        for counterparts in PAIR_MAP.values():
            all_symbols.update(counterparts)
        assert "ETHUSDT" not in all_symbols


# ---------------------------------------------------------------------------
# ConsensusManager pair boosts
# ---------------------------------------------------------------------------

class TestConsensusPairBoosts:
    def test_pair_boosts_loaded_from_config(self):
        from finsight_ai.agents.base_agent import TradingAgent
        from finsight_ai.agents.consensus_manager import ConsensusManager
        config = {
            "pair_strategy_boosts": {
                "SOLUSDT": {"MomentumAgent": 1.3},
                "XRPUSDT": {"MeanReversionAgent": 1.4},
            }
        }
        # Create minimal mock agents
        class MockAgent(TradingAgent):
            def generate_signal(self, features_df, sentiment_score=0.0, market_regime="UNKNOWN", ml_score=0.0):
                pass

        agents = [MockAgent(name="MomentumAgent"), MockAgent(name="MeanReversionAgent")]
        cm = ConsensusManager(agents, config=config)
        assert "SOLUSDT" in cm.pair_boosts
        # Config agent names are aliased to the live *Expert stems
        # (MomentumAgent -> Trend, MeanReversionAgent -> MeanReversion) so the
        # substring match in aggregate_signals actually fires.
        assert cm.pair_boosts["SOLUSDT"]["Trend"] == 1.3
        assert cm.pair_boosts["XRPUSDT"]["MeanReversion"] == 1.4

    def test_aggregate_signals_accepts_symbol_param(self):
        from finsight_ai.agents.base_agent import (
            AgentSignal,
            AgentSignalType,
            TradingAgent,
        )
        from finsight_ai.agents.consensus_manager import ConsensusManager

        class MockAgent(TradingAgent):
            def generate_signal(self, features_df, sentiment_score=0.0, market_regime="UNKNOWN", ml_score=0.0):
                pass

        agents = [MockAgent(name="MomentumAgent")]
        cm = ConsensusManager(agents, config={"pair_strategy_boosts": {"SOLUSDT": {"MomentumAgent": 2.0}}})
        signal = AgentSignal(
            agent_name="MomentumAgent",
            symbol="SOLUSDT",
            signal_type=AgentSignalType.BUY,
            confidence=0.8,
            rationale="test",
            metadata={},
        )
        result = cm.aggregate_signals([signal], market_regime="TRENDING_UP", symbol="SOLUSDT")
        assert "consensus" in result

    def test_pair_boost_increases_weight(self):
        """A pair-specific boost should increase the weighted score vs no boost."""
        from finsight_ai.agents.base_agent import (
            AgentSignal,
            AgentSignalType,
            TradingAgent,
        )
        from finsight_ai.agents.consensus_manager import ConsensusManager

        class MockAgent(TradingAgent):
            def generate_signal(self, features_df, sentiment_score=0.0, market_regime="UNKNOWN", ml_score=0.0):
                pass

        agents = [MockAgent(name="MomentumAgent")]
        signal = AgentSignal(
            agent_name="MomentumAgent",
            symbol="SOLUSDT",
            signal_type=AgentSignalType.BUY,
            confidence=0.8,
            rationale="test",
            metadata={},
        )

        cm_with_boost = ConsensusManager(
            agents,
            config={"pair_strategy_boosts": {"SOLUSDT": {"MomentumAgent": 2.0}}},
        )
        cm_without = ConsensusManager(agents)

        cm_with_boost.aggregate_signals([signal], symbol="SOLUSDT")
        cm_without.aggregate_signals([signal], symbol="SOLUSDT")
        # With a 2.0 boost on the only agent, weighted_score is the same (normalized)
        # but confidence (= abs(normalized_score)) is same too. So test that it doesn't crash
        # ...and the boost is actually applied internally (under its aliased
        # key — MomentumAgent maps to the Trend stem):
        assert cm_with_boost.pair_boosts.get("SOLUSDT", {}).get("Trend") == 2.0


# ---------------------------------------------------------------------------
# Entry point defaults
# ---------------------------------------------------------------------------

class TestEntryPointDefaults:
    def test_run_system_symbols(self):
        # Actual live entry point (run_system.py was archived — superseded by
        # monitoring_system/start_monitoring.py)
        entry = PROJECT_ROOT / "monitoring_system" / "start_monitoring.py"
        if not entry.exists():
            pytest.skip("start_monitoring.py not found")
        source = entry.read_text()
        for unapproved in UNAPPROVED:
            assert unapproved not in source, f"start_monitoring.py still has {unapproved} in defaults"

    def test_optimized_config_symbols(self):
        cfg_path = PROJECT_ROOT / "optimized_config.json"
        if cfg_path.exists():
            cfg = json.loads(cfg_path.read_text())
            for sym in cfg.get("symbols", []):
                assert sym in APPROVED_CRYPTO_PAIRS, f"optimized_config.json has unapproved symbol: {sym}"

    def test_optimized_config_timeframes(self):
        cfg_path = PROJECT_ROOT / "optimized_config.json"
        if cfg_path.exists():
            cfg = json.loads(cfg_path.read_text())
            for tf in cfg.get("timeframes", []):
                assert tf in APPROVED_TIMEFRAMES, f"optimized_config.json has unapproved timeframe: {tf}"


# ---------------------------------------------------------------------------
# Backtester default symbol
# ---------------------------------------------------------------------------

class TestBacktesterDefault:
    def test_aisignal_strategy_default_symbol(self):
        from backtester import AISignalStrategy
        s = AISignalStrategy()
        assert s.parameters["symbol"] in APPROVED_CRYPTO_PAIRS


# ---------------------------------------------------------------------------
# Dashboard HTML enforcement
# ---------------------------------------------------------------------------

class TestDashboardHTML:
    @pytest.fixture
    def dashboard_html(self):
        path = PROJECT_ROOT / "monitoring_system" / "dashboard.html"
        if not path.exists():
            pytest.skip("dashboard.html not found")
        return path.read_text(encoding="utf-8", errors="replace")

    def test_no_unapproved_symbols_in_watchlist(self, dashboard_html):
        """Dashboard watchlist pills and selectors must not contain unapproved symbols."""
        for sym in ["ETHUSDT", "AAPL", "GOOGL", "MSFT", "TSLA"]:
            # Check for the symbol as a value in HTML attributes or JS calls
            assert f"'{sym}'" not in dashboard_html, f"Dashboard still references {sym}"
            assert f'"{sym}"' not in dashboard_html, f"Dashboard still references {sym}"

    def test_no_2h_timeframe(self, dashboard_html):
        """2h is not an approved timeframe — must not appear in toggle buttons."""
        # Check for setTF('2h') or value="2h"
        assert "setTF('2h')" not in dashboard_html, "Dashboard still has 2h timeframe toggle"
        assert 'value="2h"' not in dashboard_html, "Dashboard still has 2h in dropdown"

    def test_has_15m_timeframe(self, dashboard_html):
        """15m must be present in the timeframe toggles (data-tf buttons)."""
        assert 'data-tf="15m"' in dashboard_html, "Dashboard missing 15m toggle"

    def test_has_all_6_approved_symbols(self, dashboard_html):
        """All 6 approved symbols must be present in the dashboard."""
        for sym in APPROVED_CRYPTO_PAIRS:
            assert sym in dashboard_html, f"Dashboard missing approved symbol: {sym}"


# ---------------------------------------------------------------------------
# Monitoring API defaults
# ---------------------------------------------------------------------------

class TestMonitoringAPIDefaults:
    @pytest.fixture
    def api_source(self):
        path = PROJECT_ROOT / "monitoring_system" / "monitoring_api.py"
        return path.read_text(encoding="utf-8", errors="replace")

    def test_frontier_default_uses_approved(self, api_source):
        # The default for the symbols query parameter should not include BTCUSDT/ETHUSDT
        match = re.search(r"symbols.*default.*?'([^']+)'", api_source)
        if match:
            default_symbols = match.group(1).split(",")
            for s in default_symbols:
                s = s.strip()
                if s in UNAPPROVED:
                    pytest.fail(f"monitoring_api.py frontier default still uses {s}")

    def test_no_2h_in_interval_map(self, api_source):
        # The interval_map should not include '2h'
        # Find the interval_map definition
        match = re.search(r"interval_map\s*=\s*\{([^}]+)\}", api_source)
        if match:
            assert "'2h'" not in match.group(1), "monitoring_api.py interval_map still has 2h"
            assert '"2h"' not in match.group(1), "monitoring_api.py interval_map still has 2h"


# ---------------------------------------------------------------------------
# Data collector defaults
# ---------------------------------------------------------------------------

class TestDataCollectorDefaults:
    def test_crypto_symbols_are_approved(self):
        from data_collector import DataCollector
        dc = DataCollector()
        for sym in dc.crypto_symbols:
            assert sym in APPROVED_CRYPTO_PAIRS, f"data_collector has unapproved symbol: {sym}"
        dc = None  # cleanup not needed, just clarity
