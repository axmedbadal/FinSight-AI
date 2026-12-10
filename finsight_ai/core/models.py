"""
Financial Data Processing Models
================================

This module provides core data structures for the FinSight AI financial analysis system.
It defines essential classes for representing market data, portfolios, and investment
recommendations used throughout the application.

The module uses Python dataclasses for efficient data structure definition and
includes type hints for better code readability and IDE support.

Classes:
    MarketData: Represents individual market price data points
    Portfolio: Manages investment portfolio information
    InvestmentRecommendation: Stores AI-generated investment recommendations

Author: FinSight AI Team
Date: 2025-11-06
Version: 1.0.0
"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class RecommendationAction(Enum):
    """Enum for possible recommendation actions."""
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"
    STRONG_BUY = "strong_buy"
    STRONG_SELL = "strong_sell"
    WATCH = "watch"


@dataclass
class MarketData:
    """Represents individual market price data point with OHLCV information.
    
    This class encapsulates fundamental market data that serves as the foundation
    for all financial analysis and trading operations. Each instance represents
    a single time-point's trading data.
    
    Attributes:
        symbol (str): Ticker symbol (e.g., 'AAPL', 'BTC-USD')
        timestamp (datetime): Timestamp when data was recorded
        open_price (float): Opening price for the period
        high_price (float): Highest price during the period
        low_price (float): Lowest price during the period
        close_price (float): Closing price for the period
        volume (int): Trading volume during the period
        
    Example:
        >>> data = MarketData(
        ...     symbol='AAPL',
        ...     timestamp=datetime(2025, 11, 6, 9, 30),
        ...     open_price=150.25,
        ...     high_price=152.75,
        ...     low_price=149.50,
        ...     close_price=151.80,
        ...     volume=15000000
        ... )
    """
    symbol: str
    timestamp: datetime
    open_price: float
    high_price: float
    low_price: float
    close_price: float
    volume: int
    
    def __post_init__(self) -> None:
        """Validate market data after initialization.
        
        Raises:
            ValueError: If prices are negative or volume is negative
            ValueError: If OHLC relationships are invalid (high < low, etc.)
        """
        if self.open_price <= 0 or self.high_price <= 0 or self.low_price <= 0 or self.close_price <= 0:
            raise ValueError("All prices must be positive")
        if self.volume < 0:
            raise ValueError("Volume cannot be negative")
        if self.high_price < self.low_price:
            raise ValueError("High price cannot be lower than low price")
        if not (self.low_price <= self.open_price <= self.high_price):
            raise ValueError("Open price must be between high and low prices")
        if not (self.low_price <= self.close_price <= self.high_price):
            raise ValueError("Close price must be between high and low prices")
    
    @property
    def price_range(self) -> float:
        """Calculate price range (high - low).
        
        Returns:
            float: The price range for this data point
        """
        return self.high_price - self.low_price
    
    @property
    def price_change(self) -> float:
        """Calculate price change from open to close.
        
        Returns:
            float: The absolute price change
        """
        return self.close_price - self.open_price
    
    @property
    def price_change_pct(self) -> float:
        """Calculate percentage price change from open to close.
        
        Returns:
            float: The percentage price change
            
        Note:
            Returns 0.0 if open_price is 0 to avoid division by zero
        """
        if self.open_price == 0:
            return 0.0
        return (self.price_change / self.open_price) * 100


@dataclass
class Portfolio:
    """Represents an investment portfolio with holdings and valuation.
    
    This class manages portfolio information including holdings, total value,
    and creation date. It provides methods for portfolio analysis and management.
    
    Attributes:
        name (str): Portfolio name or identifier
        total_value (float): Current total portfolio value
        holdings (List[Dict[str, Union[str, float, int]]]): List of holdings with 
            symbol, quantity, avg_price, current_price, market_value, and pnl
        created_date (datetime): When portfolio was created
        
    Example:
        >>> holdings = [{
        ...     'symbol': 'AAPL',
        ...     'quantity': 100,
        ...     'avg_price': 150.0,
        ...     'current_price': 155.0,
        ...     'market_value': 15500.0,
        ...     'pnl': 500.0
        ... }]
        >>> portfolio = Portfolio(
        ...     name="Tech Portfolio",
        ...     total_value=15500.0,
        ...     holdings=holdings,
        ...     created_date=datetime(2025, 1, 1)
        ... )
    """
    name: str
    total_value: float
    holdings: list[dict[str, str | float | int]]
    created_date: datetime
    
    def __post_init__(self) -> None:
        """Validate portfolio data after initialization.
        
        Raises:
            ValueError: If total_value is negative
            ValueError: If holdings is empty when portfolio has value
        """
        if self.total_value < 0:
            raise ValueError("Portfolio total value cannot be negative")
        if self.total_value > 0 and not self.holdings:
            raise ValueError("Portfolio with positive value must have holdings")
    
    def get_holding_count(self) -> int:
        """Get number of unique holdings in portfolio.
        
        Returns:
            int: Number of unique symbols in holdings
        """
        return len(self.holdings)
    
    def get_holding(self, symbol: str) -> dict[str, str | float | int] | None:
        """Get specific holding by symbol.
        
        Args:
            symbol (str): The ticker symbol to search for
            
        Returns:
            Optional[Dict]: Holding information if found, None otherwise
        """
        for holding in self.holdings:
            if holding.get('symbol') == symbol:
                return holding
        return None
    
    def calculate_concentration(self) -> dict[str, float]:
        """Calculate portfolio concentration metrics.
        
        Returns:
            Dict[str, float]: Dictionary with 'max_weight', 'top_3_weight', 
                and 'diversification_ratio'
        """
        if not self.holdings:
            return {'max_weight': 0.0, 'top_3_weight': 0.0, 'diversification_ratio': 0.0}
        
        weights: list[float] = []
        for holding in self.holdings:
            mv = holding.get('market_value', 0)
            mv_val = float(mv) if isinstance(mv, (int, float)) else 0.0
            weight = mv_val / self.total_value if self.total_value > 0 else 0.0
            weights.append(weight)
        
        weights.sort(reverse=True)
        max_weight = max(weights) if weights else 0
        top_3_weight = sum(weights[:3]) if len(weights) >= 3 else sum(weights)
        
        return {
            'max_weight': max_weight,
            'top_3_weight': top_3_weight,
            'diversification_ratio': 1 - max_weight
        }


@dataclass
class InvestmentRecommendation:
    """Stores AI-generated investment recommendation with confidence and reasoning.
    
    This class encapsulates the results of investment analysis, providing both
    the recommendation action and supporting evidence. It serves as the primary
    interface between AI analysis and trading decision-making.
    
    Attributes:
        symbol (str): Ticker symbol for the recommendation
        action (Union[str, RecommendationAction]): Recommended action (buy, sell, hold)
        confidence (float): Confidence level (0.0 to 1.0)
        reasoning (str): Detailed explanation for the recommendation
        timestamp (datetime): When recommendation was generated
        target_price (Optional[float]): Recommended target price if applicable
        stop_loss (Optional[float]): Recommended stop loss if applicable
        risk_level (Optional[str]): Risk level assessment (low, medium, high)
        
    Raises:
        ValueError: If confidence is not between 0.0 and 1.0
        ValueError: If action is not a valid recommendation action
        
    Example:
        >>> rec = InvestmentRecommendation(
        ...     symbol='AAPL',
        ...     action='buy',
        ...     confidence=0.85,
        ...     reasoning='Strong technical indicators and positive earnings outlook',
        ...     timestamp=datetime(2025, 11, 6, 10, 30),
        ...     target_price=160.0,
        ...     stop_loss=145.0,
        ...     risk_level='medium'
        ... )
    """
    symbol: str
    action: str | RecommendationAction
    confidence: float
    reasoning: str
    timestamp: datetime
    target_price: float | None = None
    stop_loss: float | None = None
    risk_level: str | None = None
    
    def __post_init__(self) -> None:
        """Validate recommendation data after initialization.
        
        Raises:
            ValueError: If confidence is not between 0.0 and 1.0
            ValueError: If action is not a valid recommendation action
        """
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError("Confidence must be between 0.0 and 1.0")
        
        if isinstance(self.action, str):
            valid_actions = [action.value for action in RecommendationAction]
            if self.action not in valid_actions:
                raise ValueError(f"Invalid action: {self.action}. Must be one of {valid_actions}")
        elif not isinstance(self.action, RecommendationAction):
            raise TypeError("Action must be a string or RecommendationAction enum")
    
    def get_action_enum(self) -> RecommendationAction:
        """Get action as RecommendationAction enum.
        
        Returns:
            RecommendationAction: The action as an enum value
        """
        if isinstance(self.action, RecommendationAction):
            return self.action
        return RecommendationAction(self.action)
    
    def is_strong_recommendation(self) -> bool:
        """Check if this is a strong recommendation.
        
        Returns:
            bool: True if confidence > 0.75 and action is buy/sell (not hold)
        """
        action = self.get_action_enum()
        return self.confidence > 0.75 and action in [RecommendationAction.BUY, RecommendationAction.SELL]
    
    def get_summary(self) -> str:
        """Get a brief summary of the recommendation.
        
        Returns:
            str: Short summary string
        """
        action = self.get_action_enum().value.upper()
        confidence_pct = int(self.confidence * 100)
        return f"{action} {self.symbol} with {confidence_pct}% confidence"