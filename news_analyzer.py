#!/usr/bin/env python3
"""
Financial News Analyzer
=======================

A robust news analysis system for financial market intelligence.
Integrates NewsAPI and Finviz scraping with advanced data processing.

Features:
- NewsAPI integration with rate limiting
- Finviz web scraping with anti-bot measures
- Async concurrent processing
- Data cleaning and deduplication
- Sentiment analysis and categorization
- Comprehensive error handling
- Background monitoring capabilities

Author: Financial Analysis System
Date: 2025-11-06
"""

import asyncio
import hashlib
import json
import logging
import random
import re

# Configure logging
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import aiofiles

# Third-party imports
import aiohttp
import requests
from bs4 import BeautifulSoup
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from db_layer import get_backend_name as _backend_name
from db_layer import get_sync_connection as _db_get_sync_connection

# sys.path.append('/workspace') # Removed hardcoded path
from logging_config import get_logger, setup_logging


# Data classes for structured data
@dataclass
class NewsArticle:
    """Structured representation of a news article."""
    title: str
    description: str
    url: str
    source: str
    published_at: datetime
    category: str
    ticker_symbols: list[str]
    sentiment_score: float
    relevance_score: float
    article_id: str
    content: str = ""
    image_url: str = ""
    
    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        data = asdict(self)
        data['published_at'] = self.published_at.isoformat()
        return data
    
    def __post_init__(self):
        """Generate unique article ID after initialization."""
        if not self.article_id:
            content_hash = hashlib.md5(
                f"{self.title}{self.url}".encode(), usedforsecurity=False
            ).hexdigest()
            self.article_id = content_hash[:16]


@dataclass
class MarketData:
    """Market sentiment and performance data."""
    sector_performance: dict[str, float]
    market_sentiment: dict[str, float]
    top_movers: dict[str, list[str]]
    fear_greed_index: float | None = None
    timestamp: datetime = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()


class NewsAPIClient:
    """Client for NewsAPI with rate limiting and quota management."""
    
    def __init__(self, api_key: str, logger: logging.Logger):
        self.api_key = api_key
        self.base_url = "https://newsapi.org/v2"
        self.logger = logger
        self.quota_used = 0
        self.quota_limit = 1000  # Monthly free tier limit
        self.request_history = []
        
        # Rate limiting
        self.min_interval = 1.0  # Minimum seconds between requests
        self.last_request_time = 0
    
    async def _throttle_request(self):
        """Implement rate limiting for API requests."""
        current_time = time.time()
        time_since_last = current_time - self.last_request_time
        
        if time_since_last < self.min_interval:
            sleep_time = self.min_interval - time_since_last
            await asyncio.sleep(sleep_time)
        
        self.last_request_time = time.time()
    
    def _check_quota(self) -> bool:
        """Check if we have remaining API quota."""
        return self.quota_used < self.quota_limit
    
    async def get_financial_news(self, 
                                keywords: list[str] | None = None,
                                categories: list[str] | None = None,
                                language: str = "en",
                                page_size: int = 100,
                                from_date: datetime | None = None) -> list[dict[str, Any]]:
        """
        Fetch financial news from NewsAPI.
        
        Args:
            keywords: List of keywords to search for
            categories: News categories to filter by
            language: Language code
            page_size: Number of articles per page
            from_date: Start date for articles
            
        Returns:
            List of news articles in dictionary format
        """
        if not self._check_quota():
            self.logger.warning("API quota exceeded. Stopping requests.")
            return []
        
        await self._throttle_request()
        
        # Build query parameters
        params = {
            'apiKey': self.api_key,
            'language': language,
            'pageSize': page_size,
            'sortBy': 'publishedAt'
        }
        
        # Add date filter if specified
        if from_date:
            params['from'] = from_date.isoformat()
        
        # Build search query
        if keywords:
            params['q'] = ' OR '.join(keywords)
        elif categories:
            params['category'] = ','.join(categories)
        else:
            params['q'] = 'finance OR market OR stock OR investment'
        
        try:
            async with (
                aiohttp.ClientSession() as session,
                session.get(f"{self.base_url}/everything", params=params) as response,
            ):
                    if response.status == 200:
                        data = await response.json()
                        self.quota_used += 1
                        self.request_history.append(datetime.now())
                        
                        self.logger.info(f"Successfully fetched {len(data.get('articles', []))} articles")
                        return data.get('articles', [])
                    else:
                        self.logger.error(f"NewsAPI error: {response.status} - {await response.text()}")
                        return []
                        
        except Exception as e:
            self.logger.error(f"Error fetching news from NewsAPI: {e}")
            return []


