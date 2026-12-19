"""v1.2.0 ARCH-1 / DATA-3 / SIG-1 regression tests.

The default live ``SignalGenerator`` path must route through the 15-agent
``CouncilOrchestrator`` and the mandatory ``SignalIntegrityGate``, fail closed
when the council/meta-labeler is unavailable, reject stale or gapped candles
before evaluation, and keep the legacy 6-agent path behind an explicit opt-out.
"""

from __future__ import annotations

import logging
import os
import time
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from council_v2 import CouncilOrchestrator
from meta_labeler import MetaLabelerResult
from signal_generator import AgentSignalType, MarketRegime, SignalGenerator, SignalType
from signal_integrity_gate import FreshnessCheck


def _make_features(
    tf: str = "1d",
    n: int = 80,
    *,
    stale_seconds: int = 0,
    inject_gap: bool = False,
) -> pd.DataFrame:
    freq = {"5m": "5min", "15m": "15min", "1h": "1h", "4h": "4h", "1d": "1D"}[tf]
    floor = "5min" if tf == "5m" else ("D" if tf == "1d" else freq)
    end = pd.Timestamp.now(tz="UTC").floor(floor) - pd.Timedelta(seconds=stale_seconds)
    times = pd.date_range(end=end, periods=n, freq=freq)
    close = np.full(n, 100.0)
    close[-1] = 103.0
    df = pd.DataFrame(
        {
            "timestamp": times,
            "open": close - 0.1,
            "high": close + 0.5,
            "low": close - 0.5,
            "close": close,
            "volume": np.ones(n),
        }
    )
    df.loc[df.index[-1], "volume"] = 3.0
    if inject_gap:
        # Drop the penultimate candle -> a 2x interval gap in the recent tail.
        df = df.drop(df.index[-2]).reset_index(drop=True)
    return df


class _CalibratedMetaLabeler:
    calibrated = True

    def __init__(self, probability: float = 0.9):
        self.probability = probability

    def predict(self, features: dict[str, float]) -> MetaLabelerResult:
        return MetaLabelerResult(
            probability=self.probability,
            calibrated=True,
            model_version=3,
            timestamp=pd.Timestamp.now(tz="UTC").isoformat(),
        )


class _UncalibratedMetaLabeler:
    def predict(self, features: dict[str, float]) -> MetaLabelerResult:
        return MetaLabelerResult(
            probability=0.5,
            calibrated=False,
            model_version=0,
            timestamp=pd.Timestamp.now(tz="UTC").isoformat(),
        )


def _build_generator(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    features: dict[str, pd.DataFrame],
    *,
    extra_config: dict | None = None,
    meta_labeler=None,
    council_v2=None,
    with_council: bool = True,
) -> tuple[SignalGenerator, list[tuple], list[dict]]:
    gen = SignalGenerator.__new__(SignalGenerator)
    gen.data_dir = tmp_path
    gen.cache_dir = tmp_path / "cache"
    gen.logs_dir = tmp_path / "logs"
    for d in (gen.data_dir, gen.cache_dir, gen.logs_dir):
        d.mkdir(parents=True, exist_ok=True)
    gen.config = gen._build_config(extra_config)
    gen.logger = logging.getLogger("test.live_council")
    gen.feature_cache = None
    gen.computation_cache = {}
    gen.performance_stats = defaultdict(list)
    gen.consecutive_no_trade_cycles = 0
    gen.agents = []
    gen.consensus_manager = None
    gen.feature_engineer = None
    gen.meta_labeler = meta_labeler
    if council_v2 is not None:
        gen.council_v2 = council_v2
    elif with_council:
        gen.council_v2 = CouncilOrchestrator(symbols=[], timeframes=["1d"])
    else:
        gen.council_v2 = None
        gen._council_v2_init_error = "simulated init failure"

    monkeypatch.setattr(gen, "_load_sentiment_data", lambda symbol, ts=None: {})
    monkeypatch.setattr(
        gen, "_load_technical_features",
        lambda symbol, timeframe="5m": features.get(timeframe),
    )
    monkeypatch.setattr(
        gen, "_detect_market_regime", lambda df: MarketRegime.TRENDING_UP
    )
    monkeypatch.setattr(gen, "_calculate_technical_score", lambda df: (0.4, {}))
    monkeypatch.setattr(gen, "_calculate_sentiment_score", lambda data, sym: 0.2)
    monkeypatch.setattr(gen, "_calculate_ml_score", lambda df: 0.3)

    rejected: list[tuple] = []
    monkeypatch.setattr(
        gen, "_log_rejected_signal",
        lambda symbol, signal_type, conf, reason: rejected.append(
            (symbol, signal_type, conf, reason)
        ),
    )
    saved_states: list[dict] = []

    def _capture_state(symbol, agent_signals, sentiment_score, ml_score, regime_val):
        saved_states.append({
            "symbol": symbol,
            "agents": list(agent_signals),
            "sentiment_score": sentiment_score,
            "ml_score": ml_score,
            "regime": regime_val,
        })

    monkeypatch.setattr(gen, "_save_council_state", _capture_state)
    return gen, rejected, saved_states


