"""
Sentiment Provider Abstraction Layer — replaces NewsAPI + Finviz with
premium crypto-native providers: LunarCrush, Santiment, CryptoPanic.

Implements v5.1 Section 4 requirements:
- Replace NewsAPI (1K req/month) + Finviz scraping with premium providers
- Provider abstraction layer with automatic failover
- Validation: 7-day continuous run, <0.5% data gaps

Architecture:
- SentimentProvider ABC defines the uniform contract
- LunarCrushProvider (social sentiment)
- SantimentProvider (on-chain + social, GraphQL)
- CryptoPanicProvider (news aggregation)
- NewsAPIProvider / FinvizProvider (legacy adapters, disabled by default)
- ProviderManager routes requests with automatic failover
- DataGapMonitor tracks coverage for the <0.5% gap requirement

Usage:
    manager = ProviderManager(config)
    articles = await manager.fetch_news("SOLUSDT", since=now - 3600)
    social = await manager.fetch_social_sentiment("SOLUSDT")
    onchain = await manager.fetch_onchain_metrics("SOLUSDT")
    health = manager.get_provider_health()
"""

import asyncio
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

logger = logging.getLogger(__name__)

try:
    import aiohttp
    _HAS_AIOHTTP = True
except ImportError:
    aiohttp = None
    _HAS_AIOHTTP = False


@dataclass
class NormalizedArticle:
    """Normalized news article from any provider."""
    title: str
    url: str
    source: str
    provider: str
    published_at: datetime
    category: str = "crypto"
    sentiment_score: float = 0.0
    relevance_score: float = 0.0
    symbols: List[str] = field(default_factory=list)
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SocialSentiment:
    """Normalized social sentiment data from any provider."""
    symbol: str
    provider: str
    timestamp: datetime
    sentiment_score: float  # -1 to 1
    social_volume: int = 0
    social_dominance: float = 0.0
    galaxy_score: Optional[float] = None
    altcoin_rank: Optional[int] = None
    interactions: int = 0
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class OnchainMetrics:
    """Normalized on-chain metrics from any provider."""
    symbol: str
    provider: str
    timestamp: datetime
    exchange_flow_usd: float = 0.0
    active_addresses: int = 0
    mvrv_ratio: Optional[float] = None
    nvt_ratio: Optional[float] = None
    transaction_count: int = 0
    extra: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ProviderHealth:
    """Health status for a single provider."""
    name: str
    enabled: bool
    priority: int
    status: str  # "healthy", "degraded", "circuit_open", "disabled"
    last_success: Optional[datetime] = None
    last_failure: Optional[datetime] = None
    consecutive_failures: int = 0
    quota_used: int = 0
    quota_limit: int = 0
    avg_latency_ms: float = 0.0
    data_gap_count: int = 0
    data_gap_pct: float = 0.0


class SentimentProvider(ABC):
    """Abstract base class for sentiment/news data providers."""

    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def category(self) -> str: ...

    @property
    @abstractmethod
    def priority(self) -> int: ...

    @abstractmethod
    async def fetch_news(self, symbol: str, since: Optional[datetime] = None,
                         limit: int = 50) -> List[NormalizedArticle]: ...

    @abstractmethod
    async def fetch_social_sentiment(self, symbol: str) -> Optional[SocialSentiment]: ...

    @abstractmethod
    async def fetch_onchain_metrics(self, symbol: str) -> Optional[OnchainMetrics]: ...

    @abstractmethod
    async def health_check(self) -> bool: ...


class LunarCrushProvider(SentimentProvider):
    """LunarCrush — social sentiment for crypto assets.

    API: https://api.lunarcrush.com/v2
    Provides: galaxy score, altcoin rank, social volume, sentiment.
    Rate limit: varies by plan (free tier: 500 req/day).
    """

    def __init__(self, api_key: str = "", base_url: str = "https://api.lunarcrush.com/v2",
                 timeout: int = 15, priority: int = 1):
        self._api_key = api_key
        self._base_url = base_url
        self._timeout = timeout
        self._priority = priority
        self._enabled = bool(api_key)
        self._quota_used = 0
        self._quota_limit = 500  # free tier
        self._consecutive_failures = 0
        self._circuit_open = False
        self._circuit_threshold = 5
        self._last_success: Optional[datetime] = None
        self._last_failure: Optional[datetime] = None

    @property
    def name(self) -> str:
        return "lunarcrush"

    @property
    def category(self) -> str:
        return "social"

    @property
    def priority(self) -> int:
        return self._priority

    async def fetch_news(self, symbol: str, since: Optional[datetime] = None,
                         limit: int = 50) -> List[NormalizedArticle]:
        return []  # LunarCrush is social, not news

    async def fetch_social_sentiment(self, symbol: str) -> Optional[SocialSentiment]:
        if not self._enabled or self._circuit_open:
            return None

        if not _HAS_AIOHTTP:
            logger.warning("aiohttp not available — LunarCrush fetch skipped")
            return None

        params = {
            "key": self._api_key,
            "symbol": symbol,
            "data": "meta",
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self._base_url}", params=params,
                    timeout=aiohttp.ClientTimeout(total=self._timeout),
                ) as resp:
                    if resp.status != 200:
                        self._record_failure()
                        return None
                    data = await resp.json()

            self._record_success()
            self._quota_used += 1

            if not data.get("data"):
                return None

            d = data["data"]
            return SocialSentiment(
                symbol=symbol,
                provider=self.name,
                timestamp=datetime.now(timezone.utc),
                sentiment_score=float(d.get("sentiment", 0)) / 100.0,
                social_volume=int(d.get("social_volume_24h", 0)),
                social_dominance=float(d.get("social_dominance", 0)),
                galaxy_score=float(d.get("galaxy_score", 0)),
                altcoin_rank=int(d.get("altcoin_rank", 0)) if d.get("altcoin_rank") else None,
                interactions=int(d.get("social_interactions_24h", 0)),
            )
        except Exception as e:
            logger.warning("LunarCrush fetch failed for %s: %s", symbol, e)
            self._record_failure()
            return None

    async def fetch_onchain_metrics(self, symbol: str) -> Optional[OnchainMetrics]:
        return None  # LunarCrush is social, not on-chain

    async def health_check(self) -> bool:
        return self._enabled and not self._circuit_open

    def _record_success(self):
        self._consecutive_failures = 0
        self._circuit_open = False
        self._last_success = datetime.now(timezone.utc)

    def _record_failure(self):
        self._consecutive_failures += 1
        self._last_failure = datetime.now(timezone.utc)
        if self._consecutive_failures >= self._circuit_threshold:
            self._circuit_open = True
            logger.warning("LunarCrush circuit breaker opened after %d failures",
                           self._consecutive_failures)

    def get_health(self) -> ProviderHealth:
        status = "disabled"
        if self._enabled:
            status = "circuit_open" if self._circuit_open else (
                "degraded" if self._consecutive_failures > 0 else "healthy"
            )
        return ProviderHealth(
            name=self.name, enabled=self._enabled, priority=self._priority,
            status=status, last_success=self._last_success, last_failure=self._last_failure,
            consecutive_failures=self._consecutive_failures,
            quota_used=self._quota_used, quota_limit=self._quota_limit,
        )


