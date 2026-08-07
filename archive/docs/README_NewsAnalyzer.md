# Financial News Analyzer

A robust, asynchronous financial news collection and analysis system that integrates multiple data sources and provides comprehensive market intelligence.

## Features

### 🔄 Multi-Source Data Collection
- **NewsAPI Integration**: Fetch financial news headlines with filtering by keywords and categories
- **Finviz Web Scraping**: Extract market sentiment and sector performance data
- **Concurrent Processing**: Async operations for efficient data gathering

### 📊 Advanced Data Processing
- **Intelligent Filtering**: Relevance scoring and duplicate detection
- **Ticker Symbol Extraction**: Automatic identification of stock symbols
- **Sentiment Analysis**: VADER sentiment scoring for market mood
- **Categorization**: Asset type classification (stocks, crypto, forex, bonds, commodities)

### 🛡️ Robust Error Handling
- **Rate Limiting**: API quota management and request throttling
- **Anti-Bot Measures**: User-agent rotation and request jitter for web scraping
- **Retry Mechanisms**: Automatic retry with exponential backoff
- **Network Recovery**: Graceful handling of connection failures

### 📈 Market Intelligence
- **Real-time Monitoring**: Background news analysis with configurable intervals
- **Sentiment Tracking**: Market mood analysis over time
- **Sector Analysis**: Performance tracking by market sector
- **Ticker Mentions**: Frequency analysis of stock symbols

## Quick Start

### 1. Installation

```bash
# Clone or download the files
# Install dependencies
pip install -r news_analyzer_requirements.txt
```

### 2. Configuration

Create a `config.json` file (use the provided template):

```json
{
    "newsapi_key": "your_newsapi_key_here",
    "data_dir": "/path/to/data",
    "log_level": "INFO"
}
```

