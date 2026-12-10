"""
Mock Data Generator for FinSight AI Testing Framework

This module provides realistic mock data generators for testing all FinSight AI modules.
Generates synthetic but realistic financial data that mimics real market conditions.
"""

import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Any

import numpy as np
import pandas as pd


class MarketCondition(Enum):
    """Market condition types for realistic data generation"""
    BULL = "bull"
    BEAR = "bear"
    SIDEWAYS = "sideways"
    VOLATILE = "volatile"
    CRASH = "crash"
    RALLY = "rally"

class NewsType(Enum):
    """News article types"""
    POSITIVE = "positive"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"
    BREAKING = "breaking"
    EARNINGS = "earnings"
    REGULATORY = "regulatory"

@dataclass
class MockPriceData:
    """Mock price data structure"""
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: int
    symbol: str = "BTCUSDT"

@dataclass
class MockNewsArticle:
    """Mock news article structure"""
    title: str
    content: str
    source: str
    published_at: datetime
    sentiment_score: float
    article_type: NewsType
    symbols: list[str]
    url: str = "https://example.com/article"

@dataclass
class MockTradingSignal:
    """Mock trading signal structure"""
    symbol: str
    signal_type: str  # "BUY", "SELL", "HOLD"
    confidence: float
    price: float
    timestamp: datetime
    sources: list[str]
    metadata: dict[str, Any]

@dataclass
class MockPortfolio:
    """Mock portfolio structure"""
    portfolio_id: str
    total_value: float
    cash: float
    positions: dict[str, dict[str, Any]]
    performance_metrics: dict[str, float]
    risk_metrics: dict[str, float]

