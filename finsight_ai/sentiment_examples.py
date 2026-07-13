"""
Sentiment Model Usage Examples

This file demonstrates how to use the sentiment_model.py for various financial sentiment analysis tasks.
"""

import logging
from datetime import datetime, timedelta

# Import the sentiment model
from models.sentiment_model import (
    SentimentModel,
    SentimentResult,
    SentimentBatch,
    MarketContext,
    create_market_context,
    load_sentiment_results
)

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


def example_basic_sentiment_analysis():
    """Example: Basic sentiment analysis of financial news"""
    
    logger.info("=== Basic Sentiment Analysis Example ===")
    
    # Initialize the model (using SST2 for general sentiment)
    sentiment_model = SentimentModel(
        model_type='sst2',
        device='cpu',  # Use 'cuda' if GPU available
        batch_size=16
    )
    
    # Sample financial news texts
    news_texts = [
        "Apple reports record quarterly earnings, beating analyst expectations",
        "Tesla stock plunges 10% amid production concerns and CEO controversies",
        "Microsoft announces new AI partnership, shares surge 5% in after-hours trading",
        "Federal Reserve hints at potential interest rate cuts next quarter",
        "Bitcoin reaches new all-time high following institutional adoption news"
    ]
    
    # Analyze sentiment
    results = sentiment_model.analyze_batch(
        texts=news_texts,
        source_types=['news'] * len(news_texts),
        source_names=['bloomberg', 'reuters', 'financial_times', 'cnbc', 'market_watch']
    )
    
    # Display results
    logger.info(f"Aggregated Sentiment: {results.aggregated_sentiment:.3f}")
    logger.info(f"Overall Confidence: {results.confidence:.3f}")
    logger.info(f"Market Impact: {results.market_impact}")
    
    for i, result in enumerate(results.results):
        logger.info(f"News {i+1}: {result.text[:50]}...")
        logger.info(f"  → Sentiment: {result.sentiment} (Confidence: {result.confidence:.3f})")
        logger.info(f"  → Trading Signal: {result.trading_signal}")
        logger.info(f"  → Weighted Score: {result.weighted_score:.3f}")
    
    # Save results
    saved_file = sentiment_model.save_results(results, include_raw_text=False)
    logger.info(f"Results saved to: {saved_file}")


def example_financial_specific_sentiment():
    """Example: Using FinBERT for financial-specific sentiment analysis"""
    
    logger.info("\\n=== Financial-Specific Sentiment Analysis (FinBERT) ===")
    
    # Initialize with FinBERT for financial context
    financial_model = SentimentModel(
        model_type='finbert',
        device='cpu',
        batch_size=8
    )
    
    # Sample financial reports and earnings commentary
    financial_texts = [
        "The company reported strong revenue growth of 25% YoY driven by increased demand in our core markets.",
        "Management expressed concern about macroeconomic headwinds and supply chain disruptions.",
        "Earnings per share exceeded analyst consensus by $0.15, marking the third consecutive quarter of beat.",
        "The board approved a dividend increase of 10%, reflecting confidence in future cash flows.",
        "Significant one-time charges impacted profitability, though underlying business remains solid."
    ]
    
    # Create market context
    market_context = create_market_context(
        market_trend='bullish',
        volatility=0.15,
        volume=50000000,
        market_phase='growth',
        sector_sentiment={'technology': 0.7, 'healthcare': 0.5}
    )
    
    # Analyze financial texts
    financial_results = financial_model.analyze_batch(
        texts=financial_texts,
        source_types=['financial_report'] * len(financial_texts),
        source_names=['10q', 'earnings_call', 'analyst_report', '10k', '8k'],
        market_context=market_context
    )
    
    logger.info(f"Financial Sentiment Score: {financial_results.aggregated_sentiment:.3f}")
    logger.info(f"Confidence Level: {financial_results.confidence:.3f}")
    logger.info(f"Market Impact Assessment: {financial_results.market_impact}")
    
    # Analyze temporal trends
    temporal_analysis = financial_model.get_temporal_sentiment(
        financial_results.results,
        time_window=timedelta(hours=24)
    )
    logger.info(f"24h Temporal Analysis: {temporal_analysis}")


def example_social_media_sentiment():
    """Example: Analyzing social media sentiment for trading signals"""
    
    logger.info("\\n=== Social Media Sentiment Analysis ===")
    
    # Initialize model
    social_model = SentimentModel(model_type='sst2', device='cpu')
    
    # Sample social media posts
    social_posts = [
        "Bullish on $AAPL! Strong earnings and new product pipeline 🚀",
        "TSLA to the moon! Model Y production numbers are incredible 🚗",
        "AMZN is a buy the dip opportunity, long term AWS growth story intact",
        "NFLX subscriber loss is concerning, might be time to reduce position",
        "MSFT Azure growth is slowing, expecting a market correction"
    ]
    
    # Analyze social media sentiment
    social_results = social_model.analyze_batch(
        texts=social_posts,
        source_types=['social_media'] * len(social_posts),
        source_names=['reddit_wallstreetbets', 'twitter_official', 'stock_twitter', 'reddit_stocks', 'reddit_wallstreetbets']
    )
    
    logger.info(f"Social Media Sentiment: {social_results.aggregated_sentiment:.3f}")
    
    # Show trading signals from social sentiment
    for result in social_results.results:
        logger.info(f"Post: {result.text[:40]}...")
        logger.info(f"  Signal: {result.trading_signal}, Confidence: {result.confidence:.3f}")