class SantimentProvider(SentimentProvider):
    """Santiment — on-chain + social metrics via GraphQL API.

    API: https://api.santiment.net/graphql
    Provides: exchange flow, MVRV, NVT, active addresses, social volume.
    Rate limit: varies by plan.
    """

    def __init__(self, api_key: str = "", base_url: str = "https://api.santiment.net/graphql",
                 timeout: int = 15, priority: int = 2):
        self._api_key = api_key
        self._base_url = base_url
        self._timeout = timeout
        self._priority = priority
        self._enabled = bool(api_key)
        self._consecutive_failures = 0
        self._circuit_open = False
        self._circuit_threshold = 5
        self._last_success: Optional[datetime] = None
        self._last_failure: Optional[datetime] = None

    @property
    def name(self) -> str:
        return "santiment"

    @property
    def category(self) -> str:
        return "onchain"

    @property
    def priority(self) -> int:
        return self._priority

    async def fetch_news(self, symbol: str, since: Optional[datetime] = None,
                         limit: int = 50) -> List[NormalizedArticle]:
        return []  # Santiment is on-chain, not news

    async def fetch_social_sentiment(self, symbol: str) -> Optional[SocialSentiment]:
        if not self._enabled or self._circuit_open:
            return None

        if not _HAS_AIOHTTP:
            return None

        # Map trading symbol to Santiment slug
        slug = self._symbol_to_slug(symbol)
        query = """
        query {
          getMetric(metric: "social_volume_total") {
            timeseriesData(slug: "%s", from: "utc_now-1h", to: "utc_now", interval: "1h") {
              datetime value
            }
          }
        }
        """ % slug

        try:
            headers = {"Authorization": f"Bearer {self._api_key}"}
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self._base_url, json={"query": query},
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=self._timeout),
                ) as resp:
                    if resp.status != 200:
                        self._record_failure()
                        return None
                    data = await resp.json()

            self._record_success()

            ts_data = data.get("data", {}).get("getMetric", {}).get("timeseriesData", [])
            if not ts_data:
                return None

            latest = ts_data[-1]
            return SocialSentiment(
                symbol=symbol,
                provider=self.name,
                timestamp=datetime.now(timezone.utc),
                sentiment_score=0.0,
                social_volume=int(latest.get("value", 0)),
            )
        except Exception as e:
            logger.warning("Santiment social fetch failed for %s: %s", symbol, e)
            self._record_failure()
            return None

    async def fetch_onchain_metrics(self, symbol: str) -> Optional[OnchainMetrics]:
        if not self._enabled or self._circuit_open:
            return None

        if not _HAS_AIOHTTP:
            return None

        slug = self._symbol_to_slug(symbol)
        query = """
        query {
          exchangeFlow: getMetric(metric: "exchange_balance") {
            timeseriesData(slug: "%s", from: "utc_now-1h", to: "utc_now", interval: "1h") {
              datetime value
            }
          }
          activeAddresses: getMetric(metric: "active_addresses_24h") {
            timeseriesData(slug: "%s", from: "utc_now-1h", to: "utc_now", interval: "1h") {
              datetime value
            }
          }
          mvrv: getMetric(metric: "mvrv") {
            timeseriesData(slug: "%s", from: "utc_now-1h", to: "utc_now", interval: "1h") {
              datetime value
            }
          }
        }
        """ % (slug, slug, slug)

        try:
            headers = {"Authorization": f"Bearer {self._api_key}"}
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self._base_url, json={"query": query},
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=self._timeout),
                ) as resp:
                    if resp.status != 200:
                        self._record_failure()
                        return None
                    data = await resp.json()

            self._record_success()

            metrics = data.get("data", {})
            flow_data = metrics.get("exchangeFlow", {}).get("timeseriesData", [])
            addr_data = metrics.get("activeAddresses", {}).get("timeseriesData", [])
            mvrv_data = metrics.get("mvrv", {}).get("timeseriesData", [])

            return OnchainMetrics(
                symbol=symbol,
                provider=self.name,
                timestamp=datetime.now(timezone.utc),
                exchange_flow_usd=float(flow_data[-1].get("value", 0)) if flow_data else 0.0,
                active_addresses=int(addr_data[-1].get("value", 0)) if addr_data else 0,
                mvrv_ratio=float(mvrv_data[-1].get("value", 0)) if mvrv_data else None,
            )
        except Exception as e:
            logger.warning("Santiment onchain fetch failed for %s: %s", symbol, e)
            self._record_failure()
            return None

    async def health_check(self) -> bool:
        return self._enabled and not self._circuit_open

    def _symbol_to_slug(self, symbol: str) -> str:
        """Map trading symbol to Santiment slug (e.g., SOLUSDT -> solana)."""
        slug_map = {
            "SOLUSDT": "solana",
            "XRPUSDT": "ripple",
            "SUIUSDT": "sui",
            "DOTUSDT": "polkadot",
            "ADAUSDT": "cardano",
            "XLMUSDT": "stellar",
        }
        return slug_map.get(symbol, symbol.lower().replace("usdt", ""))

    def _record_success(self):
        self._consecutive_failures = 0
        self._circuit_open = False
        self._last_success = datetime.now(timezone.utc)

    def _record_failure(self):
        self._consecutive_failures += 1
        self._last_failure = datetime.now(timezone.utc)
        if self._consecutive_failures >= self._circuit_threshold:
            self._circuit_open = True
            logger.warning("Santiment circuit breaker opened")

    def get_health(self) -> ProviderHealth:
        status = "disabled"
        if self._enabled:
            status = "circuit_open" if self._circuit_open else (
                "degraded" if self._consecutive_failures > 0 else "healthy"
            )
        return ProviderHealth(
            name=self.name, enabled=self._enabled, priority=self._priority,
            status=status, last_success=self._last_success, last_failure=self._last_failure,
            consecutive_failures=self._consecutive_failures,
        )


