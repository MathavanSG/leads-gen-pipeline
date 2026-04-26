import time
import random
import threading


class RateLimiter:
    def __init__(self, rate: float, per: float = 1.0):
        self._interval = per / rate
        self._lock = threading.Lock()
        self._last = 0.0

    def acquire(self):
        with self._lock:
            now = time.monotonic()
            wait = self._last + self._interval - now
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()

    def acquire_with_jitter(self, jitter: float = 0.2):
        self.acquire()
        time.sleep(random.uniform(0, self._interval * jitter))


def exponential_backoff(attempt: int, base: float = 2.0, max_wait: float = 64.0) -> float:
    return min(base ** attempt, max_wait) + random.uniform(0, 1)
