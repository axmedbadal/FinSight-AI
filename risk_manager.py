"""
Sophisticated Risk Manager for Position and Portfolio Risk Management
====================================================================

This module provides comprehensive risk management capabilities including:
- Position sizing algorithms (Kelly Criterion, Fixed fractional, Volatility-adjusted, Risk parity)
- Risk controls (position limits, loss limits, drawdown limits, correlation limits)
- Stop loss management (trailing, volatility-based, time-based, profit-taking)
- Portfolio management (sector, geographic, asset class limits)
- Market risk analysis (VaR, Expected Shortfall, stress testing)
- Dynamic risk adjustment and real-time monitoring

Author: Risk Management System
Date: 2025-11-06
"""

import json
import logging
import warnings
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
from scipy.optimize import minimize

warnings.filterwarnings('ignore')

# Configure logging
log_dir = Path('logs')
log_dir.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_dir / 'risk_manager.log'),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)


@dataclass
class Position:
    """Position data structure"""
    symbol: str
    quantity: float
    entry_price: float
    current_price: float
    sector: str
    geographic_region: str
    asset_class: str
    volatility: float
    beta: float
    entry_time: datetime
    stop_loss: float | None = None
    take_profit: float | None = None
    trailing_stop: float | None = None
    side: str = "BUY"


@dataclass
class RiskLimits:
    """Risk limit configuration"""
    max_position_size: float = 0.05  # 5% of portfolio
    max_sector_exposure: float = 0.25  # 25% per sector
    max_geographic_exposure: float = 0.40  # 40% per region
    max_asset_class_exposure: float = 0.60  # 60% per asset class
    max_correlation_exposure: float = 0.30  # 30% in correlated assets
    max_total_exposure: float = 0.80  # 80% of equity across all open positions
    max_daily_loss: float = 0.02  # 2% daily loss limit
    max_weekly_loss: float = 0.05  # 5% weekly loss limit
    max_drawdown: float = 0.15  # 15% maximum drawdown
    var_confidence: float = 0.95  # 95% VaR confidence
    expected_shortfall_confidence: float = 0.95  # 95% ES confidence


@dataclass
class RiskMetrics:
    """Risk metrics data structure"""
    timestamp: datetime
    portfolio_value: float
    portfolio_pnl: float
    var_1d: float
    expected_shortfall_1d: float
    beta: float
    sharpe_ratio: float
    max_drawdown: float
    sector_exposures: dict[str, float]
    geographic_exposures: dict[str, float]
    asset_class_exposures: dict[str, float]
    correlation_risk: float
    concentration_risk: float
    trailing_stops_triggered: int
    risk_alerts: list[str]


@dataclass
class RiskCheck:
    """Risk check result"""
    approved: bool
    recommended_size: float
    risk_score: float
    violations: list[str] = None
    warnings: list[str] = None
    
    def __post_init__(self):
        if self.violations is None:
            self.violations = []
        if self.warnings is None:
            self.warnings = []


class PositionSizer:
    """Advanced position sizing algorithms"""
    
    def __init__(self):
        self.risk_free_rate = 0.02  # 2% risk-free rate
        
    def kelly_criterion(self, win_probability: float, avg_win: float, avg_loss: float) -> float:
        """
        Calculate optimal position size using Kelly Criterion
        
        Args:
            win_probability: Probability of winning
            avg_win: Average winning amount
            avg_loss: Average losing amount
            
        Returns:
            Optimal position size as fraction of portfolio
        """
        if avg_loss == 0 or avg_win == 0 or win_probability <= 0 or win_probability >= 1:
            return 0.0
            
        # Kelly fraction = (bp - q) / b
        # where b = odds received on the wager (avg_win/avg_loss)
        # p = probability of winning
        # q = probability of losing
        b = avg_win / abs(avg_loss)
        q = 1 - win_probability
        
        kelly_fraction = (b * win_probability - q) / b
        
        # Cap at reasonable limits to avoid over-optimization
        return max(0, min(kelly_fraction, 0.25))
    
    def fixed_fractional(self, portfolio_value: float, risk_per_trade: float, 
                        entry_price: float, stop_loss: float) -> float:
        """
        Calculate position size using fixed fractional method
        
        Args:
            portfolio_value: Current portfolio value
            risk_per_trade: Risk per trade (e.g., 0.01 for 1%)
            entry_price: Entry price of the position
            stop_loss: Stop loss price
            
        Returns:
            Position size in shares/units
        """
        risk_amount = portfolio_value * risk_per_trade
        price_risk = abs(entry_price - stop_loss)
        
        if price_risk == 0:
            return 0
            
        return risk_amount / price_risk
    
    def volatility_adjusted(self, portfolio_value: float, target_risk: float,
                           entry_price: float, volatility: float, 
                           confidence_level: float = 2.0) -> float:
        """
        Calculate position size using volatility-adjusted method
        
        Args:
            portfolio_value: Current portfolio value
            target_risk: Target risk amount
            entry_price: Entry price
            volatility: Asset volatility (annualized)
            confidence_level: Confidence level for risk calculation
            
        Returns:
            Position size in shares/units
        """
        daily_vol = volatility / np.sqrt(252)
        risk_amount = target_risk * portfolio_value
        price_risk = entry_price * daily_vol * confidence_level
        
        if price_risk == 0:
            return 0
            
        return risk_amount / price_risk
    
    def risk_parity(self, portfolio_value: float, volatilities: dict[str, float],
                   correlations: dict[str, dict[str, float]], target_risk: float) -> dict[str, float]:
        """
        Calculate risk parity allocation across assets
        
        Args:
            portfolio_value: Total portfolio value
            volatilities: Dictionary of asset volatilities
            correlations: Correlation matrix between assets
            target_risk: Target risk per asset
            
        Returns:
            Dictionary of position sizes by asset
        """
        assets = list(volatilities.keys())
        n_assets = len(assets)
        
        # Convert to numpy arrays for optimization
        sigma = np.array([volatilities[asset] for asset in assets])
        correlation_matrix = np.array([[correlations.get(asset_i, {}).get(asset_j, 0) 
                                      for asset_j in assets] for asset_i in assets])
        
        # Convert correlation matrix to covariance matrix
        cov_matrix = np.outer(sigma, sigma) * correlation_matrix
        
        def risk_parity_objective(weights):
            """Objective function for risk parity optimization"""
            portfolio_vol = np.sqrt(np.dot(weights, np.dot(cov_matrix, weights)))
            marginal_contrib = np.dot(cov_matrix, weights) / portfolio_vol
            contrib = weights * marginal_contrib
            target_contrib = portfolio_vol / n_assets
            return np.sum((contrib - target_contrib) ** 2)
        
        # Constraints: weights sum to 1
        constraints = {'type': 'eq', 'fun': lambda x: np.sum(x) - 1}
        bounds = tuple((0, 0.5) for _ in range(n_assets))  # Max 50% per asset
        
        # Initial guess: equal weights
        x0 = np.ones(n_assets) / n_assets
        
        # Optimize
        result = minimize(risk_parity_objective, x0, method='SLSQP', 
                         bounds=bounds, constraints=constraints)
        
        if result.success:
            weights = result.x
            position_sizes = {}
            for i, asset in enumerate(assets):
                position_sizes[asset] = portfolio_value * weights[i] / volatilities[asset]
            return position_sizes
        else:
            logger.warning("Risk parity optimization failed, using equal weights")
            equal_weight = portfolio_value / n_assets
            return {asset: equal_weight / volatilities[asset] for asset in assets}