class CryptoPanicProvider(SentimentProvider):
    """CryptoPanic — crypto news aggregation.

    API: https://cryptopanic.com/api/v1/
    Provides: news articles with sentiment votes (bullish/bearish).
    Rate limit: free tier 200 req/hour, Pro tier higher.
    """

    def __init__(self, auth_token: str = "", base_url: str = "https://cryptopanic.com/api/v1",
                 timeout: int = 15, priority: int = 1):
        self._auth_token = auth_token
        self._base_url = base_url
        self._timeout = timeout
        self._priority = priority
        self._enabled = bool(auth_token)
        self._consecutive_failures = 0
        self._circuit_open = False
        self._circuit_threshold = 5
        self._last_success: Optional[datetime] = None
        self._last_failure: Optional[datetime] = None

    @property
    def name(self) -> str:
        return "cryptopanic"

    @property
    def category(self) -> str:
        return "news"

    @property
    def priority(self) -> int:
        return self._priority

    async def fetch_news(self, symbol: str, since: Optional[datetime] = None,
                         limit: int = 50) -> List[NormalizedArticle]:
        if not self._enabled or self._circuit_open:
            return []

        if not _HAS_AIOHTTP:
            return []

        # CryptoPanic uses filter=currencies with currency codes (e.g., BTC)
        currency = symbol.replace("USDT", "")
        params = {
            "auth_token": self._auth_token,
            "currencies": currency,
            "kind": "news",
            "filter": "hot",
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self._base_url}/posts/", params=params,
                    timeout=aiohttp.ClientTimeout(total=self._timeout),
                ) as resp:
                    if resp.status != 200:
                        self._record_failure()
                        return []
                    data = await resp.json()

            self._record_success()

            articles: List[NormalizedArticle] = []
            for item in data.get("results", [])[:limit]:
                votes = item.get("votes", {})
                bullish = votes.get("positive", 0)
                bearish = votes.get("negative", 0)
                total = max(1, bullish + bearish)
                sentiment = (bullish - bearish) / total

                articles.append(NormalizedArticle(
                    title=item.get("title", ""),
                    url=item.get("url", ""),
                    source=item.get("source", {}).get("domain", "cryptopanic"),
                    provider=self.name,
                    published_at=datetime.fromisoformat(
                        item.get("published_at", datetime.now(timezone.utc).isoformat()).replace("Z", "+00:00")
                    ) if item.get("published_at") else datetime.now(timezone.utc),
                    sentiment_score=sentiment,
                    relevance_score=min(1.0, (bullish + bearish) / 20.0),
                    symbols=[symbol],
                    extra={"bullish_votes": bullish, "bearish_votes": bearish},
                ))

            return articles
        except Exception as e:
            logger.warning("CryptoPanic fetch failed for %s: %s", symbol, e)
            self._record_failure()
            return []

    async def fetch_social_sentiment(self, symbol: str) -> Optional[SocialSentiment]:
        return None  # CryptoPanic is news, not social

    async def fetch_onchain_metrics(self, symbol: str) -> Optional[OnchainMetrics]:
        return None  # CryptoPanic is news, not on-chain

    async def health_check(self) -> bool:
        return self._enabled and not self._circuit_open

    def _record_success(self):
        self._consecutive_failures = 0
        self._circuit_open = False
        self._last_success = datetime.now(timezone.utc)

    def _record_failure(self):
        self._consecutive_failures += 1
        self._last_failure = datetime.now(timezone.utc)
        if self._consecutive_failures >= self._circuit_threshold:
            self._circuit_open = True
            logger.warning("CryptoPanic circuit breaker opened")

    def get_health(self) -> ProviderHealth:
        status = "disabled"
        if self._enabled:
            status = "circuit_open" if self._circuit_open else (
                "degraded" if self._consecutive_failures > 0 else "healthy"
            )
        return ProviderHealth(
            name=self.name, enabled=self._enabled, priority=self._priority,
            status=status, last_success=self._last_success, last_failure=self._last_failure,
            consecutive_failures=self._consecutive_failures,
        )


