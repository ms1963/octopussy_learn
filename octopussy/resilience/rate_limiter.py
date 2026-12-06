import time
import threading

class RateLimitExceededError(Exception):
    pass

class TokenBucketRateLimiter:
    """
    Token-Bucket Rate Limiter.
    Allows bursts up to capacity, replenishes tokens at rate per second.
    """
    def __init__(self, rate_per_second: float = 10.0, capacity: float = 20.0):
        self.rate = rate_per_second
        self.capacity = capacity
        self.tokens = capacity
        self.last_checked = time.time()
        self._lock = threading.Lock()

    def acquire(self, tokens: float = 1.0) -> bool:
        with self._lock:
            now = time.time()
            elapsed = now - self.last_checked
            self.last_checked = now
            self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
            if self.tokens >= tokens:
                self.tokens -= tokens
                return True
            return False

    def require(self, tokens: float = 1.0):
        if not self.acquire(tokens):
            raise RateLimitExceededError("Rate limit exceeded. Please throttle requests.")