class StopLossManager:
    """Advanced stop loss and profit-taking management"""
    
    def __init__(self):
        pass
    
    def trailing_stop(self, entry_price: float, current_price: float, 
                     trail_amount: float, direction: str = 'long') -> float:
        """
        Calculate trailing stop level
        
        Args:
            entry_price: Entry price
            current_price: Current price
            trail_amount: Trailing amount (absolute or percentage)
            direction: 'long' or 'short'
            
        Returns:
            Trailing stop level
        """
        if direction == 'long':
            if isinstance(trail_amount, float) and trail_amount < 1:
                # Percentage
                return current_price * (1 - trail_amount)
            else:
                # Absolute
                return current_price - trail_amount
        else:  # short
            if isinstance(trail_amount, float) and trail_amount < 1:
                # Percentage
                return current_price * (1 + trail_amount)
            else:
                # Absolute
                return current_price + trail_amount
    
    def volatility_based_stop(self, entry_price: float, volatility: float,
                             atr_multiplier: float = 2.0, direction: str = 'long') -> float:
        """
        Calculate volatility-based stop loss
        
        Args:
            entry_price: Entry price
            volatility: Asset volatility (annualized)
            atr_multiplier: ATR multiplier for stop distance
            direction: 'long' or 'short'
            
        Returns:
            Volatility-based stop level
        """
        daily_vol = volatility / np.sqrt(252)
        stop_distance = entry_price * daily_vol * atr_multiplier
        
        if direction == 'long':
            return entry_price - stop_distance
        else:
            return entry_price + stop_distance
    
    def time_based_stop(self, entry_time: datetime, max_holding_period: int) -> datetime | None:
        """
        Calculate time-based stop
        
        Args:
            entry_time: Position entry time
            max_holding_period: Maximum holding period in days
            
        Returns:
            Stop time or None if no time-based stop
        """
        if max_holding_period <= 0:
            return None
        return entry_time + timedelta(days=max_holding_period)
    
    def profit_taking_levels(self, entry_price: float, target_risk: float,
                           risk_reward_ratio: float = 2.0, 
                           partial_profit_levels: list[float] | None = None) -> list[float]:
        """
        Calculate profit-taking levels
        
        Args:
            entry_price: Entry price
            target_risk: Risk amount per trade
            risk_reward_ratio: Risk-reward ratio
            partial_profit_levels: Partial profit taking levels (percentages)
            
        Returns:
            List of profit-taking levels
        """
        if partial_profit_levels is None:
            partial_profit_levels = [0.5, 1.0, 1.5]  # 50%, 100%, 150% of risk-reward
        
        profit_distance = target_risk * risk_reward_ratio
        profit_levels = []
        
        for level in partial_profit_levels:
            profit_levels.append(entry_price + profit_distance * level)
        
        return profit_levels


class MarketRiskCalculator:
    """Market risk analysis and calculation"""
    
    def __init__(self):
        self.risk_free_rate = 0.02
    
    def historical_var(self, returns: pd.Series, confidence_level: float = 0.95,
                      time_horizon: int = 1) -> float:
        """
        Calculate historical Value at Risk
        
        Args:
            returns: Historical return series
            confidence_level: Confidence level (e.g., 0.95 for 95%)
            time_horizon: Time horizon in days
            
        Returns:
            Value at Risk
        """
        returns = returns.dropna()
        if len(returns) == 0:
            return 0.0
        
        # Calculate percentile
        percentile = (1 - confidence_level) * 100
        var_percentile = np.percentile(returns, percentile)
        
        # Scale for time horizon (assuming returns are i.i.d.)
        scaled_var = var_percentile * np.sqrt(time_horizon)
        
        return abs(scaled_var)
    
    def parametric_var(self, mean_return: float, std_return: float,
                      confidence_level: float = 0.95, time_horizon: int = 1) -> float:
        """
        Calculate parametric Value at Risk using normal distribution
        
        Args:
            mean_return: Mean return
            std_return: Standard deviation of returns
            confidence_level: Confidence level
            time_horizon: Time horizon in days
            
        Returns:
            Parametric Value at Risk
        """
        z_score = stats.norm.ppf(1 - confidence_level)
        portfolio_var = mean_return - z_score * std_return
        
        # Scale for time horizon
        scaled_var = portfolio_var * np.sqrt(time_horizon)
        
        return abs(scaled_var)
    
    def expected_shortfall(self, returns: pd.Series, confidence_level: float = 0.95) -> float:
        """
        Calculate Expected Shortfall (Conditional VaR)
        
        Args:
            returns: Historical return series
            confidence_level: Confidence level
            
        Returns:
            Expected Shortfall
        """
        returns = returns.dropna()
        if len(returns) == 0:
            return 0.0
        
        var = self.historical_var(returns, confidence_level)
        tail_returns = returns[returns <= -var]  # Losses beyond VaR
        
        if len(tail_returns) == 0:
            return var
        
        return abs(tail_returns.mean())
    
    def stress_test(self, portfolio_value: float, positions: list[Position],
                   shock_scenarios: dict[str, dict[str, float]]) -> dict[str, float]:
        """
        Perform stress testing on portfolio
        
        Args:
            portfolio_value: Current portfolio value
            positions: List of current positions
            shock_scenarios: Dictionary of stress scenarios
            
        Returns:
            Dictionary of stress test results
        """
        stress_results = {}
        
        for scenario_name, price_shocks in shock_scenarios.items():
            scenario_pnl = 0.0
            
            for position in positions:
                if position.symbol in price_shocks:
                    shock_pct = price_shocks[position.symbol]
                    position_value = position.quantity * position.current_price
                    pnl = position_value * shock_pct
                    scenario_pnl += pnl
            
            stress_results[scenario_name] = {
                'pnl': scenario_pnl,
                'return': scenario_pnl / portfolio_value,
                'var_impact': scenario_pnl  # Simplified: treat as potential loss
            }
        
        return stress_results
    
    def tail_risk_measurement(self, returns: pd.Series, confidence_levels: list[float] | None = None) -> dict[float, float]:
        """
        Measure tail risk at various confidence levels
        
        Args:
            returns: Historical return series
            confidence_levels: List of confidence levels to analyze
            
        Returns:
            Dictionary of tail risk measurements
        """
        if confidence_levels is None:
            confidence_levels = [0.90, 0.95, 0.99, 0.995, 0.999]
        
        tail_risks = {}
        
        for conf_level in confidence_levels:
            var = self.historical_var(returns, conf_level)
            es = self.expected_shortfall(returns, conf_level)
            
            tail_risks[conf_level] = {
                'var': var,
                'expected_shortfall': es,
                'tail_ratio': abs(es / var) if var > 0 else 0
            }
        
        return tail_risks


