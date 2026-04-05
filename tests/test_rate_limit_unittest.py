import unittest
from datetime import datetime, timedelta, timezone
from threading import Thread

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.rate_limit import RateLimiter


class RateLimiterTests(unittest.TestCase):
    def test_rejects_non_positive_constructor_args(self):
        with self.assertRaises(ValueError):
            RateLimiter(max_requests=0, window_seconds=60)
        with self.assertRaises(ValueError):
            RateLimiter(max_requests=2, window_seconds=0)

    def test_rejects_non_integer_constructor_args(self):
        with self.assertRaises(TypeError):
            RateLimiter(max_requests=1.5, window_seconds=60)  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            RateLimiter(max_requests=2, window_seconds=True)  # type: ignore[arg-type]

    def test_allow_within_window(self):
        limiter = RateLimiter(max_requests=2, window_seconds=60)
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.assertTrue(limiter.allow("k", now))
        self.assertTrue(limiter.allow("k", now + timedelta(seconds=1)))
        self.assertFalse(limiter.allow("k", now + timedelta(seconds=2)))

    def test_naive_datetime_is_treated_as_utc(self):
        limiter = RateLimiter(max_requests=1, window_seconds=60)
        now = datetime(2026, 1, 1)
        self.assertTrue(limiter.allow("k", now))
        self.assertFalse(limiter.allow("k", now + timedelta(seconds=1)))

    def test_rejects_empty_or_invalid_keys(self):
        limiter = RateLimiter(max_requests=1, window_seconds=60)
        with self.assertRaises(ValueError):
            limiter.allow("")
        with self.assertRaises(ValueError):
            limiter.allow("   ")
        with self.assertRaises(TypeError):
            limiter.allow(123)  # type: ignore[arg-type]

    def test_key_is_normalized_by_trimming(self):
        limiter = RateLimiter(max_requests=1, window_seconds=60)
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.assertTrue(limiter.allow(" doctor ", now))
        self.assertFalse(limiter.allow("doctor", now + timedelta(seconds=1)))

    def test_timezone_aware_inputs_are_normalized_to_utc(self):
        limiter = RateLimiter(max_requests=1, window_seconds=60)
        tz_plus_8 = timezone(timedelta(hours=8))
        first = datetime(2026, 1, 1, 8, 0, 0, tzinfo=tz_plus_8)  # equals 00:00 UTC
        second = datetime(2026, 1, 1, 0, 0, 1, tzinfo=timezone.utc)
        self.assertTrue(limiter.allow("k", first))
        self.assertFalse(limiter.allow("k", second))

    def test_rejects_invalid_now_type(self):
        limiter = RateLimiter(max_requests=1, window_seconds=60)
        with self.assertRaises(TypeError):
            limiter.allow("k", now="2026-01-01T00:00:00Z")  # type: ignore[arg-type]

    def test_rejects_overlong_key(self):
        limiter = RateLimiter(max_requests=1, window_seconds=60)
        with self.assertRaises(ValueError):
            limiter.allow("x" * 257)

    def test_window_expires(self):
        limiter = RateLimiter(max_requests=1, window_seconds=10)
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.assertTrue(limiter.allow("k", now))
        self.assertFalse(limiter.allow("k", now + timedelta(seconds=1)))
        self.assertTrue(limiter.allow("k", now + timedelta(seconds=10)))
        self.assertFalse(limiter.allow("k", now + timedelta(seconds=11)))

    def test_concurrent_requests_respect_limit(self):
        limiter = RateLimiter(max_requests=5, window_seconds=60)
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        results = []

        def worker():
            results.append(limiter.allow("k", now))

        threads = [Thread(target=worker) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(sum(1 for r in results if r), 5)


if __name__ == "__main__":
    unittest.main()