class MockDataGenerator:
    """Main mock data generator class"""
    
    def __init__(self, seed: int | None = None):
        """Initialize with optional seed for reproducible data"""
        if seed:
            random.seed(seed)
            np.random.seed(seed)
        
        self.symbols = ["BTCUSDT", "ETHUSDT", "ADAUSDT", "DOTUSDT", "LINKUSDT", 
                       "AAPL", "GOOGL", "MSFT", "TSLA", "NVDA", "AMZN", "META"]
        self.news_sources = ["Reuters", "Bloomberg", "CNBC", "Yahoo Finance", 
                           "MarketWatch", "FinViz", "Seeking Alpha"]
        self.sector_keywords = {
            "tech": ["AI", "cloud", "software", "tech", "digital", "data"],
            "crypto": ["bitcoin", "ethereum", "crypto", "blockchain", "defi"],
            "finance": ["bank", "loan", "interest", "credit", "investment"],
            "energy": ["oil", "gas", "renewable", "solar", "wind", "nuclear"],
            "healthcare": ["FDA", "drug", "trial", "medical", "biotech"]
        }
    
    def generate_price_data(self, 
                           symbol: str = "BTCUSDT",
                           days: int = 100,
                           interval: str = "1h",
                           market_condition: MarketCondition = MarketCondition.SIDEWAYS,
                           initial_price: float | None = None) -> list[MockPriceData]:
        """Generate realistic OHLCV price data"""
        
        if initial_price is None:
            initial_price = {
                "BTCUSDT": 45000.0,
                "ETHUSDT": 3000.0,
                "ADAUSDT": 1.5,
                "DOTUSDT": 25.0,
                "LINKUSDT": 15.0,
                "AAPL": 175.0,
                "GOOGL": 2750.0,
                "MSFT": 350.0,
                "TSLA": 250.0,
                "NVDA": 450.0,
                "AMZN": 3300.0,
                "META": 325.0
            }.get(symbol, 100.0)
        
        # Set volatility based on market condition
        volatility_map = {
            MarketCondition.BULL: 0.02,
            MarketCondition.BEAR: 0.025,
            MarketCondition.SIDEWAYS: 0.01,
            MarketCondition.VOLATILE: 0.05,
            MarketCondition.CRASH: 0.08,
            MarketCondition.RALLY: 0.06
        }
        
        volatility = volatility_map[market_condition]
        
        # Generate time series
        prices = []
        current_price = initial_price
        
        for i in range(days):
            # Create realistic price movement
            trend_factor = 0
            if market_condition == MarketCondition.BULL:
                trend_factor = 0.001
            elif market_condition == MarketCondition.BEAR:
                trend_factor = -0.001
            elif market_condition == MarketCondition.RALLY:
                trend_factor = 0.002
            elif market_condition == MarketCondition.CRASH:
                trend_factor = -0.003
            
            # Add random walk with trend
            change = np.random.normal(trend_factor, volatility)
            current_price *= (1 + change)
            
            # Generate OHLC from close price
            high = current_price * (1 + abs(np.random.normal(0, volatility * 0.5)))
            low = current_price * (1 - abs(np.random.normal(0, volatility * 0.5)))
            open_price = current_price * (1 + np.random.normal(0, volatility * 0.2))
            
            # Volume with some randomness
            base_volume = {
                "BTCUSDT": 1000000,
                "ETHUSDT": 800000,
                "ADAUSDT": 500000,
                "DOTUSDT": 200000,
                "LINKUSDT": 150000
            }.get(symbol, 100000)
            
            volume = int(base_volume * (1 + np.random.normal(0, 0.3)))
            
            timestamp = datetime.now() - timedelta(days=days-i, hours=i)
            
            prices.append(MockPriceData(
                timestamp=timestamp,
                open=open_price,
                high=high,
                low=low,
                close=current_price,
                volume=volume,
                symbol=symbol
            ))
        
        return prices
    
    def generate_news_articles(self, 
                              count: int = 50,
                              symbols: list[str] | None = None) -> list[MockNewsArticle]:
        """Generate realistic news articles"""
        if symbols is None:
            symbols = self.symbols
        
        if not symbols:
            return []

        articles = []
        
        # Template headlines by sentiment
        positive_headlines = [
            "Tech Giant Reports Strong Q3 Earnings, Beats Expectations",
            "Cryptocurrency Market Shows Recovery with Major Gains",
            "Federal Reserve Signals Potential Rate Cuts",
            "Innovation Breakthrough Drives Stock Price Higher",
            "Strong Consumer Spending Boosts Economic Outlook"
        ]
        
        negative_headlines = [
            "Market Volatility Increases as Economic Concerns Rise",
            "Regulatory Challenges Impact Technology Sector",
            "Supply Chain Issues Continue to Pressure Margins",
            "Geopolitical Tensions Affect Global Markets",
            "Inflation Concerns Drive Market Sell-off"
        ]
        
        neutral_headlines = [
            "Market Analysis: Key Trends to Watch This Week",
            "Analyst Reports: Industry Overview and Predictions",
            "Economic Data Release Scheduled for Tomorrow",
            "Company Updates: Quarterly Results Announcement",
            "Market Commentary: Expert Perspectives on Current Trends"
        ]
        
        # Generate articles
        for i in range(count):
            # Randomly assign sentiment and type
            sentiment_weights = [0.3, 0.4, 0.3]  # positive, neutral, negative
            sentiment = np.random.choice(
                [NewsType.POSITIVE, NewsType.NEUTRAL, NewsType.NEGATIVE],
                p=sentiment_weights
            )
            
            # Select appropriate headline template
            if sentiment == NewsType.POSITIVE:
                headline = random.choice(positive_headlines)
                content = self._generate_positive_content()
                sentiment_score = random.uniform(0.1, 0.9)
            elif sentiment == NewsType.NEGATIVE:
                headline = random.choice(negative_headlines)
                content = self._generate_negative_content()
                sentiment_score = random.uniform(-0.9, -0.1)
            else:
                headline = random.choice(neutral_headlines)
                content = self._generate_neutral_content()
                sentiment_score = random.uniform(-0.2, 0.2)
            
            # Assign to random symbol
            symbol = random.choice(symbols)
            
            # Generate realistic timestamp (last 30 days)
            days_ago = random.randint(0, 30)
            hours_ago = random.randint(0, 24)
            published_at = datetime.now() - timedelta(days=days_ago, hours=hours_ago)
            
            articles.append(MockNewsArticle(
                title=headline,
                content=content,
                source=random.choice(self.news_sources),
                published_at=published_at,
                sentiment_score=sentiment_score,
                article_type=sentiment,
                symbols=[symbol],
                url=f"https://example.com/article/{i}"
            ))
        
        return articles
    
    def generate_technical_indicators(self, 
                                    price_data: list[MockPriceData]) -> dict[str, np.ndarray]:
        """Generate technical indicators from price data"""
        df = pd.DataFrame([
            {
                'timestamp': p.timestamp,
                'open': p.open,
                'high': p.high,
                'low': p.low,
                'close': p.close,
                'volume': p.volume
            } for p in price_data
        ])
        
        indicators = {}
        
        # Moving Averages
        for period in [5, 10, 20, 50]:
            indicators[f'sma_{period}'] = df['close'].rolling(window=period).mean().values
        
        # RSI
        delta = df['close'].diff()
        gain = delta.where(delta > 0, 0)
        loss = -delta.where(delta < 0, 0)
        avg_gain = gain.rolling(window=14).mean()
        avg_loss = loss.rolling(window=14).mean()
        rs = avg_gain / avg_loss
        indicators['rsi'] = 100 - (100 / (1 + rs)).values
        
        # MACD
        exp1 = df['close'].ewm(span=12).mean()
        exp2 = df['close'].ewm(span=26).mean()
        indicators['macd'] = (exp1 - exp2).values
        # Calculate MACD signal line using pandas
        macd_series = pd.Series(indicators['macd'])
        indicators['macd_signal'] = macd_series.ewm(span=9).mean().values
        
        # Bollinger Bands
        sma20 = df['close'].rolling(window=20).mean()
        std20 = df['close'].rolling(window=20).std()
        indicators['bb_upper'] = (sma20 + 2 * std20).values
        indicators['bb_lower'] = (sma20 - 2 * std20).values
        
        # Volume indicators
        indicators['volume_sma'] = df['volume'].rolling(window=20).mean().values
        
        return indicators
    
    def generate_trading_signals(self, 
                               symbols: list[str] | None = None,
                               count: int = 20) -> list[MockTradingSignal]:
        """Generate trading signals"""
        if symbols is None:
            symbols = self.symbols[:3]  # Limited symbols for signals
        
        signals = []
        signal_types = ["BUY", "SELL", "HOLD"]
        
        for i in range(count):
            symbol = random.choice(symbols)
            signal_type = random.choice(signal_types)
            
            # Signal confidence based on signal type
            if signal_type == "HOLD":
                confidence = random.uniform(0.4, 0.7)
            else:
                confidence = random.uniform(0.6, 0.95)
            
            price = {
                "BTCUSDT": random.uniform(40000, 50000),
                "ETHUSDT": random.uniform(2500, 3500),
                "AAPL": random.uniform(160, 190),
                "GOOGL": random.uniform(2500, 3000),
                "MSFT": random.uniform(320, 380)
            }.get(symbol, random.uniform(50, 200))
            
            timestamp = datetime.now() - timedelta(hours=random.randint(0, 168))
            
            # Generate signal sources
            sources = []
            if confidence > 0.8:
                sources.extend(["technical_analysis", "sentiment_analysis", "ml_model"])
            elif confidence > 0.6:
                sources.extend(["technical_analysis", "sentiment_analysis"])
            else:
                sources.append("technical_analysis")
            
            metadata = {
                "indicators": random.choice([
                    ["rsi_oversold", "macd_bullish"],
                    ["rsi_overbought", "macd_bearish"],
                    ["bollinger_squeeze", "volume_breakout"]
                ]),
                "risk_level": random.choice(["low", "medium", "high"]),
                "timeframe": random.choice(["1h", "4h", "1d"])
            }
            
            signals.append(MockTradingSignal(
                symbol=symbol,
                signal_type=signal_type,
                confidence=confidence,
                price=price,
                timestamp=timestamp,
                sources=sources,
                metadata=metadata
            ))
        
        return signals
    
    def generate_portfolio(self, 
                          portfolio_id: str = "test_portfolio_001",
                          total_value: float = 100000.0) -> MockPortfolio:
        """Generate a mock portfolio with realistic positions"""
        
        # Generate realistic positions
        symbols_to_include = random.sample(self.symbols, k=5)
        positions = {}
        current_value = 0
        
        for symbol in symbols_to_include:
            # Random position sizing
            position_value = total_value * random.uniform(0.05, 0.25)
            current_value += position_value
            
            # Generate position details
            entry_price = {
                "BTCUSDT": random.uniform(40000, 50000),
                "ETHUSDT": random.uniform(2500, 3500),
                "AAPL": random.uniform(160, 190),
                "GOOGL": random.uniform(2500, 3000),
                "MSFT": random.uniform(320, 380)
            }.get(symbol, random.uniform(50, 200))
            
            quantity = position_value / entry_price
            current_price = entry_price * random.uniform(0.9, 1.1)  # Price variation
            pnl = (current_price - entry_price) * quantity
            
            positions[symbol] = {
                "symbol": symbol,
                "quantity": round(quantity, 4),
                "entry_price": round(entry_price, 2),
                "current_price": round(current_price, 2),
                "market_value": round(current_price * quantity, 2),
                "pnl": round(pnl, 2),
                "pnl_percent": round((pnl / (entry_price * quantity)) * 100, 2)
            }
        
        cash = total_value - current_value
        
        # Generate performance metrics
        performance_metrics = {
            "total_return": random.uniform(-0.15, 0.25),
            "daily_return": random.uniform(-0.05, 0.05),
            "sharpe_ratio": random.uniform(0.5, 2.0),
            "max_drawdown": random.uniform(-0.1, -0.3),
            "win_rate": random.uniform(0.4, 0.7),
            "profit_factor": random.uniform(1.1, 2.5)
        }
        
        # Generate risk metrics
        risk_metrics = {
            "var_95": random.uniform(0.02, 0.05),
            "cvar_95": random.uniform(0.03, 0.08),
            "beta": random.uniform(0.7, 1.3),
            "correlation": random.uniform(0.1, 0.8),
            "volatility": random.uniform(0.15, 0.35)
        }
        
        return MockPortfolio(
            portfolio_id=portfolio_id,
            total_value=round(cash + sum(p['market_value'] for p in positions.values()), 2),
            cash=round(cash, 2),
            positions=positions,
            performance_metrics=performance_metrics,
            risk_metrics=risk_metrics
        )
    
    def generate_trading_history(self, 
                               portfolio_id: str = "test_portfolio_001",
                               trades: int = 100) -> list[dict[str, Any]]:
        """Generate historical trading data"""
        trades_history = []
        
        for i in range(trades):
            symbol = random.choice(self.symbols)
            trade_type = random.choice(["BUY", "SELL"])
            
            entry_price = {
                "BTCUSDT": random.uniform(40000, 50000),
                "ETHUSDT": random.uniform(2500, 3500),
                "AAPL": random.uniform(160, 190),
                "GOOGL": random.uniform(2500, 3000),
                "MSFT": random.uniform(320, 380)
            }.get(symbol, random.uniform(50, 200))
            
            quantity = random.uniform(0.1, 10.0)
            entry_time = datetime.now() - timedelta(days=random.randint(1, 365))
            
            # Simulate trade outcome
            if trade_type == "SELL":
                # Close existing position
                pnl = random.uniform(-500, 1000)
                exit_time = entry_time + timedelta(hours=random.randint(1, 168))
            else:
                # Open new position (no PnL yet)
                pnl = 0
                exit_time = None
            
            trade_record = {
                "trade_id": f"trade_{i+1:04d}",
                "portfolio_id": portfolio_id,
                "symbol": symbol,
                "trade_type": trade_type,
                "quantity": round(quantity, 4),
                "entry_price": round(entry_price, 2),
                "exit_price": round(entry_price * random.uniform(0.95, 1.05), 2) if exit_time else None,
                "entry_time": entry_time,
                "exit_time": exit_time,
                "pnl": round(pnl, 2),
                "commission": round(random.uniform(1, 10), 2),
                "status": "closed" if exit_time else "open"
            }
            
            trades_history.append(trade_record)
        
        return trades_history
    
    def _generate_positive_content(self) -> str:
        """Generate positive news content"""
        templates = [
            ("The company reported strong quarterly results with revenue growth exceeding analyst expectations. "
            "Management expressed confidence in continued growth and announced new product initiatives."),
            ("Market sentiment remains positive as investors react favorably to recent developments. "
            "Industry analysts have raised their price targets based on strong fundamentals."),
            ("The latest earnings call highlighted significant progress in key strategic initiatives. "
            "The management team outlined an ambitious growth plan for the coming quarters.")
        ]
        return random.choice(templates)
    
    def _generate_negative_content(self) -> str:
        """Generate negative news content"""
        templates = [
            ("The company faced challenges this quarter with revenue falling short of expectations. "
            "Management cited increased competition and margin pressures as key concerns."),
            ("Market volatility has impacted investor confidence, with many analysts revising their outlook. "
            "Regulatory uncertainty continues to weigh on the sector's performance."),
            ("The latest earnings report showed declining profit margins and rising costs. "
            "Management announced cost-cutting measures to address the challenging environment.")
        ]
        return random.choice(templates)
    
    def _generate_neutral_content(self) -> str:
        """Generate neutral news content"""
        templates = [
            ("The company held its quarterly earnings call today, discussing results and future outlook. "
            "Analysts are waiting for additional information to update their assessments."),
            ("Market participants are closely monitoring developments in the industry. "
            "The latest economic data provides mixed signals for future performance."),
            ("The company announced routine business updates and strategic planning initiatives. "
            "Industry experts continue to monitor key metrics and market conditions.")
        ]
        return random.choice(templates)

def get_test_data_generator(seed: int | None = None) -> MockDataGenerator:
    """Get a configured mock data generator for testing"""
    return MockDataGenerator(seed=seed)