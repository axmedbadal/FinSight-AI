# Financial Sentiment Analysis Model

A comprehensive sentiment analysis system for financial data using state-of-the-art transformer models. This module provides advanced sentiment analysis capabilities specifically designed for financial markets, news, social media, and market commentary.

## Features

### 🚀 **Core Capabilities**
- **HuggingFace Transformers Integration**: Uses distilbert-base-uncased-finetuned-sst-2-english and financial-specific models like ProsusAI/finbert
- **Batch Processing**: Efficient analysis of multiple texts with configurable batch sizes
- **GPU Acceleration**: Automatic GPU detection and utilization when available
- **Model Caching**: Intelligent model caching to avoid reloading and improve performance

### 📊 **Financial-Specific Analysis**
- **Source-Weighted Scoring**: Reliability weighting based on source type and reputation
- **Trading Signal Generation**: Automatic conversion of sentiment scores to actionable trading signals (bullish/bearish/neutral)
- **Market Context Integration**: Considers current market conditions in sentiment interpretation
- **Temporal Analysis**: Tracks sentiment trends over time

### 🎯 **Data Source Support**
- **Financial News**: Analysis of headlines and articles from major financial outlets
- **Social Media**: Reddit, Twitter, and other social platform sentiment analysis
- **Financial Reports**: SEC filings, earnings calls, analyst reports
- **Market Commentary**: Expert opinions and market analysis

### ⚡ **Performance Optimization**
- **Multi-threading**: Concurrent processing for better performance
- **Memory Management**: Efficient memory usage with configurable limits
- **Error Handling**: Comprehensive error handling and fallback mechanisms
- **Configurable Parameters**: Customizable batch sizes, max sequence lengths, and caching

## Installation

### Prerequisites
```bash
pip install torch>=2.0.0 transformers>=4.30.0 datasets>=2.0.0 accelerate>=0.20.0
```

### Optional Dependencies
```bash
pip install nltk spacy  # For advanced text preprocessing
```

## Quick Start

### Basic Usage

```python
from models.sentiment_model import SentimentModel, create_market_context

# Initialize the model
sentiment_model = SentimentModel(
    model_type='sst2',  # or 'finbert' for financial-specific analysis
    device='auto'       # Automatically detect GPU/CPU
)

# Analyze a single text
result = sentiment_model.analyze_single_text(
    "Apple reports record quarterly earnings, beating analyst expectations",
    source_type='news',
    source_name='bloomberg'
)

print(f"Sentiment: {result.sentiment}")
print(f"Confidence: {result.confidence:.3f}")
print(f"Trading Signal: {result.trading_signal}")
```

### Batch Analysis

```python
# Analyze multiple texts
texts = [
    "Tesla stock rallies 8% on strong delivery numbers",
    "Microsoft cloud revenue grows 25% year-over-year",
    "Amazon reports loss due to heavy investments"
]

source_types = ['news', 'news', 'news']
source_names = ['reuters', 'bloomberg', 'market_watch']

# Perform batch analysis
results = sentiment_model.analyze_batch(
    texts=texts,
    source_types=source_types,
    source_names=source_names
)

print(f"Aggregated Sentiment: {results.aggregated_sentiment:.3f}")
print(f"Market Impact: {results.market_impact}")
```

### Financial-Specific Analysis with FinBERT

```python
# Use FinBERT for financial context
financial_model = SentimentModel(model_type='finbert')

# Create market context for better interpretation
market_context = create_market_context(
    market_trend='bullish',
    volatility=0.15,
    volume=50000000,
    market_phase='growth'
)

# Analyze financial texts
financial_texts = [
    "The company reported strong revenue growth driven by increased demand",
    "Management expressed concern about macroeconomic headwinds",
    "Earnings per share exceeded analyst consensus"
]

financial_results = financial_model.analyze_batch(
    texts=financial_texts,
    source_types=['financial_report'] * len(financial_texts),
    source_names=['10q', 'earnings_call', 'analyst_report'],
    market_context=market_context
)
```

### Composite Sentiment Scoring

```python
# Analyze different sources
news_results = sentiment_model.analyze_news_data(news_data)
social_results = sentiment_model.analyze_social_media(social_data)
report_results = sentiment_model.analyze_financial_reports(report_data)

# Combine with custom weights
composite_score = sentiment_model.generate_composite_score(
    [news_results, social_results, report_results],
    weights={'news': 0.4, 'social_media': 0.1, 'financial_report': 0.5}
)

print(f"Composite Score: {composite_score['composite_score']:.3f}")
print(f"Signal Strength: {composite_score['signal_strength']:.3f}")
```

## API Reference

### Classes

#### `SentimentModel`
Main sentiment analysis class with the following key methods:

**`__init__(model_type, device, batch_size, max_length, cache_dir, output_dir)`**
- `model_type`: Model to use ('sst2', 'finbert', 'financial_bert')
- `device`: Device for inference ('cuda', 'cpu', None for auto-detect)
- `batch_size`: Batch processing size (default: 32)
- `max_length`: Maximum text length for tokenization (default: 512)
- `cache_dir`: Model cache directory
- `output_dir`: Results output directory

**`analyze_single_text(text, source_type, source_name, market_context)`**
- Analyze sentiment of a single text
- Returns: `SentimentResult` object

**`analyze_batch(texts, source_types, source_names, market_context, use_threading)`**
- Analyze sentiment of multiple texts
- Returns: `SentimentBatch` object

