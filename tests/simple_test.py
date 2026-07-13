"""
Simple test to verify the testing framework works
"""

import pytest
from tests.mocks.mock_data_generator import get_test_data_generator, MarketCondition

def test_mock_data_generator_basic():
    """Test basic mock data generation"""
    generator = get_test_data_generator(seed=42)
    
    # Generate simple price data
    price_data = generator.generate_price_data(
        symbol="BTCUSDT",
        days=10,
        market_condition=MarketCondition.SIDEWAYS
    )
    
    assert len(price_data) == 10
    assert price_data[0].symbol == "BTCUSDT"
    assert price_data[0].open > 0
    assert price_data[0].close > 0

def test_mock_data_generator_news():
    """Test news article generation"""
    generator = get_test_data_generator(seed=123)
    
    news = generator.generate_news_articles(count=5)
    
    assert len(news) == 5
    assert all(article.title for article in news)
    assert all(-1 <= article.sentiment_score <= 1 for article in news)

if __name__ == "__main__":
    test_mock_data_generator_basic()
    test_mock_data_generator_news()
    print("✅ Simple tests passed - Testing framework is working!")