def example_composite_sentiment():
    """Example: Creating composite sentiment scores from multiple sources"""
    
    logger.info("\\n=== Composite Sentiment Analysis ===")
    
    # Initialize model
    model = SentimentModel(model_type='sst2', device='cpu')
    
    # Create market context
    market_context = create_market_context(
        market_trend='bullish',
        volatility=0.2,
        volume=100000000
    )
    
    # Sample data from different sources
    news_data = [
        {
            'title': 'Tech Stocks Rally on Strong Earnings',
            'content': 'Major technology companies reported better than expected quarterly results, driving sector-wide gains.',
            'source': 'bloomberg'
        },
        {
            'title': 'Federal Reserve Maintains Interest Rates',
            'content': 'The Fed kept interest rates unchanged, citing stable inflation and strong employment figures.',
            'source': 'reuters'
        }
    ]
    
    social_data = [
        {'content': '$QQQ bull run continues! Tech sector momentum unstoppable', 'platform': 'reddit_wallstreetbets'},
        {'content': 'Market sentiment remains bullish into year-end', 'platform': 'twitter_official'}
    ]
    
    # Analyze different sources
    news_results = model.analyze_news_data(news_data, market_context)
    social_results = model.analyze_social_media(social_data, market_context)
    
    # Combine results for composite score
    sentiment_batches = [news_results, social_results]
    
    # Custom weights for different sources
    custom_weights = {
        'news': 0.7,        # Higher weight for traditional news
        'social_media': 0.3  # Lower weight for social media due to noise
    }
    
    composite_score = model.generate_composite_score(
        sentiment_batches,
        weights=custom_weights
    )
    
    logger.info("=== COMPOSITE SENTIMENT ANALYSIS ===")
    logger.info(f"Overall Composite Score: {composite_score['composite_score']:.3f}")
    logger.info(f"Overall Confidence: {composite_score['confidence']:.3f}")
    logger.info(f"Signal Strength: {composite_score['signal_strength']:.3f}")
    logger.info("\\nSource Breakdown:")
    
    for source, data in composite_score['breakdown'].items():
        logger.info(f"  {source}:")
        logger.info(f"    Score: {data['score']:.3f}")
        logger.info(f"    Confidence: {data['confidence']:.3f}")
        logger.info(f"    Weight: {data['weight']:.1%}")
        logger.info(f"    Contribution: {data['contribution']:.3f}")


def example_model_management():
    """Example: Model management and caching"""
    
    logger.info("\\n=== Model Management Example ===")
    
    # Initialize model
    model = SentimentModel(
        model_type='sst2',
        device='cpu',
        cache_dir='./models/cache/'
    )
    
    # Get model information
    model_info = model.get_model_info()
    logger.info("Model Information:")
    for key, value in model_info.items():
        logger.info(f"  {key}: {value}")
    
    # Test with different models (switch between them)
    test_text = "The company's financial performance exceeded expectations this quarter."
    
    for model_type in ['sst2', 'finbert']:
        logger.info(f"\\nTesting with {model_type} model:")
        
        # Switch model (this would require reinitialization in practice)
        temp_model = SentimentModel(model_type=model_type, device='cpu')
        result = temp_model.analyze_single_text(test_text)
        
        logger.info(f"  Sentiment: {result.sentiment}")
        logger.info(f"  Confidence: {result.confidence:.3f}")
        logger.info(f"  Score: {result.score:.3f}")


def example_load_previous_results():
    """Example: Loading and analyzing previous sentiment results"""
    
    logger.info("\\n=== Loading Previous Results Example ===")
    
    # Load the results from the file saved earlier
    try:
        # Load results (adjust path as needed)
        results_data = load_sentiment_results('./data/processed/sentiment_scores_20251106_054431.json')
        
        logger.info("Loaded sentiment analysis results:")
        logger.info(f"  Timestamp: {results_data['timestamp']}")
        logger.info(f"  Aggregated Sentiment: {results_data['aggregated_sentiment']:.3f}")
        logger.info(f"  Confidence: {results_data['confidence']:.3f}")
        logger.info(f"  Market Impact: {results_data['market_impact']}")
        logger.info(f"  Results Count: {results_data['results_count']}")
        
        # Analyze patterns in loaded results
        sentiments = [r['sentiment'] for r in results_data['results']]
        confidences = [r['confidence'] for r in results_data['results']]
        
        positive_count = sentiments.count('POSITIVE')
        negative_count = sentiments.count('NEGATIVE')
        neutral_count = sentiments.count('NEUTRAL')
        
        logger.info("\\nSentiment Distribution:")
        logger.info(f"  Positive: {positive_count}/{results_data['results_count']}")
        logger.info(f"  Negative: {negative_count}/{results_data['results_count']}")
        logger.info(f"  Neutral: {neutral_count}/{results_data['results_count']}")
        logger.info(f"  Average Confidence: {sum(confidences)/len(confidences):.3f}")
        
    except FileNotFoundError:
        logger.info("No previous results file found to load.")


if __name__ == "__main__":
    """Run all sentiment analysis examples"""
    
    logger.info("Starting Financial Sentiment Analysis Examples")
    logger.info("=" * 60)
    
    try:
        # Run all examples
        example_basic_sentiment_analysis()
        example_financial_specific_sentiment()
        example_social_media_sentiment()
        example_composite_sentiment()
        example_model_management()
        example_load_previous_results()
        
        logger.info("\\n" + "=" * 60)
        logger.info("All sentiment analysis examples completed successfully!")
        
    except Exception as e:
        logger.error(f"Error running examples: {str(e)}")
        raise