**`analyze_news_data(news_data, market_context)`**
- Analyze financial news data
- Returns: `SentimentBatch` object

**`analyze_social_media(social_data, market_context)`**
- Analyze social media data
- Returns: `SentimentBatch` object

#### `SentimentResult`
Data class containing individual sentiment analysis results:
- `text`: Original text analyzed
- `sentiment`: Sentiment label ('POSITIVE', 'NEGATIVE', 'NEUTRAL')
- `confidence`: Model confidence score (0-1)
- `score`: Raw sentiment score (-1 to 1)
- `source_type`: Type of source (news, social_media, etc.)
- `timestamp`: Analysis timestamp
- `source_reliability`: Source reliability score (0-1)
- `weighted_score`: Weighted sentiment score
- `trading_signal`: Trading signal (bullish, bearish, neutral)

#### `SentimentBatch`
Data class for batch analysis results:
- `results`: List of `SentimentResult` objects
- `aggregated_sentiment`: Combined sentiment score
- `confidence`: Overall confidence level
- `market_impact`: Impact assessment (high, medium, low)
- `timestamp`: Analysis timestamp

#### `MarketContext`
Data class for market context information:
- `market_trend`: Overall market trend (bullish, bearish, sideways)
- `volatility`: Market volatility level
- `volume`: Trading volume
- `market_phase`: Current market phase (recovery, growth, decline, consolidation)
- `sector_sentiment`: Sector-specific sentiment scores

### Utility Functions

#### `create_market_context(market_trend, volatility, volume, market_phase, sector_sentiment)`
Create a MarketContext object with default or custom parameters.

#### `load_sentiment_results(filepath)`
Load previously saved sentiment analysis results from JSON file.

## Model Configuration

### Supported Models

1. **SST2 (distilbert-base-uncased-finetuned-sst-2-english)**
   - General sentiment analysis model
   - Fast and reliable for general text
   - Good baseline performance

2. **FinBERT (ProsusAI/finbert)**
   - Financial-specific sentiment model
   - Specialized for financial text
   - Better performance on financial content

3. **Financial BERT (nlptown/bert-base-multilingual-uncased-sentiment)**
   - Multilingual financial sentiment model
   - Supports multiple languages
   - Good for international markets

### Source Reliability Weights

The model uses predefined reliability scores for different sources:

**News Sources:**
- Reuters: 0.9
- Bloomberg: 0.9
- Financial Times: 0.85
- CNBC: 0.8
- Yahoo Finance: 0.75
- Market Watch: 0.75
- General: 0.6

**Social Media:**
- Reddit WallStreetBets: 0.4
- Reddit Stocks: 0.6
- Twitter Official: 0.7
- Stock Twitter: 0.5
- General: 0.3

**Financial Reports:**
- 10-K: 0.95
- 10-Q: 0.9
- 8-K: 0.85
- Earnings Call: 0.8
- Analyst Report: 0.75
- General: 0.7

## Output Format

Results are saved to `data/processed/sentiment_scores_YYYYMMDD_HHMMSS.json` with the following structure:

```json
{
  "timestamp": "2025-11-06T05:44:31.524658",
  "aggregated_sentiment": -0.234,
  "confidence": 0.943,
  "market_impact": "low",
  "results_count": 5,
  "results": [
    {
      "text": "Amazon reports net loss due to heavy investments...",
      "sentiment": "NEGATIVE",
      "confidence": 0.999,
      "score": -0.998,
      "source_type": "news",
      "timestamp": "2025-11-06T05:44:31.022628",
      "source_reliability": 0.75,
      "weighted_score": -0.748,
      "trading_signal": "bearish"
    }
  ],
  "model_info": {
    "model_type": "sst2",
    "device": "cpu",
    "batch_size": 8
  }
}
```

## Performance Considerations

### Memory Management
- Models are cached to avoid reloading
- Batch processing reduces memory overhead
- Configurable cache size and cleanup

### GPU Acceleration
- Automatically detects and uses GPU when available
- Falls back to CPU if GPU unavailable
- Optimal batch sizes for different hardware

### Error Handling
- Graceful handling of model loading failures
- Fallback to neutral sentiment on inference errors
- Comprehensive logging for debugging

## Examples

Run the examples to see the sentiment model in action:

```bash
python finsight_ai/sentiment_examples.py
```

This will demonstrate:
- Basic sentiment analysis
- Financial-specific sentiment analysis with FinBERT
- Social media sentiment analysis
- Composite sentiment scoring
- Model management and caching
- Loading and analyzing previous results

## Contributing

When contributing to the sentiment model:

1. **Add new models**: Extend the `MODELS` dictionary with new model configurations
2. **Source weights**: Update `SOURCE_WEIGHTS` with reliability scores for new sources
3. **Trading signals**: Modify signal generation logic in `_convert_to_trading_signal()`
4. **Tests**: Add comprehensive tests for new features
5. **Documentation**: Update this README and add docstrings

## License

This project is part of FinSight AI and follows the same licensing terms.

## Changelog

### v1.0.0 (2025-11-06)
- Initial release with HuggingFace Transformers integration
- Support for SST2, FinBERT, and Financial BERT models
- Batch processing with multi-threading support
- GPU acceleration and automatic device detection
- Comprehensive error handling and logging
- Source-weighted sentiment scoring
- Trading signal generation
- Temporal sentiment analysis
- JSON output with detailed results
- Market context integration
- Composite sentiment scoring
- Model caching and memory management