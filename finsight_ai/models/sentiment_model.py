"""
Advanced Financial Sentiment Analysis Module

This module provides comprehensive sentiment analysis for financial data using
state-of-the-art transformers models. It supports various financial text sources
and generates actionable trading signals based on sentiment analysis.

Features:
- HuggingFace Transformers integration
- Financial-specific sentiment models (FinBERT)
- Batch processing for efficiency
- GPU acceleration support
- Source-weighted sentiment scoring
- Trading signal generation
- Comprehensive error handling
"""

import json
import logging
import os
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Union, Any
from dataclasses import dataclass, asdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import warnings

import numpy as np
import pandas as pd
import torch
from transformers import (
    AutoTokenizer, 
    AutoModelForSequenceClassification, 
    pipeline,
    BatchEncoding,
    PreTrainedTokenizer,
    PreTrainedModel
)
from torch.utils.data import DataLoader, TensorDataset
import torch.nn.functional as F

# Configure logging
logger = logging.getLogger(__name__)

# Suppress warnings for cleaner output
warnings.filterwarnings('ignore')


@dataclass
class SentimentResult:
    """Sentiment analysis result structure"""
    text: str
    sentiment: str  # POSITIVE, NEGATIVE, NEUTRAL
    confidence: float
    score: float  # Raw sentiment score (-1 to 1)
    source_type: str  # news, social_media, financial_report, market_commentary
    timestamp: datetime
    source_reliability: float  # 0 to 1
    weighted_score: float  # confidence * reliability * score
    trading_signal: str  # bullish, bearish, neutral


@dataclass
class SentimentBatch:
    """Batch sentiment analysis result"""
    results: List[SentimentResult]
    aggregated_sentiment: float
    confidence: float
    market_impact: str  # high, medium, low
    timestamp: datetime


@dataclass
class MarketContext:
    """Market context for sentiment interpretation"""
    market_trend: str  # bullish, bearish, sideways
    volatility: float
    volume: int
    market_phase: str  # recovery, growth, decline, consolidation
    sector_sentiment: Dict[str, float]


