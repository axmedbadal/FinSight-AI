"""Hand-calculated regression tests for ``RiskManager.can_open_position``.

The paper executor calls this gate before every fill. A false approval here is
worse than a false rejection, so the tests assert both the arithmetic and the
fail-closed behaviour on malformed state.
"""

from __future__ import annotations

import pytest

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
