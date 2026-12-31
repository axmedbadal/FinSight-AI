"""
Comprehensive Trading Strategy Backtester

This module provides a complete backtesting framework for validating trading strategies
including performance metrics, risk analysis, optimization, and reporting capabilities.

Author: Financial AI System
Date: 2025-11-06
"""

import itertools
import json
import logging
import os
import warnings
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd
from scipy.optimize import differential_evolution

# Suppress warnings
warnings.filterwarnings('ignore')

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

@dataclass
class BacktestConfig:
    """Configuration class for backtesting parameters"""
    initial_capital: float = 100000.0
    commission: float = 0.001  # 0.1%
    slippage: float = 0.0005   # 0.05% (legacy fixed — overridden by adaptive model)
    spread: float = 0.0002     # 0.02%
    risk_free_rate: float = 0.02  # 2% annual risk-free rate
    benchmark: str = '^GSPC'  # S&P 500 as default benchmark
    max_drawdown_threshold: float = 0.20  # 20% max drawdown
    confidence_level: float = 0.95  # 95% confidence for VaR
    rebalance_frequency: str = 'D'  # Daily rebalancing
    transaction_cost_model: str = 'linear'  # linear, quadratic, fixed
    periods_per_year: int = 252  # Auto-detected from data frequency when not provided
    base_bps: float = 5.0       # Adaptive slippage base (basis points)
    impact_factor: float = 10.0  # Adaptive slippage impact (bps per 1% of portfolio)
    max_slippage_bps: float = 50.0  # Cap adaptive slippage at 50 bps (0.50%)
    # A signal computed from bar N's close is filled at bar N+delay's open.
    # Delay 1 removes the classic same-bar close look-ahead bias. Delay 0 is
    # retained for explicit legacy comparisons, not as the default.
    execution_delay_bars: int = 1

@dataclass
class PerformanceMetrics:
    """Container for performance metrics"""
    total_return: float
    annualized_return: float
    volatility: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown: float
    calmar_ratio: float
    win_rate: float
    profit_factor: float
    var_95: float
    var_99: float
    beta: float | None = None
    alpha: float | None = None
    information_ratio: float | None = None
    expectancy: float | None = None
    average_win: float | None = None
    average_loss: float | None = None
    trade_count: int | None = None
    exposure: float | None = None
    average_holding_seconds: float | None = None
    cvar_95: float | None = None
    cvar_99: float | None = None
    execution_assumption: str | None = None


def metrics_to_dict(metrics: PerformanceMetrics | None) -> dict[str, Any]:
    """Serialize ``PerformanceMetrics`` to a plain dict (empty if missing)."""
    if metrics is None:
        return {}
    return asdict(metrics)

class Strategy(ABC):
    """Abstract base class for trading strategies"""
    
    def __init__(self, name: str, parameters: dict[str, Any] | None = None):
        self.name = name
        self.parameters = parameters or {}
        
    @abstractmethod
    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate trading signals (-1, 0, 1) for short, hold, long"""
    
    @abstractmethod
    def get_position_size(self, data: pd.DataFrame, signals: pd.Series, capital: float) -> pd.Series:
        """Calculate position sizes based on signals and available capital"""

class SMAStrategy(Strategy):
    """Simple Moving Average Crossover Strategy"""
    
    def __init__(self, short_window: int = 20, long_window: int = 50):
        super().__init__("SMA_Crossover", {
            'short_window': short_window,
            'long_window': long_window
        })
        
    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate signals based on SMA crossover"""
        if 'close' not in data.columns:
            raise ValueError("Data must contain 'close' column")
            
        close = data['close']
        short_ma = close.rolling(window=self.parameters['short_window']).mean()
        long_ma = close.rolling(window=self.parameters['long_window']).mean()
        
        signals = pd.Series(0, index=data.index)
        signals[short_ma > long_ma] = 1   # Long signal
        signals[short_ma < long_ma] = -1  # Short signal
        
        return signals.fillna(0)
    
    def get_position_size(self, data: pd.DataFrame, signals: pd.Series, capital: float) -> pd.Series:
        """Full position sizing - all in or all out"""
        positions = signals.copy()
        positions[positions != 0] = capital * 0.95  # Use 95% of capital
        return positions

class RSIStrategy(Strategy):
    """RSI Mean Reversion Strategy"""
    
    def __init__(self, rsi_period: int = 14, oversold: float = 30, overbought: float = 70):
        super().__init__("RSI_MeanReversion", {
            'rsi_period': rsi_period,
            'oversold': oversold,
            'overbought': overbought
        })
        
    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate signals based on RSI levels"""
        if 'close' not in data.columns:
            raise ValueError("Data must contain 'close' column")
            
        from finsight_ai.core import indicators
        rsi = indicators.calculate_rsi(data['close'], period=self.parameters['rsi_period'])
        
        signals = pd.Series(0, index=data.index)
        signals[rsi < self.parameters['oversold']] = 1   # Oversold - buy
        signals[rsi > self.parameters['overbought']] = -1  # Overbought - sell
        
        return signals.fillna(0)
    
    def get_position_size(self, data: pd.DataFrame, signals: pd.Series, capital: float) -> pd.Series:
        """Full position sizing"""
        positions = signals.copy()
        positions[positions != 0] = capital * 0.95
        return positions

class CustomStrategy(Strategy):
    """Dynamic strategy defined by a list of conditions"""
    
    def __init__(self, conditions: list[dict[str, Any]]):
        super().__init__("Custom_Strategy", {'conditions': conditions})
        
    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Combine multiple conditions to generate signals"""
        if 'close' not in data.columns:
            raise ValueError("Data must contain 'close' column")
            
        final_signals = pd.Series(1, index=data.index) # Assume long until a condition fails
        
        for cond in self.parameters['conditions']:
            indicator = cond['indicator']
            operator = cond['operator']
            target = cond['target']
            
            # Calculate indicator value
            val = self._calculate_indicator(data, indicator)
            
            # Calculate target value
            try:
                target_val = float(target)
            except Exception:
                target_val = self._calculate_indicator(data, target)
                
            # Apply operator
            cond_mask = pd.Series(False, index=data.index)
            if operator == 'GT' or operator == 'CROSS_OVER':
                cond_mask = val > target_val
            elif operator == 'LT' or operator == 'CROSS_UNDER':
                cond_mask = val < target_val
                
            final_signals = final_signals & cond_mask
            
        signals = pd.Series(0, index=data.index)
        signals[final_signals] = 1
        
        return signals.fillna(0)
        
    def _calculate_indicator(self, data: pd.DataFrame, name: str) -> pd.Series:
        """Helper to calculate technical indicators"""
        if name == 'PRICE':
            return data['close']
        elif name == 'RSI':
            from finsight_ai.core import indicators
            return indicators.calculate_rsi(data['close'], period=14)
        elif name.startswith('SMA_'):
            window = int(name.split('_')[1])
            return data['close'].rolling(window=window).mean()
        return pd.Series(0, index=data.index)

    def get_position_size(self, data: pd.DataFrame, signals: pd.Series, capital: float) -> pd.Series:
        positions = signals.copy()
        positions[positions != 0] = capital * 0.95
        return positions

