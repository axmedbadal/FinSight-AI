"""Hand-calculated regression tests for ``RiskManager.can_open_position``.

The paper executor calls this gate before every fill. A false approval here is
worse than a false rejection, so the tests assert both the arithmetic and the
fail-closed behaviour on malformed state.
"""

from __future__ import annotations

import pytest

from circuit_breakers import CircuitBreaker
from config_schema import CircuitBreakerConfig
from risk_manager import RiskLimits, RiskManager


@pytest.fixture()
def manager() -> RiskManager:
    return RiskManager(initial_capital=100_000.0)


@pytest.mark.unit
class TestCanOpenPosition:
    def test_valid_order_is_allowed(self, manager: RiskManager) -> None:
        allowed, reason = manager.can_open_position(
            "BTCUSDT", 0.01, price=100.0, quantity_unit="fraction"
        )

        assert allowed is True
        assert reason == ""

    def test_duplicate_open_position_is_rejected(self, manager: RiskManager) -> None:
        assert manager.open_trade("BTCUSDT", 100.0, 0.01, "BUY") is True

        allowed, reason = manager.can_open_position("BTCUSDT", 0.01, price=100.0)

        assert allowed is False
        assert "Duplicate" in reason

    def test_same_side_duplicate_is_rejected_with_explicit_side(
        self, manager: RiskManager
    ) -> None:
        assert manager.open_trade("BTCUSDT", 100.0, 0.01, "BUY") is True

        allowed, reason = manager.can_open_position(
            "BTCUSDT", 0.01, price=100.0, side="BUY"
        )

        assert allowed is False
        assert "Duplicate" in reason

    def test_opposite_side_is_allowed_to_close(
        self, manager: RiskManager
    ) -> None:
        assert manager.open_trade("BTCUSDT", 100.0, 0.01, "SELL") is True

        allowed, reason = manager.can_open_position(
            "BTCUSDT", 0.01, price=100.0, side="BUY"
        )

        assert allowed is True, reason

    def test_opposite_side_does_not_add_exposure(self, manager: RiskManager) -> None:
        manager.risk_limits.max_position_size = 0.01
        manager.risk_limits.max_total_exposure = 0.01
        assert manager.open_trade("BTCUSDT", 100.0, 0.01, "BUY") is True

        # A close order larger than the configured cap is still an exit.
        allowed, reason = manager.can_open_position(
            "BTCUSDT", 0.5, price=100.0, side="SELL"
        )

        assert allowed is True, reason

    def test_per_asset_limit_is_enforced(self, manager: RiskManager) -> None:
        # 6,000 / 100,000 = 6% > 5% max_position_size.
        allowed, reason = manager.can_open_position(
            "BTCUSDT", 0.06, price=100.0, quantity_unit="fraction"
        )

        assert allowed is False
        assert "Position size limit" in reason

    def test_total_exposure_limit_is_enforced(self, manager: RiskManager) -> None:
        manager.risk_limits.max_total_exposure = 0.15
        manager.risk_limits.max_position_size = 0.10
        # Existing 8,000 notional. Proposed 6,000 => 14,000 / 100,000 = 14%.
        assert manager.open_trade("ETHUSDT", 100.0, 0.08, "BUY") is True

        # 14% is below 15%; this smaller order is allowed.
        allowed, reason = manager.can_open_position(
            "BTCUSDT", 0.06, price=100.0, quantity_unit="fraction"
        )
        assert allowed is True, reason

        # Existing 8,000 + 8,000 = 16,000 / 100,000 = 16% > 15%.
        allowed, reason = manager.can_open_position(
            "SOLUSDT", 0.08, price=100.0, quantity_unit="fraction"
        )
        assert allowed is False
        assert "exposure limit" in reason

    def test_available_capital_is_enforced(self, manager: RiskManager) -> None:
        manager.risk_limits.max_position_size = 1.0
        manager.risk_limits.max_total_exposure = 2.0
        # Existing 95,000 notional leaves only 5,000 of equity.
        assert manager.open_trade("ETHUSDT", 100.0, 0.95, "BUY") is True

        allowed, reason = manager.can_open_position(
            "BTCUSDT", 500.0, price=100.0, quantity_unit="units"
        )

        assert allowed is False
        assert "Insufficient available capital" in reason

    def test_daily_loss_limit_is_enforced(self, manager: RiskManager) -> None:
        # 2% daily limit on 100,000 equity = 2,000 loss.
        manager.record_realized_pnl(-2_000.0)

        allowed, reason = manager.can_open_position("BTCUSDT", 0.01, price=100.0)

        assert allowed is False
        assert "Daily loss limit" in reason

    def test_weekly_loss_limit_is_enforced(self, manager: RiskManager) -> None:
        # 5% weekly limit on 100,000 equity = 5,000 loss.
        manager.record_realized_pnl(-5_000.0)

        allowed, reason = manager.can_open_position("BTCUSDT", 0.01, price=100.0)

        assert allowed is False
        assert "loss limit" in reason

    def test_drawdown_limit_is_enforced(self, manager: RiskManager) -> None:
        # Peak 100,000 -> 85,000 is exactly the 15% maximum drawdown.
        manager.update_portfolio_value(85_000.0)

        allowed, reason = manager.can_open_position("BTCUSDT", 0.01, price=100.0)

        assert allowed is False
        assert "Drawdown limit" in reason

    @pytest.mark.parametrize("bad_equity", [0.0, -1.0, float("nan"), float("inf")])
    def test_invalid_equity_fails_closed(
        self, manager: RiskManager, bad_equity: float
    ) -> None:
        manager.portfolio_value = bad_equity

        allowed, reason = manager.can_open_position("BTCUSDT", 0.01, price=100.0)

        assert allowed is False
        assert "portfolio value" in reason.lower()

    @pytest.mark.parametrize("bad_quantity", [0.0, -1.0, float("nan"), float("inf"), "x"])
    def test_invalid_quantity_fails_closed(
        self, manager: RiskManager, bad_quantity: object
    ) -> None:
        allowed, _ = manager.can_open_position("BTCUSDT", bad_quantity, price=100.0)

        assert allowed is False

    @pytest.mark.parametrize("bad_price", [0.0, -1.0, float("nan"), float("inf")])
    def test_invalid_price_fails_closed(
        self, manager: RiskManager, bad_price: float
    ) -> None:
        allowed, _ = manager.can_open_position(
            "BTCUSDT", 0.01, price=bad_price, quantity_unit="units"
        )

        assert allowed is False

    def test_unit_quantity_requires_price(self, manager: RiskManager) -> None:
        allowed, reason = manager.can_open_position(
            "BTCUSDT", 10.0, quantity_unit="units"
        )

        assert allowed is False
        assert "Price required" in reason

    def test_open_trade_ignores_unusable_values(self, manager: RiskManager) -> None:
        assert manager.open_trade("BTCUSDT", 0.0, 0.01, "BUY") is False
        assert manager.open_trade("BTCUSDT", 100.0, 0.0, "BUY") is False
        assert manager.open_trade("", 100.0, 0.01, "BUY") is False
        assert manager.positions == []

    def test_close_trade_removes_position(self, manager: RiskManager) -> None:
        assert manager.open_trade("BTCUSDT", 100.0, 0.01, "BUY") is True

        assert manager.close_trade("BTCUSDT") is True
        assert manager.positions == []

    def test_sync_open_positions_replaces_book(self, manager: RiskManager) -> None:
        assert manager.open_trade("OLDUSDT", 50.0, 0.01, "BUY") is True

        manager.sync_open_positions(
            [
                {
                    "symbol": "BTCUSDT",
                    "quantity": 2.5,
                    "entry_price": 100.0,
                    "current_price": 102.0,
                }
            ],
            equity=99_000.0,
        )

        assert [p.symbol for p in manager.positions] == ["BTCUSDT"]
        assert manager.positions[0].quantity == pytest.approx(2.5)
        assert manager.portfolio_value == pytest.approx(99_000.0)

    def test_sync_open_positions_skips_malformed_rows(
        self, manager: RiskManager
    ) -> None:
        manager.sync_open_positions(
            [
                {"symbol": "", "quantity": 1.0, "entry_price": 100.0},
                {"symbol": "BTCUSDT", "quantity": 0.0, "entry_price": 100.0},
                {"symbol": "BTCUSDT", "quantity": 1.0, "entry_price": 0.0},
                {"symbol": "BTCUSDT", "quantity": "nan", "entry_price": 100.0},
                {"symbol": "BADUSDT", "quantity": 1.0, "entry_price": 100.0, "volatility": "x"},
                {"symbol": "ETHUSDT", "quantity": 1.0, "entry_price": 100.0},
            ],
            equity=float("nan"),
        )

        assert [p.symbol for p in manager.positions] == ["ETHUSDT"]
        assert manager.portfolio_value == pytest.approx(100_000.0)

    def test_record_realized_pnl_updates_equity(self, manager: RiskManager) -> None:
        manager.record_realized_pnl(-1_000.0)

        assert manager.portfolio_value == pytest.approx(99_000.0)
        assert manager._daily_realized_pnl == pytest.approx(-1_000.0)

    def test_position_fraction_is_converted_to_units(self, manager: RiskManager) -> None:
        # 1% of 100,000 at $100 = 10 units.
        assert manager.open_trade("BTCUSDT", 100.0, 0.01, "BUY") is True

        assert manager.positions[0].quantity == pytest.approx(10.0)