class DataGapMonitor:
    """Monitors data gaps for the <0.5% gap requirement.

    Tracks expected vs received timestamps per symbol per channel.
    Computes gap percentage over a rolling window.
    """

    def __init__(self, expected_interval_seconds: int = 300, max_gap_pct: float = 0.005):
        self._expected_interval = expected_interval_seconds
        self._max_gap_pct = max_gap_pct
        self._fetch_history: Dict[str, List[Tuple[datetime, bool]]] = {}

    def record_fetch(self, symbol: str, channel: str, success: bool):
        key = f"{symbol}:{channel}"
        ts = datetime.now(timezone.utc)
        if key not in self._fetch_history:
            self._fetch_history[key] = []
        self._fetch_history[key].append((ts, success))
        # Keep only last 24 hours
        cutoff = ts.timestamp() - 86400
        self._fetch_history[key] = [
            (t, s) for t, s in self._fetch_history[key] if t.timestamp() > cutoff
        ]

    def get_gap_pct(self, symbol: str, channel: str) -> float:
        key = f"{symbol}:{channel}"
        history = self._fetch_history.get(key, [])
        if not history:
            return 0.0
        failures = sum(1 for _, s in history if not s)
        return failures / len(history)

    def is_within_threshold(self, symbol: str, channel: str) -> bool:
        return self.get_gap_pct(symbol, channel) <= self._max_gap_pct

    def get_status(self) -> Dict[str, Any]:
        return {
            "expected_interval_seconds": self._expected_interval,
            "max_gap_pct": self._max_gap_pct,
            "monitored_keys": list(self._fetch_history.keys()),
            "gaps": {
                key: {
                    "total_fetches": len(history),
                    "failures": sum(1 for _, s in history if not s),
                    "gap_pct": sum(1 for _, s in history if not s) / max(1, len(history)),
                    "within_threshold": self.is_within_threshold(*key.split(":")),
                }
                for key, history in self._fetch_history.items()
            },
        }