class MACDStrategy(Strategy):
    """MACD Momentum Strategy"""
    
    def __init__(self, fast: int = 12, slow: int = 26, signal: int = 9):
        super().__init__("MACD_Momentum", {
            'fast': fast,
            'slow': slow,
            'signal': signal
        })
        
    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        """Generate signals based on MACD crossover"""
        if 'close' not in data.columns:
            raise ValueError("Data must contain 'close' column")
            
        from finsight_ai.core import indicators
        macd_result = indicators.calculate_macd(data['close'], fast=self.parameters['fast'], slow=self.parameters['slow'], signal=self.parameters['signal'])
        macd_line = macd_result['macd']
        signal_line = macd_result['signal']
        histogram = macd_line - signal_line
        
        signals = pd.Series(0, index=data.index)
        signals[(macd_line > signal_line) & (histogram > 0)] = 1   # Bullish
        signals[(macd_line < signal_line) & (histogram < 0)] = -1  # Bearish
        
        return signals.fillna(0)
    
    def get_position_size(self, data: pd.DataFrame, signals: pd.Series, capital: float) -> pd.Series:
        """Full position sizing"""
        positions = signals.copy()
        positions[positions != 0] = capital * 0.95
        return positions

class AISignalStrategy(Strategy):
    """AI Strategy leveraging SignalGenerator and FeatureEngineer"""
    
    def __init__(self, symbol: str = "SOLUSDT"):
        super().__init__("AISignal_Strategy", {'symbol': symbol})
        try:
            from pathlib import Path

            from feature_engineer import FeatureEngineer
            from signal_generator import SignalGenerator
            _cfg = {}
            _cfg_path = Path(__file__).resolve().parent / 'config.json'
            if _cfg_path.exists():
                try:
                    with open(_cfg_path, 'r', encoding='utf-8') as _f:
                        _cfg = json.load(_f)
                except Exception:
                    _cfg = {}
            self.sg = SignalGenerator(config=_cfg)
            self.fe = FeatureEngineer()
        except ImportError:
            self.sg = None
            self.fe = None
            
    def generate_signals(self, data: pd.DataFrame) -> pd.Series:
        if self.fe is None or self.sg is None:
            logger.warning("AI components not available. Defaulting to HOLD.")
            return pd.Series(0, index=data.index)
            
        # 1. Feature Engineering
        features = self.fe.process_dataset(data.copy(), symbol=self.parameters['symbol'], save_features=False)
        
        # 2. Iterate and generate signals
        signals = pd.Series(0, index=data.index)
        
        for i in range(20, len(features)):
            window = features.iloc[:i+1]
            tech_score, _ = self.sg._calculate_technical_score(window)
            ml_score = self.sg._calculate_ml_score(window)
            
            # Combine scores (assuming neutral sentiment for backtest to avoid lookahead/missing data)
            combined = (0.6 * tech_score) + (0.4 * ml_score)
            
            # Determine signal (thresholds tuned for backtesting noise reduction)
            if combined >= 0.4:
                signals.iloc[i] = 1
            elif combined <= -0.4:
                signals.iloc[i] = -1
                
        return signals

    def get_position_size(self, data: pd.DataFrame, signals: pd.Series, capital: float) -> pd.Series:
        positions = signals.copy()
        # Scale position based on confidence or fixed
        positions[positions != 0] = capital * 0.95
        return positions

