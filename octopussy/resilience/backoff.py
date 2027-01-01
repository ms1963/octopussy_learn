import time
import random
import logging
from typing import Callable, Any, List, Optional, Type, Tuple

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
        retry_exceptions: Tuple[Type[Exception], ...] = (Exception,),
        exponential_factor: float = 2.0,
        jitter: bool = True,
        retry_on_names: Optional[List[str]] = None,
        never_retry: Tuple[Type[Exception], ...] = (),
    ):
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.retry_exceptions = retry_exceptions
        self.exponential_factor = exponential_factor
        self.jitter = jitter
        # Only retry exceptions whose class (or a base class) has one of these names; empty = all.
        self.retry_on_names = set(retry_on_names or [])
        self.never_retry = never_retry

    def should_retry(self, exc: BaseException) -> bool:
        if self.never_retry and isinstance(exc, self.never_retry):
            return False
        if not self.retry_on_names:
            return True
        return any(c.__name__ in self.retry_on_names for c in type(exc).__mro__)

    def execute(self, func: Callable[..., Any], *args, **kwargs) -> Any:
        last_exception = None
        for attempt in range(self.max_retries + 1):
            try:
                return func(*args, **kwargs)
            except self.retry_exceptions as exc:
                last_exception = exc
                if not self.should_retry(exc):
                    raise
                if attempt == self.max_retries:
                    logger.error(f"Retry exhausted after {attempt} attempts: {exc}")
                    break
                # calculate backoff with jitter
                delay = min(self.max_delay, self.base_delay * (self.exponential_factor ** attempt))
                jittered_delay = delay * random.uniform(0.5, 1.0) if self.jitter else delay
                logger.warning(f"Attempt {attempt + 1} failed with {exc}. Backing off for {jittered_delay:.2f}s...")
                time.sleep(jittered_delay)
        raise RetryExhaustedError(f"All {self.max_retries} retries failed.") from last_exception