class FinvizScraper:
    """Web scraper for Finviz financial news with anti-bot measures."""
    
    def __init__(self, logger: logging.Logger):
        self.logger = logger
        self.base_url = "https://finviz.com"
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive'
        })
        
        # Rate limiting
        self.last_request_time = 0
        self.min_interval = 2.0  # Minimum seconds between requests
    
    def _rotate_user_agent(self) -> dict[str, str]:
        """Rotate user agent to avoid detection."""
        user_agents = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        ]
        return {'User-Agent': random.choice(user_agents)}
    
    async def _throttle_request(self):
        """Implement rate limiting for scraping."""
        current_time = time.time()
        time_since_last = current_time - self.last_request_time
        
        if time_since_last < self.min_interval:
            sleep_time = self.min_interval - time_since_last
            await asyncio.sleep(sleep_time + random.uniform(0, 1))  # Add jitter
        
        self.last_request_time = time.time()
    
    def _parse_finviz_page(self, html_content: str) -> list[dict[str, Any]]:
        """Parse Finviz news page HTML."""
        try:
            soup = BeautifulSoup(html_content, 'html.parser')
            articles = []
            
            # Find news table
            news_table = soup.find('table', class_='tweet-table')
            if not news_table:
                self.logger.warning("Could not find news table on Finviz page")
                return articles
            
            # Parse news rows
            rows = news_table.find_all('tr')[1:]  # Skip header row
            
            for row in rows:
                try:
                    cells = row.find_all('td')
                    if len(cells) >= 3:
                        # Extract data from cells
                        time_cell = cells[0].get_text(strip=True)
                        headline_cell = cells[1]
                        source_cell = cells[2].get_text(strip=True)
                        
                        # Extract headline and link
                        headline_link = headline_cell.find('a')
                        if headline_link:
                            title = headline_link.get_text(strip=True)
                            url = headline_link.get('href')
                            
                            # Convert relative URLs to absolute
                            if url.startswith('/'):
                                url = f"{self.base_url}{url}"
                            
                            # Estimate published time
                            published_at = self._parse_finviz_time(time_cell)
                            
                            article = {
                                'title': title,
                                'description': title,  # Finviz doesn't provide descriptions
                                'url': url,
                                'source': f"Finviz - {source_cell}",
                                'published_at': published_at,
                                'category': 'Market News'
                            }
                            
                            articles.append(article)
                            
                except Exception as e:
                    self.logger.warning(f"Error parsing Finviz row: {e}")
                    continue
            
            self.logger.info(f"Parsed {len(articles)} articles from Finviz")
            return articles
            
        except Exception as e:
            self.logger.error(f"Error parsing Finviz HTML: {e}")
            return []
    
    def _parse_finviz_time(self, time_text: str) -> datetime:
        """Parse Finviz time format to datetime."""
        try:
            # Finviz uses formats like "Nov 6, 4:30 PM" or "Nov 5, 2024, 10:15 AM"
            now = datetime.now()
            
            if ',' in time_text:
                # Full date format: "Nov 5, 2024, 10:15 AM"
                try:
                    return datetime.strptime(time_text, "%b %d, %Y, %I:%M %p")
                except Exception as e:
                    self.logger.debug(f"Finviz time format #1 failed for '{time_text}': {e}")

                # Try with different format
                try:
                    return datetime.strptime(time_text, "%b %d, %Y, %I:%M %p")
                except Exception as e:
                    self.logger.debug(f"Finviz time format #2 failed for '{time_text}': {e}")

            # Time only format: "Nov 6, 4:30 PM"
            try:
                return datetime.strptime(f"{time_text} {now.year}", "%b %d, %I:%M %p %Y")
            except Exception as e:
                self.logger.debug(f"Finviz time-only format failed for '{time_text}': {e}")
            
            # If all parsing fails, return current time
            self.logger.warning(f"Could not parse Finviz time: {time_text}")
            return now
            
        except Exception as e:
            self.logger.error(f"Error parsing Finviz time '{time_text}': {e}")
            return datetime.now()
    
    async def get_market_news(self, limit: int = 50) -> list[dict[str, Any]]:
        """
        Get market news from Finviz.
        
        Args:
            limit: Maximum number of articles to retrieve
            
        Returns:
            List of news articles
        """
        await self._throttle_request()
        
        try:
            # Set random headers to avoid detection
            self.session.headers.update(self._rotate_user_agent())
            
            # Get main news page
            response = self.session.get(f"{self.base_url}/news.ashx", timeout=10)
            response.raise_for_status()
            
            # Parse articles
            articles = self._parse_finviz_page(response.text)
            
            # Limit results
            return articles[:limit]
            
        except Exception as e:
            self.logger.error(f"Error scraping Finviz: {e}")
            return []