class PortfolioRiskMonitor:
    """Real-time portfolio risk monitoring and alerting"""
    
    def __init__(self, risk_limits: RiskLimits):
        self.risk_limits = risk_limits
        self.daily_pnl = 0.0
        self.weekly_pnl = 0.0
        self.peak_portfolio_value = 0.0
        self.risk_alerts = []
        
    def monitor_positions(self, positions: list[Position], portfolio_value: float) -> dict[str, Any]:
        """
        Monitor position-level risk metrics
        
        Args:
            positions: Current positions
            portfolio_value: Current portfolio value
            
        Returns:
            Dictionary of position risk metrics
        """
        position_metrics = {
            'total_positions': len(positions),
            'exposure_by_symbol': {},
            'exposure_by_sector': {},
            'exposure_by_geography': {},
            'exposure_by_asset_class': {},
            'position_sizes': [],
            'correlation_exposure': 0.0,
            'concentration_risk': 0.0
        }
        
        # Calculate exposures
        total_exposure = 0
        
        for position in positions:
            position_value = position.quantity * position.current_price
            position_weight = position_value / portfolio_value
            
            # Symbol exposure
            if position.symbol not in position_metrics['exposure_by_symbol']:
                position_metrics['exposure_by_symbol'][position.symbol] = 0
            position_metrics['exposure_by_symbol'][position.symbol] += position_weight
            
            # Sector exposure
            if position.sector not in position_metrics['exposure_by_sector']:
                position_metrics['exposure_by_sector'][position.sector] = 0
            position_metrics['exposure_by_sector'][position.sector] += position_weight
            
            # Geographic exposure
            if position.geographic_region not in position_metrics['exposure_by_geography']:
                position_metrics['exposure_by_geography'][position.geographic_region] = 0
            position_metrics['exposure_by_geography'][position.geographic_region] += position_weight
            
            # Asset class exposure
            if position.asset_class not in position_metrics['exposure_by_asset_class']:
                position_metrics['exposure_by_asset_class'][position.asset_class] = 0
            position_metrics['exposure_by_asset_class'][position.asset_class] += position_weight
            
            total_exposure += position_value
            position_metrics['position_sizes'].append({
                'symbol': position.symbol,
                'value': position_value,
                'weight': position_weight,
                'volatility': position.volatility,
                'beta': position.beta
            })
        
        # Calculate concentration risk (Herfindahl index)
        if len(positions) > 0:
            weights = [pos.quantity * pos.current_price / total_exposure for pos in positions if total_exposure > 0]
            herfindahl_index = sum(w ** 2 for w in weights)
            position_metrics['concentration_risk'] = herfindahl_index
        
        return position_metrics
    
    def check_risk_limits(self, position_metrics: dict[str, Any], 
                         portfolio_value: float) -> list[str]:
        """
        Check if risk limits are being violated
        
        Args:
            position_metrics: Position risk metrics
            portfolio_value: Current portfolio value
            
        Returns:
            List of risk limit violations
        """
        violations = []
        
        # Check position size limits
        for symbol, weight in position_metrics['exposure_by_symbol'].items():
            if weight > self.risk_limits.max_position_size:
                violations.append(f"Position size limit violated for {symbol}: {weight:.2%} > {self.risk_limits.max_position_size:.2%}")
        
        # Check sector exposure limits
        for sector, weight in position_metrics['exposure_by_sector'].items():
            if weight > self.risk_limits.max_sector_exposure:
                violations.append(f"Sector exposure limit violated for {sector}: {weight:.2%} > {self.risk_limits.max_sector_exposure:.2%}")
        
        # Check geographic exposure limits
        for region, weight in position_metrics['exposure_by_geography'].items():
            if weight > self.risk_limits.max_geographic_exposure:
                violations.append(f"Geographic exposure limit violated for {region}: {weight:.2%} > {self.risk_limits.max_geographic_exposure:.2%}")
        
        # Check asset class exposure limits
        for asset_class, weight in position_metrics['exposure_by_asset_class'].items():
            if weight > self.risk_limits.max_asset_class_exposure:
                violations.append(f"Asset class exposure limit violated for {asset_class}: {weight:.2%} > {self.risk_limits.max_asset_class_exposure:.2%}")
        
        # Check correlation exposure
        if position_metrics['correlation_exposure'] > self.risk_limits.max_correlation_exposure:
            violations.append(f"Correlation exposure too high: {position_metrics['correlation_exposure']:.2%} > {self.risk_limits.max_correlation_exposure:.2%}")
        
        # Check concentration risk (Herfindahl index > 0.5 indicates high concentration)
        if position_metrics['concentration_risk'] > 0.5:
            violations.append(f"High concentration risk: {position_metrics['concentration_risk']:.3f} > 0.5")
        
        return violations
    
    def calculate_dynamic_adjustments(self, market_volatility: float, 
                                    position_correlations: dict[str, dict[str, float]],
                                    model_uncertainty: float) -> dict[str, float]:
        """
        Calculate dynamic risk adjustments based on market conditions
        
        Args:
            market_volatility: Current market volatility
            position_correlations: Correlation matrix between positions
            model_uncertainty: Model uncertainty factor
            
        Returns:
            Dictionary of adjustment factors
        """
        adjustments = {
            'volatility_adjustment': 1.0,
            'correlation_adjustment': 1.0,
            'uncertainty_adjustment': 1.0,
            'overall_adjustment': 1.0
        }
        
        # Volatility adjustment - reduce position sizes in high volatility
        baseline_vol = 0.15  # 15% baseline volatility
        if market_volatility > baseline_vol:
            vol_adjustment = baseline_vol / market_volatility
            adjustments['volatility_adjustment'] = max(vol_adjustment, 0.5)  # Cap at 50% reduction
        
        # Correlation adjustment - reduce exposure to highly correlated positions
        if position_correlations:
            avg_correlation = np.mean([corr for corr_dict in position_correlations.values() 
                                     for corr in corr_dict.values() if isinstance(corr, (int, float))])
            if avg_correlation > 0.7:
                adjustments['correlation_adjustment'] = 0.8  # 20% reduction for high correlation
        
        # Model uncertainty adjustment
        if model_uncertainty > 0.1:
            uncertainty_adjustment = 1.0 - (model_uncertainty * 0.5)
            adjustments['uncertainty_adjustment'] = max(uncertainty_adjustment, 0.7)
        
        # Overall adjustment
        adjustments['overall_adjustment'] = (adjustments['volatility_adjustment'] * 
                                           adjustments['correlation_adjustment'] * 
                                           adjustments['uncertainty_adjustment'])
        
        return adjustments