class SentimentModel:
    """
    Advanced Financial Sentiment Analysis Model
    
    This class provides comprehensive sentiment analysis capabilities for financial
    text data using transformer models. It supports batch processing, GPU acceleration,
    and generates actionable trading signals.
    """
    
    # Model configurations
    MODELS = {
        'sst2': {
            'name': 'distilbert-base-uncased-finetuned-sst-2-english',
            'description': 'General sentiment analysis model',
            'max_length': 512,
            'languages': ['en']
        },
        'finbert': {
            'name': 'ProsusAI/finbert',
            'description': 'Financial-specific sentiment model',
            'max_length': 512,
            'languages': ['en']
        },
        'financial_bert': {
            'name': 'nlptown/bert-base-multilingual-uncased-sentiment',
            'description': 'Multilingual financial sentiment model',
            'max_length': 512,
            'languages': ['en', 'fr', 'de', 'es', 'it']
        }
    }
    
    # Source reliability weights
    SOURCE_WEIGHTS = {
        'news': {
            'reuters': 0.9,
            'bloomberg': 0.9,
            'financial_times': 0.85,
            'cnbc': 0.8,
            'yahoo_finance': 0.75,
            'market_watch': 0.75,
            'general': 0.6
        },
        'social_media': {
            'twitter_official': 0.7,
            'reddit_wallstreetbets': 0.4,
            'reddit_stocks': 0.6,
            'stock_twitter': 0.5,
            'general': 0.3
        },
        'financial_report': {
            '10k': 0.95,
            '10q': 0.9,
            '8k': 0.85,
            'earnings_call': 0.8,
            'analyst_report': 0.75,
            'general': 0.7
        },
        'market_commentary': {
            'institutional': 0.85,
            'professional': 0.8,
            'influencer': 0.6,
            'general': 0.4
        }
    }
    
    def __init__(
        self,
        model_type: str = 'finbert',
        device: Optional[str] = None,
        batch_size: int = 32,
        max_length: int = 512,
        cache_dir: str = './models/cache/',
        output_dir: str = './data/processed/'
    ):
        """
        Initialize the sentiment analysis model
        
        Args:
            model_type: Type of model to use ('sst2', 'finbert', 'financial_bert')
            device: Device to use ('cuda', 'cpu', None for auto-detect)
            batch_size: Batch size for processing
            max_length: Maximum sequence length for tokenization
            cache_dir: Directory for model caching
            output_dir: Directory for saving results
        """
        self.model_type = model_type
        self.batch_size = batch_size
        self.max_length = max_length
        self.cache_dir = cache_dir
        self.output_dir = output_dir
        
        # Auto-detect device
        if device is None:
            self.device = 'cuda' if torch.cuda.is_available() else 'cpu'
        else:
            self.device = device
            
        # Initialize model components
        self.tokenizer: Optional[PreTrainedTokenizer] = None
        self.model: Optional[PreTrainedModel] = None
        self.pipeline: Optional[Any] = None
        
        # Model cache
        self._model_cache = {}
        
        # Setup directories
        os.makedirs(cache_dir, exist_ok=True)
        os.makedirs(output_dir, exist_ok=True)
        
        logger.info(f"Initializing SentimentModel with device: {self.device}")
        
        # Load model
        self._load_model()
    
    def _load_model(self) -> None:
        """Load the sentiment analysis model"""
        try:
            model_config = self.MODELS[self.model_type]
            model_name = model_config['name']
            
            logger.info(f"Loading model: {model_name}")
            
            # Create cache key
            cache_key = f"{model_name}_{self.device}"
            
            if cache_key in self._model_cache:
                logger.info("Using cached model")
                self.tokenizer, self.model, self.pipeline = self._model_cache[cache_key]
                return
            
            # Load tokenizer and model
            self.tokenizer = AutoTokenizer.from_pretrained(
                model_name,
                cache_dir=self.cache_dir,
                do_lower_case=True
            )
            
            self.model = AutoModelForSequenceClassification.from_pretrained(
                model_name,
                cache_dir=self.cache_dir
            ).to(self.device)
            
            # Create pipeline for easy inference
            self.pipeline = pipeline(
                "sentiment-analysis",
                model=self.model,
                tokenizer=self.tokenizer,
                device=0 if self.device == 'cuda' else -1,
                return_all_scores=True
            )
            
            # Cache the model
            self._model_cache[cache_key] = (self.tokenizer, self.model, self.pipeline)
            
            logger.info(f"Model loaded successfully on {self.device}")
            
        except Exception as e:
            logger.error(f"Failed to load model: {str(e)}")
            raise
    
    def _preprocess_text(self, text: str) -> str:
        """
        Preprocess text for sentiment analysis
        
        Args:
            text: Raw text to preprocess
            
        Returns:
            Preprocessed text
        """
        if not isinstance(text, str):
            text = str(text)
        
        # Clean text
        text = text.strip()
        text = ' '.join(text.split())  # Remove extra whitespace
        
        # Truncate if too long
        if len(text) > self.max_length * 4:  # Rough approximation
            text = text[:self.max_length * 4]
        
        return text
    
    def _get_source_reliability(
        self, 
        source_type: str, 
        source_name: str = 'general'
    ) -> float:
        """
        Get reliability score for a source
        
        Args:
            source_type: Type of source (news, social_media, etc.)
            source_name: Specific source name
            
        Returns:
            Reliability score (0-1)
        """
        try:
            return self.SOURCE_WEIGHTS.get(source_type, {}).get(source_name, 0.5)
        except Exception:
            return 0.5
    
    def _convert_to_trading_signal(
        self, 
        sentiment_score: float, 
        confidence: float,
        market_context: Optional[MarketContext] = None
    ) -> str:
        """
        Convert sentiment score to trading signal
        
        Args:
            sentiment_score: Raw sentiment score (-1 to 1)
            confidence: Model confidence (0 to 1)
            market_context: Current market context
            
        Returns:
            Trading signal (bullish, bearish, neutral)
        """
        # Adjust thresholds based on confidence
        high_confidence_threshold = 0.8
        medium_confidence_threshold = 0.6
        
        # Adjust sentiment score based on confidence
        adjusted_score = sentiment_score * confidence
        
        # Adjust for market context if provided
        if market_context:
            market_adjustment = 0
            if market_context.market_trend == 'bullish':
                market_adjustment = 0.1
            elif market_context.market_trend == 'bearish':
                market_adjustment = -0.1
            
            adjusted_score += market_adjustment
        
        # Generate signal
        if confidence < medium_confidence_threshold:
            return 'neutral'
        elif adjusted_score > 0.3:
            return 'bullish'
        elif adjusted_score < -0.3:
            return 'bearish'
        else:
            return 'neutral'
    
    def analyze_single_text(
        self,
        text: str,
        source_type: str = 'news',
        source_name: str = 'general',
        market_context: Optional[MarketContext] = None
    ) -> SentimentResult:
        """
        Analyze sentiment of a single text
        
        Args:
            text: Text to analyze
            source_type: Type of source
            source_name: Specific source name
            market_context: Current market context
            
        Returns:
            SentimentResult object
        """
        try:
            # Preprocess text
            processed_text = self._preprocess_text(text)
            
            # Get source reliability
            reliability = self._get_source_reliability(source_type, source_name)
            
            # Perform sentiment analysis
            result = self.pipeline(processed_text)[0]
            
            # Process results
            scores = {item['label']: item['score'] for item in result}
            
            # Determine sentiment
            if 'POSITIVE' in scores and 'NEGATIVE' in scores:
                positive_score = scores['POSITIVE']
                negative_score = scores['NEGATIVE']
                sentiment_score = positive_score - negative_score  # -1 to 1
                
                if positive_score > negative_score:
                    sentiment = 'POSITIVE'
                    confidence = positive_score
                elif negative_score > positive_score:
                    sentiment = 'NEGATIVE'
                    confidence = negative_score
                else:
                    sentiment = 'NEUTRAL'
                    confidence = max(positive_score, negative_score)
            else:
                # Handle other label formats
                label = result[0]['label']
                score = result[0]['score']
                
                if 'POS' in label.upper() or 'POSITIVE' in label.upper():
                    sentiment = 'POSITIVE'
                    sentiment_score = score
                    confidence = score
                elif 'NEG' in label.upper() or 'NEGATIVE' in label.upper():
                    sentiment = 'NEGATIVE'
                    sentiment_score = -score
                    confidence = score
                else:
                    sentiment = 'NEUTRAL'
                    sentiment_score = 0
                    confidence = score
            
            # Calculate weighted score
            weighted_score = sentiment_score * confidence * reliability
            
            # Generate trading signal
            trading_signal = self._convert_to_trading_signal(
                sentiment_score, confidence, market_context
            )
            
            return SentimentResult(
                text=processed_text,
                sentiment=sentiment,
                confidence=confidence,
                score=sentiment_score,
                source_type=source_type,
                timestamp=datetime.now(),
                source_reliability=reliability,
                weighted_score=weighted_score,
                trading_signal=trading_signal
            )
            
        except Exception as e:
            logger.error(f"Error analyzing text: {str(e)}")
            # Return neutral result on error
            return SentimentResult(
                text=text,
                sentiment='NEUTRAL',
                confidence=0.0,
                score=0.0,
                source_type=source_type,
                timestamp=datetime.now(),
                source_reliability=0.5,
                weighted_score=0.0,
                trading_signal='neutral'
            )
    
    def analyze_batch(
        self,
        texts: List[str],
        source_types: Optional[List[str]] = None,
        source_names: Optional[List[str]] = None,
        market_context: Optional[MarketContext] = None,
        use_threading: bool = True
    ) -> SentimentBatch:
        """
        Analyze sentiment of multiple texts in batch
        
        Args:
            texts: List of texts to analyze
            source_types: List of source types (optional)
            source_names: List of source names (optional)
            market_context: Current market context
            use_threading: Whether to use threading for processing
            
        Returns:
            SentimentBatch object with aggregated results
        """
        if not texts:
            return SentimentBatch([], 0.0, 0.0, 'low', datetime.now())
        
        # Setup parameters
        if source_types is None:
            source_types = ['news'] * len(texts)
        if source_names is None:
            source_names = ['general'] * len(texts)
        
        results = []
        
        if use_threading and len(texts) > 1:
            # Use threading for better performance
            with ThreadPoolExecutor(max_workers=min(4, len(texts))) as executor:
                futures = []
                
                for i, text in enumerate(texts):
                    source_type = source_types[i] if i < len(source_types) else 'news'
                    source_name = source_names[i] if i < len(source_names) else 'general'
                    
                    future = executor.submit(
                        self.analyze_single_text,
                        text,
                        source_type,
                        source_name,
                        market_context
                    )
                    futures.append(future)
                
                # Collect results
                for future in as_completed(futures):
                    try:
                        result = future.result()
                        results.append(result)
                    except Exception as e:
                        logger.error(f"Error in batch processing: {str(e)}")
        
        else:
            # Sequential processing
            for text in texts:
                source_type = source_types[results.__len__()] if results.__len__() < len(source_types) else 'news'
                source_name = source_names[results.__len__()] if results.__len__() < len(source_names) else 'general'
                
                result = self.analyze_single_text(
                    text, source_type, source_name, market_context
                )
                results.append(result)
        
        # Aggregate results
        if results:
            # Calculate aggregated sentiment
            weighted_scores = [r.weighted_score for r in results]
            confidences = [r.confidence for r in results]
            
            aggregated_sentiment = np.mean(weighted_scores)
            overall_confidence = np.mean(confidences)
            
            # Determine market impact
            if overall_confidence > 0.8 and abs(aggregated_sentiment) > 0.5:
                market_impact = 'high'
            elif overall_confidence > 0.6 and abs(aggregated_sentiment) > 0.3:
                market_impact = 'medium'
            else:
                market_impact = 'low'
        else:
            aggregated_sentiment = 0.0
            overall_confidence = 0.0
            market_impact = 'low'
        
        return SentimentBatch(
            results=results,
            aggregated_sentiment=aggregated_sentiment,
            confidence=overall_confidence,
            market_impact=market_impact,
            timestamp=datetime.now()
        )
    
    def analyze_news_data(
        self,
        news_data: List[Dict[str, Any]],
        market_context: Optional[MarketContext] = None
    ) -> SentimentBatch:
        """
        Analyze sentiment of news data
        
        Args:
            news_data: List of news articles with fields like 'title', 'content', 'source'
            market_context: Current market context
            
        Returns:
            SentimentBatch with news sentiment analysis
        """
        texts = []
        source_types = []
        source_names = []
        
        for article in news_data:
            # Combine title and content
            title = article.get('title', '')
            content = article.get('content', '')
            source = article.get('source', 'general').lower()
            
            combined_text = f"{title} {content}".strip()
            if combined_text:
                texts.append(combined_text)
                source_types.append('news')
                source_names.append(source)
        
        return self.analyze_batch(texts, source_types, source_names, market_context)
    
    def analyze_social_media(
        self,
        social_data: List[Dict[str, Any]],
        market_context: Optional[MarketContext] = None
    ) -> SentimentBatch:
        """
        Analyze sentiment of social media data
        
        Args:
            social_data: List of social media posts
            market_context: Current market context
            
        Returns:
            SentimentBatch with social media sentiment analysis
        """
        texts = []
        source_types = []
        source_names = []
        
        for post in social_data:
            content = post.get('content', '')
            platform = post.get('platform', 'general').lower()
            
            if content:
                texts.append(content)
                source_types.append('social_media')
                source_names.append(platform)
        
        return self.analyze_batch(texts, source_types, source_names, market_context)
    
    def analyze_financial_reports(
        self,
        report_data: List[Dict[str, Any]],
        market_context: Optional[MarketContext] = None
    ) -> SentimentBatch:
        """
        Analyze sentiment of financial reports
        
        Args:
            report_data: List of financial reports
            market_context: Current market context
            
        Returns:
            SentimentBatch with financial report sentiment analysis
        """
        texts = []
        source_types = []
        source_names = []
        
        for report in report_data:
            content = report.get('content', '')
            report_type = report.get('type', 'general').lower()
            
            if content:
                texts.append(content)
                source_types.append('financial_report')
                source_names.append(report_type)
        
        return self.analyze_batch(texts, source_types, source_names, market_context)
    
    def analyze_market_commentary(
        self,
        commentary_data: List[Dict[str, Any]],
        market_context: Optional[MarketContext] = None
    ) -> SentimentBatch:
        """
        Analyze sentiment of market commentary
        
        Args:
            commentary_data: List of market commentary pieces
            market_context: Current market context
            
        Returns:
            SentimentBatch with market commentary sentiment analysis
        """
        texts = []
        source_types = []
        source_names = []
        
        for commentary in commentary_data:
            content = commentary.get('content', '')
            author_type = commentary.get('author_type', 'general').lower()
            
            if content:
                texts.append(content)
                source_types.append('market_commentary')
                source_names.append(author_type)
        
        return self.analyze_batch(texts, source_types, source_names, market_context)
    
    def get_temporal_sentiment(
        self,
        sentiment_results: List[SentimentResult],
        time_window: timedelta = timedelta(hours=24)
    ) -> Dict[str, Any]:
        """
        Analyze temporal sentiment trends
        
        Args:
            sentiment_results: List of sentiment results
            time_window: Time window for trend analysis
            
        Returns:
            Dictionary with temporal sentiment analysis
        """
        if not sentiment_results:
            return {'trend': 'neutral', 'change': 0.0, 'volatility': 0.0}
        
        # Sort by timestamp
        sorted_results = sorted(sentiment_results, key=lambda x: x.timestamp)
        
        # Group by time windows
        now = datetime.now()
        window_start = now - time_window
        
        recent_results = [
            r for r in sorted_results 
            if r.timestamp >= window_start
        ]
        
        if len(recent_results) < 2:
            return {'trend': 'insufficient_data', 'change': 0.0, 'volatility': 0.0}
        
        # Calculate sentiment over time
        timestamps = [r.timestamp for r in recent_results]
        scores = [r.weighted_score for r in recent_results]
        
        # Calculate trend
        if len(scores) >= 2:
            recent_avg = np.mean(scores[-3:]) if len(scores) >= 3 else scores[-1]
            earlier_avg = np.mean(scores[:-3]) if len(scores) > 3 else scores[0]
            change = recent_avg - earlier_avg
            
            # Determine trend
            if change > 0.1:
                trend = 'improving'
            elif change < -0.1:
                trend = 'declining'
            else:
                trend = 'stable'
            
            # Calculate volatility
            volatility = np.std(scores)
        else:
            trend = 'neutral'
            change = 0.0
            volatility = 0.0
        
        return {
            'trend': trend,
            'change': change,
            'volatility': volatility,
            'data_points': len(recent_results),
            'time_window_hours': time_window.total_seconds() / 3600
        }
    
    def generate_composite_score(
        self,
        sentiment_batches: List[SentimentBatch],
        weights: Optional[Dict[str, float]] = None
    ) -> Dict[str, float]:
        """
        Generate composite sentiment score from multiple sources
        
        Args:
            sentiment_batches: List of sentiment batches from different sources
            weights: Custom weights for different source types
            
        Returns:
            Composite sentiment score and breakdown
        """
        if not sentiment_batches:
            return {'composite_score': 0.0, 'confidence': 0.0, 'breakdown': {}}
        
        # Default weights
        default_weights = {
            'news': 0.4,
            'social_media': 0.1,
            'financial_report': 0.3,
            'market_commentary': 0.2
        }
        
        if weights:
            default_weights.update(weights)
        
        composite_score = 0.0
        total_weight = 0.0
        breakdown = {}
        
        for batch in sentiment_batches:
            if batch.results:
                source_type = batch.results[0].source_type
                weight = default_weights.get(source_type, 0.1)
                
                # Calculate weighted contribution
                source_score = batch.aggregated_sentiment
                source_confidence = batch.confidence
                
                contribution = source_score * source_confidence * weight
                composite_score += contribution
                total_weight += weight
                
                breakdown[source_type] = {
                    'score': source_score,
                    'confidence': source_confidence,
                    'weight': weight,
                    'contribution': contribution
                }
        
        # Normalize by total weight
        if total_weight > 0:
            composite_score /= total_weight
        
        # Calculate overall confidence
        if sentiment_batches:
            overall_confidence = np.mean([b.confidence for b in sentiment_batches])
        else:
            overall_confidence = 0.0
        
        return {
            'composite_score': composite_score,
            'confidence': overall_confidence,
            'breakdown': breakdown,
            'signal_strength': abs(composite_score) * overall_confidence
        }
    
    def save_results(
        self,
        sentiment_batch: SentimentBatch,
        filename: Optional[str] = None,
        include_raw_text: bool = False
    ) -> str:
        """
        Save sentiment analysis results to JSON file
        
        Args:
            sentiment_batch: SentimentBatch to save
            filename: Custom filename (optional)
            include_raw_text: Whether to include raw text in output
            
        Returns:
            Path to saved file
        """
        if filename is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"sentiment_scores_{timestamp}.json"
        
        filepath = os.path.join(self.output_dir, filename)
        
        # Prepare results for JSON serialization
        results_data = []
        for result in sentiment_batch.results:
            result_dict = asdict(result)
            result_dict['timestamp'] = result.timestamp.isoformat()
            
            if not include_raw_text:
                # Truncate or remove raw text to save space
                result_dict['text'] = result.text[:100] + '...' if len(result.text) > 100 else result.text
            
            results_data.append(result_dict)
        
        output_data = {
            'timestamp': sentiment_batch.timestamp.isoformat(),
            'aggregated_sentiment': sentiment_batch.aggregated_sentiment,
            'confidence': sentiment_batch.confidence,
            'market_impact': sentiment_batch.market_impact,
            'results_count': len(sentiment_batch.results),
            'results': results_data,
            'model_info': {
                'model_type': self.model_type,
                'device': self.device,
                'batch_size': self.batch_size
            }
        }
        
        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(output_data, f, indent=2, ensure_ascii=False)
            
            logger.info(f"Results saved to {filepath}")
            return filepath
            
        except Exception as e:
            logger.error(f"Failed to save results: {str(e)}")
            raise
    
    def clear_cache(self) -> None:
        """Clear model cache to free memory"""
        self._model_cache.clear()
        logger.info("Model cache cleared")
    
    def get_model_info(self) -> Dict[str, Any]:
        """Get information about the loaded model"""
        return {
            'model_type': self.model_type,
            'model_name': self.MODELS[self.model_type]['name'],
            'device': self.device,
            'batch_size': self.batch_size,
            'max_length': self.max_length,
            'cached_models': len(self._model_cache),
            'memory_usage': self._get_memory_usage()
        }
    
    def _get_memory_usage(self) -> Dict[str, float]:
        """Get memory usage information"""
        try:
            if torch.cuda.is_available():
                return {
                    'gpu_memory_allocated': torch.cuda.memory_allocated() / 1024**3,  # GB
                    'gpu_memory_reserved': torch.cuda.memory_reserved() / 1024**3   # GB
                }
            else:
                return {'cpu_memory': 0.0}  # Would need psutil for CPU memory
        except Exception:
            return {'memory': 0.0}