class Backtester:
    """Main backtesting engine"""
    
    def __init__(self, config: BacktestConfig = None, meta_labeler=None, require_walk_forward: bool = False):
        self.config = config or BacktestConfig()
        self.meta_labeler = meta_labeler
        self.require_walk_forward = require_walk_forward
        self.walk_forward_result: dict[str, Any] | None = None
        self.positions = pd.DataFrame()
        self.portfolio_value = pd.Series()
        self.trades = pd.DataFrame()
        self.equity_curve = pd.Series()
        self.performance_metrics = None
        
    def load_data(self, data: pd.DataFrame) -> pd.DataFrame:
        """Load and prepare market data"""
        if data.empty:
            raise ValueError("Data cannot be empty")
            
        # Ensure required columns exist
        required_cols = ['open', 'high', 'low', 'close', 'volume']
        missing_cols = [col for col in required_cols if col not in data.columns]
        if missing_cols:
            raise ValueError(f"Missing required columns: {missing_cols}")
            
        # Ensure datetime index
        if not isinstance(data.index, pd.DatetimeIndex):
            if 'timestamp' in data.columns:
                data = data.set_index(pd.to_datetime(data['timestamp']))
                data = data.drop(columns=['timestamp'])
            elif 'date' in data.columns:
                data = data.set_index(pd.to_datetime(data['date']))
                data = data.drop(columns=['date'])
            else:
                data = data.set_index(pd.to_datetime(data.index))
            
        # Drop rows with invalid/NaT timestamps and sort by date
        data = data[data.index.notna()].sort_index()
        
        return data
    
    def calculate_transaction_costs(self, trades: pd.DataFrame, price: float) -> float:
        """Calculate transaction costs using adaptive slippage.

        Adaptive model mirrors execution_engine.py:
            slippage_bps = base_bps + (order_pct * impact_factor)
            where order_pct = (shares * price / portfolio_value) * 100
        Total cost = shares * price * (commission + slippage) applied on BOTH
        entry and exit legs, matching paper-trading behaviour.
        """
        shares = abs(trades['shares'])
        notional = shares * price
        initial_capital = getattr(self.config, 'initial_capital', 100000.0)
        base_bps = getattr(self.config, 'base_bps', 5.0)
        impact_factor = getattr(self.config, 'impact_factor', 10.0)

        max_slippage_bps = getattr(self.config, 'max_slippage_bps', 50.0)
        order_pct = (notional / max(initial_capital, 1.0)) * 100.0
        adaptive_slippage_bps = min(base_bps + (order_pct * impact_factor), max_slippage_bps)
        adaptive_slippage = adaptive_slippage_bps / 10000.0

        if self.config.transaction_cost_model == 'quadratic':
            return notional * (self.config.commission + adaptive_slippage) * (1 + shares * 0.001)
        else:  # linear, fixed, or adaptive — use adaptive slippage for all
            return notional * (self.config.commission + adaptive_slippage)
    
    def validate_walk_forward_stability(self) -> dict[str, Any]:
        """Mandatory pre-trade validation: run 30-round walk-forward stability test.

        Returns a dict with 'passed', 'reason', and full walk_forward_stability_test
        output. When require_walk_forward is True and the meta_labeler is configured,
        the backtest will abort if this gate fails.
        """
        if self.meta_labeler is None:
            return {"passed": True, "reason": "no_meta_labeler_configured",
                    "mandatory": self.require_walk_forward}
        try:
            result = self.meta_labeler.walk_forward_stability_test()
            self.walk_forward_result = result
            passed = bool(result.get("stable", False))
            return {
                "passed": passed,
                "mandatory": self.require_walk_forward,
                "num_windows": result.get("num_windows", 0),
                "num_rounds_configured": result.get("num_rounds_configured", 0),
                "overall_wr_std": result.get("overall_wr_std", 0.0),
                "wr_gate_passed": result.get("wr_gate_passed", True),
                "std_gate_passed": result.get("std_gate_passed", True),
                "reason": result.get("reason", "unknown"),
                "full_result": result,
            }
        except Exception as e:
            logger.warning("Walk-forward stability validation error: %s", e)
            return {"passed": not self.require_walk_forward,
                    "reason": f"validation_error: {e}",
                    "mandatory": self.require_walk_forward}

    def run_backtest(self, data: pd.DataFrame, strategy: Strategy) -> dict[str, Any]:
        """Run the complete backtest"""
        logger.info(f"Starting backtest for strategy: {strategy.name}")

        # Mandatory walk-forward stability gate (v5.1 Section 8)
        wf_check = self.validate_walk_forward_stability()
        if self.require_walk_forward and not wf_check["passed"]:
            logger.error(
                "Backtest ABORTED: walk-forward stability gate failed — %s",
                wf_check.get("reason", "unknown"),
            )
            return {
                "walk_forward_validation": wf_check,
                "aborted": True,
                "reason": wf_check.get("reason", "walk_forward_failed"),
                "performance_metrics": None,
                "trades": pd.DataFrame(),
                "equity_curve": pd.Series(),
                "positions": pd.DataFrame(),
            }

        # Load and prepare data
        data = self.load_data(data)

        if self.config.periods_per_year == 252 and len(data) > 1:
            try:
                inferred_freq = pd.infer_freq(data.index)
                periods_map = {
                    'D': 252, 'B': 252, 'W': 52, 'M': 12, 'Q': 4,
                    'H': 252 * 7, 'h': 252 * 7, 'T': 252 * 7 * 60, 'min': 252 * 7 * 60,
                    'S': 252 * 7 * 60 * 60, 'L': 252 * 7 * 60 * 60 * 1000, 'ms': 252 * 7 * 60 * 60 * 1000,
                }
                base_freq = None
                if inferred_freq:
                    base_freq = inferred_freq[0]
                if base_freq in periods_map:
                    self.config.periods_per_year = periods_map[base_freq]
                else:
                    deltas = data.index.to_series().diff().dropna()
                    if len(deltas) > 0:
                        seconds = deltas.median().total_seconds()
                        if seconds > 0:
                            self.config.periods_per_year = max(1, int((252 * 6.5 * 3600) / seconds))
            except Exception as e:
                logger.debug(f"Could not infer periods_per_year from data frequency: {e}")

        # Initialize tracking variables
        portfolio_value = [self.config.initial_capital]
        positions = []
        trades_list = []
        current_position = 0.0
        cash = self.config.initial_capital
        entry_price = 0.0
        entry_transaction_cost = 0.0
        stop_loss_price = 0.0
        take_profit_price = 0.0
        exposed_bars = 0
        open_timestamp = None
        holding_periods: list[float] = []
        
        # Generate signals and positions. Signals are shifted so a decision made
        # from bar N's completed OHLCV is executed at bar N+delay's open rather
        # than at the same close that produced it.
        signals = strategy.generate_signals(data)
        position_sizes = strategy.get_position_size(data, signals, self.config.initial_capital)

        try:
            delay = int(getattr(self.config, 'execution_delay_bars', 0) or 0)
        except (TypeError, ValueError):
            delay = 0
        delay = max(0, delay)
        if delay:
            signals = signals.shift(delay)
            position_sizes = position_sizes.shift(delay)
        signals = signals.fillna(0)
        position_sizes = position_sizes.fillna(0)

        # Iterate through data
        for i, (timestamp, row) in enumerate(data.iterrows()):
            mark_price = float(row['close'])
            execution_price = float(row.get('open', mark_price))
            if not np.isfinite(execution_price) or execution_price <= 0:
                execution_price = mark_price
            
            # Check for position changes
            signal = signals.loc[timestamp]
            target_position_value = position_sizes.loc[timestamp]
            
            if signal != 0 and current_position == 0:
                # Open new position
                if abs(target_position_value) > cash:
                    target_position_value = cash * np.sign(target_position_value) * 0.95

                shares = target_position_value / execution_price
                transaction_cost = self.calculate_transaction_costs(
                    pd.Series({'shares': shares}), execution_price
                )

                if shares > 0:
                    cash -= target_position_value + transaction_cost
                    stop_loss_price = execution_price * 0.98   # 2% stop-loss
                    take_profit_price = execution_price * 1.03  # 3% take-profit
                else:
                    cash += abs(target_position_value) - transaction_cost
                    stop_loss_price = execution_price * 1.02   # 2% stop-loss (short)
                    take_profit_price = execution_price * 0.97  # 3% take-profit (short)
                current_position = shares
                entry_price = execution_price
                entry_transaction_cost = transaction_cost
                open_timestamp = timestamp

                trades_list.append({
                    'timestamp': timestamp,
                    'type': 'BUY' if shares > 0 else 'SELL_SHORT',
                    'shares': abs(shares),
                    'price': execution_price,
                    'value': abs(target_position_value),
                    'transaction_cost': transaction_cost,
                    'signal': signal
                })

            elif current_position != 0:
                # Stop-loss / take-profit check against intra-bar high/low.
                # Uses high/low instead of close to avoid look-ahead bias and
                # fill at the stop/TP price when breached intra-bar.
                triggered = False
                if current_position > 0:  # BUY
                    if row['low'] <= stop_loss_price:
                        exit_price = stop_loss_price
                        triggered = True
                    elif row['high'] >= take_profit_price:
                        exit_price = take_profit_price
                        triggered = True
                else:  # SELL (short)
                    if row['high'] >= stop_loss_price:
                        exit_price = stop_loss_price
                        triggered = True
                    elif row['low'] <= take_profit_price:
                        exit_price = take_profit_price
                        triggered = True

                if not triggered and signal == 0:
                    # Signal-based exit (no stop/TP breach) fills at the next
                    # executable open, never at the close that generated it.
                    exit_price = execution_price
                    triggered = True

                if triggered:
                    position_value = current_position * exit_price
                    transaction_cost = self.calculate_transaction_costs(
                        pd.Series({'shares': current_position}), exit_price
                    )

                    if current_position > 0:
                        cash += position_value - transaction_cost
                        pnl = (exit_price - entry_price) * current_position - entry_transaction_cost - transaction_cost
                    else:
                        cash -= abs(position_value) + transaction_cost
                        pnl = (entry_price - exit_price) * abs(current_position) - entry_transaction_cost - transaction_cost

                    trades_list.append({
                        'timestamp': timestamp,
                        'type': 'SELL' if current_position > 0 else 'BUY_TO_COVER',
                        'shares': abs(current_position),
                        'price': exit_price,
                        'value': abs(position_value),
                        'transaction_cost': transaction_cost,
                        'pnl': pnl,
                        'signal': signal
                    })

                    current_position = 0.0
                    entry_price = 0.0
                    entry_transaction_cost = 0.0
                    if open_timestamp is not None:
                        holding_periods.append((timestamp - open_timestamp).total_seconds())
                        open_timestamp = None

            # Track fraction of time with capital at risk.
            if current_position != 0:
                exposed_bars += 1

            # Calculate current portfolio value
            if current_position >= 0:
                portfolio_value.append(cash + current_position * mark_price)
            else:
                # For a short, cash already holds the sale proceeds, so equity
                # is cash minus the cost to buy back the borrowed units.
                portfolio_value.append(cash - abs(current_position) * mark_price)

        # Close any position still open on the final bar so trade statistics and
        # the equity curve include the exit and its transaction cost.
        if current_position != 0 and len(data) > 0:
            final_price = float(data['close'].iloc[-1])
            position_value = current_position * final_price
            transaction_cost = self.calculate_transaction_costs(
                pd.Series({'shares': current_position}), final_price
            )
            if current_position > 0:
                cash += position_value - transaction_cost
                pnl = (final_price - entry_price) * current_position - entry_transaction_cost - transaction_cost
                close_type = 'SELL'
            else:
                cash -= abs(position_value) + transaction_cost
                pnl = (entry_price - final_price) * abs(current_position) - entry_transaction_cost - transaction_cost
                close_type = 'BUY_TO_COVER'
            trades_list.append({
                'timestamp': data.index[-1],
                'type': close_type,
                'shares': abs(current_position),
                'price': final_price,
                'value': abs(position_value),
                'transaction_cost': transaction_cost,
                'pnl': pnl,
                'signal': 0,
            })
            portfolio_value[-1] = cash
            if open_timestamp is not None:
                holding_periods.append((data.index[-1] - open_timestamp).total_seconds())
                open_timestamp = None
            current_position = 0.0
            
        # Store results
        self.trades = pd.DataFrame(trades_list)
        self.portfolio_value = pd.Series(portfolio_value[1:], index=data.index)
        self.equity_curve = self.portfolio_value
        self._exposed_bars = exposed_bars
        self._holding_periods = holding_periods
        self._bar_count = len(data)
        
        # Calculate performance metrics
        self.performance_metrics = self.calculate_performance_metrics()
        
        logger.info(f"Backtest completed. Total return: {self.performance_metrics.total_return:.2%}")
        
        return {
            'performance_metrics': self.performance_metrics,
            'trades': self.trades,
            'equity_curve': self.equity_curve,
            'positions': positions,
            'walk_forward_validation': wf_check,
            'execution_assumption': (
                "next_bar_open" if delay >= 1 else "same_bar_close_legacy"
            ),
            'execution_delay_bars': delay,
        }
    
    def calculate_performance_metrics(self) -> PerformanceMetrics:
        """Calculate comprehensive performance metrics"""
        returns = self.portfolio_value.pct_change().fillna(0)

        ppy = max(1, int(getattr(self.config, 'periods_per_year', 252) or 252))

        # Basic metrics
        total_return = (self.portfolio_value.iloc[-1] / self.config.initial_capital) - 1
        if 1 + total_return > 0:
            annualized_return = (1 + total_return) ** (ppy / max(1, len(self.portfolio_value))) - 1
        else:  # equity wiped out; fractional power of a negative base is undefined
            annualized_return = -1.0
        volatility = returns.std() * np.sqrt(ppy)

        # Risk-adjusted metrics
        excess_returns = returns - self.config.risk_free_rate / ppy
        sharpe_ratio = excess_returns.mean() / returns.std() * np.sqrt(ppy) if returns.std() > 0 else 0

        # Sortino ratio (using downside deviation). Keep the standard deviation
        # on the same per-period basis as excess_returns, then annualize once.
        negative_returns = returns[returns < 0]
        downside_deviation = negative_returns.std() if len(negative_returns) > 1 else 0
        sortino_ratio = excess_returns.mean() / downside_deviation * np.sqrt(ppy) if downside_deviation > 0 else 0
        
        # Maximum drawdown
        peak = self.portfolio_value.expanding().max()
        drawdown = (self.portfolio_value - peak) / peak
        max_drawdown = abs(drawdown.min())
        
        # Calmar ratio
        calmar_ratio = annualized_return / max_drawdown if max_drawdown > 0 else 0
        
        # Trading metrics — only closed trades (rows with a realized pnl) count.
        closed_trades = pd.DataFrame()
        if not self.trades.empty and 'pnl' in self.trades.columns:
            closed_trades = self.trades[self.trades['pnl'].notna()]

        trade_count = int(len(closed_trades))
        expectancy = 0.0
        average_win = 0.0
        average_loss = 0.0
        if trade_count > 0:
            winning_trades = closed_trades[closed_trades['pnl'] > 0]
            losing_trades = closed_trades[closed_trades['pnl'] < 0]

            win_rate = len(winning_trades) / trade_count
            total_wins = winning_trades['pnl'].sum() if len(winning_trades) > 0 else 0
            total_losses = abs(losing_trades['pnl'].sum()) if len(losing_trades) > 0 else 0
            if total_losses > 0:
                profit_factor = total_wins / total_losses
            else:
                profit_factor = 10.0 if total_wins > 0 else 0.0

            expectancy = float(closed_trades['pnl'].mean())
            average_win = float(winning_trades['pnl'].mean()) if len(winning_trades) > 0 else 0.0
            average_loss = float(losing_trades['pnl'].mean()) if len(losing_trades) > 0 else 0.0
        else:
            win_rate = 0
            profit_factor = 0

        holding_periods = getattr(self, '_holding_periods', [])
        average_holding_seconds = float(np.mean(holding_periods)) if holding_periods else 0.0
        bar_count = getattr(self, '_bar_count', len(self.portfolio_value)) or 1
        exposure = float(getattr(self, '_exposed_bars', 0)) / bar_count
        
        # Value at Risk / Conditional Value at Risk (Expected Shortfall).
        # Returns are per-bar simple returns; VaR is the left-tail quantile and
        # CVaR is the mean loss severity in the tail at or beyond VaR.
        var_95 = float(np.percentile(returns, 5))
        var_99 = float(np.percentile(returns, 1))

        def _tail_mean(returns_series: pd.Series, quantile: float) -> float:
            threshold = float(np.percentile(returns_series, quantile))
            tail = returns_series[returns_series <= threshold]
            if len(tail) == 0:
                return threshold
            return float(tail.mean())

        cvar_95 = _tail_mean(returns, 5.0)
        cvar_99 = _tail_mean(returns, 1.0)

        try:
            delay = int(getattr(self.config, 'execution_delay_bars', 0) or 0)
        except (TypeError, ValueError):
            delay = 0
        execution_assumption = (
            "next_bar_open" if delay >= 1 else "same_bar_close_legacy"
        )

        return PerformanceMetrics(
            total_return=total_return,
            annualized_return=annualized_return,
            volatility=volatility,
            sharpe_ratio=sharpe_ratio,
            sortino_ratio=sortino_ratio,
            max_drawdown=max_drawdown,
            calmar_ratio=calmar_ratio,
            win_rate=win_rate,
            profit_factor=profit_factor,
            var_95=var_95,
            var_99=var_99,
            expectancy=expectancy,
            average_win=average_win,
            average_loss=average_loss,
            trade_count=trade_count,
            exposure=exposure,
            average_holding_seconds=average_holding_seconds,
            cvar_95=cvar_95,
            cvar_99=cvar_99,
            execution_assumption=execution_assumption,
        )

    def buy_and_hold_baseline(self, data: pd.DataFrame) -> dict[str, Any]:
        """Simple close-to-close buy-and-hold benchmark (no trading costs).

        Provides context for a strategy's return; it is a passive reference
        series, not a claim of achievable performance (no fees, slippage,
        dividends or taxes are modelled).
        """
        prepared = self.load_data(data)
        close = prepared['close'].astype(float)
        initial = float(self.config.initial_capital)
        if close.empty or initial <= 0 or not np.isfinite(close.iloc[0]) or close.iloc[0] <= 0:
            return {
                "total_return": 0.0,
                "annualized_return": 0.0,
                "volatility": 0.0,
                "sharpe_ratio": 0.0,
                "max_drawdown": 0.0,
                "n_bars": int(len(close)),
                "note": "insufficient valid prices",
            }
        equity = initial * (close / float(close.iloc[0]))
        returns = equity.pct_change().fillna(0.0)
        ppy = max(1, int(getattr(self.config, 'periods_per_year', 252) or 252))
        total_return = float(equity.iloc[-1] / initial - 1.0)
        annualized_return = (
            float((1.0 + total_return) ** (ppy / max(1, len(equity))) - 1.0)
            if 1.0 + total_return > 0
            else -1.0
        )
        volatility = float(returns.std() * np.sqrt(ppy)) if len(returns) > 1 else 0.0
        excess = returns - float(getattr(self.config, 'risk_free_rate', 0.0)) / ppy
        std = returns.std()
        sharpe = float(excess.mean() / std * np.sqrt(ppy)) if std > 0 else 0.0
        peak = equity.expanding().max()
        max_drawdown = float(abs(((equity - peak) / peak).min()))
        return {
            "total_return": total_return,
            "annualized_return": annualized_return,
            "volatility": volatility,
            "sharpe_ratio": sharpe,
            "max_drawdown": max_drawdown,
            "n_bars": int(len(close)),
        }

    def compare_execution_assumptions(
        self,
        data: pd.DataFrame,
        strategy: Strategy,
    ) -> dict[str, Any]:
        """Run strategy under legacy same-bar-close and next-bar-open fills.

        Old backtest results (before v1.1.0) used same-bar close execution,
        which is optimistic. This method produces a side-by-side comparison so
        results can be discussed without mixing assumptions.
        """
        legacy_delay = 0
        try:
            configured_delay = int(getattr(self.config, 'execution_delay_bars', 1) or 0)
        except (TypeError, ValueError):
            configured_delay = 1
        next_delay = max(1, configured_delay)

        legacy_config = replace(self.config, execution_delay_bars=legacy_delay)
        next_config = replace(self.config, execution_delay_bars=next_delay)

        legacy_bt = Backtester(legacy_config, meta_labeler=self.meta_labeler)
        next_bt = Backtester(next_config, meta_labeler=self.meta_labeler)
        legacy_result = legacy_bt.run_backtest(data, strategy)
        next_result = next_bt.run_backtest(data, strategy)

        legacy_metrics = metrics_to_dict(legacy_result.get("performance_metrics"))
        next_metrics = metrics_to_dict(next_result.get("performance_metrics"))
        delta_keys = (
            "total_return",
            "annualized_return",
            "sharpe_ratio",
            "max_drawdown",
            "trade_count",
            "cvar_95",
            "cvar_99",
        )
        delta: dict[str, float] = {}
        for key in delta_keys:
            legacy_val = legacy_metrics.get(key)
            next_val = next_metrics.get(key)
            if (
                isinstance(legacy_val, (int, float))
                and isinstance(next_val, (int, float))
                and np.isfinite(legacy_val)
                and np.isfinite(next_val)
            ):
                delta[key] = float(next_val) - float(legacy_val)

        return {
            "legacy_same_bar_close": legacy_metrics,
            "next_bar_open": next_metrics,
            "delta_next_minus_legacy": delta,
            "execution_delay_bars": {
                "legacy": legacy_delay,
                "next_bar_open": next_delay,
            },
            "buy_and_hold_baseline": next_bt.buy_and_hold_baseline(data),
            "caveat": (
                "Legacy results fill at the signal bar's close (look-ahead "
                "optimistic) and are not directly comparable to next-bar-open "
                "results. State the execution assumption whenever comparing."
            ),
        }
    
    def walk_forward_analysis(self, data: pd.DataFrame, strategy: Strategy, 
                            train_months: int = 12, test_months: int = 3,
                            step_months: int = 1) -> dict[str, PerformanceMetrics]:
        """Perform walk-forward analysis"""
        logger.info("Starting walk-forward analysis")
        
        data = self.load_data(data)
        results = {}
        
        start_date = data.index.min()
        end_date = data.index.max()
        
        current_date = start_date + pd.DateOffset(months=train_months)
        
        while current_date < end_date:
            # Define train and test periods
            train_start = current_date - pd.DateOffset(months=train_months)
            train_end = current_date
            test_end = min(current_date + pd.DateOffset(months=test_months), end_date)
            
            # Split data
            train_data = data[train_start:train_end]
            test_data = data[train_end:test_end]
            
            if len(train_data) < 30 or len(test_data) < 7:
                break
            
            # Run backtest on test data
            temp_backtester = Backtester(self.config)
            test_result = temp_backtester.run_backtest(test_data, strategy)
            
            results[f"{train_end.strftime('%Y-%m')}_{test_end.strftime('%Y-%m')}"] = test_result['performance_metrics']
            
            # Move forward
            current_date += pd.DateOffset(months=step_months)
        
        return results
    
    def monte_carlo_simulation(self, data: pd.DataFrame, strategy: Strategy, 
                             num_simulations: int = 1000) -> dict[str, np.ndarray]:
        """Perform Monte Carlo simulation"""
        logger.info(f"Starting Monte Carlo simulation with {num_simulations} runs")
        
        returns = self.portfolio_value.pct_change().dropna()
        simulation_results = []
        
        for _ in range(num_simulations):
            # Bootstrap sample returns
            bootstrap_returns = np.random.choice(returns, size=len(returns), replace=True)
            # Calculate cumulative returns
            cumulative_returns = (1 + bootstrap_returns).cumprod()
            simulation_results.append(cumulative_returns)
        
        return {
            'cumulative_returns': np.array(simulation_results),
            'mean_path': np.mean(simulation_results, axis=0),
            'percentile_5': np.percentile(simulation_results, 5, axis=0),
            'percentile_95': np.percentile(simulation_results, 95, axis=0)
        }
    
    def optimize_parameters(self, data: pd.DataFrame, strategy_class: type,
                          param_ranges: dict[str, list], objective: str = 'sharpe_ratio',
                          method: str = 'grid') -> dict[str, Any]:
        """Optimize strategy parameters"""
        logger.info(f"Optimizing parameters for {strategy_class.__name__}")
        
        if method == 'grid':
            return self._grid_search_optimization(data, strategy_class, param_ranges, objective)
        elif method == 'differential_evolution':
            return self._differential_evolution_optimization(data, strategy_class, param_ranges, objective)
        else:
            raise ValueError(f"Unknown optimization method: {method}")
    
    def _grid_search_optimization(self, data: pd.DataFrame, strategy_class: type,
                                param_ranges: dict[str, list], objective: str) -> dict[str, Any]:
        """Perform grid search optimization"""
        # Generate parameter combinations
        param_names = list(param_ranges.keys())
        param_values = list(param_ranges.values())
        param_combinations = list(itertools.product(*param_values))
        
        results = []
        
        for i, params in enumerate(param_combinations):
            param_dict = dict(zip(param_names, params))
            strategy = strategy_class(**param_dict)
            
            try:
                result = self.run_backtest(data, strategy)
                metric_value = getattr(result['performance_metrics'], objective)
                results.append({
                    'parameters': param_dict,
                    'objective_value': metric_value,
                    'performance_metrics': result['performance_metrics']
                })
            except Exception as e:
                logger.warning(f"Failed with parameters {param_dict}: {e}")
                continue
        
        # Find best parameters
        best_result = max(results, key=lambda x: x['objective_value'])
        
        return {
            'best_parameters': best_result['parameters'],
            'best_score': best_result['objective_value'],
            'all_results': results
        }
    
    def _differential_evolution_optimization(self, data: pd.DataFrame, strategy_class: type,
                                           param_ranges: dict[str, list], objective: str) -> dict[str, Any]:
        """Perform differential evolution optimization"""
        # Define bounds for optimization
        bounds = []
        param_names = list(param_ranges.keys())
        
        for param_name in param_names:
            values = param_ranges[param_name]
            bounds.append((min(values), max(values)))
        
        def objective_function(params):
            param_dict = dict(zip(param_names, [int(p) if isinstance(p, float) else p for p in params]))
            strategy = strategy_class(**param_dict)
            
            try:
                result = self.run_backtest(data, strategy)
                metric_value = getattr(result['performance_metrics'], objective)
                return -metric_value  # Minimize negative for maximization
            except Exception:
                return 0  # Return worst case if fails
        
        # Run optimization
        result = differential_evolution(objective_function, bounds, seed=42)
        
        # Get best parameters
        best_params = dict(zip(param_names, [int(p) if isinstance(p, float) else p for p in result.x]))
        best_strategy = strategy_class(**best_params)
        self.run_backtest(data, best_strategy)
        
        return {
            'best_parameters': best_params,
            'best_score': -result.fun,
            'optimization_result': result
        }
    
    def stress_test(self, data: pd.DataFrame, strategy: Strategy, 
                   scenarios: list[dict[str, float]] | None = None) -> dict[str, PerformanceMetrics]:
        """Perform stress testing with different market scenarios"""
        if scenarios is None:
            scenarios = [
                {'shock': -0.10, 'duration': 5},    # 10% shock for 5 days
                {'shock': -0.20, 'duration': 10},   # 20% shock for 10 days
                {'volatility_increase': 2.0},       # Double volatility
                {'correlation_breakdown': 0.3},     # Reduce correlations
            ]
        
        results = {}
        
        for i, scenario in enumerate(scenarios):
            scenario_data = data.copy()
            
            if 'shock' in scenario and 'duration' in scenario:
                # Apply price shock
                shock_days = min(scenario['duration'], len(scenario_data) // 10)
                shock_factor = 1 + scenario['shock']
                scenario_data.iloc[:shock_days] = scenario_data.iloc[:shock_days] * shock_factor
            
            if 'volatility_increase' in scenario:
                # Increase volatility
                returns = scenario_data['close'].pct_change()
                returns *= scenario['volatility_increase']
                scenario_data['close'] = scenario_data['close'].iloc[0] * (1 + returns).cumprod()
            
            # Run backtest
            temp_backtester = Backtester(self.config)
            test_result = temp_backtester.run_backtest(scenario_data, strategy)
            results[f'scenario_{i+1}'] = test_result['performance_metrics']
        
        return results

class ReportGenerator:
    """Generate comprehensive backtest reports"""
    
    def __init__(self, output_dir: str = 'output/reports'):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)
        os.makedirs(f"{output_dir}/charts", exist_ok=True)
    
    def generate_report(self, backtester: Backtester, strategy_name: str,
                      additional_data: dict[str, Any] | None = None) -> str:
        """Generate comprehensive backtest report"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        report_name = f"backtest_report_{strategy_name}_{timestamp}"
        
        # Create main report
        report_content = self._create_html_report(backtester, strategy_name, additional_data)
        
        # Save HTML report
        report_path = f"{self.output_dir}/{report_name}.html"
        with open(report_path, 'w') as f:
            f.write(report_content)
        
        # Generate charts
        self._generate_charts(backtester, strategy_name)
        
        # Generate JSON summary
        self._generate_json_summary(backtester, strategy_name, f"{self.output_dir}/{report_name}.json")
        
        logger.info(f"Report generated: {report_path}")
        return report_path
    
    def _create_html_report(self, backtester: Backtester, strategy_name: str, 
                          additional_data: dict[str, Any] | None = None) -> str:
        """Create HTML report with charts and metrics"""
        metrics = backtester.performance_metrics
        
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Backtest Report - {strategy_name}</title>
            <style>
                :root {{
                    --bg-primary: #0b1120;
                    --bg-surface: #111827;
                    --bg-elevated: #1a2236;
                    --border-subtle: rgba(255,255,255,0.06);
                    --text-primary: #e2e8f0;
                    --text-secondary: #8892a8;
                    --text-muted: #5a6478;
                    --accent: #38bdf8;
                    --green: #10b981;
                    --red: #ef4444;
                    --font-sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
                }}
                body {{ background: var(--bg-primary); color: var(--text-primary); font-family: var(--font-sans); margin: 40px; -webkit-font-smoothing: antialiased; }}
                .header {{ text-align: center; margin-bottom: 30px; }}
                .header h1 {{ font-size: 1.6rem; font-weight: 600; color: var(--text-primary); }}
                .header h2 {{ font-size: 1.1rem; font-weight: 500; color: var(--accent); }}
                .header p {{ font-size: 0.82rem; color: var(--text-muted); }}
                .metrics {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin: 30px 0; }}
                .metric-card {{ background: var(--bg-surface); border: 1px solid var(--border-subtle); padding: 20px; border-radius: 12px; text-align: center; }}
                .metric-value {{ font-size: 1.5rem; font-weight: 700; color: var(--accent); }}
                .metric-label {{ font-size: 0.78rem; color: var(--text-secondary); margin-top: 6px; text-transform: uppercase; letter-spacing: 0.05em; }}
                .chart {{ margin: 30px 0; }}
                .chart h3 {{ font-size: 1rem; font-weight: 600; color: var(--text-primary); margin-bottom: 12px; }}
                table {{ width: 100%; border-collapse: collapse; margin: 20px 0; background: var(--bg-surface); border-radius: 12px; overflow: hidden; }}
                th, td {{ padding: 10px 14px; text-align: left; border-bottom: 1px solid var(--border-subtle); font-size: 0.82rem; }}
                th {{ background: var(--bg-elevated); color: var(--text-muted); font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; font-size: 0.7rem; }}
                td {{ color: var(--text-primary); }}
                tr:last-child td {{ border-bottom: none; }}
                h3 {{ font-size: 1rem; font-weight: 600; color: var(--text-primary); margin: 24px 0 8px; }}
            </style>
            <script src="https://cdn.plot.ly/plotly-latest.min.js"></script>
        </head>
        <body>
            <div class="header">
                <h1>Trading Strategy Backtest Report</h1>
                <h2>{strategy_name}</h2>
                <p>Generated on: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
            </div>
            
            <div class="metrics">
                <div class="metric-card">
                    <div class="metric-value">{metrics.total_return:.2%}</div>
                    <div class="metric-label">Total Return</div>
                </div>
                <div class="metric-card">
                    <div class="metric-value">{metrics.annualized_return:.2%}</div>
                    <div class="metric-label">Annualized Return</div>
                </div>
                <div class="metric-card">
                    <div class="metric-value">{metrics.sharpe_ratio:.2f}</div>
                    <div class="metric-label">Sharpe Ratio</div>
                </div>
                <div class="metric-card">
                    <div class="metric-value">{metrics.max_drawdown:.2%}</div>
                    <div class="metric-label">Max Drawdown</div>
                </div>
                <div class="metric-card">
                    <div class="metric-value">{metrics.win_rate:.2%}</div>
                    <div class="metric-label">Win Rate</div>
                </div>
                <div class="metric-card">
                    <div class="metric-value">{metrics.profit_factor:.2f}</div>
                    <div class="metric-label">Profit Factor</div>
                </div>
            </div>
            
            <div class="chart">
                <h3>Equity Curve</h3>
                <div id="equity-chart"></div>
            </div>
            
            <div class="chart">
                <h3>Drawdown</h3>
                <div id="drawdown-chart"></div>
            </div>
            
            <div class="chart">
                <h3>Monthly Returns</h3>
                <div id="returns-chart"></div>
            </div>
            
            {self._create_trades_table(backtester.trades)}
            
            <script>
                // Equity curve chart
                {self._create_equity_chart_js(backtester.equity_curve)}
                
                // Drawdown chart
                {self._create_drawdown_chart_js(backtester.equity_curve)}
                
                // Monthly returns chart
                {self._create_returns_chart_js(backtester.equity_curve)}
            </script>
        </body>
        </html>
        """
        
        return html_content
    
    def _create_trades_table(self, trades: pd.DataFrame) -> str:
        """Create trades table HTML"""
        if trades.empty:
            return ""
        
        table_html = """
        <h3>Trade History</h3>
        <table>
            <tr>
                <th>Timestamp</th>
                <th>Type</th>
                <th>Shares</th>
                <th>Price</th>
                <th>Value</th>
                <th>P&L</th>
            </tr>
        """
        
        for _, trade in trades.iterrows():
            pnl_str = f"${trade.get('pnl', 0):.2f}" if 'pnl' in trade else ""
            table_html += f"""
            <tr>
                <td>{trade['timestamp']}</td>
                <td>{trade['type']}</td>
                <td>{trade['shares']:.2f}</td>
                <td>${trade['price']:.2f}</td>
                <td>${trade['value']:.2f}</td>
                <td>{pnl_str}</td>
            </tr>
            """
        
        table_html += "</table>"
        return table_html
    
    def _create_equity_chart_js(self, equity_curve: pd.Series) -> str:
        """Create equity curve chart JavaScript"""
        x_data = [str(date) for date in equity_curve.index]
        y_data = equity_curve.values.tolist()
        
        return f"""
        var equityData = [{{
            x: {x_data},
            y: {y_data},
            type: 'scatter',
            mode: 'lines',
            name: 'Portfolio Value',
            line: {{color: '#10b981', width: 2.5}}
        }}];
        
        Plotly.newPlot('equity-chart', equityData, {{
            title: {{text: 'Portfolio Equity Curve', font: {{color: '#e2e8f0', size: 16}}}},
            paper_bgcolor: 'rgba(0,0,0,0)',
            plot_bgcolor: 'rgba(0,0,0,0)',
            font: {{color: '#8892a8', family: 'Inter, -apple-system, sans-serif'}},
            xaxis: {{title: {{text: 'Date'}}, gridcolor: 'rgba(255,255,255,0.04)', color: '#5a6478'}},
            yaxis: {{title: {{text: 'Portfolio Value ($)'}}, gridcolor: 'rgba(255,255,255,0.04)', color: '#5a6478'}},
            margin: {{l: 60, r: 20, t: 40, b: 50}}
        }});
        """
    
    def _create_drawdown_chart_js(self, equity_curve: pd.Series) -> str:
        """Create drawdown chart JavaScript"""
        peak = equity_curve.expanding().max()
        drawdown = (equity_curve - peak) / peak * 100
        
        x_data = [str(date) for date in drawdown.index]
        y_data = drawdown.values.tolist()
        
        return f"""
        var drawdownData = [{{
            x: {x_data},
            y: {y_data},
            type: 'scatter',
            mode: 'lines',
            name: 'Drawdown (%)',
            fill: 'tozeroy',
            line: {{color: '#ef4444'}},
            fillcolor: 'rgba(239,68,68,0.15)'
        }}];
        
        Plotly.newPlot('drawdown-chart', drawdownData, {{
            title: {{text: 'Drawdown Analysis', font: {{color: '#e2e8f0', size: 16}}}},
            paper_bgcolor: 'rgba(0,0,0,0)',
            plot_bgcolor: 'rgba(0,0,0,0)',
            font: {{color: '#8892a8', family: 'Inter, -apple-system, sans-serif'}},
            xaxis: {{title: {{text: 'Date'}}, gridcolor: 'rgba(255,255,255,0.04)', color: '#5a6478'}},
            yaxis: {{title: {{text: 'Drawdown (%)'}}, gridcolor: 'rgba(255,255,255,0.04)', color: '#5a6478'}},
            margin: {{l: 60, r: 20, t: 40, b: 50}}
        }});
        """
    
    def _create_returns_chart_js(self, equity_curve: pd.Series) -> str:
        """Create monthly returns chart JavaScript"""
        monthly_returns = equity_curve.resample('M').last().pct_change().dropna() * 100
        
        x_data = [str(date) for date in monthly_returns.index]
        y_data = monthly_returns.values.tolist()
        
        return f"""
        var returnsData = [{{
            x: {x_data},
            y: {y_data},
            type: 'bar',
            name: 'Monthly Returns (%)',
            marker: {{color: '#10b981'}}
        }}];
        
        Plotly.newPlot('returns-chart', returnsData, {{
            title: {{text: 'Monthly Returns', font: {{color: '#e2e8f0', size: 16}}}},
            paper_bgcolor: 'rgba(0,0,0,0)',
            plot_bgcolor: 'rgba(0,0,0,0)',
            font: {{color: '#8892a8', family: 'Inter, -apple-system, sans-serif'}},
            xaxis: {{title: {{text: 'Month'}}, gridcolor: 'rgba(255,255,255,0.04)', color: '#5a6478'}},
            yaxis: {{title: {{text: 'Return (%)'}}, gridcolor: 'rgba(255,255,255,0.04)', color: '#5a6478'}},
            margin: {{l: 60, r: 20, t: 40, b: 50}}
        }});
        """
    
    def _generate_charts(self, backtester: Backtester, strategy_name: str):
        """Generate standalone chart files.

        Matplotlib is imported lazily so importing the backtester (and the
        whole CLI) does not pay the multi-second pyplot/font-cache cost.
        """
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        os.makedirs(f"{self.output_dir}/charts", exist_ok=True)

        # Equity curve
        plt.figure(figsize=(12, 6))
        plt.plot(backtester.equity_curve.index, backtester.equity_curve.values)
        plt.title(f'{strategy_name} - Equity Curve')
        plt.xlabel('Date')
        plt.ylabel('Portfolio Value ($)')
        plt.grid(True)
        plt.tight_layout()
        plt.savefig(f"{self.output_dir}/charts/equity_curve_{strategy_name}.png")
        plt.close()
        
        # Drawdown chart
        peak = backtester.equity_curve.expanding().max()
        drawdown = (backtester.equity_curve - peak) / peak
        
        plt.figure(figsize=(12, 6))
        plt.fill_between(drawdown.index, drawdown.values * 100, 0, alpha=0.3, color='red')
        plt.plot(drawdown.index, drawdown.values * 100, color='red')
        plt.title(f'{strategy_name} - Drawdown')
        plt.xlabel('Date')
        plt.ylabel('Drawdown (%)')
        plt.grid(True)
        plt.tight_layout()
        plt.savefig(f"{self.output_dir}/charts/drawdown_{strategy_name}.png")
        plt.close()
    
    def _generate_json_summary(self, backtester: Backtester, strategy_name: str, output_path: str):
        """Generate JSON summary"""
        summary = {
            'strategy_name': strategy_name,
            'backtest_date': datetime.now().isoformat(),
            'performance_metrics': {
                'total_return': backtester.performance_metrics.total_return,
                'annualized_return': backtester.performance_metrics.annualized_return,
                'volatility': backtester.performance_metrics.volatility,
                'sharpe_ratio': backtester.performance_metrics.sharpe_ratio,
                'sortino_ratio': backtester.performance_metrics.sortino_ratio,
                'max_drawdown': backtester.performance_metrics.max_drawdown,
                'calmar_ratio': backtester.performance_metrics.calmar_ratio,
                'win_rate': backtester.performance_metrics.win_rate,
                'profit_factor': backtester.performance_metrics.profit_factor,
                'var_95': backtester.performance_metrics.var_95,
                'var_99': backtester.performance_metrics.var_99,
                'cvar_95': backtester.performance_metrics.cvar_95,
                'cvar_99': backtester.performance_metrics.cvar_99,
                'execution_assumption': backtester.performance_metrics.execution_assumption
            },
            'trades_summary': {
                'total_trades': len(backtester.trades),
                'total_pnl': backtester.trades.get('pnl', pd.Series()).sum() if not backtester.trades.empty else 0
            }
        }
        
        with open(output_path, 'w') as f:
            json.dump(summary, f, indent=2, default=str)