@pytest.mark.unit
class TestLiveCouncilV2Integration:
    def test_v2_is_default_live_path(self, tmp_path, monkeypatch):
        gen, rejected, saved = _build_generator(
            tmp_path, monkeypatch, {"1d": _make_features("1d")},
            extra_config={"signal_timeframe": "1d"},
            meta_labeler=_CalibratedMetaLabeler(0.9),
        )
        assert gen.config["council_v2_enabled"] is True

        signal = gen._generate_single_signal("BTCUSDT", pd.Timestamp.now().to_pydatetime())

        assert signal is not None
        assert signal.signal_type in (
            SignalType.BUY, SignalType.SELL,
            SignalType.STRONG_BUY, SignalType.STRONG_SELL,
        )
        assert signal.confidence > 0
        meta = signal.metadata
        assert meta["council_version"] == "v2"
        assert meta["council_v2"] is True
        assert meta["meta_prob"] == pytest.approx(0.9)
        assert meta["meta_labeler_status"] == "calibrated"
        assert meta["gate_stats"]["passed"] > 0
        assert meta["total_agents"] == 15
        # Per-agent attribution covers every council member.
        assert len(meta["agent_confidence"]) == 15
        for detail in meta["agent_confidence"].values():
            assert {"signal", "confidence", "gate_passed", "reason"} <= set(detail)
        assert meta["mtf_directions"]["1d"] == "up"
        assert meta["expires_at"]
        # Dashboard council state was written with per-agent rows.
        assert saved and len(saved[0]["agents"]) == 15
        first_agent = saved[0]["agents"][0]
        assert hasattr(first_agent, "signal_type")
        assert first_agent.signal_type.name in ("BUY", "SELL", "NEUTRAL")
        assert rejected == []

    def test_uncalibrated_meta_labeler_fails_closed(self, tmp_path, monkeypatch):
        gen, rejected, saved = _build_generator(
            tmp_path, monkeypatch, {"1d": _make_features("1d")},
            extra_config={"signal_timeframe": "1d"},
            meta_labeler=_UncalibratedMetaLabeler(),
        )

        signal = gen._generate_single_signal("BTCUSDT", pd.Timestamp.now().to_pydatetime())

        assert signal is not None
        assert signal.signal_type == SignalType.HOLD
        assert signal.confidence == 0.0
        meta = signal.metadata
        assert meta["council_version"] == "v2"
        assert meta["meta_prob"] is None
        assert meta["meta_labeler_status"] == "meta_labeler_uncalibrated"
        assert meta["gate_stats"]["passed"] == 0
        assert meta["gate_stats"]["rejected"] > 0
        assert saved, "council state should still be saved for dashboard visibility"

    def test_missing_orchestrator_fails_closed(self, tmp_path, monkeypatch):
        gen, rejected, saved = _build_generator(
            tmp_path, monkeypatch, {"1d": _make_features("1d")},
            extra_config={"signal_timeframe": "1d"},
            meta_labeler=_CalibratedMetaLabeler(0.9),
            with_council=False,
        )

        signal = gen._generate_single_signal("BTCUSDT", pd.Timestamp.now().to_pydatetime())

        assert signal is not None
        assert signal.signal_type == SignalType.HOLD
        assert signal.confidence == 0.0
        assert "council_v2_unavailable" in signal.metadata["rejected_reason"]
        assert any("data" not in r[3] for r in rejected)
        assert saved, "council state should record the fail-closed cycle"

    def test_legacy_path_runs_only_when_explicitly_disabled(self, tmp_path, monkeypatch):
        features = _make_features("1d")
        gen, _, saved = _build_generator(
            tmp_path, monkeypatch, {"1d": features},
            extra_config={"council_v2_enabled": False, "signal_timeframe": "1d"},
            meta_labeler=_CalibratedMetaLabeler(0.9),
        )

        # Legacy council: no agents, neutral consensus.
        gen.agents = []
        gen.consensus_manager = SimpleNamespace(
            aggregate_signals=lambda agents, regime, symbol=None: {
                "consensus": AgentSignalType.NEUTRAL,
                "confidence": 0.0,
                "agreement": 0.0,
                "votes": {},
            }
        )
        called = {"v2": False}
        monkeypatch.setattr(
            gen, "_generate_signal_v2",
            lambda **kwargs: called.__setitem__("v2", True),
        )

        signal = gen._generate_single_signal("BTCUSDT", pd.Timestamp.now().to_pydatetime())

        assert signal is not None
        assert signal.signal_type == SignalType.HOLD
        assert "council_v2" not in (signal.metadata or {})
        assert called["v2"] is False
        assert saved

    def test_stale_candles_rejected_before_signal_generation(self, tmp_path, monkeypatch):
        stale = _make_features("5m", stale_seconds=12 * 60)  # > 2 x 5m periods
        gen, rejected, saved = _build_generator(
            tmp_path, monkeypatch, {"5m": stale},
            meta_labeler=_CalibratedMetaLabeler(0.9),
        )
        gen.config["signal_timeframe"] = "5m"

        signal = gen._generate_single_signal("BTCUSDT", pd.Timestamp.now().to_pydatetime())

        assert signal is None
        assert rejected and rejected[-1][3].startswith("data_integrity:")
        assert "stale_candles" in rejected[-1][3]
        assert saved == []

    def test_candle_gap_rejected_before_signal_generation(self, tmp_path, monkeypatch):
        gapped = _make_features("1d", inject_gap=True)
        gen, rejected, saved = _build_generator(
            tmp_path, monkeypatch, {"1d": gapped},
            extra_config={"signal_timeframe": "1d"},
            meta_labeler=_CalibratedMetaLabeler(0.9),
        )

        signal = gen._generate_single_signal("BTCUSDT", pd.Timestamp.now().to_pydatetime())

        assert signal is None
        assert rejected and "candle_gap_recent" in rejected[-1][3]
        assert saved == []

    def test_5m_mtf_directions_computed_and_missing_confirmation_rejects(self, tmp_path, monkeypatch):
        features = {
            "5m": _make_features("5m"),
            "15m": _make_features("15m"),
            "1h": _make_features("1h"),
            "4h": _make_features("4h"),
        }
        gen, _, _ = _build_generator(
            tmp_path, monkeypatch, features,
            meta_labeler=_CalibratedMetaLabeler(0.9),
        )
        gen.config["signal_timeframe"] = "5m"

        directions = gen._compute_tf_directions("BTCUSDT", "5m", features["5m"])
        assert directions == {"5m": "up", "15m": "up", "1h": "up", "4h": "up"}

        missing_one = dict(features)
        missing_one.pop("15m")
        gen2, _, _ = _build_generator(
            tmp_path, monkeypatch, missing_one,
            meta_labeler=_CalibratedMetaLabeler(0.9),
        )
        gen2.config["signal_timeframe"] = "5m"
        directions2 = gen2._compute_tf_directions("BTCUSDT", "5m", missing_one["5m"])
        assert directions2["15m"] == "none"
        assert directions2["1h"] == "up"

    def test_stale_feature_file_not_used_as_fallback(self, tmp_path, monkeypatch):
        """SIG-1: live fetch failure must not fall back to a stale feature CSV."""
        feat_dir = tmp_path / "processed" / "features"
        feat_dir.mkdir(parents=True)
        csv_path = feat_dir / "features_BTCUSDT_5m_test.csv"
        _make_features("5m").to_csv(csv_path, index=False)
        old = time.time() - 3600
        os.utime(csv_path, (old, old))

        gen = SignalGenerator.__new__(SignalGenerator)
        gen.data_dir = tmp_path
        gen.logger = logging.getLogger("test.stale")
        gen.feature_cache = None
        monkeypatch.setattr(gen, "_fetch_and_compute_features", lambda s, tf: None)

        assert gen._load_technical_features("BTCUSDT", "5m") is None


