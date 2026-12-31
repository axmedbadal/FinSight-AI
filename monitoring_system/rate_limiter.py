"""In-memory sliding-window rate limiter for the dashboard HTTP API.

SEC-2: the monitoring API previously had no request-rate protection. This is a
dependency-free, thread-safe limiter intended for the single-process local /
research dashboard. Networked deployments should still sit behind a reverse
proxy with its own global limits.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable


class InMemoryRateLimiter:
    """Per-key sliding-window request limiter.

    Parameters
    ----------
    max_requests:
        Maximum number of requests allowed per key within ``window_seconds``.
    window_seconds:
        Sliding window length in seconds.
    clock:
        Injectable monotonic clock (defaults to ``time.monotonic``) for tests.
    """

    def __init__(
        self,
        max_requests: int = 600,
        window_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_requests = max(1, int(max_requests))
        self.window_seconds = max(0.001, float(window_seconds))
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str, now: float | None = None) -> tuple[bool, float]:
        """Record a request for ``key``.

        Returns ``(allowed, retry_after_seconds)``. When rejected, the request
        is not recorded so a client cannot lock itself out indefinitely.
        """
        ts = self._clock() if now is None else float(now)
        cutoff = ts - self.window_seconds
        with self._lock:
            bucket = self._hits.get(key)
            if bucket is None:
                bucket = deque()
                self._hits[key] = bucket
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = max(0.0, bucket[0] + self.window_seconds - ts)
                return False, retry_after
            bucket.append(ts)
            # Opportunistic cleanup of idle keys to bound memory.
            if len(self._hits) > 4096:
                idle = [
                    k for k, b in self._hits.items()
                    if not b or b[-1] <= cutoff
                ]
                for k in idle:
                    self._hits.pop(k, None)
            return True, 0.0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
