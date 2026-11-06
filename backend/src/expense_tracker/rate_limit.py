"""Bounded, single-process limiter for the local single-worker deployment."""

import hashlib
from collections import deque
from collections.abc import Callable
from threading import Lock
from time import monotonic


class RateLimitExceeded(Exception):
    pass


class AuthRateLimiter:
    def __init__(self, *, clock: Callable[[], float] = monotonic, max_keys: int = 4096):
        self.clock = clock
        self.max_keys = max_keys
        self.buckets: dict[str, deque[float]] = {}
        self.lock = Lock()

    def check(self, *, namespace: str, key: str, limit: int) -> None:
        digest = hashlib.sha256(f"{namespace}:{key}".encode()).hexdigest()
        with self.lock:
            now = self.clock()
            for existing in list(self.buckets):
                bucket = self.buckets[existing]
                while bucket and bucket[0] <= now - 60:
                    bucket.popleft()
                if not bucket:
                    del self.buckets[existing]
            bucket = self.buckets.get(digest)
            if bucket is None:
                if len(self.buckets) >= self.max_keys:
                    raise RateLimitExceeded()
                bucket = self.buckets[digest] = deque()
            if len(bucket) >= limit:
                raise RateLimitExceeded()
            bucket.append(now)
