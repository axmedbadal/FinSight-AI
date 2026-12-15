"""Agent failure isolation and attribution in the AI council.

A crashed agent must be logged and attributed distinctly from an agent that
simply found no signal. Either way it must not inject false confidence into the
council result.
"""

from __future__ import annotations

import logging

import pandas as pd
import pytest

from council_v2 import CouncilOrchestrator


def _raising(*_args: object, **_kwargs: object) -> tuple[str, float]:
    raise RuntimeError("simulated agent crash")


def _neutral(*_args: object, **_kwargs: object) -> tuple[str, float]:
    return "NEUTRAL", 0.0


@pytest.mark.unit
class TestAgentFailureIsolation:
    def test_failing_agent_is_logged_and_isolated(self, caplog: pytest.LogCaptureFixture) -> None:
        council = CouncilOrchestrator(symbols=["BTCUSDT"], timeframes=["1h"])
        failing_agent = "MomentumAgent"

        def fake_get_signal_fn(agent_name: str):
            return _raising if agent_name == failing_agent else _neutral

        council._get_signal_fn = fake_get_signal_fn  # type: ignore[method-assign]

        with caplog.at_level(logging.ERROR, logger="council_v2"):
            result = council.evaluate("BTCUSDT", "1h", pd.DataFrame(), "NORMAL")

        # A single crashed agent cannot raise out of the council.
        assert result.direction == "NEUTRAL"
        assert result.confidence == pytest.approx(0.0)
        assert result.passed_gate_count == 0
        # Crashed agents are skipped before the gate, never counted as rejections.
        assert failing_agent not in result.rejected_agents
        # ...but the failure is attributable in the logs.
        assert any(
            failing_agent in record.getMessage() for record in caplog.records
        ), [record.getMessage() for record in caplog.records]

    def test_multiple_failing_agents_do_not_create_confidence(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        council = CouncilOrchestrator(symbols=["BTCUSDT"], timeframes=["1h"])
        failing = {"MomentumAgent", "MeanReversionAgent", "DRLAgent"}

        def fake_get_signal_fn(agent_name: str):
            return _raising if agent_name in failing else _neutral

        council._get_signal_fn = fake_get_signal_fn  # type: ignore[method-assign]

        with caplog.at_level(logging.ERROR, logger="council_v2"):
            result = council.evaluate("BTCUSDT", "1h", pd.DataFrame(), "NORMAL")

        assert result.direction == "NEUTRAL"
        assert result.passed_gate_count == 0
        logged = " ".join(record.getMessage() for record in caplog.records)
        for name in failing:
            assert name in logged