class DataProcessor:
    """Process and clean financial news data."""
    
    def __init__(self, logger: logging.Logger):
        self.logger = logger
        self.sentiment_analyzer = SentimentIntensityAnalyzer()
        
        # Financial keywords and patterns
        self.financial_keywords = {
            'stocks': ['stock', 'equity', 'share', 'earnings', 'dividend', 'split'],
            'crypto': ['bitcoin', 'ethereum', 'crypto', 'blockchain', 'defi'],
            'forex': ['forex', 'currency', 'exchange rate', 'dollar', 'euro'],
            'bonds': ['bond', 'treasury', 'yield', 'interest rate'],
            'commodities': ['oil', 'gold', 'silver', 'commodity', 'natural gas']
        }
        
        self.ticker_pattern = re.compile(r'\b[A-Z]{1,5}\b')
        self.money_pattern = re.compile(r'\$[\d,]+(?:\.\d{2})?')
        self.percentage_pattern = re.compile(r'\d+(?:\.\d+)?%')
    
    def extract_ticker_symbols(self, text: str) -> list[str]:
        """Extract stock ticker symbols from text."""
        potential_tickers = self.ticker_pattern.findall(text)
        
        # Filter out common words that might look like tickers
        common_words = {
            'THE', 'AND', 'FOR', 'ARE', 'BUT', 'NOT', 'YOU', 'ALL', 'CAN', 'HER',
            'WAS', 'ONE', 'OUR', 'HAD', 'HAVE', 'THIS', 'WILL', 'WITH', 'YOUR',
            'FROM', 'THEY', 'KNOW', 'WANT', 'BEEN', 'GOOD', 'MUCH', 'SOME',
            'TIME', 'VERY', 'WHEN', 'COME', 'HERE', 'JUST', 'LIKE', 'LONG',
            'MAKE', 'MANY', 'OVER', 'SUCH', 'TAKE', 'THAN', 'THEIR', 'THEM',
            'WAY', 'WHAT', 'WORK', 'WORLD', 'WOULD', 'GET', 'HAS', 'ITS'
        }
        
        # Filter out common words and short strings
        tickers = []
        for ticker in potential_tickers:
            if len(ticker) >= 2 and ticker not in common_words:
                tickers.append(ticker)
        
        return list(set(tickers))  # Remove duplicates
    
    def categorize_article(self, title: str, description: str) -> str:
        """Categorize article by financial market type."""
        text = f"{title} {description}".lower()
        
        # Count keyword matches for each category
        category_scores = {}
        for category, keywords in self.financial_keywords.items():
            score = sum(1 for keyword in keywords if keyword in text)
            if score > 0:
                category_scores[category] = score
        
        # Return category with highest score, default to 'general'
        if category_scores:
            return max(category_scores, key=category_scores.get)
        return 'general'
    
    def calculate_sentiment(self, text: str) -> float:
        """Calculate sentiment score using VADER."""
        try:
            scores = self.sentiment_analyzer.polarity_scores(text)
            return scores['compound']  # Range: -1 to 1
        except Exception as e:
            self.logger.warning(f"Error calculating sentiment: {e}")
            return 0.0
    
    def calculate_relevance_score(self, article: dict[str, Any]) -> float:
        """Calculate relevance score for financial news."""
        title = article.get('title', '').lower()
        description = article.get('description', '').lower()
        text = f"{title} {description}"
        
        score = 0.0
        
        # Base relevance from title
        if any(word in title for word in ['breaking', 'alert', 'urgent', 'update']):
            score += 0.3
        
        # Market impact indicators
        impact_words = ['surge', 'plummet', 'crash', 'rally', 'spike', 'drop', 'rise', 'gain', 'loss']
        if any(word in text for word in impact_words):
            score += 0.2
        
        # Financial terms
        financial_indicators = ['earnings', 'revenue', 'profit', 'loss', 'dividend', 'ipo', 'merger', 'acquisition']
        if any(word in text for word in financial_indicators):
            score += 0.2
        
        # Ticker symbols boost relevance
        tickers = self.extract_ticker_symbols(text)
        if tickers:
            score += min(len(tickers) * 0.1, 0.3)
        
        # Market cap mentions
        if self.money_pattern.search(text):
            score += 0.1
        
        # Percentage changes
        if self.percentage_pattern.search(text):
            score += 0.1
        
        return min(score, 1.0)  # Cap at 1.0
    
    def clean_article(self, raw_article: dict[str, Any]) -> NewsArticle:
        """Clean and process raw article data."""
        try:
            # Extract text content
            title = raw_article.get('title', '').strip()
            description = raw_article.get('description', '').strip()
            url = raw_article.get('url', '').strip()
            source = raw_article.get('source', '').strip()
            
            # Handle published date
            published_at = raw_article.get('published_at')
            if isinstance(published_at, str):
                try:
                    published_at = datetime.fromisoformat(published_at.replace('Z', '+00:00'))
                except Exception:
                    published_at = datetime.now()
            elif not published_at:
                published_at = datetime.now()
            
            # Extract ticker symbols
            ticker_symbols = self.extract_ticker_symbols(f"{title} {description}")
            
            # Categorize article
            category = self.categorize_article(title, description)
            
            # Calculate sentiment
            sentiment_text = f"{title} {description}"
            sentiment_score = self.calculate_sentiment(sentiment_text)
            
            # Calculate relevance
            relevance_score = self.calculate_relevance_score(raw_article)
            
            # Create NewsArticle object
            article = NewsArticle(
                title=title,
                description=description,
                url=url,
                source=source,
                published_at=published_at,
                category=category,
                ticker_symbols=ticker_symbols,
                sentiment_score=sentiment_score,
                relevance_score=relevance_score,
                article_id="",  # Will be generated in __post_init__
                content=raw_article.get('content', ''),
                image_url=raw_article.get('urlToImage', '')
            )
            
            return article
            
        except Exception as e:
            self.logger.error(f"Error cleaning article: {e}")
            raise


