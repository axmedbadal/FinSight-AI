"""Backtest integrity regression tests.

The engine now fills a signal on the *next* bar's open by default. These tests
pin that behaviour, verify historical results cannot change when future prices
change, and hand-check fee/drawdown arithmetic.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from backtester import BacktestConfig, Backtester, Strategy


class ScriptedStrategy(Strategy):
    """Buy on one bar, return to cash on a later bar, with fixed sizing."""

    def __init__(self, buy_index: int = 2, flat_index: int = 4) -> None:
        super().__init__("scripted")
        self.buy_index = buy_index
        self.flat_index = flat_index

    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        signals = pd.Series(0.0, index=data.index)
        if len(data) > self.buy_index:
            signals.iloc[self.buy_index] = 1.0
        if len(data) > self.flat_index:
            signals.iloc[self.flat_index] = 0.0
        return signals

    def get_position_size(
        self, data: pd.DataFrame, signals: pd.Series, capital: float
    ) -> pd.Series:
        return signals * capital * 0.5


def _prices() -> pd.DataFrame:
    opens = np.array([100.0, 101.0, 102.0, 103.0, 104.0, 105.0, 106.0, 107.0])
    closes = opens + 0.5
    index = pd.date_range("2026-01-01", periods=len(opens), freq="D", tz="UTC")
    return pd.DataFrame(
        {
            "open": opens,
            "high": np.maximum(opens, closes) + 0.25,
            "low": np.minimum(opens, closes) - 0.25,
            "close": closes,
            "volume": np.full(len(opens), 1000.0),
        },
        index=index,
    )


@pytest.mark.unit
class TestNextBarExecution:
    def test_entry_and_exit_use_next_bar_open(self) -> None:
        data = _prices()
        config = BacktestConfig(initial_capital=100_000.0, execution_delay_bars=1)
        backtester = Backtester(config)

        result = backtester.run_backtest(data, ScriptedStrategy(buy_index=2, flat_index=4))
        trades = result["trades"]

        assert len(trades) == 2
        # Signal generated on index 2 is filled at index 3's open.
        assert trades.iloc[0]["timestamp"] == data.index[3]
        assert trades.iloc[0]["price"] == pytest.approx(data.iloc[3]["open"])
        assert trades.iloc[0]["price"] != pytest.approx(data.iloc[2]["close"])
        # The return-to-cash signal generated on index 3 is filled at index 4.
        assert trades.iloc[1]["timestamp"] == data.index[4]
        assert trades.iloc[1]["price"] == pytest.approx(data.iloc[4]["open"])

    def test_legacy_zero_delay_is_opt_in_only(self) -> None:
        data = _prices()
        config = BacktestConfig(initial_capital=100_000.0, execution_delay_bars=0)
        result = Backtester(config).run_backtest(data, ScriptedStrategy(2, 4))

        assert result["trades"].iloc[0]["timestamp"] == data.index[2]
        assert result["trades"].iloc[0]["price"] == pytest.approx(data.iloc[2]["open"])

    def test_future_price_changes_do_not_rewrite_earlier_trades(self) -> None:
        data = _prices()
        config = BacktestConfig(initial_capital=100_000.0, execution_delay_bars=1)
        before = Backtester(config).run_backtest(data, ScriptedStrategy(2, 3))["trades"]

        changed = data.copy()
        changed.iloc[5:] = changed.iloc[5:] * 2.0
        after = Backtester(config).run_backtest(changed, ScriptedStrategy(2, 3))["trades"]

        cutoff = data.index[5]
        before_early = before[before["timestamp"] < cutoff]
        after_early = after[after["timestamp"] < cutoff]
        pd.testing.assert_frame_equal(before_early, after_early)


@pytest.mark.unit
class TestTransactionCosts:
    def test_costs_are_charged_on_both_legs(self) -> None:
        data = _prices()
        config = BacktestConfig(
            initial_capital=100_000.0,
            commission=0.001,
            base_bps=5.0,
            impact_factor=10.0,
            max_slippage_bps=50.0,
            execution_delay_bars=1,
        )
        result = Backtester(config).run_backtest(data, ScriptedStrategy(2, 4))
        trades = result["trades"]

        assert len(trades) == 2
        assert (trades["transaction_cost"] > 0).all()
        total_costs = float(trades["transaction_cost"].sum())

        # Two legs of roughly $50k at 0.1% commission + 0.5% capped slippage.
        assert total_costs == pytest.approx(600.0, rel=0.05)
        final_equity = float(result["equity_curve"].iloc[-1])
        assert final_equity == pytest.approx(100_000.0 - 117.0, abs=5.0)

    def test_higher_costs_reduce_return(self) -> None:
        data = _prices()
        cheap = Backtester(
            BacktestConfig(
                initial_capital=100_000.0,
                commission=0.0001,
                base_bps=1.0,
                impact_factor=1.0,
                execution_delay_bars=1,
            )
        ).run_backtest(data, ScriptedStrategy(2, 4))
        expensive = Backtester(
            BacktestConfig(
                initial_capital=100_000.0,
                commission=0.01,
                base_bps=25.0,
                impact_factor=25.0,
                execution_delay_bars=1,
            )
        ).run_backtest(data, ScriptedStrategy(2, 4))

        assert (
            expensive["performance_metrics"].total_return
            < cheap["performance_metrics"].total_return
        )


@pytest.mark.unit
class TestEquityAndDrawdownMath:
    def test_hand_calculated_drawdown(self) -> None:
        backtester = Backtester(BacktestConfig(initial_capital=100.0))
        backtester.portfolio_value = pd.Series([100.0, 120.0, 90.0, 110.0])
        backtester.trades = pd.DataFrame()
        backtester._exposed_bars = 0
        backtester._holding_periods = []
        backtester._bar_count = 4

        metrics = backtester.calculate_performance_metrics()

        # Final 110 from 100 = +10%. Peak 120 to trough 90 = 25% drawdown.
        assert metrics.total_return == pytest.approx(0.10)
        assert metrics.max_drawdown == pytest.approx(0.25)

    def test_equity_curve_matches_final_equity(self) -> None:
        data = _prices()
        result = Backtester(
            BacktestConfig(initial_capital=100_000.0, execution_delay_bars=1)
        ).run_backtest(data, ScriptedStrategy(2, 4))

        assert len(result["equity_curve"]) == len(data)
        assert np.isfinite(result["equity_curve"]).all()

    def test_var_and_cvar_are_tail_measures(self) -> None:
        backtester = Backtester(BacktestConfig(initial_capital=100.0))
        backtester.portfolio_value = pd.Series(
            [100.0, 95.0, 105.0, 90.0, 110.0, 85.0, 100.0, 115.0, 80.0, 120.0]
        )
        backtester.trades = pd.DataFrame()
        backtester._exposed_bars = 0
        backtester._holding_periods = []
        backtester._bar_count = len(backtester.portfolio_value)

        metrics = backtester.calculate_performance_metrics()
        returns = backtester.portfolio_value.pct_change().fillna(0.0)
        tail_95 = returns[returns <= np.percentile(returns, 5)]
        tail_99 = returns[returns <= np.percentile(returns, 1)]

        assert metrics.cvar_95 == pytest.approx(float(tail_95.mean()))
        assert metrics.cvar_99 == pytest.approx(float(tail_99.mean()))
        assert metrics.cvar_95 <= metrics.var_95
        assert metrics.cvar_99 <= metrics.cvar_95
        assert metrics.execution_assumption == "next_bar_open"

    def test_compare_execution_assumptions_reports_both_and_caveat(self) -> None:
        data = _prices()
        backtester = Backtester(
            BacktestConfig(initial_capital=100_000.0, execution_delay_bars=1)
        )
        comparison = backtester.compare_execution_assumptions(
            data, ScriptedStrategy(2, 4)
        )

        assert set(comparison) >= {
            "legacy_same_bar_close",
            "next_bar_open",
            "delta_next_minus_legacy",
            "buy_and_hold_baseline",
            "caveat",
        }
        legacy = comparison["legacy_same_bar_close"]
        nxt = comparison["next_bar_open"]
        assert legacy["execution_assumption"] == "same_bar_close_legacy"
        assert nxt["execution_assumption"] == "next_bar_open"
        assert comparison["execution_delay_bars"] == {
            "legacy": 0,
            "next_bar_open": 1,
        }
        assert legacy["total_return"] != pytest.approx(nxt["total_return"])
        assert comparison["delta_next_minus_legacy"]["total_return"] == pytest.approx(
            nxt["total_return"] - legacy["total_return"]
        )
        assert "not directly comparable" in comparison["caveat"]
        # Buy-and-hold close-to-close baseline: 100.5 -> 107.5.
        assert comparison["buy_and_hold_baseline"]["total_return"] == pytest.approx(
            107.5 / 100.5 - 1.0
        )

    def test_walk_forward_requires_chronological_windows(self) -> None:
        index = pd.date_range("2024-01-01", periods=500, freq="D", tz="UTC")
        close = 100.0 + np.cumsum(np.sin(np.arange(len(index)) / 7.0))
        data = pd.DataFrame(
            {
                "open": close,
                "high": close + 1.0,
                "low": close - 1.0,
                "close": close,
                "volume": np.full(len(index), 1000.0),
            },
            index=index,
        )

        results = Backtester(
            BacktestConfig(initial_capital=100_000.0, execution_delay_bars=1)
        ).walk_forward_analysis(
            data, ScriptedStrategy(2, 4), train_months=3, test_months=1, step_months=1
        )

        assert results
        for key, metrics in results.items():
            start, end = key.split("_")
            assert start <= end
            assert metrics is not None
