from __future__ import annotations

from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Deque, Dict


class RateLimiter:
    MAX_KEY_LENGTH = 256

    def __init__(self, max_requests: int, window_seconds: int) -> None:
        if not isinstance(max_requests, int) or isinstance(max_requests, bool):
            raise TypeError("max_requests must be an integer")
        if not isinstance(window_seconds, int) or isinstance(window_seconds, bool):
            raise TypeError("window_seconds must be an integer")
        if max_requests <= 0:
            raise ValueError("max_requests must be > 0")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be > 0")
        self.max_requests = max_requests
        self.window = timedelta(seconds=window_seconds)
        self.buckets: Dict[str, Deque[datetime]] = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str, now: datetime | None = None) -> bool:
        if not isinstance(key, str):
            raise TypeError("key must be a string")
        if not key.strip():
            raise ValueError("key must be a non-empty string")
        if now is not None and not isinstance(now, datetime):
            raise TypeError("now must be a datetime or None")
        key = key.strip()
        if len(key) > self.MAX_KEY_LENGTH:
            raise ValueError("key is too long")
        ts = now or datetime.now(timezone.utc)
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        else:
            ts = ts.astimezone(timezone.utc)
        with self._lock:
            bucket = self.buckets[key]
            boundary = ts - self.window
            while bucket and bucket[0] <= boundary:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                return False
            bucket.append(ts)
            return True