class ProviderManager:
    """Provider abstraction layer with automatic failover.

    Routes requests to providers based on category and priority.
    On failure, automatically falls back to the next provider in the chain.
    """

    def __init__(self, config: Optional[Dict] = None):
        self._providers: Dict[str, SentimentProvider] = {}
        self._gap_monitor = DataGapMonitor()
        self._config = config or {}
        self._initialize_providers()

    def _initialize_providers(self):
        """Initialize providers from config.

        Free providers (CoinGecko, Fear&Greed, RSS, CryptoCompare) are
        enabled by default with no API key required. Premium providers
        (LunarCrush, Santiment, CryptoPanic) need API keys.
        """
        providers_cfg = self._config.get("sentiment_providers", {})

        # --- FREE PROVIDERS (enabled by default, no key needed) ---

        # CoinGecko — free social + market data
        cg_cfg = providers_cfg.get("coingecko", {})
        if cg_cfg.get("enabled", True):  # default: enabled
            self._providers["coingecko"] = CoinGeckoProvider(
                priority=cg_cfg.get("priority", 1),
                timeout=cg_cfg.get("timeout", 15),
            )

        # Fear & Greed Index — free market sentiment
        fg_cfg = providers_cfg.get("fear_greed", {})
        if fg_cfg.get("enabled", True):  # default: enabled
            self._providers["fear_greed"] = FearGreedProvider(
                priority=fg_cfg.get("priority", 1),
                timeout=fg_cfg.get("timeout", 10),
            )

        # RSS News feeds — free news from CoinDesk/CoinTelegraph/Bitcoin.com
        rss_cfg = providers_cfg.get("rss_news", {})
        if rss_cfg.get("enabled", True):  # default: enabled
            self._providers["rss_news"] = RSSNewsProvider(
                priority=rss_cfg.get("priority", 2),
                timeout=rss_cfg.get("timeout", 15),
            )

        # CryptoCompare — free news API
        cc_cfg = providers_cfg.get("cryptocompare", {})
        if cc_cfg.get("enabled", True):  # default: enabled
            self._providers["cryptocompare"] = CryptoCompareProvider(
                priority=cc_cfg.get("priority", 1),
                timeout=cc_cfg.get("timeout", 15),
            )

        # --- PREMIUM PROVIDERS (need API keys, disabled by default) ---

        # LunarCrush
        lc_cfg = providers_cfg.get("lunarcrush", {})
        if lc_cfg.get("enabled", False) and lc_cfg.get("api_key", ""):
            self._providers["lunarcrush"] = LunarCrushProvider(
                api_key=lc_cfg["api_key"],
                priority=lc_cfg.get("priority", 1),
                timeout=lc_cfg.get("timeout", 15),
            )

        # Santiment
        san_cfg = providers_cfg.get("santiment", {})
        if san_cfg.get("enabled", False) and san_cfg.get("api_key", ""):
            self._providers["santiment"] = SantimentProvider(
                api_key=san_cfg["api_key"],
                priority=san_cfg.get("priority", 2),
                timeout=san_cfg.get("timeout", 15),
            )

        # CryptoPanic (premium — needs auth token)
        cp_cfg = providers_cfg.get("cryptopanic", {})
        if cp_cfg.get("enabled", False) and cp_cfg.get("auth_token", ""):
            self._providers["cryptopanic"] = CryptoPanicProvider(
                auth_token=cp_cfg["auth_token"],
                priority=cp_cfg.get("priority", 1),
                timeout=cp_cfg.get("timeout", 15),
            )

        logger.info("ProviderManager initialized with providers: %s", list(self._providers.keys()))

    def _get_sorted_providers(self, category: str) -> List[SentimentProvider]:
        """Get providers for a category, sorted by priority."""
        providers = [p for p in self._providers.values() if p.category == category or p.category == "all"]
        return sorted(providers, key=lambda p: p.priority)

    async def fetch_news(self, symbol: str, since: Optional[datetime] = None,
                         limit: int = 50) -> List[NormalizedArticle]:
        """Fetch news with automatic failover across providers."""
        all_articles: List[NormalizedArticle] = []
        for provider in self._get_sorted_providers("news"):
            try:
                articles = await provider.fetch_news(symbol, since=since, limit=limit)
                self._gap_monitor.record_fetch(symbol, "news", len(articles) > 0)
                all_articles.extend(articles)
                if articles:
                    break  # Got data from this provider
            except Exception as e:
                logger.warning("Provider %s failed for news: %s", provider.name, e)
                self._gap_monitor.record_fetch(symbol, "news", False)
        return all_articles

    async def fetch_social_sentiment(self, symbol: str) -> Optional[SocialSentiment]:
        """Fetch social sentiment with failover."""
        for provider in self._get_sorted_providers("social"):
            try:
                result = await provider.fetch_social_sentiment(symbol)
                self._gap_monitor.record_fetch(symbol, "social", result is not None)
                if result:
                    return result
            except Exception as e:
                logger.warning("Provider %s failed for social: %s", provider.name, e)
                self._gap_monitor.record_fetch(symbol, "social", False)
        return None

    async def fetch_onchain_metrics(self, symbol: str) -> Optional[OnchainMetrics]:
        """Fetch on-chain metrics with failover."""
        for provider in self._get_sorted_providers("onchain"):
            try:
                result = await provider.fetch_onchain_metrics(symbol)
                self._gap_monitor.record_fetch(symbol, "onchain", result is not None)
                if result:
                    return result
            except Exception as e:
                logger.warning("Provider %s failed for onchain: %s", provider.name, e)
                self._gap_monitor.record_fetch(symbol, "onchain", False)
        return None

    async def fetch_all(self, symbol: str) -> Dict[str, Any]:
        """Fetch all available data for a symbol in parallel."""
        news_task = asyncio.create_task(self.fetch_news(symbol))
        social_task = asyncio.create_task(self.fetch_social_sentiment(symbol))
        onchain_task = asyncio.create_task(self.fetch_onchain_metrics(symbol))

        news, social, onchain = await asyncio.gather(news_task, social_task, onchain_task)

        return {
            "symbol": symbol,
            "news": news,
            "social_sentiment": social,
            "onchain_metrics": onchain,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    def get_provider_health(self) -> Dict[str, ProviderHealth]:
        """Get health status for all providers."""
        return {name: p.get_health() for name, p in self._providers.items() if hasattr(p, "get_health")}

    def get_data_gap_status(self) -> Dict[str, Any]:
        """Get data gap monitoring status."""
        return self._gap_monitor.get_status()

    def get_status(self) -> Dict[str, Any]:
        return {
            "providers": list(self._providers.keys()),
            "provider_health": {
                name: {
                    "enabled": h.enabled,
                    "status": h.status,
                    "priority": h.priority,
                    "consecutive_failures": h.consecutive_failures,
                    "last_success": h.last_success.isoformat() if h.last_success else None,
                }
                for name, h in self.get_provider_health().items()
            },
            "data_gaps": self.get_data_gap_status(),
        }


# ──────────────────────────────────────────────
# FREE PROVIDERS — no API key, no registration required
# ──────────────────────────────────────────────


class CoinGeckoProvider(SentimentProvider):
    """CoinGecko — completely free API, no key needed.

    Provides: market data, social trends, community sentiment.
    Rate limit: 10-30 req/min (free tier, no key).
    URL: https://api.coingecko.com/api/v3
    """

    def __init__(self, base_url: str = "https://api.coingecko.com/api/v3",
                 timeout: int = 15, priority: int = 1):
        self._base_url = base_url
        self._timeout = timeout
        self._priority = priority
        self._enabled = True  # always enabled — it's free
        self._consecutive_failures = 0
        self._circuit_open = False
        self._circuit_threshold = 10  # higher threshold for free provider
        self._last_success: Optional[datetime] = None
        self._last_failure: Optional[datetime] = None

        # Map our symbols to CoinGecko coin IDs
        self._COIN_IDS = {
            "SOLUSDT": "solana",
            "XRPUSDT": "ripple",
            "SUIUSDT": "sui",
            "DOTUSDT": "polkadot",
            "ADAUSDT": "cardano",
            "XLMUSDT": "stellar",
        }

    @property
    def name(self) -> str:
        return "coingecko"

    @property
    def category(self) -> str:
        return "all"  # provides both social and market data

    @property
    def priority(self) -> int:
        return self._priority

    async def fetch_news(self, symbol: str, since: Optional[datetime] = None,
                         limit: int = 50) -> List[NormalizedArticle]:
        return []  # CoinGecko doesn't provide news articles

    async def fetch_social_sentiment(self, symbol: str) -> Optional[SocialSentiment]:
        if not self._enabled or self._circuit_open:
            return None

        coin_id = self._COIN_IDS.get(symbol)
        if not coin_id:
            return None

        if not _HAS_AIOHTTP:
            return None

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self._base_url}/coins/{coin_id}",
                    params={"localization": "false", "tickers": "false",
                            "market_data": "false", "community_data": "true",
                            "developer_data": "false", "sparkline": "false"},
                    timeout=aiohttp.ClientTimeout(total=self._timeout),
                ) as resp:
                    if resp.status != 200:
                        self._record_failure()
                        return None
                    data = await resp.json()

            self._record_success()

            community = data.get("community_data", {})
            # CoinGecko provides social media metrics
            twitter_followers = int(community.get("twitter_followers", 0) or 0)
            reddit_subscribers = int(community.get("reddit_subscribers", 0) or 0)
            reddit_avg_posts = float(community.get("reddit_average_posts_48h", 0) or 0)
            reddit_avg_comments = float(community.get("reddit_average_comments_48h", 0) or 0)
            reddit_accounts = int(community.get("reddit_accounts_active_48h", 0) or 0)

            # Derive a sentiment score from social activity
            # More activity = more engagement = higher sentiment proxy
            social_volume = reddit_avg_posts * 10 + reddit_avg_comments + reddit_accounts
            # Normalize: high activity is slightly bullish, low is neutral
            if social_volume > 0:
                sentiment_score = min(0.8, 0.3 + (social_volume / 500.0) * 0.3)
            else:
                sentiment_score = 0.0

            return SocialSentiment(
                symbol=symbol,
                provider=self.name,
                timestamp=datetime.now(timezone.utc),
                sentiment_score=sentiment_score,
                social_volume=int(social_volume),
                social_dominance=0.0,
                interactions=twitter_followers + reddit_subscribers,
                extra={
                    "twitter_followers": twitter_followers,
                    "reddit_subscribers": reddit_subscribers,
                    "reddit_active_48h": reddit_accounts,
                },
            )
        except Exception as e:
            logger.warning("CoinGecko social fetch failed for %s: %s", symbol, e)
            self._record_failure()
            return None

    async def fetch_onchain_metrics(self, symbol: str) -> Optional[OnchainMetrics]:
        # CoinGecko provides market data, not true on-chain
        # But we can use market cap and volume as proxies
        if not self._enabled or self._circuit_open:
            return None

        coin_id = self._COIN_IDS.get(symbol)
        if not coin_id:
            return None

        if not _HAS_AIOHTTP:
            return None

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self._base_url}/simple/price",
                    params={"ids": coin_id, "vs_currencies": "usd",
                            "include_market_cap": "true",
                            "include_24hr_vol": "true"},
                    timeout=aiohttp.ClientTimeout(total=self._timeout),
                ) as resp:
                    if resp.status != 200:
                        self._record_failure()
                        return None
                    data = await resp.json()

            self._record_success()

            coin_data = data.get(coin_id, {})
            market_cap = float(coin_data.get("usd_market_cap", 0) or 0)
            volume_24h = float(coin_data.get("usd_24h_vol", 0) or 0)

            # Volume / Market Cap ratio as a proxy for activity
            active_addresses = int(volume_24h / max(1, market_cap) * 10000) if market_cap else 0

            return OnchainMetrics(
                symbol=symbol,
                provider=self.name,
                timestamp=datetime.now(timezone.utc),
                exchange_flow_usd=volume_24h,
                active_addresses=active_addresses,
                extra={"market_cap_usd": market_cap, "volume_24h_usd": volume_24h},
            )
        except Exception as e:
            logger.warning("CoinGecko onchain fetch failed for %s: %s", symbol, e)
            self._record_failure()
            return None

    async def health_check(self) -> bool:
        return self._enabled and not self._circuit_open

    def _record_success(self):
        self._consecutive_failures = 0
        self._circuit_open = False
        self._last_success = datetime.now(timezone.utc)

    def _record_failure(self):
        self._consecutive_failures += 1
        self._last_failure = datetime.now(timezone.utc)
        if self._consecutive_failures >= self._circuit_threshold:
            self._circuit_open = True
            logger.warning("CoinGecko circuit breaker opened after %d failures",
                           self._consecutive_failures)

    def get_health(self) -> ProviderHealth:
        status = "circuit_open" if self._circuit_open else (
            "degraded" if self._consecutive_failures > 0 else "healthy"
        )
        return ProviderHealth(
            name=self.name, enabled=self._enabled, priority=self._priority,
            status=status, last_success=self._last_success, last_failure=self._last_failure,
            consecutive_failures=self._consecutive_failures,
        )