@pytest.mark.unit
class TestFreshnessGateTimeframes:
    def test_5m_candle_within_two_periods_passes(self, tmp_path, monkeypatch):
        check = FreshnessCheck()
        old_but_valid = pd.Timestamp.now(tz="UTC").to_pydatetime() - pd.Timedelta(minutes=4)
        assert check.check(old_but_valid, "5m").passed is True

    def test_5m_candle_older_than_grace_fails(self):
        check = FreshnessCheck()
        stale = pd.Timestamp.now(tz="UTC").to_pydatetime() - pd.Timedelta(minutes=11)
        assert check.check(stale, "5m").passed is False

    def test_explicit_max_age_still_enforced(self):
        check = FreshnessCheck(max_age_ms=100)
        stale = pd.Timestamp.now(tz="UTC").to_pydatetime() - pd.Timedelta(seconds=1)
        assert check.check(stale, "15m").passed is False

    def test_aware_non_utc_timestamp_is_converted(self):
        check = FreshnessCheck(max_age_ms=60_000)
        now_utc = pd.Timestamp.now(tz="UTC")
        # A fresh instant expressed in +05:00 must not be misread as stale.
        plus5 = now_utc.tz_convert("Etc/GMT-5").to_pydatetime()
        assert check.check(plus5, "15m").passed is True