**Get NewsAPI Key:**
1. Sign up at [newsapi.org](https://newsapi.org)
2. Free tier provides 1000 requests/month
3. Add key to `config.json` or environment variable `NEWSAPI_KEY`

### 3. Basic Usage

```python
from news_analyzer import NewsAnalyzer, load_config
import asyncio

async def main():
    # Load configuration
    config = load_config('config.json')
    
    # Initialize analyzer
    analyzer = NewsAnalyzer(config)
    
    # Run analysis
    results = await analyzer.run_analysis(
        newsapi_keywords=['stock market', 'finance'],
        finviz_limit=30,
        relevance_threshold=0.3
    )
    
    print(f"Processed {results['total_articles_processed']} articles")

asyncio.run(main())
```

### 4. Run Examples

```bash
# Basic analysis
python news_analyzer_examples.py basic

# Financial focus
python news_analyzer_examples.py financial_focus

# Batch analysis
python news_analyzer_examples.py batch_analysis

# Real-time monitoring
python news_analyzer_examples.py real_time_monitoring
```

## Architecture

### Core Components

1. **NewsAPIClient**: Handles NewsAPI integration with rate limiting
2. **FinvizScraper**: Web scraping with anti-bot measures
3. **DataProcessor**: Data cleaning, sentiment analysis, and categorization
4. **NewsAnalyzer**: Main orchestrator and workflow management

### Data Flow

```
Raw News Sources → Async Fetching → Data Processing → 
Sentiment Analysis → Filtering → Storage → Output
```

### Database Schema

```sql
CREATE TABLE articles (
    article_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    url TEXT UNIQUE,
    source TEXT,
    published_at TIMESTAMP,
    category TEXT,
    ticker_symbols TEXT,  -- JSON array
    sentiment_score REAL,  -- -1.0 to 1.0
    relevance_score REAL,  -- 0.0 to 1.0
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

## Configuration Options

### NewsAPI Settings
- `rate_limit_requests_per_month`: 1000 (free tier)
- `min_interval_between_requests`: 1.0 seconds
- `default_page_size`: 100 articles per request

### Finviz Settings
- `rate_limit_interval`: 2.0 seconds between requests
- `timeout_seconds`: 10 seconds request timeout
- `user_agent_rotation`: true for anti-bot measures

### Processing Settings
- `relevance_threshold`: Minimum score for article inclusion (0.0-1.0)
- `sentiment_threshold`: Threshold for sentiment classification
- `max_articles_per_analysis`: Limit to prevent memory issues

### Monitoring Settings
- `background_monitoring_enabled`: Enable continuous monitoring
- `monitor_interval_minutes`: How often to check for news
- `auto_save_enabled`: Save results automatically

## Usage Examples

### Single Analysis Run

```python
results = await analyzer.run_analysis(
    newsapi_keywords=['earnings', 'merger', 'acquisition'],
    finviz_limit=25,
    relevance_threshold=0.4,
    save_to_file=True
)
```

### Market Sentiment Summary

```python
summary = await analyzer.get_market_sentiment_summary(hours_back=24)

print(f"Average sentiment: {summary['average_sentiment']:.3f}")
print(f"Sentiment trend: {summary['sentiment_trend']}")
print(f"Most mentioned ticker: {summary['ticker_analysis']['most_mentioned']['ticker']}")
```

### Background Monitoring

```python
from news_analyzer import background_news_monitor

# Start monitoring every 30 minutes
await background_news_monitor(
    analyzer=analyzer,
    interval_minutes=30,
    relevance_threshold=0.4
)
```

### Database Queries

```python
import sqlite3

with sqlite3.connect(analyzer.db_path) as conn:
    # Get recent high-sentiment articles
    cursor = conn.execute('''
        SELECT title, sentiment_score, published_at
        FROM articles 
        WHERE sentiment_score > 0.5 
        ORDER BY published_at DESC 
        LIMIT 10
    ''')
    articles = cursor.fetchall()
```

## Output Format

### JSON Structure

```json
{
    "timestamp": "2025-11-06T05:40:10",
    "total_articles": 150,
    "articles": [
        {
            "title": "Stock Market Rallies on Strong Earnings",
            "description": "Major indices rise...",
            "url": "https://example.com/article",
            "source": "Financial Times",
            "published_at": "2025-11-06T05:30:00",
            "category": "stocks",
            "ticker_symbols": ["AAPL", "MSFT", "GOOGL"],
            "sentiment_score": 0.75,
            "relevance_score": 0.85,
            "article_id": "abc123def456",
            "content": "Full article content...",
            "image_url": "https://example.com/image.jpg"
        }
    ],
    "summary": {
        "categories": {"stocks": 45, "crypto": 12, "forex": 8},
        "sentiment_distribution": {"Positive": 67, "Neutral": 45, "Negative": 38},
        "top_tickers": {"AAPL": 15, "MSFT": 12, "TSLA": 8},
        "average_sentiment": 0.12,
        "high_relevance_count": 34
    }
}
```

## Error Handling

### Common Issues and Solutions

1. **API Quota Exceeded**
   ```python
   # Check quota usage
   print(f"API calls used: {analyzer.newsapi_client.quota_used}/1000")
   ```

2. **Web Scraping Blocks**
   ```python
   # Increase delay between requests
   analyzer.finviz_scraper.min_interval = 3.0
   ```

3. **Database Locked**
   ```python
   # Check if another process is using the database
   analyzer.db_path.unlink(missing_ok=True)  # Reset database
   ```

### Logging

Logs are written to `/workspace/logs/news_analyzer.log`:

```python
# Configure log level
config['log_level'] = 'DEBUG'  # for verbose logging

# Logs include:
# - API request success/failure
# - Web scraping results
# - Data processing statistics
# - Error details and stack traces
```

## Performance Optimization

### Concurrent Processing
- Uses asyncio for concurrent API requests
- ThreadPoolExecutor for CPU-intensive tasks
- Batch processing for large datasets

### Memory Management
- Streaming JSON parsing for large responses
- Database indexing for fast queries
- Configurable limits on article processing

### Rate Limiting
- Automatic request throttling
- Jitter for web scraping to avoid detection
- Smart retry with exponential backoff

## Security Considerations

- **API Keys**: Store in environment variables, not hardcoded
- **User-Agent**: Rotate to avoid IP blocking
- **Data Sanitization**: Validate all inputs and outputs
- **Rate Limiting**: Respect API terms of service

## Advanced Features

### Custom Sentiment Analysis
```python
# Extend DataProcessor for custom models
class CustomDataProcessor(DataProcessor):
    def calculate_sentiment(self, text: str) -> float:
        # Use custom ML model here
        return custom_model.predict(text)
```

### Custom Data Sources
```python
# Add new data source
class CustomScraper:
    async def get_news(self) -> List[Dict]:
        # Implement custom scraping logic
        pass

# Integrate into NewsAnalyzer
analyzer.custom_scraper = CustomScraper()
```

### Real-time Alerts
```python
# Set up alerts for high-impact news
async def check_for_alerts(analyzer):
    summary = await analyzer.get_market_sentiment_summary(hours_back=1)
    if summary['average_sentiment'] < -0.5:
        await send_alert("Negative market sentiment detected!")
```

## Troubleshooting

### Enable Debug Logging
```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

### Test Connectivity
```python
# Test NewsAPI connectivity
async with aiohttp.ClientSession() as session:
    async with session.get('https://newsapi.org/v2/top-headlines?apiKey=YOUR_KEY') as response:
        print(f"Status: {response.status}")
```

### Database Issues
```python
# Reset database
analyzer.db_path.unlink(missing_ok=True)
analyzer._init_database()
```

## Contributing

1. Fork the repository
2. Create feature branch
3. Add tests for new functionality
4. Update documentation
5. Submit pull request

## License

This project is provided as-is for educational and research purposes.

## Support

For issues or questions:
1. Check the logs for error details
2. Review configuration settings
3. Test with minimal example
4. Open an issue with full error traceback

---

**Note**: This system is designed for educational and research purposes. Ensure compliance with API terms of service and relevant regulations when using for commercial applications.