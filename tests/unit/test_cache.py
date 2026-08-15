"""
Unit tests for finsight_ai/core/cache.py (Phase 3.1).
"""

import time

import pandas as pd
import pytest

from finsight_ai.core.cache import DiskCache, FeatureCache, TTLMemoize, memoize_ttl


class TestTTLMemoize:
    def test_caches_result(self):
        calls = {"n": 0}

        @memoize_ttl(ttl_seconds=30)
        def f(x):
            calls["n"] += 1
            return x * 2

        assert f(5) == 10
        assert f(5) == 10
        assert calls["n"] == 1

    def test_distinct_args(self):
        @memoize_ttl(ttl_seconds=30)
        def f(x):
            return x * 2

        assert f(1) == 2
        assert f(2) == 4

    def test_expiry(self):
        calls = {"n": 0}

        @memoize_ttl(ttl_seconds=0.1)
        def f(x):
            calls["n"] += 1
            return x

        f(1)
        time.sleep(0.15)
        f(1)
        assert calls["n"] == 2

    def test_cache_clear(self):
        calls = {"n": 0}

        @memoize_ttl(ttl_seconds=30)
        def f(x):
            calls["n"] += 1
            return x

        f(1)
        f(1)
        f.cache_clear()
        f(1)
        assert calls["n"] == 2

    def test_class_api(self):
        cacher = TTLMemoize(ttl_seconds=10, maxsize=2)

        @cacher
        def f(x):
            return x

        f(1)
        f(1)
        info = cacher.info()
        assert info["size"] == 1


class TestDiskCache:
    def test_roundtrip(self, tmp_path):
        cache = DiskCache(cache_dir=str(tmp_path))
        cache.set("foo", {"a": 1, "b": [1, 2, 3]})
        assert cache.get("foo") == {"a": 1, "b": [1, 2, 3]}

    def test_miss(self, tmp_path):
        cache = DiskCache(cache_dir=str(tmp_path))
        assert cache.get("missing") is None

    def test_ttl_expiry(self, tmp_path):
        cache = DiskCache(cache_dir=str(tmp_path), default_ttl=0.1)
        cache.set("k", "v")
        assert cache.get("k") == "v"
        time.sleep(0.15)
        assert cache.get("k") is None

    def test_delete(self, tmp_path):
        cache = DiskCache(cache_dir=str(tmp_path))
        cache.set("k", "v")
        cache.delete("k")
        assert cache.get("k") is None


class TestFeatureCache:
    @pytest.fixture
    def frame(self):
        return pd.DataFrame({"close": [1.0, 2.0, 3.0], "rsi": [40.0, 50.0, 60.0]})

    def test_roundtrip(self, tmp_path, frame):
        cache = FeatureCache(cache_dir=str(tmp_path))
        cache.set("BTCUSDT", "1h", frame)
        got = cache.get("BTCUSDT", "1h")
        assert got is not None
        assert got["close"].tolist() == [1.0, 2.0, 3.0]

    def test_miss(self, tmp_path):
        cache = FeatureCache(cache_dir=str(tmp_path))
        assert cache.get("ETHUSDT", "1d") is None

    def test_distinct_keys(self, tmp_path, frame):
        cache = FeatureCache(cache_dir=str(tmp_path))
        cache.set("BTCUSDT", "1h", frame)
        assert cache.get("ETHUSDT", "1h") is None

    def test_clear(self, tmp_path, frame):
        cache = FeatureCache(cache_dir=str(tmp_path))
        cache.set("BTCUSDT", "1h", frame)
        cache.clear()
        assert cache.get("BTCUSDT", "1h") is None