@pytest.mark.unit
class TestRiskLimitDefaults:
    def test_total_exposure_default_is_conservative(self) -> None:
        assert RiskLimits().max_total_exposure == pytest.approx(0.80)


def _relax_concentration(manager: RiskManager) -> None:
    """Raise every limit so a single concentration rule can be isolated."""
    manager.risk_limits.max_position_size = 1.0
    manager.risk_limits.max_total_exposure = 1.0
    manager.risk_limits.max_sector_exposure = 1.0
    manager.risk_limits.max_geographic_exposure = 1.0
    manager.risk_limits.max_asset_class_exposure = 1.0
    manager.risk_limits.max_correlation_exposure = 1.0


@pytest.mark.unit
class TestPortfolioConcentrationLimits:
    """RISK-1: sector/geographic/asset-class/correlation limits are enforced."""

    def test_sector_limit_is_enforced(self, manager: RiskManager) -> None:
        _relax_concentration(manager)
        manager.risk_limits.max_sector_exposure = 0.10
        assert manager.open_trade("ETHUSDT", 100.0, 0.06, "BUY") is True

        allowed, reason = manager.can_open_position(
            "BTCUSDT", 0.06, price=100.0, quantity_unit="fraction"
        )

        assert allowed is False
        assert "Sector exposure limit exceeded" in reason
        assert "crypto" in reason

    def test_sector_limit_allows_a_different_sector(self, manager: RiskManager) -> None:
        _relax_concentration(manager)
        manager.risk_limits.max_sector_exposure = 0.10
        assert (
            manager.open_trade("ETHUSDT", 100.0, 0.06, "BUY", sector="defi") is True
        )

        allowed, reason = manager.can_open_position(
            "BTCUSDT", 0.06, price=100.0, sector="layer1"
        )

        assert allowed is True, reason

    def test_geographic_limit_is_enforced(self, manager: RiskManager) -> None:
        _relax_concentration(manager)
        manager.risk_limits.max_geographic_exposure = 0.10
        assert manager.open_trade("ETHUSDT", 100.0, 0.06, "BUY") is True

        allowed, reason = manager.can_open_position(
            "BTCUSDT", 0.06, price=100.0
        )

        assert allowed is False
        assert "Geographic exposure limit exceeded" in reason
        assert "global" in reason

    def test_asset_class_limit_is_enforced(self, manager: RiskManager) -> None:
        _relax_concentration(manager)
        manager.risk_limits.max_asset_class_exposure = 0.10
        assert manager.open_trade("ETHUSDT", 100.0, 0.06, "BUY") is True

        allowed, reason = manager.can_open_position(
            "BTCUSDT", 0.06, price=100.0
        )

        assert allowed is False
        assert "Asset class exposure limit exceeded" in reason
        assert "crypto" in reason

    def test_crypto_correlation_limit_is_enforced(self, manager: RiskManager) -> None:
        _relax_concentration(manager)
        manager.risk_limits.max_correlation_exposure = 0.10
        assert manager.open_trade("ETHUSDT", 100.0, 0.06, "BUY") is True

        allowed, reason = manager.can_open_position(
            "BTCUSDT", 0.06, price=100.0
        )

        assert allowed is False
        assert "Correlation exposure limit exceeded" in reason

    def test_crypto_correlation_within_limit_is_allowed(
        self, manager: RiskManager
    ) -> None:
        _relax_concentration(manager)
        manager.risk_limits.max_correlation_exposure = 0.30
        assert manager.open_trade("ETHUSDT", 100.0, 0.08, "BUY") is True

        allowed, reason = manager.can_open_position(
            "BTCUSDT", 0.06, price=100.0
        )

        assert allowed is True, reason

    def test_explicit_low_correlation_allows(self, manager: RiskManager) -> None:
        _relax_concentration(manager)
        manager.risk_limits.max_correlation_exposure = 0.10
        assert manager.open_trade("ETHUSDT", 100.0, 0.06, "BUY") is True

        allowed, reason = manager.can_open_position(
            "BTCUSDT",
            0.06,
            price=100.0,
            correlations={"ETHUSDT": 0.1},
        )

        assert allowed is True, reason

    def test_explicit_high_correlation_rejects(self, manager: RiskManager) -> None:
        _relax_concentration(manager)
        manager.risk_limits.max_correlation_exposure = 0.10
        assert manager.open_trade("ETHUSDT", 100.0, 0.06, "BUY") is True

        allowed, reason = manager.can_open_position(
            "BTCUSDT",
            0.06,
            price=100.0,
            correlations={"ETHUSDT": 0.95},
        )

        assert allowed is False
        assert "Correlation exposure limit exceeded" in reason

    def test_invalid_correlations_mapping_fails_closed(
        self, manager: RiskManager
    ) -> None:
        _relax_concentration(manager)

        allowed, reason = manager.can_open_position(
            "BTCUSDT", 0.06, price=100.0, correlations="not-a-mapping"
        )

        assert allowed is False
        assert "Invalid correlations mapping" in reason

    @pytest.mark.parametrize("threshold", [-0.1, 1.5, float("nan")])
    def test_invalid_correlation_threshold_fails_closed(
        self, manager: RiskManager, threshold: float
    ) -> None:
        _relax_concentration(manager)

        allowed, reason = manager.can_open_position(
            "BTCUSDT", 0.06, price=100.0, correlation_threshold=threshold
        )

        assert allowed is False
        assert "Invalid correlation threshold" in reason

    def test_invalid_concentration_limit_fails_closed(
        self, manager: RiskManager
    ) -> None:
        _relax_concentration(manager)
        manager.risk_limits.max_sector_exposure = 0.0

        allowed, reason = manager.can_open_position(
            "BTCUSDT", 0.06, price=100.0
        )

        assert allowed is False
        assert "Invalid sector exposure limit" in reason

    def test_open_trade_defaults_crypto_classification(
        self, manager: RiskManager
    ) -> None:
        assert manager.open_trade("BTCUSDT", 100.0, 0.01, "BUY") is True

        position = manager.positions[0]
        assert position.sector == "crypto"
        assert position.geographic_region == "global"
        assert position.asset_class == "crypto"

    def test_open_trade_preserves_explicit_classification(
        self, manager: RiskManager
    ) -> None:
        assert (
            manager.open_trade(
                "AAPL",
                150.0,
                0.01,
                "BUY",
                sector="technology",
                geographic_region="us",
                asset_class="equity",
            )
            is True
        )

        position = manager.positions[0]
        assert position.sector == "technology"
        assert position.geographic_region == "us"
        assert position.asset_class == "equity"


