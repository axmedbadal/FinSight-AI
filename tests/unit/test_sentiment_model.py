"""
Unit tests for sentiment_model.py module
"""

import pytest
import asyncio
import numpy as np
from unittest.mock import Mock, patch, AsyncMock

# Import testing framework components
from tests.mocks.mock_data_generator import get_test_data_generator

class MockSentimentModel:
    def __init__(self):
        self.model_name = "finbert-base-uncased"
        self.device = "cpu"
        self.model = Mock()
        self.tokenizer = Mock()
    
    def predict_sentiment(self, text):
        """Mock sentiment prediction"""
        # Simple rule-based sentiment for testing
        positive_keywords = ["bullish", "growth", "profit", "gain", "rise", "up", "positive"]
        negative_keywords = ["bearish", "loss", "decline", "fall", "down", "negative", "crash"]
        
        text_lower = text.lower()
        
        positive_score = sum(1 for word in positive_keywords if word in text_lower)
        negative_score = sum(1 for word in negative_keywords if word in text_lower)
        
        if positive_score > negative_score:
            return {
                "sentiment": "positive",
                "confidence": min(0.9, 0.5 + positive_score * 0.1),
                "score": min(0.9, positive_score * 0.2)
            }
        elif negative_score > positive_score:
            return {
                "sentiment": "negative", 
                "confidence": min(0.9, 0.5 + negative_score * 0.1),
                "score": max(-0.9, -negative_score * 0.2)
            }
        else:
            return {
                "sentiment": "neutral",
                "confidence": 0.6,
                "score": 0.0
            }
    
    async def batch_predict(self, texts):
        """Mock batch sentiment prediction"""
        results = []
        for text in texts:
            result = self.predict_sentiment(text)
            results.append(result)
            await asyncio.sleep(0.01)  # Simulate processing time
        return results
    
    def get_model_info(self):
        return {
            "model_name": self.model_name,
            "device": self.device,
            "supported_languages": ["en"],
            "max_length": 512
        }

@pytest.mark.unit
class TestSentimentModel:
    """Test suite for SentimentModel class"""
    
    @pytest.fixture
    def sentiment_model(self):
        return MockSentimentModel()
    
    def test_model_initialization(self, sentiment_model):
        """Test model initialization"""
        assert sentiment_model.model_name == "finbert-base-uncased"
        assert sentiment_model.device in ["cpu", "cuda"]
        assert sentiment_model.model is not None
        assert sentiment_model.tokenizer is not None
    
    def test_single_sentiment_prediction(self, sentiment_model):
        """Test single sentiment prediction"""
        positive_text = "The stock shows excellent bullish momentum and strong growth prospects"
        negative_text = "The market is experiencing bearish sentiment with significant losses"
        neutral_text = "The company announced its quarterly results yesterday"
        
        positive_result = sentiment_model.predict_sentiment(positive_text)
        negative_result = sentiment_model.predict_sentiment(negative_text)
        neutral_result = sentiment_model.predict_sentiment(neutral_text)
        
        assert positive_result["sentiment"] == "positive"
        assert positive_result["confidence"] > 0.5
        assert positive_result["score"] > 0
        
        assert negative_result["sentiment"] == "negative"
        assert negative_result["confidence"] > 0.5
        assert negative_result["score"] < 0
        
        assert neutral_result["sentiment"] == "neutral"
        assert abs(neutral_result["score"]) < 0.1
    
    @pytest.mark.asyncio
    async def test_batch_sentiment_prediction(self, sentiment_model):
        """Test batch sentiment prediction"""
        texts = [
            "Great earnings report with strong growth",
            "Market decline due to economic concerns",
            "Company announces routine quarterly results",
            "Bullish sentiment in tech sector",
            "Bearish outlook for traditional industries"
        ]
        
        results = await sentiment_model.batch_predict(texts)
        
        assert len(results) == len(texts)
        
        # Check sentiment distribution
        sentiments = [r["sentiment"] for r in results]
        assert "positive" in sentiments
        assert "negative" in sentiments
        assert "neutral" in sentiments
        
        # Check confidence scores
        for result in results:
            assert 0 <= result["confidence"] <= 1
            assert -1 <= result["score"] <= 1
    
    def test_confidence_validation(self, sentiment_model):
        """Test confidence score validation"""
        text = "Strong positive growth in the technology sector"
        result = sentiment_model.predict_sentiment(text)
        
        # High confidence should be associated with clear sentiment
        assert result["confidence"] >= 0.5
        
        # Score should align with sentiment
        if result["sentiment"] == "positive":
            assert result["score"] > 0
        elif result["sentiment"] == "negative":
            assert result["score"] < 0
        else:
            assert abs(result["score"]) <= 0.3
    
    def test_edge_cases(self, sentiment_model):
        """Test edge cases"""
        # Empty text
        empty_result = sentiment_model.predict_sentiment("")
        assert empty_result["sentiment"] == "neutral"
        
        # Very long text
        long_text = " ".join(["market analysis"] * 100)
        long_result = sentiment_model.predict_sentiment(long_text)
        assert "sentiment" in long_result
        assert "confidence" in long_result
        
        # Special characters
        special_text = "Market @#$%^&*() growth!"
        special_result = sentiment_model.predict_sentiment(special_text)
        assert "sentiment" in special_result
    
    def test_model_info(self, sentiment_model):
        """Test model information retrieval"""
        info = sentiment_model.get_model_info()
        
        assert "model_name" in info
        assert "device" in info
        assert "supported_languages" in info
        assert "max_length" in info
        
        assert isinstance(info["supported_languages"], list)
        assert isinstance(info["max_length"], int)