def create_sample_data(start_date: str = '2020-01-01', end_date: str = '2024-01-01', 
                      freq: str = '1D') -> pd.DataFrame:
    """Create sample OHLCV data for testing"""
    dates = pd.date_range(start=start_date, end=end_date, freq=freq)
    
    # Generate realistic price data using geometric Brownian motion
    np.random.seed(42)
    returns = np.random.normal(0.0005, 0.02, len(dates))  # Daily returns
    
    prices = [100]  # Starting price
    for ret in returns[1:]:
        prices.append(prices[-1] * (1 + ret))
    
    # Create OHLCV data
    data = pd.DataFrame(index=dates)
    data['close'] = prices
    
    # Generate other OHLC columns
    for i in range(len(data)):
        close = data['close'].iloc[i]
        high = close * (1 + abs(np.random.normal(0, 0.01)))
        low = close * (1 - abs(np.random.normal(0, 0.01)))
        open_price = data['close'].iloc[i-1] if i > 0 else close
        
        data.loc[data.index[i], 'open'] = open_price
        data.loc[data.index[i], 'high'] = max(open_price, close, high)
        data.loc[data.index[i], 'low'] = min(open_price, close, low)
        data.loc[data.index[i], 'volume'] = np.random.randint(1000000, 10000000)
    
    return data[['open', 'high', 'low', 'close', 'volume']]