class _StubBreaker:
    def __init__(
        self,
        can_trade: bool = True,
        reasons: list[str] | None = None,
        error: Exception | None = None,
    ) -> None:
        self._can_trade = can_trade
        self._reasons = list(reasons or [])
        self._error = error
        self.recorded: list[tuple[str, float]] = []

    def can_trade(self) -> bool:
        if self._error is not None:
            raise self._error
        return self._can_trade

    def get_halt_reasons(self) -> list[str]:
        return list(self._reasons)

    def record_trade(self, symbol: str, pnl_pct: float) -> None:
        self.recorded.append((symbol, pnl_pct))


@pytest.mark.unit
class TestCircuitBreakerIntegration:
    """RISK-2: a supplied breaker is fail-closed for new exposure only."""

    def test_halted_breaker_rejects_new_position(self) -> None:
        breaker = _StubBreaker(can_trade=False, reasons=["daily_loss"])
        manager = RiskManager(initial_capital=100_000.0, circuit_breaker=breaker)

        allowed, reason = manager.can_open_position("BTCUSDT", 0.01, price=100.0)

        assert allowed is False
        assert "Circuit breaker halted" in reason
        assert "daily_loss" in reason

    def test_breaker_error_fails_closed(self) -> None:
        breaker = _StubBreaker(error=RuntimeError("breaker unavailable"))
        manager = RiskManager(initial_capital=100_000.0, circuit_breaker=breaker)

        allowed, reason = manager.can_open_position("BTCUSDT", 0.01, price=100.0)

        assert allowed is False
        assert "Circuit breaker evaluation failed" in reason

    def test_active_breaker_allows_new_position(self) -> None:
        breaker = _StubBreaker()
        manager = RiskManager(initial_capital=100_000.0, circuit_breaker=breaker)

        allowed, reason = manager.can_open_position("BTCUSDT", 0.01, price=100.0)

        assert allowed is True, reason

    def test_opposite_side_close_bypasses_halted_breaker(self) -> None:
        breaker = _StubBreaker(can_trade=False)
        manager = RiskManager(initial_capital=100_000.0, circuit_breaker=breaker)
        assert manager.open_trade("BTCUSDT", 100.0, 0.01, "SELL") is True

        allowed, reason = manager.can_open_position(
            "BTCUSDT", 0.01, price=100.0, side="BUY"
        )

        assert allowed is True, reason

    def test_record_realized_pnl_forwards_percentage_to_breaker(self) -> None:
        breaker = _StubBreaker()
        manager = RiskManager(initial_capital=100_000.0, circuit_breaker=breaker)

        manager.record_realized_pnl(-1_000.0, symbol="BTCUSDT")

        assert breaker.recorded == [("BTCUSDT", pytest.approx(-0.01))]
        assert manager.portfolio_value == pytest.approx(99_000.0)

    def test_record_realized_pnl_ignores_non_finite(self) -> None:
        breaker = _StubBreaker()
        manager = RiskManager(initial_capital=100_000.0, circuit_breaker=breaker)

        manager.record_realized_pnl(float("nan"), symbol="BTCUSDT")

        assert breaker.recorded == []
        assert manager.portfolio_value == pytest.approx(100_000.0)

    def test_real_breaker_halts_after_daily_loss(self) -> None:
        breaker = CircuitBreaker(CircuitBreakerConfig(daily_loss_halt_pct=0.01))
        manager = RiskManager(initial_capital=100_000.0, circuit_breaker=breaker)
        manager.risk_limits.max_daily_loss = 1.0
        manager.risk_limits.max_weekly_loss = 1.0
        manager.risk_limits.max_drawdown = 1.0

        manager.record_realized_pnl(-2_000.0, symbol="BTCUSDT")

        allowed, reason = manager.can_open_position("BTCUSDT", 0.01, price=100.0)

        assert allowed is False
        assert "Circuit breaker halted" in reason
        assert "daily_loss" in reason