# Utility functions

def create_market_context(
    market_trend: str = 'sideways',
    volatility: float = 0.2,
    volume: int = 1000000,
    market_phase: str = 'consolidation',
    sector_sentiment: Optional[Dict[str, float]] = None
) -> MarketContext:
    """
    Create a MarketContext object
    
    Args:
        market_trend: Overall market trend
        volatility: Market volatility level
        volume: Trading volume
        market_phase: Current market phase
        sector_sentiment: Sector-specific sentiment scores
        
    Returns:
        MarketContext object
    """
    return MarketContext(
        market_trend=market_trend,
        volatility=volatility,
        volume=volume,
        market_phase=market_phase,
        sector_sentiment=sector_sentiment or {}
    )


def load_sentiment_results(filepath: str) -> Dict[str, Any]:
    """
    Load sentiment analysis results from JSON file
    
    Args:
        filepath: Path to JSON file
        
    Returns:
        Loaded sentiment results
    """
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"Failed to load sentiment results: {str(e)}")
        raise


# Example usage and testing
if __name__ == "__main__":
    # Example usage
    logging.basicConfig(level=logging.INFO)
    
    # Initialize model
    sentiment_model = SentimentModel(model_type='finbert')
    
    # Example texts
    test_texts = [
        "Apple reports strong Q4 earnings, beating analyst expectations",
        "Tesla stock plunges 10% amid production concerns",
        "Federal Reserve hints at possible interest rate cuts",
        "Bitcoin reaches new all-time high as institutional adoption grows"
    ]
    
    # Create market context
    market_context = create_market_context(
        market_trend='bullish',
        volatility=0.15,
        market_phase='growth'
    )
    
    # Analyze sentiment
    results = sentiment_model.analyze_batch(
        test_texts,
        market_context=market_context
    )
    
    # Print results
    print(f"Aggregated Sentiment: {results.aggregated_sentiment:.3f}")
    print(f"Confidence: {results.confidence:.3f}")
    print(f"Market Impact: {results.market_impact}")
    
    for result in results.results:
        print(f"\nText: {result.text[:50]}...")
        print(f"Sentiment: {result.sentiment} (confidence: {result.confidence:.3f})")
        print(f"Trading Signal: {result.trading_signal}")
    
    # Save results
    saved_file = sentiment_model.save_results(results)
    print(f"\nResults saved to: {saved_file}")