class NewsAnalyzer:
    """Main news analysis orchestrator."""
    
    def __init__(self, config: dict[str, Any]):
        """Initialize the news analyzer with configuration."""
        # Setup logger
        setup_logging('logs')
        self.logger = get_logger('news_analyzer')
        
        # Configuration
        self.config = config
        self.api_key = config.get('newsapi_key', '')
        self.data_dir = Path(config.get('data_dir', 'data'))
        self.output_dir = self.data_dir / 'processed'
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # v5.1 Section 4: NewsAPI and Finviz are disabled by default.
        # Premium providers (LunarCrush/Santiment/CryptoPanic) replace them.
        # Set newsapi.enabled=true or finviz.enabled=true in config to re-enable.
        newsapi_cfg = config.get('newsapi', {})
        finviz_cfg = config.get('finviz', {})
        newsapi_enabled = newsapi_cfg.get('enabled', False) if isinstance(newsapi_cfg, dict) else False
        finviz_enabled = finviz_cfg.get('enabled', False) if isinstance(finviz_cfg, dict) else False

        # Initialize components (only if enabled)
        self.newsapi_client = NewsAPIClient(self.api_key, self.logger) if (self.api_key and newsapi_enabled) else None
        self.finviz_scraper = FinvizScraper(self.logger) if finviz_enabled else None
        self.data_processor = DataProcessor(self.logger)
        
        # Setup database for deduplication
        self.db_path = self.data_dir / 'news_database.db'
        self._init_database()
        
        self.logger.info("NewsAnalyzer initialized successfully")
    
    def _init_database(self):
        """Initialize SQLite database for article storage."""
        try:
            with _db_get_sync_connection(self.db_path) as conn:
                conn.execute('''
                    CREATE TABLE IF NOT EXISTS articles (
                        article_id TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        url TEXT UNIQUE,
                        source TEXT,
                        published_at TIMESTAMP,
                        category TEXT,
                        ticker_symbols TEXT,
                        sentiment_score REAL,
                        relevance_score REAL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')
                
                conn.execute('''
                    CREATE INDEX IF NOT EXISTS idx_published_at 
                    ON articles(published_at)
                ''')
                
                conn.execute('''
                    CREATE INDEX IF NOT EXISTS idx_category 
                    ON articles(category)
                ''')
                
                conn.commit()
                self.logger.info("Database initialized successfully")
                
        except Exception as e:
            self.logger.error(f"Error initializing database: {e}")
    
    def is_duplicate(self, article_id: str, url: str) -> bool:
        """Check if article is already in database."""
        try:
            with _db_get_sync_connection(self.db_path) as conn:
                cursor = conn.execute(
                    'SELECT article_id FROM articles WHERE article_id = ? OR url = ?',
                    (article_id, url)
                )
                return cursor.fetchone() is not None
        except Exception as e:
            self.logger.error(f"Error checking for duplicates: {e}")
            return False
    
    def store_article(self, article: NewsArticle) -> bool:
        """Store article in database."""
        try:
            with _db_get_sync_connection(self.db_path) as conn:
                if _backend_name() == "timescaledb":
                    conn.execute('''
                        INSERT INTO articles (
                            article_id, title, url, source, published_at,
                            category, ticker_symbols, sentiment_score, relevance_score
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT (article_id) DO UPDATE SET
                            title=EXCLUDED.title, url=EXCLUDED.url, source=EXCLUDED.source,
                            published_at=EXCLUDED.published_at, category=EXCLUDED.category,
                            ticker_symbols=EXCLUDED.ticker_symbols,
                            sentiment_score=EXCLUDED.sentiment_score,
                            relevance_score=EXCLUDED.relevance_score
                    ''', (
                        article.article_id, article.title, article.url,
                        article.source, article.published_at, article.category,
                        json.dumps(article.ticker_symbols),
                        article.sentiment_score, article.relevance_score
                    ))
                else:
                    conn.execute('''
                        INSERT OR REPLACE INTO articles (
                            article_id, title, url, source, published_at,
                            category, ticker_symbols, sentiment_score, relevance_score
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        article.article_id, article.title, article.url,
                        article.source, article.published_at, article.category,
                        json.dumps(article.ticker_symbols),
                        article.sentiment_score, article.relevance_score
                    ))
                conn.commit()
                return True
        except Exception as e:
            self.logger.error(f"Error storing article: {e}")
            return False
    
    async def fetch_news_concurrent(self, 
                                  newsapi_params: dict[str, Any] | None = None,
                                  finviz_limit: int = 50) -> list[NewsArticle]:
        """Fetch news from multiple sources concurrently."""
        tasks = []
        
        # NewsAPI task
        if self.newsapi_client and newsapi_params:
            task = asyncio.create_task(
                self.newsapi_client.get_financial_news(**newsapi_params)
            )
            tasks.append(('newsapi', task))
        
        # Finviz task
        if self.finviz_scraper:
            task = asyncio.create_task(
                self.finviz_scraper.get_market_news(limit=finviz_limit)
            )
            tasks.append(('finviz', task))
        
        # Wait for all tasks to complete
        results = {}
        for source, task in tasks:
            try:
                raw_articles = await task
                results[source] = raw_articles
                self.logger.info(f"Fetched {len(raw_articles)} articles from {source}")
            except Exception as e:
                self.logger.error(f"Error fetching from {source}: {e}")
                results[source] = []
        
        return results
    
    async def process_articles(self, raw_articles: dict[str, list[dict[str, Any]]]) -> list[NewsArticle]:
        """Process raw articles into structured NewsArticle objects."""
        all_processed = []
        
        for source, articles in raw_articles.items():
            self.logger.info(f"Processing {len(articles)} articles from {source}")
            
            # Process articles concurrently
            tasks = []
            for raw_article in articles:
                task = asyncio.create_task(self._process_single_article(raw_article))
                tasks.append(task)
            
            # Collect results
            processed_articles = await asyncio.gather(*tasks, return_exceptions=True)
            
            # Filter successful results and remove duplicates
            for article in processed_articles:
                if isinstance(article, NewsArticle):
                    # Check for duplicates
                    if not self.is_duplicate(article.article_id, article.url):
                        all_processed.append(article)
                        self.store_article(article)
        
        self.logger.info(f"Processed {len(all_processed)} unique articles total")
        return all_processed
    
    async def _process_single_article(self, raw_article: dict[str, Any]) -> NewsArticle:
        """Process a single raw article."""
        try:
            return self.data_processor.clean_article(raw_article)
        except Exception as e:
            self.logger.warning(f"Error processing article: {e}")
            return None
    
    async def save_processed_news(self, articles: list[NewsArticle]) -> str:
        """Save processed news to JSON file."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"news_analysis_{timestamp}.json"
        filepath = self.output_dir / filename
        
        try:
            # Prepare data for JSON serialization
            data = {
                'timestamp': timestamp,
                'total_articles': len(articles),
                'articles': [article.to_dict() for article in articles],
                'summary': {
                    'categories': {},
                    'sentiment_distribution': {},
                    'top_tickers': {},
                    'average_sentiment': 0.0,
                    'high_relevance_count': 0
                }
            }
            
            # Generate summary statistics
            if articles:
                # Category distribution
                for article in articles:
                    category = article.category
                    data['summary']['categories'][category] = \
                        data['summary']['categories'].get(category, 0) + 1
                
                # Sentiment distribution
                for article in articles:
                    sentiment_range = self._get_sentiment_range(article.sentiment_score)
                    data['summary']['sentiment_distribution'][sentiment_range] = \
                        data['summary']['sentiment_distribution'].get(sentiment_range, 0) + 1
                
                # Top tickers
                ticker_counts = {}
                for article in articles:
                    for ticker in article.ticker_symbols:
                        ticker_counts[ticker] = ticker_counts.get(ticker, 0) + 1
                
                data['summary']['top_tickers'] = dict(
                    sorted(ticker_counts.items(), key=lambda x: x[1], reverse=True)[:20]
                )
                
                # Overall statistics
                data['summary']['average_sentiment'] = sum(
                    a.sentiment_score for a in articles
                ) / len(articles)
                
                data['summary']['high_relevance_count'] = sum(
                    1 for a in articles if a.relevance_score > 0.7
                )
            
            # Save to file
            async with aiofiles.open(filepath, 'w') as f:
                await f.write(json.dumps(data, indent=2, default=str))
            
            self.logger.info(f"Saved {len(articles)} articles to {filepath}")
            return str(filepath)
            
        except Exception as e:
            self.logger.error(f"Error saving processed news: {e}")
            raise
    
    def _get_sentiment_range(self, sentiment_score: float) -> str:
        """Categorize sentiment score into ranges."""
        if sentiment_score >= 0.5:
            return 'Positive'
        elif sentiment_score >= -0.5:
            return 'Neutral'
        else:
            return 'Negative'
    
    async def get_market_sentiment_summary(self, hours_back: int = 24) -> dict[str, Any]:
        """Generate market sentiment summary from recent articles."""
        try:
            with _db_get_sync_connection(self.db_path) as conn:
                # Get recent articles
                cutoff_time = datetime.now() - timedelta(hours=hours_back)
                cursor = conn.execute('''
                    SELECT category, ticker_symbols, sentiment_score, relevance_score
                    FROM articles 
                    WHERE published_at >= ?
                ''', (cutoff_time,))
                
                articles = cursor.fetchall()
                
                if not articles:
                    return {"error": "No recent articles found"}
                
                # Calculate metrics
                total_articles = len(articles)
                avg_sentiment = sum(row[2] for row in articles) / total_articles
                
                # Category analysis
                categories = {}
                ticker_sentiment = {}
                
                for category, ticker_symbols_str, sentiment, relevance in articles:
                    # Category counts
                    categories[category] = categories.get(category, 0) + 1
                    
                    # Ticker analysis
                    try:
                        ticker_symbols = json.loads(ticker_symbols_str) if ticker_symbols_str else []
                        for ticker in ticker_symbols:
                            if ticker not in ticker_sentiment:
                                ticker_sentiment[ticker] = {'sentiments': [], 'count': 0}
                            ticker_sentiment[ticker]['sentiments'].append(sentiment)
                            ticker_sentiment[ticker]['count'] += 1
                    except Exception as e:
                        self.logger.debug(f"Skipping malformed ticker entry: {e}")
                
                # Calculate ticker averages
                ticker_averages = {}
                for ticker, data in ticker_sentiment.items():
                    ticker_averages[ticker] = {
                        'avg_sentiment': sum(data['sentiments']) / len(data['sentiments']),
                        'article_count': data['count']
                    }
                
                # Find most mentioned and most positive/negative tickers
                if ticker_averages:
                    most_mentioned = max(ticker_averages.items(), key=lambda x: x[1]['article_count'])
                    most_positive = max(ticker_averages.items(), key=lambda x: x[1]['avg_sentiment'])
                    most_negative = min(ticker_averages.items(), key=lambda x: x[1]['avg_sentiment'])
                else:
                    most_mentioned = most_positive = most_negative = None
                
                summary = {
                    'total_articles': total_articles,
                    'average_sentiment': avg_sentiment,
                    'sentiment_trend': 'Positive' if avg_sentiment > 0 else 'Negative',
                    'categories': categories,
                    'ticker_analysis': {
                        'most_mentioned': {
                            'ticker': most_mentioned[0] if most_mentioned else None,
                            'mentions': most_mentioned[1]['article_count'] if most_mentioned else 0
                        },
                        'most_positive': {
                            'ticker': most_positive[0] if most_positive else None,
                            'sentiment': most_positive[1]['avg_sentiment'] if most_positive else 0
                        },
                        'most_negative': {
                            'ticker': most_negative[0] if most_negative else None,
                            'sentiment': most_negative[1]['avg_sentiment'] if most_negative else 0
                        }
                    },
                    'time_range_hours': hours_back
                }
                
                return summary
                
        except Exception as e:
            self.logger.error(f"Error generating market sentiment summary: {e}")
            return {"error": str(e)}
    
    async def run_analysis(self, 
                          newsapi_keywords: list[str] | None = None,
                          newsapi_categories: list[str] | None = None,
                          finviz_limit: int = 50,
                          relevance_threshold: float = 0.3,
                          save_to_file: bool = True) -> dict[str, Any]:
        """
        Run complete news analysis workflow.
        
        Args:
            newsapi_keywords: Keywords for NewsAPI search
            newsapi_categories: Categories for NewsAPI filter
            finviz_limit: Number of articles from Finviz
            relevance_threshold: Minimum relevance score to include
            save_to_file: Whether to save results to file
            
        Returns:
            Analysis results dictionary
        """
        self.logger.info("Starting news analysis workflow")
        
        try:
            # Fetch news from multiple sources
            newsapi_params = {}
            if newsapi_keywords:
                newsapi_params['keywords'] = newsapi_keywords
            if newsapi_categories:
                newsapi_params['categories'] = newsapi_categories
            if not newsapi_params:
                newsapi_params = {
                    'keywords': ['stock market', 'finance', 'investment', 'earnings']
                }
            
            raw_articles = await self.fetch_news_concurrent(newsapi_params, finviz_limit)
            
            # Process articles
            processed_articles = await self.process_articles(raw_articles)
            
            # Filter by relevance threshold
            filtered_articles = [
                article for article in processed_articles 
                if article.relevance_score >= relevance_threshold
            ]
            
            self.logger.info(f"Filtered to {len(filtered_articles)} high-relevance articles")
            
            # Save results if requested
            saved_file = None
            if save_to_file and filtered_articles:
                saved_file = await self.save_processed_news(filtered_articles)
            
            # Generate market sentiment summary
            sentiment_summary = await self.get_market_sentiment_summary()
            
            # Prepare results
            results = {
                'timestamp': datetime.now().isoformat(),
                'total_articles_fetched': sum(len(articles) for articles in raw_articles.values()),
                'total_articles_processed': len(processed_articles),
                'high_relevance_articles': len(filtered_articles),
                'relevance_threshold': relevance_threshold,
                'sources': {source: len(articles) for source, articles in raw_articles.items()},
                'saved_file': saved_file,
                'sentiment_summary': sentiment_summary
            }
            
            self.logger.info("News analysis workflow completed successfully")
            return results
            
        except Exception as e:
            self.logger.error(f"Error in news analysis workflow: {e}")
            return {}

    async def get_symbol_news(self, symbol: str, days_back: int = 7, max_articles: int = 100) -> list[dict[str, Any]]:
        """
        Get news articles for a specific symbol.
        
        Args:
            symbol: Ticker symbol
            days_back: Number of days to look back
            max_articles: Maximum number of articles to return
            
        Returns:
            List of news articles
        """
        try:
            # Calculate date range
            from_date = datetime.now() - timedelta(days=days_back)
            
            # Fetch news
            newsapi_params = {
                'keywords': [symbol],
                'from_date': from_date,
                'page_size': min(max_articles, 100)
            }
            
            raw_articles = await self.fetch_news_concurrent(newsapi_params, finviz_limit=max_articles)
            
            # Process articles
            processed_articles = await self.process_articles(raw_articles)
            
            # Convert to dicts
            return [article.to_dict() for article in processed_articles[:max_articles]]
            
        except Exception as e:
            self.logger.error(f"Error getting news for {symbol}: {e}")
            return []
            raise


# Background monitoring functions
async def background_news_monitor(analyzer: NewsAnalyzer, 
                                interval_minutes: int = 30,
                                relevance_threshold: float = 0.4):
    """
    Background function to continuously monitor and analyze news.
    
    Args:
        analyzer: Initialized NewsAnalyzer instance
        interval_minutes: How often to run analysis (in minutes)
        relevance_threshold: Relevance threshold for articles
    """
    analyzer.logger.info(f"Starting background news monitoring (interval: {interval_minutes} minutes)")
    
    while True:
        try:
            # Run analysis
            results = await analyzer.run_analysis(
                newsapi_keywords=['breaking news', 'market update', 'earnings'],
                finviz_limit=30,
                relevance_threshold=relevance_threshold,
                save_to_file=True
            )
            
            analyzer.logger.info(f"Background analysis completed: {results['high_relevance_articles']} articles processed")
            
            # Wait for next interval
            await asyncio.sleep(interval_minutes * 60)
            
        except Exception as e:
            analyzer.logger.error(f"Error in background monitoring: {e}")
            await asyncio.sleep(60)  # Wait 1 minute before retrying


# Configuration and utility functions
def load_config(config_path: str | None = None) -> dict[str, Any]:
    """Load configuration from file or environment."""
    config = {
        'newsapi_key': '',  # Set this in environment or config
        'data_dir': './data',
        'log_level': 'INFO',
        'max_concurrent_requests': 5,
        'retry_attempts': 3
    }
    
    # Try to load from file
    if config_path and Path(config_path).exists():
        try:
            with open(config_path, 'r') as f:
                file_config = json.load(f)
                config.update(file_config)
        except Exception as e:
            print(f"Warning: Could not load config from {config_path}: {e}")
    
    # Override with environment variables
    import os
    if os.getenv('NEWSAPI_KEY'):
        config['newsapi_key'] = os.getenv('NEWSAPI_KEY')
    
    return config


async def main():
    """Main function for standalone execution."""
    # Load configuration
    config = load_config()
    
    # Initialize analyzer
    analyzer = NewsAnalyzer(config)
    
    # Run analysis
    try:
        results = await analyzer.run_analysis(
            newsapi_keywords=['stock market', 'financial news', 'earnings'],
            finviz_limit=40,
            relevance_threshold=0.3,
            save_to_file=True
        )
        
        print("Analysis completed!")
        print(f"Total articles processed: {results['total_articles_processed']}")
        print(f"High relevance articles: {results['high_relevance_articles']}")
        print(f"Results saved to: {results['saved_file']}")
        
        # Print sentiment summary
        if 'sentiment_summary' in results:
            summary = results['sentiment_summary']
            print("\nMarket Sentiment Summary:")
            print(f"Average sentiment: {summary.get('average_sentiment', 0):.3f}")
            print(f"Sentiment trend: {summary.get('sentiment_trend', 'Unknown')}")
            
            if summary.get('ticker_analysis', {}).get('most_mentioned', {}).get('ticker'):
                most_mentioned = summary['ticker_analysis']['most_mentioned']
                print(f"Most mentioned ticker: {most_mentioned['ticker']} ({most_mentioned['mentions']} mentions)")
        
    except Exception as e:
        analyzer.logger.error(f"Error in main execution: {e}")
        raise


if __name__ == "__main__":
    # Run the analysis
    asyncio.run(main())