@pytest.mark.unit
class TestCouncilOrchestratorAttribution:
    def test_per_agent_attribution_and_explicit_meta_prob(self):
        features = _make_features("1d")
        council = CouncilOrchestrator(
            symbols=["BTCUSDT"],
            timeframes=["1d"],
            meta_labeler_fn=lambda: 0.9,
        )
        class _Fresh:
            timestamp = pd.Timestamp.now(tz="UTC").to_pydatetime()
            atr = 0.6
            price = 103.0

        result = council.evaluate(
            "BTCUSDT", "1d", features, "TRENDING_UP",
            market_data=_Fresh(), meta_prob=0.9,
        )
        assert result.meta_prob == pytest.approx(0.9)
        assert result.gate_stats["total"] == result.gate_stats["passed"] + result.gate_stats["rejected"]
        assert set(result.agent_signals) == {a for a in council.agents if a not in council.disabled_agents}
        for details in result.agent_signals.values():
            assert details["gate_passed"] is True or details.get("reason")
        assert result.passed_gate_count > 0

    def test_explicit_none_meta_prob_fails_closed_even_with_labeler_fn(self):
        features = _make_features("1d")
        council = CouncilOrchestrator(
            symbols=["BTCUSDT"],
            timeframes=["1d"],
            meta_labeler_fn=lambda: 0.99,
        )
        class _Fresh:
            timestamp = pd.Timestamp.now(tz="UTC").to_pydatetime()
            atr = 0.6
            price = 103.0

        result = council.evaluate(
            "BTCUSDT", "1d", features, "TRENDING_UP",
            market_data=_Fresh(), meta_prob=None,
        )
        assert result.passed_gate_count == 0
        assert result.direction == "NEUTRAL"
        assert result.meta_prob is None
