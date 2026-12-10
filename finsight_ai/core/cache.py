"""
Caching layer for FinSight AI (Phase 3.1).

Provides:
    * ``memoize_ttl``      - in-memory TTL cache decorator (thread-safe).
    * ``DiskCache``        - JSON-on-disk cache with TTL for expensive
                             serializable computations (e.g. feature frames
                             per symbol/timeframe).
    * ``FeatureCache``     - hybrid in-memory + disk cache for precomputed
                             technical feature DataFrames.

Design notes:
    * In-memory layer uses ``functools.lru_cache`` with a TTL wrapper so hot
      paths (indicator calls, scoring) never recompute within a window.
    * Disk layer names files deterministically from the cache key so repeated
      runs across processes reuse work.
    * Thread-safe: writes go through ``threading.Lock``.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections.abc import Callable
from functools import wraps
from pathlib import Path
from typing import Any

import pandas as pd


class TTLMemoize:
    """In-memory cache decorator with time-to-live expiry (Phase 3.1).

    Usage::

        @TTLMemoize(ttl_seconds=60)
        def expensive(x): ...

    Thread-safe and keyed on all positional/keyword arguments.
    """

    def __init__(self, ttl_seconds: float = 60.0, maxsize: int = 128):
        self.ttl_seconds = ttl_seconds
        self.maxsize = maxsize
        self._cache: dict[tuple, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def _make_key(self, args: tuple, kwargs: dict) -> tuple:
        try:
            return (args, frozenset(kwargs.items()))
        except Exception:
            return (str(args), str(kwargs))

    def __call__(self, func: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            key = self._make_key(args, kwargs)
            now = time.monotonic()
            with self._lock:
                hit = self._cache.get(key)
                if hit is not None:
                    expires, value = hit
                    if now < expires:
                        return value
                    del self._cache[key]
                if len(self._cache) >= self.maxsize:
                    # Evict oldest entry by insertion order.
                    oldest = next(iter(self._cache))
                    del self._cache[oldest]
            value = func(*args, **kwargs)
            with self._lock:
                self._cache[key] = (now + self.ttl_seconds, value)
            return value

        wrapper.cache_clear = self.clear  # type: ignore[attr-defined]
        return wrapper

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()

    def info(self) -> dict[str, Any]:
        with self._lock:
            return {"size": len(self._cache), "maxsize": self.maxsize,
                    "ttl_seconds": self.ttl_seconds}


def memoize_ttl(ttl_seconds: float = 60.0, maxsize: int = 128) -> TTLMemoize:
    """Convenience decorator wrapping :class:`TTLMemoize`."""
    return TTLMemoize(ttl_seconds=ttl_seconds, maxsize=maxsize)


class DiskCache:
    """JSON-on-disk cache with TTL (Phase 3.1).

    Keys are hashed to filenames so any JSON-serialisable payload can be
    cached across processes. Thread-safe.
    """

    def __init__(self, cache_dir: str | Path = "data/cache", default_ttl: float = 300.0):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.default_ttl = default_ttl
        self._lock = threading.Lock()

    def _path_for(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]
        return self.cache_dir / f"{digest}.json"

    def get(self, key: str) -> Any | None:
        path = self._path_for(key)
        if not path.exists():
            return None
        try:
            with self._lock, open(path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
            if "expires" in payload and payload["expires"] < time.time():
                self.delete(key)
                return None
            return payload.get("value")
        except (json.JSONDecodeError, OSError, KeyError):
            return None

    def set(self, key: str, value: Any, ttl: float | None = None) -> None:
        path = self._path_for(key)
        payload = {
            "created": time.time(),
            "expires": time.time() + (ttl if ttl is not None else self.default_ttl),
            "value": value,
        }
        with self._lock:
            try:
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump(payload, fh)
            except (OSError, TypeError):
                pass  # Non-serialisable values are simply not cached.

    def delete(self, key: str) -> None:
        path = self._path_for(key)
        with self._lock:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

    def clear(self) -> None:
        with self._lock:
            for path in self.cache_dir.glob("*.json"):
                try:
                    path.unlink()
                except OSError:
                    pass


class FeatureCache:
    """Hybrid in-memory + disk cache for precomputed feature DataFrames.

    DataFrames are stored in memory (fast) and optionally persisted to
    ``data/cache/features`` as pickled parquet for cross-process reuse.
    """

    def __init__(self, cache_dir: str | Path = "data/cache/features",
                 enable_disk: bool = True, default_ttl: float = 600.0):
        self._mem: dict[tuple, tuple[float, pd.DataFrame]] = {}
        self._lock = threading.Lock()
        self.enable_disk = enable_disk
        self.default_ttl = default_ttl
        self.cache_dir = Path(cache_dir)
        if enable_disk:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _key(self, symbol: str, timeframe: str, extra: Any = None) -> tuple:
        return (symbol, timeframe, str(extra))

    def _path_for(self, key: tuple) -> Path:
        digest = hashlib.sha256(repr(key).encode("utf-8")).hexdigest()[:32]
        return self.cache_dir / f"{digest}.parquet"

    def get(self, symbol: str, timeframe: str, extra: Any = None) -> pd.DataFrame | None:
        key = self._key(symbol, timeframe, extra)
        now = time.monotonic()
        with self._lock:
            hit = self._mem.get(key)
            if hit is not None:
                expires, df = hit
                if now < expires:
                    return df
                del self._mem[key]
        if self.enable_disk:
            path = self._path_for(key)
            if path.exists():
                try:
                    # Disk entries honour the TTL too. Without this check a
                    # parquet written months ago is reloaded forever (memory
                    # entry expires -> disk re-cached -> repeat), which is how
                    # the monitor ended up scoring frozen Aug-15 features
                    # (identical ML scores every cycle, no trades executed).
                    file_age = now - path.stat().st_mtime
                    if file_age > self.default_ttl:
                        path.unlink(missing_ok=True)
                        return None
                    df = pd.read_parquet(path)
                    with self._lock:
                        self._mem[key] = (now + self.default_ttl, df)
                    return df
                except Exception:
                    return None
        return None

    def set(self, symbol: str, timeframe: str, df: pd.DataFrame, extra: Any = None,
            ttl: float | None = None) -> None:
        key = self._key(symbol, timeframe, extra)
        now = time.monotonic()
        with self._lock:
            self._mem[key] = (now + (ttl if ttl is not None else self.default_ttl), df)
        if self.enable_disk:
            path = self._path_for(key)
            try:
                df.to_parquet(path)
            except Exception:
                pass

    def clear(self) -> None:
        with self._lock:
            self._mem.clear()
        if self.enable_disk:
            for path in self.cache_dir.glob("*.parquet"):
                try:
                    path.unlink()
                except OSError:
                    pass
