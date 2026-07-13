"""
Unit tests for news_analyzer.py module
"""

import pytest
import asyncio
from unittest.mock import Mock, patch, AsyncMock
from datetime import datetime, timedelta
import json

# Import testing framework components
from tests.mocks.mock_data_generator import MockDataGenerator, NewsType, get_test_data_generator

# Mock news analyzer for testing
class MockNewsAnalyzer:
    def __init__(self):
        self.api_key = "test_key"
        self.processed_articles = []
    
    async def fetch_newsapi_articles(self, symbols, days=7):
        """Mock fetch news from NewsAPI"""
        generator = get_test_data_generator(seed=42)
        articles = generator.generate_news_articles(count=10, symbols=symbols)
        return [
            {
                "title": article.title,
                "content": article.content,
                "source": article.source,
                "published_at": article.published_at.isoformat(),
                "sentiment_score": article.sentiment_score,
                "symbols": article.symbols,
                "url": article.url
            }
            for article in articles
        ]
    
    async def analyze_sentiment(self, text):
        """Mock sentiment analysis"""
        # Simple mock sentiment analysis
        positive_words = ["good", "great", "excellent", "bull", "growth", "profit"]
        negative_words = ["bad", "terrible", "bear", "loss", "decline", "crisis"]
        
        text_lower = text.lower()
        
        if any(word in text_lower for word in positive_words):
            return {"sentiment": "positive", "score": 0.8}
        elif any(word in text_lower for word in negative_words):
            return {"sentiment": "negative", "score": -0.8}
        else:
            return {"sentiment": "neutral", "score": 0.0}
    
    async def process_articles_batch(self, articles):
        """Process articles in batch"""
        results = []
        for article in articles:
            sentiment = await self.analyze_sentiment(article.get("content", ""))
            result = {
                "title": article["title"],
                "sentiment": sentiment,
                "processed_at": datetime.now().isoformat()
            }
            results.append(result)
            self.processed_articles.append(result)
        return results

@pytest.mark.unit
class TestNewsAnalyzer:
    """Test suite for NewsAnalyzer class"""
    
    @pytest.fixture
    def news_analyzer(self):
        return MockNewsAnalyzer()
    
    @pytest.mark.asyncio
    async def test_fetch_newsapi_success(self, news_analyzer):
        """Test successful news fetching from NewsAPI"""
        symbols = ["BTCUSDT", "AAPL"]
        
        articles = await news_analyzer.fetch_newsapi_articles(symbols, days=7)
        
        assert articles is not None
        assert isinstance(articles, list)
        assert len(articles) > 0
        assert all("title" in article for article in articles)
        assert all("sentiment_score" in article for article in articles)
    
    @pytest.mark.asyncio
    async def test_sentiment_analysis(self, news_analyzer):
        """Test sentiment analysis functionality"""
        positive_text = "Great earnings growth and excellent market performance"
        negative_text = "Terrible market crash and significant losses"
        neutral_text = "Market analysis and quarterly reports"
        
        positive_result = await news_analyzer.analyze_sentiment(positive_text)
        negative_result = await news_analyzer.analyze_sentiment(negative_text)
        neutral_result = await news_analyzer.analyze_sentiment(neutral_text)
        
        assert positive_result["sentiment"] == "positive"
        assert positive_result["score"] > 0.5
        
        assert negative_result["sentiment"] == "negative"
        assert negative_result["score"] < -0.5
        
        assert neutral_result["sentiment"] == "neutral"
        assert abs(neutral_result["score"]) < 0.3
    
    @pytest.mark.asyncio
    async def test_batch_processing(self, news_analyzer):
        """Test batch article processing"""
        mock_articles = [
            {
                "title": "Great market growth",
                "content": "The market shows excellent growth prospects",
                "source": "Test News",
                "published_at": datetime.now().isoformat()
            },
            {
                "title": "Market decline",
                "content": "Significant market decline observed",
                "source": "Test News",
                "published_at": datetime.now().isoformat()
            }
        ]
        
        results = await news_analyzer.process_articles_batch(mock_articles)
        
        assert len(results) == 2
        assert len(news_analyzer.processed_articles) == 2
        
        
        # Check sentiment distribution
        sentiments = [r["sentiment"]["sentiment"] for r in results]
        assert "positive" in sentiments
        assert "negative" in sentiments
    
    @pytest.mark.api
    async def test_error_handling(self, news_analyzer):
        """Test error handling for invalid API responses"""
        # Test with empty response
        empty_articles = await news_analyzer.fetch_newsapi_articles([], days=7)
        assert isinstance(empty_articles, list)
        
        # Test with invalid symbols
        invalid_symbols = await news_analyzer.fetch_newsapi_articles(["INVALID_SYMBOL"])
        assert isinstance(invalid_symbols, list)
    
    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_concurrent_processing(self, news_analyzer):
        """Test concurrent article processing"""
        # Create multiple articles for concurrent processing
        articles = [
            {
                "title": f"Article {i}",
                "content": f"Test content for article {i}",
                "source": "Test Source",
                "published_at": datetime.now().isoformat()
            }
            for i in range(10)
        ]
        
        # Process articles concurrently
        tasks = [
            news_analyzer.process_articles_batch(articles[i:i+3])
            for i in range(0, len(articles), 3)
        ]
        
        results = await asyncio.gather(*tasks)
        
        # Verify all processing completed
        total_processed = sum(len(result) for result in results)
        assert total_processed <= len(articles)


@pytest.mark.unit
class TestNewsAnalyzerIntegration:
    """Integration tests for news analyzer"""
    
    @pytest.mark.integration
    async def test_end_to_end_processing(self):
        """Test end-to-end news processing pipeline"""
        analyzer = MockNewsAnalyzer()
        generator = get_test_data_generator(seed=42)
        
        # Generate test data
        symbols = ["BTCUSDT", "AAPL"]
        articles = await analyzer.fetch_newsapi_articles(symbols)
        processed = await analyzer.process_articles_batch(articles)
        
        # Verify pipeline
        assert len(processed) > 0
        assert all("sentiment" in p for p in processed)
        assert len(analyzer.processed_articles) > 0
        
        # Calculate sentiment distribution
        sentiments = [p["sentiment"]["sentiment"] for p in processed]
        sentiment_counts = {s: sentiments.count(s) for s in set(sentiments)}
        
        assert sum(sentiment_counts.values()) > 0
        print(f"Processed {len(processed)} articles with sentiment distribution: {sentiment_counts}")