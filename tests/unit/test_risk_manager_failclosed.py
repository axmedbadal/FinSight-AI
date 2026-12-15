"""Fail-closed behaviour for ``RiskManager.check_risk``.

The risk engine must reject a proposed trade whenever its inputs are missing,
non-finite or otherwise unusable. Silently approving such a trade is the most
dangerous failure mode in the whole pipeline.
"""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from risk_manager import RiskManager


def _signal(**overrides: object) -> SimpleNamespace:
    payload: dict[str, object] = {"signal_strength": 1.0, "position_size": None}
    payload.update(overrides)
    return SimpleNamespace(**payload)


@pytest.fixture()
def manager() -> RiskManager:
    return RiskManager(initial_capital=100_000.0)


@pytest.mark.unit
class TestCheckRiskFailClosed:
    def test_valid_signal_is_approved(self, manager: RiskManager) -> None:
        result = manager.check_risk([_signal()], 100_000.0, {})

        assert result.approved is True
        assert result.recommended_size > 0
        assert result.violations == []

    @pytest.mark.parametrize(
        "portfolio_value",
        [0, -1, float("nan"), float("inf"), float("-inf"), None, "not-a-number"],
    )
    def test_invalid_portfolio_value_is_rejected(
        self, manager: RiskManager, portfolio_value: object
    ) -> None:
        result = manager.check_risk([_signal()], portfolio_value, {})

        assert result.approved is False
        assert result.recommended_size == 0.0
        assert result.violations

    def test_no_signals_is_rejected(self, manager: RiskManager) -> None:
        result = manager.check_risk([], 100_000.0, {})

        assert result.approved is False
        assert result.recommended_size == 0.0
        assert "No signals provided" in result.violations

    @pytest.mark.parametrize("bad_size", [float("nan"), float("inf"), "abc"])
    def test_corrupt_position_size_is_rejected(
        self, manager: RiskManager, bad_size: object
    ) -> None:
        result = manager.check_risk(
            [_signal(position_size=bad_size)], 100_000.0, {}
        )

        assert result.approved is False
        assert result.recommended_size == 0.0
        assert any("position size" in v.lower() for v in result.violations)

    def test_non_numeric_signal_strength_falls_back_safely(
        self, manager: RiskManager
    ) -> None:
        result = manager.check_risk([_signal(signal_strength=None)], 100_000.0, {})

        assert math.isfinite(result.recommended_size)
        assert result.recommended_size > 0

    def test_zero_position_size_falls_back_to_limit(self, manager: RiskManager) -> None:
        result = manager.check_risk([_signal(position_size=0.0)], 100_000.0, {})

        assert result.approved is True
        assert result.recommended_size > 0

    def test_valid_position_size_is_used_directly(self, manager: RiskManager) -> None:
        result = manager.check_risk([_signal(position_size=0.02)], 100_000.0, {})

        assert result.approved is True
        assert result.recommended_size == pytest.approx(2000.0)