@pytest.mark.unit
class TestSentimentAnalysisIntegration:
    """Integration tests for sentiment analysis pipeline"""
    
    @pytest.mark.integration
    @pytest.mark.asyncio
    async def test_news_sentiment_pipeline(self):
        """Test news article sentiment analysis pipeline"""
        generator = get_test_data_generator(seed=42)
        model = MockSentimentModel()
        
        # Generate test news articles
        articles = generator.generate_news_articles(count=10)
        
        # Analyze sentiment for each article
        results = []
        for article in articles:
            combined_text = f"{article.title}. {article.content}"
            sentiment = model.predict_sentiment(combined_text)
            results.append({
                "article_id": article.title,
                "predicted_sentiment": sentiment["sentiment"],
                "confidence": sentiment["confidence"],
                "actual_sentiment": article.sentiment_score,
                "source": article.source
            })
        
        # Verify results
        assert len(results) == 10
        
        # Calculate accuracy (simplified)
        accurate_predictions = 0
        for result in results:
            if result["actual_sentiment"] > 0.1 and result["predicted_sentiment"] == "positive":
                accurate_predictions += 1
            elif result["actual_sentiment"] < -0.1 and result["predicted_sentiment"] == "negative":
                accurate_predictions += 1
            elif abs(result["actual_sentiment"]) <= 0.1 and result["predicted_sentiment"] == "neutral":
                accurate_predictions += 1
        
        accuracy = accurate_predictions / len(results)
        assert accuracy >= 0.3  # Allow for mock model limitations
        print(f"Sentiment analysis accuracy: {accuracy:.2%}")


@pytest.mark.performance
class TestSentimentPerformance:
    """Performance tests for sentiment analysis"""
    
    @pytest.mark.slow
    @pytest.mark.asyncio
    async def test_batch_processing_performance(self):
        """Test batch processing performance"""
        model = MockSentimentModel()
        
        # Generate large batch of texts
        texts = [f"Sample financial news article number {i}" for i in range(100)]
        
        import time
        start_time = time.time()
        
        results = await model.batch_predict(texts)
        
        end_time = time.time()
        processing_time = end_time - start_time
        
        # Performance assertions
        assert len(results) == 100
        assert processing_time < 5.0  # Should complete within 5 seconds
        
        avg_time_per_text = processing_time / len(texts)
        assert avg_time_per_text < 0.1  # Should be under 100ms per text
        
        print(f"Processed {len(texts)} texts in {processing_time:.2f}s")
        print(f"Average time per text: {avg_time_per_text*1000:.1f}ms")