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


class SlidingWindowRateLimiter:
    """
    At most ``max_requests`` calls per ``window_seconds`` (sliding window).
    ``acquire(block=True)`` waits for a free slot up to ``timeout`` seconds, then raises.
    ``max_requests <= 0`` disables the limit.
    """
    def __init__(self, max_requests: int = 120, window_seconds: float = 60.0):
        self.max_requests = int(max_requests)
        self.window_seconds = float(window_seconds)
        self._calls = []
        self._lock = threading.Lock()

    def _wait_time(self, now: float) -> float:
        cutoff = now - self.window_seconds
        self._calls = [t for t in self._calls if t > cutoff]
        if len(self._calls) < self.max_requests:
            return 0.0
        return self._calls[0] + self.window_seconds - now

    def acquire(self, block: bool = True, timeout: float = None) -> bool:
        if self.max_requests <= 0:
            return True
        deadline = time.time() + (self.window_seconds if timeout is None else timeout)
        while True:
            with self._lock:
                now = time.time()
                wait = self._wait_time(now)
                if wait <= 0:
                    self._calls.append(now)
                    return True
            if not block or now + wait > deadline:
                raise RateLimitExceededError(
                    f"Rate limit of {self.max_requests} requests per {self.window_seconds:.0f} s reached.")
            time.sleep(min(wait, 0.5))