class FearGreedProvider(SentimentProvider):
    """Fear & Greed Index — completely free, no key needed.

    Provides: market-wide sentiment index (0-100).
    URL: https://api.alternative.me/fng/
    Rate limit: none (public API).
    """

    def __init__(self, base_url: str = "https://api.alternative.me/fng",
                 timeout: int = 10, priority: int = 1):
        self._base_url = base_url
        self._timeout = timeout
        self._priority = priority
        self._enabled = True
        self._consecutive_failures = 0
        self._circuit_open = False
        self._circuit_threshold = 10
        self._last_success: Optional[datetime] = None
        self._last_failure: Optional[datetime] = None

    @property
    def name(self) -> str:
        return "fear_greed"

    @property
    def category(self) -> str:
        return "all"

    @property
    def priority(self) -> int:
        return self._priority

    async def fetch_news(self, symbol: str, since: Optional[datetime] = None,
                         limit: int = 50) -> List[NormalizedArticle]:
        return []

    async def fetch_social_sentiment(self, symbol: str) -> Optional[SocialSentiment]:
        if not self._enabled or self._circuit_open:
            return None

        if not _HAS_AIOHTTP:
            return None

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self._base_url}/",
                    params={"limit": 1, "format": "json"},
                    timeout=aiohttp.ClientTimeout(total=self._timeout),
                ) as resp:
                    if resp.status != 200:
                        self._record_failure()
                        return None
                    data = await resp.json()

            self._record_success()

            fng_data = data.get("data", [{}])[0]
            value = int(fng_data.get("value", 50))
            classification = fng_data.get("value_classification", "Neutral")

            # Convert 0-100 scale to -1 to 1 sentiment score
            # Extreme Fear (0-25) = very bearish, Extreme Greed (75-100) = very bullish
            sentiment_score = (value - 50) / 50.0  # -1 to 1

            return SocialSentiment(
                symbol=symbol,
                provider=self.name,
                timestamp=datetime.now(timezone.utc),
                sentiment_score=sentiment_score,
                social_volume=0,
                social_dominance=0.0,
                extra={
                    "fear_greed_value": value,
                    "fear_greed_classification": classification,
                },
            )
        except Exception as e:
            logger.warning("Fear & Greed fetch failed: %s", e)
            self._record_failure()
            return None

    async def fetch_onchain_metrics(self, symbol: str) -> Optional[OnchainMetrics]:
        return None

    async def health_check(self) -> bool:
        return self._enabled and not self._circuit_open

    def _record_success(self):
        self._consecutive_failures = 0
        self._circuit_open = False
        self._last_success = datetime.now(timezone.utc)

    def _record_failure(self):
        self._consecutive_failures += 1
        self._last_failure = datetime.now(timezone.utc)
        if self._consecutive_failures >= self._circuit_threshold:
            self._circuit_open = True
            logger.warning("Fear & Greed circuit breaker opened")

    def get_health(self) -> ProviderHealth:
        status = "circuit_open" if self._circuit_open else (
            "degraded" if self._consecutive_failures > 0 else "healthy"
        )
        return ProviderHealth(
            name=self.name, enabled=self._enabled, priority=self._priority,
            status=status, last_success=self._last_success, last_failure=self._last_failure,
            consecutive_failures=self._consecutive_failures,
        )


