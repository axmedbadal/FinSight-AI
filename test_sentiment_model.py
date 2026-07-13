"""
Test script for the sentiment_model.py module
"""

import os
import sys
import logging
from datetime import datetime, timedelta

# Add the project root to the Python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from finsight_ai.models.sentiment_model import (
    SentimentModel,
    SentimentResult,
    SentimentBatch,
    MarketContext,
    create_market_context
)

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def test_sentiment_model():
    """Test the sentiment model with various financial texts"""
    
    logger.info("Starting sentiment model test")
    
    try:
        # Initialize the model
        logger.info("Initializing sentiment model...")
        sentiment_model = SentimentModel(
            model_type='sst2',  # Use SST2 for faster testing
            device='cpu',  # Use CPU for testing
            batch_size=8
        )
        
        logger.info(f"Model loaded successfully: {sentiment_model.get_model_info()}")
        
        # Test data
        test_cases = [
            {
                'texts': [
                    "Apple reports record quarterly earnings, beating analyst expectations with strong iPhone sales",
                    "Tesla stock rallies 8% after delivering more vehicles than expected in Q4",
                    "Microsoft Azure cloud revenue grows 25% year-over-year, driving stock price higher",
                    "Amazon reports net loss due to heavy investments, shares decline 3%",
                    "Netflix subscriber growth slows, causing concerns about future growth prospects"
                ],
                'source_types': ['news', 'news', 'news', 'news', 'news'],
                'source_names': ['reuters', 'bloomberg', 'financial_times', 'market_watch', 'cnbc']
            },
            {
                'texts': [
                    "Bullish on AAPL, strong fundamentals and upcoming product launches",
                    "TSLA to the moon! Production numbers look amazing",
                    "AMZN might be a good dip buy here, long term outlook is still positive",
                    "NFLX is losing subscribers, time to short this stock",
                    "MSFT is overvalued, expecting a correction soon"
                ],
                'source_types': ['social_media'] * 5,
                'source_names': ['reddit_wallstreetbets', 'reddit_stocks', 'twitter_official', 'reddit_wallstreetbets', 'stock_twitter']
            }
        ]
        
        # Create market context
        market_context = create_market_context(
            market_trend='bullish',
            volatility=0.15,
            volume=50000000,
            market_phase='growth',
            sector_sentiment={'technology': 0.7, 'consumer_discretionary': 0.5}
        )
        
        logger.info("Testing single text analysis...")
        # Test single text analysis
        single_result = sentiment_model.analyze_single_text(
            "Apple's Q4 earnings exceeded expectations with strong iPhone sales and services growth",
            source_type='news',
            source_name='bloomberg',
            market_context=market_context
        )
        
        logger.info(f"Single text result - Sentiment: {single_result.sentiment}, Confidence: {single_result.confidence:.3f}")
        logger.info(f"Trading Signal: {single_result.trading_signal}, Weighted Score: {single_result.weighted_score:.3f}")
        
        # Test batch analysis
        logger.info("Testing batch analysis...")
        for i, test_case in enumerate(test_cases):
            logger.info(f"Processing test case {i+1}...")
            
            batch_results = sentiment_model.analyze_batch(
                texts=test_case['texts'],
                source_types=test_case['source_types'],
                source_names=test_case['source_names'],
                market_context=market_context,
                use_threading=True
            )
            
            logger.info(f"Batch {i+1} - Aggregated Sentiment: {batch_results.aggregated_sentiment:.3f}")
            logger.info(f"Batch {i+1} - Confidence: {batch_results.confidence:.3f}")
            logger.info(f"Batch {i+1} - Market Impact: {batch_results.market_impact}")
            logger.info(f"Batch {i+1} - Results Count: {len(batch_results.results)}")
            
            # Show individual results
            for j, result in enumerate(batch_results.results[:2]):  # Show first 2 results
                logger.info(f"  Result {j+1}: {result.text[:50]}...")
                logger.info(f"    Sentiment: {result.sentiment}, Confidence: {result.confidence:.3f}")
                logger.info(f"    Signal: {result.trading_signal}, Score: {result.weighted_score:.3f}")
            
            # Test temporal sentiment analysis
            temporal_analysis = sentiment_model.get_temporal_sentiment(
                batch_results.results,
                time_window=timedelta(hours=1)
            )
            
            logger.info(f"  Temporal Analysis: {temporal_analysis}")
            
            # Save results
            if i == 0:  # Save first batch results
                saved_file = sentiment_model.save_results(batch_results, include_raw_text=False)
                logger.info(f"Results saved to: {saved_file}")
        
        # Test composite scoring
        logger.info("Testing composite scoring...")
        sentiment_batches = [
            sentiment_model.analyze_batch(test_cases[0]['texts'][:2], use_threading=False),
            sentiment_model.analyze_batch(test_cases[1]['texts'][:2], use_threading=False)
        ]
        
        composite_score = sentiment_model.generate_composite_score(
            sentiment_batches,
            weights={'news': 0.6, 'social_media': 0.4}
        )
        
        logger.info(f"Composite Score Results:")
        logger.info(f"  Composite Score: {composite_score['composite_score']:.3f}")
        logger.info(f"  Overall Confidence: {composite_score['confidence']:.3f}")
        logger.info(f"  Signal Strength: {composite_score['signal_strength']:.3f}")
        logger.info(f"  Breakdown: {composite_score['breakdown']}")
        
        logger.info("All tests completed successfully!")
        
        # Display final model info
        logger.info(f"Final model info: {sentiment_model.get_model_info()}")
        
    except Exception as e:
        logger.error(f"Test failed with error: {str(e)}")
        raise

if __name__ == "__main__":
    test_sentiment_model()