def main():
    """Example usage of the backtester"""
    # Create sample data
    print("Creating sample data...")
    data = create_sample_data('2020-01-01', '2024-01-01')
    
    # Configure backtester
    config = BacktestConfig(
        initial_capital=100000,
        commission=0.001,
        slippage=0.0005,
        risk_free_rate=0.02
    )
    
    # Initialize backtester
    backtester = Backtester(config)
    
    # Test different strategies
    strategies = [
        SMAStrategy(20, 50),
        RSIStrategy(14, 30, 70),
        MACDStrategy(12, 26, 9)
    ]
    
    results = {}
    
    for strategy in strategies:
        print(f"\\nTesting strategy: {strategy.name}")
        
        # Run backtest
        result = backtester.run_backtest(data, strategy)
        
        # Store results
        results[strategy.name] = result
        
        # Print performance metrics
        metrics = result['performance_metrics']
        print(f"Total Return: {metrics.total_return:.2%}")
        print(f"Annualized Return: {metrics.annualized_return:.2%}")
        print(f"Sharpe Ratio: {metrics.sharpe_ratio:.2f}")
        print(f"Max Drawdown: {metrics.max_drawdown:.2%}")
        print(f"Win Rate: {metrics.win_rate:.2%}")
        
        # Generate report
        report_generator = ReportGenerator()
        report_path = report_generator.generate_report(backtester, strategy.name)
        print(f"Report generated: {report_path}")
    
    # Parameter optimization example
    print("\\nRunning parameter optimization...")
    optimization_result = backtester.optimize_parameters(
        data, SMAStrategy,
        {'short_window': [10, 15, 20, 25], 'long_window': [40, 50, 60, 70]},
        'sharpe_ratio',
        'grid'
    )
    print(f"Best parameters: {optimization_result['best_parameters']}")
    print(f"Best score: {optimization_result['best_score']:.2f}")
    
    # Walk-forward analysis
    print("\\nRunning walk-forward analysis...")
    best_strategy = SMAStrategy(**optimization_result['best_parameters'])
    walk_forward_results = backtester.walk_forward_analysis(data, best_strategy)
    print(f"Walk-forward periods: {len(walk_forward_results)}")
    
    # Monte Carlo simulation
    print("\\nRunning Monte Carlo simulation...")
    mc_results = backtester.monte_carlo_simulation(data, best_strategy, 100)
    print(f"Monte Carlo completed. Mean final value: ${mc_results['mean_path'][-1]:,.2f}")
    
    # Stress testing
    print("\\nRunning stress tests...")
    stress_results = backtester.stress_test(data, best_strategy)
    print(f"Stress test scenarios: {len(stress_results)}")
    
    print("\\nBacktesting completed successfully!")

if __name__ == "__main__":
    main()