class RSSNewsProvider(SentimentProvider):
    """RSS feed news provider — completely free, no key needed.

    Fetches crypto news from free RSS feeds:
    - CoinDesk
    - CoinTelegraph
    - Bitcoin.com News

    Parses articles and derives sentiment from keywords.
    """

    FEEDS = [
        ("https://www.coindesk.com/arc/outboundfeeds/rss/?outputType=xml", "CoinDesk"),
        ("https://cointelegraph.com/rss", "CoinTelegraph"),
        ("https://news.bitcoin.com/feed/", "Bitcoin.com"),
    ]

    # Simple keyword-based sentiment
    BULLISH_KEYWORDS = {"bullish", "surge", "rally", "breakout", "gain", "pump",
                        "adoption", "institutional", "upgrade", "partnership",
                        "approve", "approval", "positive", "growth", "support"}
    BEARISH_KEYWORDS = {"bearish", "crash", "dump", "decline", "fall", "drop",
                        "hack", "exploit", "ban", "regulation", "lawsuit",
                        "sell-off", "fear", "liquidation", "down", "loss"}

    def __init__(self, timeout: int = 15, priority: int = 2):
        self._timeout = timeout
        self._priority = priority
        self._enabled = True
        self._consecutive_failures = 0
        self._circuit_open = False
        self._circuit_threshold = 10
        self._last_success: Optional[datetime] = None
        self._last_failure: Optional[datetime] = None

    @property
    def name(self) -> str:
        return "rss_news"

    @property
    def category(self) -> str:
        return "news"

    @property
    def priority(self) -> int:
        return self._priority

    def _score_sentiment(self, text: str) -> float:
        """Simple keyword-based sentiment scoring."""
        text_lower = text.lower()
        words = set(text_lower.split())
        bullish = len(words & self.BULLISH_KEYWORDS)
        bearish = len(words & self.BEARISH_KEYWORDS)
        total = bullish + bearish
        if total == 0:
            return 0.0
        return (bullish - bearish) / total

    async def fetch_news(self, symbol: str, since: Optional[datetime] = None,
                         limit: int = 50) -> List[NormalizedArticle]:
        if not self._enabled or self._circuit_open:
            return []

        if not _HAS_AIOHTTP:
            return []

        # Extract the base coin name for filtering
        coin_name = symbol.replace("USDT", "").lower()

        articles: List[NormalizedArticle] = []

        for feed_url, source_name in self.FEEDS:
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(
                        feed_url,
                        timeout=aiohttp.ClientTimeout(total=self._timeout),
                    ) as resp:
                        if resp.status != 200:
                            continue
                        xml_text = await resp.text()

                # Simple RSS XML parsing (avoid feedparser dependency)
                import re
                items = re.findall(r'<item>(.*?)</item>', xml_text, re.DOTALL)
                for item_xml in items[:20]:  # first 20 per feed
                    title_match = re.search(r'<title><!\[CDATA\[(.*?)\]\]></title>|<title>(.*?)</title>', item_xml)
                    link_match = re.search(r'<link>(.*?)</link>', item_xml)
                    date_match = re.search(r'<pubDate>(.*?)</pubDate>', item_xml)

                    title = (title_match.group(1) or title_match.group(2)) if title_match else ""
                    url = link_match.group(1) if link_match else ""
                    pub_date_str = date_match.group(1) if date_match else ""

                    # Filter by symbol relevance
                    if coin_name and coin_name not in title.lower():
                        continue

                    sentiment = self._score_sentiment(title)

                    try:
                        from email.utils import parsedate_to_datetime
                        pub_date = parsedate_to_datetime(pub_date_str) if pub_date_str else datetime.now(timezone.utc)
                    except Exception:
                        pub_date = datetime.now(timezone.utc)

                    articles.append(NormalizedArticle(
                        title=title,
                        url=url,
                        source=source_name,
                        provider=self.name,
                        published_at=pub_date,
                        sentiment_score=sentiment,
                        relevance_score=0.8 if coin_name in title.lower() else 0.3,
                        symbols=[symbol],
                    ))

                    if len(articles) >= limit:
                        break

                if len(articles) >= limit:
                    break

            except Exception as e:
                logger.debug("RSS feed %s failed: %s", source_name, e)
                continue

        if articles:
            self._record_success()
        else:
            # Don't count empty as failure — might just be no matching news
            self._record_success()

        return articles[:limit]

    async def fetch_social_sentiment(self, symbol: str) -> Optional[SocialSentiment]:
        return None

    async def fetch_onchain_metrics(self, symbol: str) -> Optional[OnchainMetrics]:
        return None

    async def health_check(self) -> bool:
        return self._enabled and not self._circuit_open

    def _record_success(self):
        self._consecutive_failures = 0
        self._circuit_open = False
        self._last_success = datetime.now(timezone.utc)

    def _record_failure(self):
        self._consecutive_failures += 1
        self._last_failure = datetime.now(timezone.utc)
        if self._consecutive_failures >= self._circuit_threshold:
            self._circuit_open = True

    def get_health(self) -> ProviderHealth:
        status = "circuit_open" if self._circuit_open else (
            "degraded" if self._consecutive_failures > 0 else "healthy"
        )
        return ProviderHealth(
            name=self.name, enabled=self._enabled, priority=self._priority,
            status=status, last_success=self._last_success, last_failure=self._last_failure,
            consecutive_failures=self._consecutive_failures,
        )


