import time
import random
import logging
from typing import Callable, Any, Type, Tuple

logger = logging.getLogger("octopussy.resilience.backoff")

class RetryExhaustedError(Exception):
    pass

class ExponentialBackoffRetry:
    """
    Exponential Backoff with Full Jitter Retry Pattern.
    Formula: sleep = min(max_delay, base_delay * (2 ** attempt)) * random.uniform(0.5, 1.0)
    """
    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 0.5,
        max_delay: float = 10.0,
        retry_exceptions: Tuple[Type[Exception], ...] = (Exception,)
    ):
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.retry_exceptions = retry_exceptions

    def execute(self, func: Callable[..., Any], *args, **kwargs) -> Any:
        last_exception = None
        for attempt in range(self.max_retries + 1):
            try:
                return func(*args, **kwargs)
            except self.retry_exceptions as exc:
                last_exception = exc
                if attempt == self.max_retries:
                    logger.error(f"Retry exhausted after {attempt} attempts: {exc}")
                    break
                # calculate backoff with jitter
                delay = min(self.max_delay, self.base_delay * (2 ** attempt))
                jittered_delay = delay * random.uniform(0.5, 1.0)
                logger.warning(f"Attempt {attempt + 1} failed with {exc}. Backing off for {jittered_delay:.2f}s...")
                time.sleep(jittered_delay)
        raise RetryExhaustedError(f"All {self.max_retries} retries failed.") from last_exception