class RiskManager:
    """Main Risk Manager class coordinating all risk management components"""
    
    def __init__(self, risk_limits: RiskLimits = None, initial_capital: float = 1000000.0, 
                 max_position_size: float | None = None, stop_loss: float | None = None, take_profit: float | None = None,
                 circuit_breaker: Any | None = None):
        # Create risk limits with provided parameters
        if risk_limits is None:
            risk_limits = RiskLimits()
            if max_position_size is not None:
                risk_limits.max_position_size = max_position_size
            if stop_loss is not None:
                risk_limits.max_daily_loss = stop_loss
        
        self.risk_limits = risk_limits
        self.position_sizer = PositionSizer()
        self.stop_loss_manager = StopLossManager()
        self.market_risk_calculator = MarketRiskCalculator()
        self.portfolio_monitor = PortfolioRiskMonitor(self.risk_limits)
        # Optional circuit breaker gate. When supplied it is evaluated before
        # opening a new position and fails closed on errors/halted state.
        self.circuit_breaker = circuit_breaker
        
        self.positions: list[Position] = []
        self.portfolio_value = initial_capital
        self.portfolio_history = []
        self.risk_metrics_history = []
        self.stop_loss = stop_loss or 0.02
        self.take_profit = take_profit or 0.06

        # Portfolio-level state used by can_open_position(). These defaults make
        # the gate fail closed only when an actual limit is breached, rather
        # than because the bookkeeping fields were never initialised.
        self._peak_portfolio_value = max(float(initial_capital or 0.0), 0.0)
        self._daily_realized_pnl = 0.0
        self._weekly_realized_pnl = 0.0
        self._pnl_day = datetime.now().date()
        self._pnl_week = datetime.now().isocalendar()[:2]
        
    def add_position(self, position: Position) -> bool:
        """
        Add a new position to the portfolio
        
        Args:
            position: Position to add
            
        Returns:
            True if position was added successfully, False if it violates risk limits
        """
        # Check if adding this position would violate risk limits
        test_positions = self.positions + [position]
        test_metrics = self.portfolio_monitor.monitor_positions(test_positions, self.portfolio_value)
        violations = self.portfolio_monitor.check_risk_limits(test_metrics, self.portfolio_value)
        
        if violations:
            logger.warning(f"Position {position.symbol} rejected due to risk limit violations: {violations}")
            return False
        
        self.positions.append(position)
        # Auto-set a trailing stop loss if none was provided
        if position.stop_loss is None:
            self.set_stop_losses(position.symbol, 'trailing', trail_amount=self.stop_loss)
        logger.info(f"Position added: {position.symbol} - {position.quantity} shares at {position.entry_price}")
        return True
    
    def check_risk(self, signals: list[Any], portfolio_value: float, positions: dict[str, Any]) -> RiskCheck:
        """
        Check risk for a potential trade based on signals.
        
        Args:
            signals: List of trading signals
            portfolio_value: Current portfolio value
            positions: Current positions dictionary
            
        Returns:
            RiskCheck object with approval status and recommendations
        """
        if not signals or len(signals) == 0:
            return RiskCheck(
                approved=False,
                recommended_size=0.0,
                risk_score=1.0,
                violations=["No signals provided"]
            )

        # Fail closed on invalid portfolio inputs. A non-finite or non-positive
        # portfolio value makes every downstream sizing/limit calculation
        # meaningless, so it must reject rather than silently approve.
        try:
            portfolio_value = float(portfolio_value)
        except (TypeError, ValueError):
            return RiskCheck(
                approved=False,
                recommended_size=0.0,
                risk_score=1.0,
                violations=["Invalid portfolio value"]
            )
        if not np.isfinite(portfolio_value) or portfolio_value <= 0:
            return RiskCheck(
                approved=False,
                recommended_size=0.0,
                risk_score=1.0,
                violations=["Invalid portfolio value"]
            )
        
        # Get the first signal (or strongest signal)
        signal = signals[0] if isinstance(signals, list) else signals
        
        # Calculate recommended position size
        # Priority: signal.position_size (set by signal_generator Kelly calc) > simple fallback
        signal_strength = getattr(signal, 'signal_strength', 0.5) if hasattr(signal, 'signal_strength') else 0.5
        # Normalize SignalStrength enum to a numeric multiplier (falls back to 0.5 for plain floats)
        _STRENGTH_MULTIPLIERS = {'WEAK': 0.5, 'MODERATE': 0.8, 'STRONG': 1.0, 'VERY_STRONG': 1.2}
        if hasattr(signal_strength, 'name') and hasattr(signal_strength, 'value') and not isinstance(signal_strength, (int, float)):
            signal_strength = _STRENGTH_MULTIPLIERS.get(signal_strength.name, 1.0)
        elif isinstance(signal_strength, bool):
            signal_strength = 1.0 if signal_strength else 0.5
        position_size_frac = getattr(signal, 'position_size', None)
        try:
            strength_mult = float(signal_strength)
        except (TypeError, ValueError):
            strength_mult = 0.5
        if not np.isfinite(strength_mult) or strength_mult <= 0:
            strength_mult = 0.5

        try:
            frac = float(position_size_frac) if position_size_frac is not None else None
        except (TypeError, ValueError):
            frac = float('nan')
        if frac is not None and not np.isfinite(frac):
            # An explicitly provided but non-numeric/non-finite size is corrupt
            # risk information: reject instead of guessing a fallback size.
            violations = ["Invalid position size"]
            self._log_rejected_signal(
                signal=signal,
                reason='; '.join(violations),
                risk_score=1.0,
            )
            return RiskCheck(
                approved=False,
                recommended_size=0.0,
                risk_score=1.0,
                violations=violations,
            )
        if frac is not None and frac > 0:
            recommended_size = frac * portfolio_value
        else:
            try:
                max_frac = float(self.risk_limits.max_position_size)
            except (TypeError, ValueError):
                max_frac = float('nan')
            base_size = max_frac * portfolio_value
            recommended_size = base_size * strength_mult

        # Fail closed on an unusable size: NaN/inf/zero/negative sizes must never
        # reach execution as an approved trade.
        if not np.isfinite(recommended_size) or recommended_size <= 0:
            violations = ["Invalid position size"]
            self._log_rejected_signal(
                signal=signal,
                reason='; '.join(violations),
                risk_score=1.0,
            )
            return RiskCheck(
                approved=False,
                recommended_size=0.0,
                risk_score=1.0,
                violations=violations,
            )
        
        # Check if adding this position would violate risk limits
        # Convert positions dict to Position objects for monitoring
        position_list = []
        for symbol, pos_data in positions.items():
            if isinstance(pos_data, dict):
                position_list.append(Position(
                    symbol=symbol,
                    quantity=pos_data.get('quantity', 0),
                    entry_price=pos_data.get('price', 0),
                    current_price=pos_data.get('price', 0),
                    sector=pos_data.get('sector', 'unknown'),
                    geographic_region=pos_data.get('region', 'unknown'),
                    asset_class=pos_data.get('asset_class', 'unknown'),
                    volatility=pos_data.get('volatility', 0.2),
                    beta=pos_data.get('beta', 1.0),
                    entry_time=datetime.now()
                ))
        
        # Monitor positions and check limits
        position_metrics = self.portfolio_monitor.monitor_positions(position_list, portfolio_value)
        violations = self.portfolio_monitor.check_risk_limits(position_metrics, portfolio_value)
        
        # Calculate risk score (0-1, where 1 is highest risk)
        risk_score = 0.5  # Default moderate risk
        if violations:
            risk_score = min(0.5 + len(violations) * 0.1, 1.0)
        
        # Check if approved (no violations and reasonable risk score)
        approved = len(violations) == 0 and risk_score < 0.7
        
        # Log rejected signals to monitoring database
        if not approved and violations:
            self._log_rejected_signal(
                signal=signal,
                reason='; '.join(violations),
                risk_score=risk_score
            )

        return RiskCheck(
            approved=approved,
            recommended_size=recommended_size,
            risk_score=risk_score,
            violations=violations,
            warnings=[] if approved else ["High risk detected"]
        )

    # ------------------------------------------------------------------
    # Portfolio state and mandatory pre-execution gate
    # ------------------------------------------------------------------

    def _roll_pnl_windows(self) -> None:
        """Reset daily/weekly realized PnL counters when the period changes."""
        today = datetime.now().date()
        if today != self._pnl_day:
            self._daily_realized_pnl = 0.0
            self._pnl_day = today
        week = datetime.now().isocalendar()[:2]
        if week != self._pnl_week:
            self._weekly_realized_pnl = 0.0
            self._pnl_week = week

    def update_portfolio_value(self, portfolio_value: float) -> None:
        """Update mark-to-market equity and the high-water mark used for drawdown."""
        try:
            value = float(portfolio_value)
        except (TypeError, ValueError):
            return
        if not np.isfinite(value) or value < 0:
            return
        self.portfolio_value = value
        self._peak_portfolio_value = max(self._peak_portfolio_value, value)
        self.portfolio_monitor.peak_portfolio_value = self._peak_portfolio_value

    def record_realized_pnl(self, pnl: float, symbol: str = "") -> None:
        """Record a closed-trade PnL for daily loss, weekly loss and drawdown gates."""
        try:
            value = float(pnl)
        except (TypeError, ValueError):
            return
        if not np.isfinite(value):
            return
        self._roll_pnl_windows()
        self._daily_realized_pnl += value
        self._weekly_realized_pnl += value
        previous_equity = float(self.portfolio_value)
        self.update_portfolio_value(max(0.0, previous_equity + value))
        if self.circuit_breaker is not None and previous_equity > 0:
            try:
                self.circuit_breaker.record_trade(
                    str(symbol or "UNKNOWN"), value / previous_equity
                )
            except Exception:
                logger.exception("Circuit breaker failed to record realized PnL")

    def open_trade(
        self,
        symbol: str,
        entry_price: float | None = None,
        quantity: float | None = None,
        side: str | None = None,
        **kwargs: Any,
    ) -> bool:
        """Register a filled position so the next risk check sees it.

        ``quantity`` follows the executor/paper-engine convention: values up to
        1.0 are a fraction of portfolio equity, larger values are absolute
        units. Unusable values are ignored rather than poisoning the book.
        """
        try:
            sym = str(symbol or "").strip()
            price = float(entry_price)
            raw_qty = float(quantity)
        except (TypeError, ValueError):
            return False
        if not sym or not np.isfinite(price) or not np.isfinite(raw_qty):
            return False
        if price <= 0 or raw_qty <= 0:
            return False

        equity = float(self.portfolio_value)
        if not np.isfinite(equity) or equity <= 0:
            return False

        units = raw_qty if raw_qty > 1.0 else (raw_qty * equity) / price
        if not np.isfinite(units) or units <= 0:
            return False

        if any(p.symbol == sym and p.quantity > 0 for p in self.positions):
            return False

        position = Position(
            symbol=sym,
            quantity=units,
            entry_price=price,
            current_price=price,
            sector=str(kwargs.get("sector") or ("crypto" if sym.upper().endswith("USDT") else "unknown")),
            geographic_region=str(
                kwargs.get("geographic_region")
                or kwargs.get("region")
                or ("global" if sym.upper().endswith("USDT") else "unknown")
            ),
            asset_class=str(
                kwargs.get("asset_class")
                or ("crypto" if sym.upper().endswith("USDT") else "unknown")
            ),
            volatility=float(kwargs.get("volatility", 0.2) or 0.2),
            beta=float(kwargs.get("beta", 1.0) or 1.0),
            entry_time=datetime.now(),
            stop_loss=kwargs.get("stop_loss"),
            take_profit=kwargs.get("take_profit"),
            side=(str(side or "BUY").upper() if str(side or "BUY").upper() in ("BUY", "SELL") else "BUY"),
        )
        self.positions.append(position)
        self.update_portfolio_value(equity)
        logger.info("Risk book registered %s %s units at %.6f", sym, side or "BUY", units)
        return True

    def close_trade(self, symbol: str) -> bool:
        """Remove a closed position from the risk book."""
        for i, position in enumerate(self.positions):
            if position.symbol == symbol:
                self.positions.pop(i)
                return True
        return False

    def sync_open_positions(
        self,
        positions: Any,
        equity: float | None = None,
    ) -> None:
        """Reconcile the risk book with the durable broker/paper ledger.

        The executor calls this after a fill so a closed position never keeps
        consuming exposure (which would eventually block every new trade with a
        stale "duplicate position"). Malformed rows are skipped rather than
        poisoning the book; ``equity`` is ignored when non-finite/negative.
        """
        rebuilt: list[Position] = []
        for raw in positions or []:
            def get(name: str, default: Any = None) -> Any:
                if isinstance(raw, dict):
                    return raw.get(name, default)
                return getattr(raw, name, default)

            try:
                symbol = str(get("symbol") or "").strip()
                quantity = float(get("quantity"))
                entry_price = float(get("entry_price"))
                current_price = float(get("current_price", entry_price))
                volatility = float(get("volatility", 0.2) or 0.2)
                beta = float(get("beta", 1.0) or 1.0)
                raw_side = str(get("side", get("position_type", "BUY")) or "BUY").upper()
            except (TypeError, ValueError):
                continue
            if not symbol:
                continue
            if not all(
                np.isfinite(v)
                for v in (quantity, entry_price, current_price, volatility, beta)
            ):
                continue
            if quantity <= 0 or entry_price <= 0 or current_price <= 0:
                continue

            pos_side = raw_side if raw_side in ("BUY", "SELL") else "BUY"
            rebuilt.append(
                Position(
                    symbol=symbol,
                    quantity=quantity,
                    entry_price=entry_price,
                    current_price=current_price,
                    sector=str(get("sector", "unknown") or "unknown"),
                    geographic_region=str(
                        get("geographic_region", "unknown") or "unknown"
                    ),
                    asset_class=str(get("asset_class", "unknown") or "unknown"),
                    volatility=volatility,
                    beta=beta,
                    entry_time=datetime.now(),
                    stop_loss=get("stop_loss"),
                    take_profit=get("take_profit"),
                    side=pos_side,
                )
            )

        self.positions = rebuilt
        if equity is not None:
            try:
                value = float(equity)
            except (TypeError, ValueError):
                return
            if np.isfinite(value) and value >= 0:
                self.update_portfolio_value(value)

    def get_scaled_position_pct(self, symbol: str | None = None) -> float:
        """Return a conservative size multiplier based on current risk state."""
        try:
            equity = float(self.portfolio_value)
        except (TypeError, ValueError):
            return 0.0
        if not np.isfinite(equity) or equity <= 0:
            return 0.0
        if self._peak_portfolio_value > 0:
            drawdown = (self._peak_portfolio_value - equity) / self._peak_portfolio_value
            if drawdown >= float(self.risk_limits.max_drawdown):
                return 0.0
            if drawdown > 0:
                return max(0.25, 1.0 - drawdown / max(float(self.risk_limits.max_drawdown), 1e-9))
        return 1.0

    def can_open_position(
        self,
        symbol: str,
        quantity: float | None = None,
        price: float | None = None,
        quantity_unit: str = "fraction",
        side: str | None = None,
        **kwargs: Any,
    ) -> tuple[bool, str]:
        """Fail-closed pre-execution risk gate.

        Returns ``(allowed, reason)``. The method is deliberately total: any
        malformed input, missing state or unexpected exception rejects the
        trade instead of allowing it through.
        """
        try:
            sym = str(symbol or "").strip()
            if not sym:
                return False, "Invalid symbol"

            equity = float(self.portfolio_value)
            if not np.isfinite(equity) or equity <= 0:
                return False, "Invalid portfolio value"

            self._roll_pnl_windows()
            max_daily_loss = float(self.risk_limits.max_daily_loss)
            if np.isfinite(max_daily_loss) and max_daily_loss > 0:
                if self._daily_realized_pnl <= -max_daily_loss * equity:
                    return False, (
                        f"Daily loss limit reached: {self._daily_realized_pnl:.2f} <= "
                        f"{-max_daily_loss * equity:.2f}"
                    )
            max_weekly_loss = float(self.risk_limits.max_weekly_loss)
            if np.isfinite(max_weekly_loss) and max_weekly_loss > 0:
                if self._weekly_realized_pnl <= -max_weekly_loss * equity:
                    return False, (
                        f"Weekly loss limit reached: {self._weekly_realized_pnl:.2f} <= "
                        f"{-max_weekly_loss * equity:.2f}"
                    )

            max_drawdown = float(self.risk_limits.max_drawdown)
            if self._peak_portfolio_value > 0 and np.isfinite(max_drawdown) and max_drawdown > 0:
                drawdown = (self._peak_portfolio_value - equity) / self._peak_portfolio_value
                if drawdown >= max_drawdown:
                    return False, (
                        f"Drawdown limit reached: {drawdown:.2%} >= {max_drawdown:.2%}"
                    )

            existing_position = next(
                (p for p in self.positions if p.symbol == sym and p.quantity > 0),
                None,
            )
            if existing_position is not None:
                request_side = str(side or "").strip().upper()
                held_side = str(getattr(existing_position, "side", "BUY") or "BUY").upper()
                if (
                    request_side in ("BUY", "SELL")
                    and request_side != held_side
                ):
                    # A reduce/close order releases exposure instead of adding
                    # it; the duplicate guard must not block the exit path.
                    return True, ""
                return False, f"Duplicate open position for {sym}"

            # Optional circuit breaker gate (fail-closed): a supplied breaker
            # that is halted or errors blocks new exposure. Opposite-side
            # closes above are never blocked by this gate.
            if self.circuit_breaker is not None:
                try:
                    if not bool(self.circuit_breaker.can_trade()):
                        reasons: list[str] = []
                        try:
                            reasons = list(self.circuit_breaker.get_halt_reasons())
                        except Exception:
                            reasons = []
                        return False, (
                            "Circuit breaker halted"
                            + (f": {', '.join(reasons)}" if reasons else "")
                        )
                except Exception as exc:
                    logger.exception("Circuit breaker evaluation failed; rejecting trade")
                    return False, f"Circuit breaker evaluation failed: {exc}"

            gross_exposure = sum(
                abs(float(p.quantity) * float(p.current_price))
                for p in self.positions
                if np.isfinite(float(p.quantity)) and np.isfinite(float(p.current_price))
            )
            if not np.isfinite(gross_exposure):
                return False, "Invalid existing exposure"

            if quantity is not None:
                try:
                    qty = float(quantity)
                except (TypeError, ValueError):
                    return False, "Invalid quantity"
                if not np.isfinite(qty) or qty <= 0:
                    return False, "Invalid quantity"

                unit = str(quantity_unit or "fraction").lower()
                if unit not in ("fraction", "units"):
                    return False, "Invalid quantity unit"

                if price is not None:
                    try:
                        px = float(price)
                    except (TypeError, ValueError):
                        return False, "Invalid price"
                    if not np.isfinite(px) or px <= 0:
                        return False, "Invalid price"
                else:
                    px = None

                if unit == "units":
                    if px is None:
                        return False, "Price required for unit quantity"
                    notional = qty * px
                elif qty > 1.0:
                    # The paper engine treats a fraction >1 as units.
                    if px is None:
                        return False, "Price required for fractional quantity >1"
                    notional = qty * px
                else:
                    notional = qty * equity

                if not np.isfinite(notional) or notional <= 0:
                    return False, "Invalid order notional"

                # Enforce per-asset sizing when the actual fill size is known.
                if px is not None and notional / equity > float(self.risk_limits.max_position_size):
                    return False, (
                        f"Position size limit exceeded: {notional / equity:.2%} > "
                        f"{self.risk_limits.max_position_size:.2%}"
                    )

                max_total = float(self.risk_limits.max_total_exposure)
                if not np.isfinite(max_total) or max_total <= 0:
                    return False, "Invalid total exposure limit"
                if gross_exposure + notional > max_total * equity:
                    return False, (
                        f"Portfolio exposure limit exceeded: "
                        f"{(gross_exposure + notional) / equity:.2%} > {max_total:.2%}"
                    )

                available = max(0.0, equity - gross_exposure)
                if notional > available:
                    return False, (
                        f"Insufficient available capital: need {notional:.2f}, have {available:.2f}"
                    )

                # RISK-1: portfolio concentration limits. These were configured
                # and reported by analytics but previously not enforced by the
                # pre-trade gate. Default classification is crypto for USDT
                # pairs; callers may pass explicit sector/geographic_region/
                # asset_class/correlations for other instruments.
                is_crypto = sym.upper().endswith("USDT")
                sector = str(kwargs.get("sector") or ("crypto" if is_crypto else "unknown"))
                region = str(
                    kwargs.get("geographic_region")
                    or kwargs.get("region")
                    or ("global" if is_crypto else "unknown")
                )
                asset_class = str(kwargs.get("asset_class") or ("crypto" if is_crypto else "unknown"))

                def _exposure_for(attr: str, target: str) -> float:
                    total = 0.0
                    for p in self.positions:
                        if str(getattr(p, attr, "unknown")) != target:
                            continue
                        try:
                            q = float(p.quantity)
                            px = float(p.current_price)
                        except (TypeError, ValueError):
                            raise ValueError(f"invalid position state for {p.symbol}")
                        if not np.isfinite(q) or not np.isfinite(px):
                            raise ValueError(f"non-finite position state for {p.symbol}")
                        total += abs(q * px)
                    return total

                concentration_checks = (
                    ("sector", sector, "max_sector_exposure", "Sector exposure limit exceeded"),
                    ("geographic_region", region, "max_geographic_exposure", "Geographic exposure limit exceeded"),
                    ("asset_class", asset_class, "max_asset_class_exposure", "Asset class exposure limit exceeded"),
                )
                for attr, target, limit_name, label in concentration_checks:
                    max_frac = float(getattr(self.risk_limits, limit_name))
                    if not np.isfinite(max_frac) or max_frac <= 0:
                        return False, f"Invalid {attr} exposure limit"
                    combined = _exposure_for(attr, target) + notional
                    if combined > max_frac * equity:
                        return False, (
                            f"{label} for {target}: {combined / equity:.2%} > {max_frac:.2%}"
                        )

                # Correlation exposure: sum notional of existing positions whose
                # correlation to the proposed symbol is at or above threshold.
                # Explicit ``correlations`` wins; otherwise crypto pairs are
                # conservatively assumed highly correlated (0.8) and same-sector
                # non-crypto names 0.5.
                correlations = kwargs.get("correlations") or {}
                if not isinstance(correlations, dict):
                    return False, "Invalid correlations mapping"
                threshold = float(kwargs.get("correlation_threshold", 0.7))
                if not np.isfinite(threshold) or threshold < 0 or threshold > 1:
                    return False, "Invalid correlation threshold"
                max_corr = float(self.risk_limits.max_correlation_exposure)
                if not np.isfinite(max_corr) or max_corr <= 0:
                    return False, "Invalid correlation exposure limit"
                correlated_exposure = 0.0
                for p in self.positions:
                    raw_corr = correlations.get(p.symbol)
                    if raw_corr is None:
                        same_crypto = is_crypto and str(getattr(p, "asset_class", "")) == "crypto"
                        same_sector = (
                            sector not in ("unknown", "")
                            and str(getattr(p, "sector", "")) == sector
                        )
                        corr = 0.8 if same_crypto else (0.5 if same_sector else 0.0)
                    else:
                        try:
                            corr = abs(float(raw_corr))
                        except (TypeError, ValueError):
                            return False, f"Invalid correlation for {p.symbol}"
                        if not np.isfinite(corr):
                            return False, f"Invalid correlation for {p.symbol}"
                    if corr >= threshold:
                        try:
                            q = float(p.quantity)
                            px = float(p.current_price)
                        except (TypeError, ValueError):
                            return False, f"Invalid position state for {p.symbol}"
                        if not np.isfinite(q) or not np.isfinite(px):
                            return False, f"Non-finite position state for {p.symbol}"
                        correlated_exposure += abs(q * px)
                if correlated_exposure + notional > max_corr * equity:
                    return False, (
                        f"Correlation exposure limit exceeded: "
                        f"{(correlated_exposure + notional) / equity:.2%} > {max_corr:.2%}"
                    )

            return True, ""
        except Exception as exc:  # fail closed on any unexpected state
            logger.exception("Risk gate failed closed")
            return False, f"Risk check failed: {exc}"

    def _log_rejected_signal(self, signal: Any, reason: str, risk_score: float):
        """Log a rejected signal to the monitoring database (SQLite or TimescaleDB)."""
        try:
            from db_layer import get_sync_connection
            db_path = Path(__file__).resolve().parent / 'data' / 'monitoring.db'
            if not db_path.exists():
                return
            
            conn = get_sync_connection(str(db_path))
            cursor = conn.cursor()
            
            symbol = getattr(signal, 'symbol', str(signal)) if signal else 'unknown'
            signal_type = ''
            confidence = 0.0
            if hasattr(signal, 'signal_type'):
                signal_type = signal.signal_type.value if hasattr(signal.signal_type, 'value') else str(signal.signal_type)
            if hasattr(signal, 'confidence'):
                confidence = float(signal.confidence)
            
            cursor.execute('''
                INSERT INTO rejected_signals 
                (timestamp, symbol, signal_type, confidence, rejection_reason, risk_score, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                datetime.now().isoformat(),
                symbol,
                signal_type,
                confidence,
                reason,
                risk_score,
                json.dumps({'source': 'risk_manager'})
            ))
            
            conn.commit()
            conn.close()
            logger.info(f"Rejected signal logged for {symbol}: {reason}")
        except Exception as e:
            logger.error(f"Error logging rejected signal: {e}")

    def remove_position(self, symbol: str) -> bool:
        """
        Remove a position from the portfolio
        
        Args:
            symbol: Symbol of position to remove
            
        Returns:
            True if position was removed successfully
        """
        for i, position in enumerate(self.positions):
            if position.symbol == symbol:
                removed = self.positions.pop(i)
                logger.info(f"Position removed: {removed.symbol} - {removed.quantity} shares")
                return True
        
        logger.warning(f"Position {symbol} not found for removal")
        return False
    
    def update_position_prices(self, new_prices: dict[str, float]) -> None:
        """
        Update current prices for all positions
        
        Args:
            new_prices: Dictionary of symbol -> new price mappings
        """
        for position in self.positions:
            if position.symbol in new_prices:
                position.current_price = new_prices[position.symbol]
    
    def calculate_position_size(self, symbol: str, signal_data: dict[str, Any],
                              current_prices: dict[str, float]) -> float:
        """
        Calculate optimal position size based on signal and risk parameters
        
        Args:
            symbol: Asset symbol
            signal_data: Trading signal data
            current_prices: Current market prices
            
        Returns:
            Optimal position size
        """
        entry_price = current_prices.get(symbol, 0)
        if entry_price == 0:
            return 0

        # Get historical volatility and other parameters for this asset
        # In a real implementation, this would come from a market data service
        volatility = signal_data.get('volatility', 0.15)  # Default 15% volatility
        win_prob = signal_data.get('win_probability', 0.6)
        avg_win = signal_data.get('avg_win', 0.02)
        avg_loss = signal_data.get('avg_loss', -0.01)

        # Apply different sizing methods and take the minimum for conservative approach.
        # Normalize all to *fraction of portfolio* so they can be compared apples-to-apples.
        kelly_frac = self.position_sizer.kelly_criterion(win_prob, avg_win, avg_loss)
        fixed_frac_shares = self.position_sizer.fixed_fractional(
            self.portfolio_value, 0.01, entry_price, entry_price * 0.95  # 1% risk, 5% stop
        )
        fixed_frac = (fixed_frac_shares * entry_price) / self.portfolio_value if self.portfolio_value > 0 else 0
        vol_adj_shares = self.position_sizer.volatility_adjusted(
            self.portfolio_value, 0.01, entry_price, volatility
        )
        vol_adj_frac = (vol_adj_shares * entry_price) / self.portfolio_value if self.portfolio_value > 0 else 0

        # Return the most conservative size (smallest fraction)
        fractions = [f for f in [kelly_frac, fixed_frac, vol_adj_frac] if f > 0]
        optimal_fraction = min(fractions) if fractions else 0

        # Convert to shares/units
        if optimal_fraction > 0:
            return (self.portfolio_value * optimal_fraction) / entry_price
        else:
            return 0
    
    def set_stop_losses(self, symbol: str, stop_type: str = 'trailing',
                       **kwargs) -> bool:
        """
        Set stop loss for a position
        
        Args:
            symbol: Symbol of position
            stop_type: Type of stop ('trailing', 'volatility', 'time')
            **kwargs: Additional parameters for stop calculation
            
        Returns:
            True if stop was set successfully
        """
        for position in self.positions:
            if position.symbol == symbol:
                if stop_type == 'trailing':
                    trail_amount = kwargs.get('trail_amount', 0.05)  # 5% default
                    position.stop_loss = self.stop_loss_manager.trailing_stop(
                        position.entry_price, position.current_price, trail_amount, 'long'
                    )
                elif stop_type == 'volatility':
                    atr_multiplier = kwargs.get('atr_multiplier', 2.0)
                    position.stop_loss = self.stop_loss_manager.volatility_based_stop(
                        position.entry_price, position.volatility, atr_multiplier, 'long'
                    )
                elif stop_type == 'time':
                    max_days = kwargs.get('max_holding_period', 30)
                    stop_time = self.stop_loss_manager.time_based_stop(
                        position.entry_time, max_days
                    )
                    position.stop_loss = stop_time  # Store as datetime in production
                
                logger.info(f"Stop loss set for {symbol}: {position.stop_loss}")
                return True
        
        return False
    
    def check_stop_losses(self) -> list[str]:
        """
        Check which positions should be closed due to stop losses

        Returns:
            List of symbols to close
        """
        to_close = []

        for position in self.positions:
            if position.stop_loss is None:
                continue
            sl = position.stop_loss
            if isinstance(sl, datetime):
                if datetime.now() > sl:
                    to_close.append(position.symbol)
            elif isinstance(sl, (int, float)):
                if float(position.current_price) <= float(sl):
                    to_close.append(position.symbol)
            else:
                logger.warning(
                    f"Unsupported stop_loss type for {position.symbol}: {type(sl).__name__}"
                )

        return to_close
    
    def calculate_portfolio_risk_metrics(self, returns_data: pd.Series = None) -> RiskMetrics:
        """
        Calculate comprehensive portfolio risk metrics
        
        Args:
            returns_data: Historical portfolio returns (optional)
            
        Returns:
            RiskMetrics object with all risk calculations
        """
        # Position metrics
        position_metrics = self.portfolio_monitor.monitor_positions(self.positions, self.portfolio_value)
        
        # Calculate portfolio P&L
        portfolio_pnl = sum(pos.quantity * (pos.current_price - pos.entry_price) 
                          for pos in self.positions)
        
        # Market risk calculations
        if returns_data is None:
            # Generate synthetic returns for demo
            returns_data = pd.Series(np.random.normal(0.001, 0.02, 252))
        
        var_1d = self.market_risk_calculator.historical_var(returns_data, self.risk_limits.var_confidence)
        es_1d = self.market_risk_calculator.expected_shortfall(returns_data, self.risk_limits.expected_shortfall_confidence)
        
        # Portfolio beta (simplified calculation)
        portfolio_beta = np.mean([pos.beta for pos in self.positions]) if self.positions else 1.0
        
        # Sharpe ratio
        excess_returns = returns_data.mean() - self.market_risk_calculator.risk_free_rate / 252
        sharpe_ratio = excess_returns / returns_data.std() if returns_data.std() > 0 else 0
        
        # Maximum drawdown (simplified)
        cumulative_returns = (1 + returns_data).cumprod()
        running_max = cumulative_returns.expanding().max()
        drawdown = (cumulative_returns - running_max) / running_max
        max_drawdown = abs(drawdown.min()) if len(drawdown) > 0 else 0
        
        # Risk alerts
        violations = self.portfolio_monitor.check_risk_limits(position_metrics, self.portfolio_value)
        
        # Trailing stops triggered
        trailing_stops_triggered = len(self.check_stop_losses())
        
        risk_metrics = RiskMetrics(
            timestamp=datetime.now(),
            portfolio_value=self.portfolio_value,
            portfolio_pnl=portfolio_pnl,
            var_1d=var_1d,
            expected_shortfall_1d=es_1d,
            beta=portfolio_beta,
            sharpe_ratio=sharpe_ratio,
            max_drawdown=max_drawdown,
            sector_exposures=position_metrics['exposure_by_sector'],
            geographic_exposures=position_metrics['exposure_by_geography'],
            asset_class_exposures=position_metrics['exposure_by_asset_class'],
            correlation_risk=position_metrics['correlation_exposure'],
            concentration_risk=position_metrics['concentration_risk'],
            trailing_stops_triggered=trailing_stops_triggered,
            risk_alerts=violations
        )
        
        return risk_metrics
    
    def perform_stress_testing(self, scenarios: dict[str, dict[str, float]] | None = None) -> dict[str, Any]:
        """
        Perform stress testing on the current portfolio
        
        Args:
            scenarios: Stress test scenarios (if None, use default scenarios)
            
        Returns:
            Dictionary of stress test results
        """
        if scenarios is None:
            scenarios = {
                'market_crash': {symbol: -0.20 for symbol in {pos.symbol for pos in self.positions}},
                'sector_rotation': {symbol: -0.10 if pos.sector == 'Technology' else 0.05 
                                  for pos in self.positions for symbol in [pos.symbol]},
                'correlation_spike': {symbol: -0.15 for symbol in {pos.symbol for pos in self.positions}}
            }
        
        stress_results = self.market_risk_calculator.stress_test(
            self.portfolio_value, self.positions, scenarios
        )
        
        return stress_results
    
    def get_risk_dashboard_data(self) -> dict[str, Any]:
        """
        Generate comprehensive risk dashboard data
        
        Returns:
            Dictionary containing all risk dashboard metrics
        """
        position_metrics = self.portfolio_monitor.monitor_positions(self.positions, self.portfolio_value)
        risk_metrics = self.calculate_portfolio_risk_metrics()
        stress_results = self.perform_stress_testing()
        
        # Dynamic adjustments
        market_volatility = np.mean([pos.volatility for pos in self.positions]) if self.positions else 0.15
        correlations = {pos.symbol: {other.symbol: 0.5 for other in self.positions} for pos in self.positions}
        model_uncertainty = 0.05  # Default uncertainty
        
        adjustments = self.portfolio_monitor.calculate_dynamic_adjustments(
            market_volatility, correlations, model_uncertainty
        )
        
        dashboard_data = {
            'timestamp': datetime.now().isoformat(),
            'portfolio_value': self.portfolio_value,
            'portfolio_pnl': risk_metrics.portfolio_pnl,
            'total_positions': len(self.positions),
            'position_metrics': position_metrics,
            'risk_metrics': asdict(risk_metrics),
            'stress_test_results': stress_results,
            'dynamic_adjustments': adjustments,
            'risk_limits': asdict(self.risk_limits),
            'risk_score': self._calculate_overall_risk_score(risk_metrics, position_metrics),
            'recommendations': self._generate_risk_recommendations(risk_metrics, position_metrics, adjustments)
        }
        
        return dashboard_data
    
    def _calculate_overall_risk_score(self, risk_metrics: RiskMetrics, 
                                    position_metrics: dict[str, Any]) -> float:
        """
        Calculate overall risk score (0-100, where 100 is highest risk)
        
        Args:
            risk_metrics: Portfolio risk metrics
            position_metrics: Position-level metrics
            
        Returns:
            Overall risk score
        """
        score = 0.0
        
        # VaR contribution (30% weight)
        var_score = min(risk_metrics.var_1d * 10, 30)  # Cap at 30 points
        score += var_score
        
        # Concentration risk contribution (25% weight)
        concentration_score = position_metrics['concentration_risk'] * 100 * 0.25
        score += concentration_score
        
        # Drawdown contribution (20% weight)
        drawdown_score = risk_metrics.max_drawdown * 100 * 0.20
        score += drawdown_score
        
        # Number of positions contribution (15% weight)
        position_count = position_metrics['total_positions']
        if position_count < 5:
            position_risk_score = (5 - position_count) * 3
        elif position_count > 50:
            position_risk_score = (position_count - 50) * 0.5
        else:
            position_risk_score = 5
        
        score += min(position_risk_score, 15)
        
        # Risk alerts contribution (10% weight)
        alert_score = len(risk_metrics.risk_alerts) * 2
        score += min(alert_score, 10)
        
        return min(score, 100)  # Cap at 100
    
    def _generate_risk_recommendations(self, risk_metrics: RiskMetrics,
                                     position_metrics: dict[str, Any],
                                     adjustments: dict[str, float]) -> list[str]:
        """
        Generate actionable risk management recommendations
        
        Args:
            risk_metrics: Current risk metrics
            position_metrics: Position-level metrics
            adjustments: Dynamic risk adjustments
            
        Returns:
            List of recommendations
        """
        recommendations = []
        
        # Concentration risk recommendations
        if position_metrics['concentration_risk'] > 0.5:
            recommendations.append("High concentration risk detected. Consider diversifying across more positions.")
        
        # VaR recommendations
        if risk_metrics.var_1d > 0.03:  # 3% daily VaR
            recommendations.append("High Value at Risk. Consider reducing position sizes or hedging.")
        
        # Sector concentration recommendations
        max_sector_exposure = max(position_metrics['exposure_by_sector'].values()) if position_metrics['exposure_by_sector'] else 0
        if max_sector_exposure > 0.25:
            recommendations.append("High sector concentration. Consider diversifying across sectors.")
        
        # Correlation risk recommendations
        if risk_metrics.correlation_risk > 0.7:
            recommendations.append("High correlation risk. Positions may move together during market stress.")
        
        # Dynamic adjustment recommendations
        if adjustments['overall_adjustment'] < 0.8:
            recommendations.append("Market conditions warrant reduced position sizes. Apply volatility-based scaling.")
        
        # Drawdown recommendations
        if risk_metrics.max_drawdown > 0.1:  # 10% drawdown
            recommendations.append("High maximum drawdown. Consider implementing stricter stop losses.")
        
        # Risk alerts recommendations
        if risk_metrics.risk_alerts:
            recommendations.append("Active risk limit violations detected. Review and adjust positions immediately.")
        
        return recommendations
    
    def save_risk_metrics(self, filepath: str = '/workspace/data/processed/risk_metrics.json') -> None:
        """
        Save current risk metrics to JSON file
        
        Args:
            filepath: Path to save the metrics
        """
        dashboard_data = self.get_risk_dashboard_data()
        
        try:
            with open(filepath, 'w') as f:
                json.dump(dashboard_data, f, indent=2, default=str)
            logger.info(f"Risk metrics saved to {filepath}")
        except Exception as e:
            logger.error(f"Failed to save risk metrics: {e}")
    
    def integrate_with_signal_generator(self, signal_data: dict[str, Any]) -> dict[str, Any]:
        """
        Integrate risk management with signal generator
        
        Args:
            signal_data: Signal data from signal generator
            
        Returns:
            Risk-adjusted signal data
        """
        risk_adjusted_signals = {}
        
        for symbol, signal in signal_data.items():
            # Calculate risk-adjusted position size
            current_price = signal.get('current_price', 100)  # Default price
            position_size = self.calculate_position_size(symbol, signal, 
                                                       {symbol: current_price})
            
            # Get dynamic adjustments
            adjustments = self.portfolio_monitor.calculate_dynamic_adjustments(
                signal.get('market_volatility', 0.15),
                signal.get('correlations', {}),
                signal.get('model_uncertainty', 0.05)
            )
            
            # Apply adjustments to signal
            adjusted_signal = signal.copy()
            adjusted_signal['position_size'] = position_size
            adjusted_signal['risk_adjustment'] = adjustments['overall_adjustment']
            adjusted_signal['risk_score'] = self._calculate_signal_risk_score(signal)
            
            risk_adjusted_signals[symbol] = adjusted_signal
        
        return risk_adjusted_signals
    
    def _calculate_signal_risk_score(self, signal: dict[str, Any]) -> float:
        """
        Calculate risk score for a trading signal
        
        Args:
            signal: Trading signal data
            
        Returns:
            Risk score (0-100)
        """
        score = 0.0
        
        # Confidence factor (lower confidence = higher risk)
        confidence = signal.get('confidence', 0.5)
        score += (1 - confidence) * 30
        
        # Volatility factor
        volatility = signal.get('volatility', 0.15)
        score += min(volatility * 100, 20)
        
        # Model uncertainty
        uncertainty = signal.get('model_uncertainty', 0.1)
        score += uncertainty * 200
        
        return min(score, 100)


# Example usage and testing functions
def create_sample_portfolio() -> list[Position]:
    """Create a sample portfolio for testing"""
    return [
        Position(
            symbol='AAPL', quantity=100, entry_price=140, current_price=145,
            sector='Technology', geographic_region='US', asset_class='Equities',
            volatility=0.25, beta=1.2, entry_time=datetime.now() - timedelta(days=10)
        ),
        Position(
            symbol='MSFT', quantity=50, entry_price=280, current_price=290,
            sector='Technology', geographic_region='US', asset_class='Equities',
            volatility=0.22, beta=1.1, entry_time=datetime.now() - timedelta(days=8)
        ),
        Position(
            symbol='JPM', quantity=200, entry_price=110, current_price=115,
            sector='Financials', geographic_region='US', asset_class='Equities',
            volatility=0.30, beta=1.0, entry_time=datetime.now() - timedelta(days=5)
        ),
        Position(
            symbol='TSLA', quantity=30, entry_price=800, current_price=750,
            sector='Automotive', geographic_region='US', asset_class='Equities',
            volatility=0.60, beta=2.0, entry_time=datetime.now() - timedelta(days=3)
        )
    ]


def main():
    """Main function demonstrating risk manager functionality"""
    logger.info("Starting Risk Manager Demo")
    
    # Initialize risk manager
    risk_limits = RiskLimits()
    risk_manager = RiskManager(risk_limits)
    
    # Create sample portfolio
    positions = create_sample_portfolio()
    
    # Add positions to risk manager
    for position in positions:
        success = risk_manager.add_position(position)
        if success:
            # Set stop losses
            risk_manager.set_stop_losses(position.symbol, 'trailing', trail_amount=0.05)
    
    # Update position prices (simulate market movement)
    new_prices = {'AAPL': 148, 'MSFT': 295, 'JPM': 112, 'TSLA': 720}
    risk_manager.update_position_prices(new_prices)
    
    # Generate risk metrics
    risk_metrics = risk_manager.calculate_portfolio_risk_metrics()
    logger.info(f"Portfolio VaR: {risk_metrics.var_1d:.4f}")
    logger.info(f"Portfolio Sharpe Ratio: {risk_metrics.sharpe_ratio:.3f}")
    logger.info(f"Max Drawdown: {risk_metrics.max_drawdown:.2%}")
    
    # Perform stress testing
    risk_manager.perform_stress_testing()
    logger.info("Stress test completed")
    
    # Get risk dashboard data
    dashboard_data = risk_manager.get_risk_dashboard_data()
    logger.info(f"Overall Risk Score: {dashboard_data['risk_score']:.1f}")
    
    # Save risk metrics
    risk_manager.save_risk_metrics()
    
    # Integration with signal generator (example)
    sample_signal = {
        'NVDA': {
            'confidence': 0.7,
            'volatility': 0.35,
            'win_probability': 0.65,
            'avg_win': 0.03,
            'avg_loss': -0.015,
            'market_volatility': 0.20,
            'model_uncertainty': 0.08,
            'current_price': 500
        }
    }
    
    risk_manager.integrate_with_signal_generator(sample_signal)
    logger.info("Signal integration completed")
    
    logger.info("Risk Manager Demo completed successfully")


if __name__ == "__main__":
    main()