class CryptoCompareProvider(SentimentProvider):
    """CryptoCompare — free news API, no key needed for basic endpoints.

    Provides: crypto news articles with categories.
    URL: https://min-api.cryptocompare.com/data/v2/news/
    Rate limit: free tier without key is generous.
    """

    def __init__(self, base_url: str = "https://min-api.cryptocompare.com/data/v2",
                 timeout: int = 15, priority: int = 1):
        self._base_url = base_url
        self._timeout = timeout
        self._priority = priority
        self._enabled = True
        self._consecutive_failures = 0
        self._circuit_open = False
        self._circuit_threshold = 10
        self._last_success: Optional[datetime] = None
        self._last_failure: Optional[datetime] = None

    @property
    def name(self) -> str:
        return "cryptocompare"

    @property
    def category(self) -> str:
        return "news"

    @property
    def priority(self) -> int:
        return self._priority

    async def fetch_news(self, symbol: str, since: Optional[datetime] = None,
                         limit: int = 50) -> List[NormalizedArticle]:
        if not self._enabled or self._circuit_open:
            return []

        if not _HAS_AIOHTTP:
            return []

        coin = symbol.replace("USDT", "")

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self._base_url}/news/",
                    params={"lang": "EN", "categories": coin},
                    timeout=aiohttp.ClientTimeout(total=self._timeout),
                ) as resp:
                    if resp.status != 200:
                        self._record_failure()
                        return []
                    data = await resp.json()

            self._record_success()

            articles: List[NormalizedArticle] = []
            for item in data.get("Data", [])[:limit]:
                title = item.get("title", "")
                body = item.get("body", "")

                # Simple sentiment from title
                bullish = sum(1 for w in ["surge", "rally", "gain", "bullish", "adoption",
                                          "upgrade", "approve", "positive"] if w in title.lower())
                bearish = sum(1 for w in ["crash", "dump", "bearish", "ban", "hack",
                                          "lawsuit", "sell", "fear"] if w in title.lower())
                total = bullish + bearish
                sentiment = (bullish - bearish) / total if total > 0 else 0.0

                pub_date = datetime.fromtimestamp(
                    item.get("published_on", 0), tz=timezone.utc
                ) if item.get("published_on") else datetime.now(timezone.utc)

                articles.append(NormalizedArticle(
                    title=title,
                    url=item.get("url", ""),
                    source=item.get("source_info", {}).get("name", "cryptocompare"),
                    provider=self.name,
                    published_at=pub_date,
                    sentiment_score=sentiment,
                    relevance_score=0.7,
                    symbols=[symbol],
                    extra={"categories": item.get("categories", "")},
                ))

            return articles
        except Exception as e:
            logger.warning("CryptoCompare fetch failed for %s: %s", symbol, e)
            self._record_failure()
            return []

    async def fetch_social_sentiment(self, symbol: str) -> Optional[SocialSentiment]:
        return None

    async def fetch_onchain_metrics(self, symbol: str) -> Optional[OnchainMetrics]:
        return None

    async def health_check(self) -> bool:
        return self._enabled and not self._circuit_open

    def _record_success(self):
        self._consecutive_failures = 0
        self._circuit_open = False
        self._last_success = datetime.now(timezone.utc)

    def _record_failure(self):
        self._consecutive_failures += 1
        self._last_failure = datetime.now(timezone.utc)
        if self._consecutive_failures >= self._circuit_threshold:
            self._circuit_open = True

    def get_health(self) -> ProviderHealth:
        status = "circuit_open" if self._circuit_open else (
            "degraded" if self._consecutive_failures > 0 else "healthy"
        )
        return ProviderHealth(
            name=self.name, enabled=self._enabled, priority=self._priority,
            status=status, last_success=self._last_success, last_failure=self._last_failure,
            consecutive_failures=self._consecutive_failures,
        )
