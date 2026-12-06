import time
import logging
from enum import Enum
from typing import Callable, Any, Optional

logger = logging.getLogger("octopussy.resilience.circuit_breaker")

class CircuitState(Enum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"

class CircuitBreakerOpenException(Exception):
    pass

class CircuitBreaker:
    """
    POSA Circuit Breaker Pattern.
    Prevents cascade failures across remote LLMs and MCP servers.
    """
    def __init__(self, name: str, failure_threshold: int = 3, recovery_timeout_sec: float = 10.0):
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout_sec = recovery_timeout_sec
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time: Optional[float] = None

    def execute(self, func: Callable[..., Any], *args, **kwargs) -> Any:
        now = time.time()
        if self.state == CircuitState.OPEN:
            if self.last_failure_time and (now - self.last_failure_time >= self.recovery_timeout_sec):
                logger.info(f"CircuitBreaker[{self.name}] transition OPEN -> HALF_OPEN")
                self.state = CircuitState.HALF_OPEN
            else:
                raise CircuitBreakerOpenException(f"CircuitBreaker[{self.name}] is OPEN. Requests rejected.")

        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result
        except Exception as exc:
            self._on_failure(exc)
            raise

    def _on_success(self):
        if self.state == CircuitState.HALF_OPEN:
            logger.info(f"CircuitBreaker[{self.name}] transition HALF_OPEN -> CLOSED")
        self.failure_count = 0
        self.state = CircuitState.CLOSED

    def _on_failure(self, exc: Exception):
        self.failure_count += 1
        self.last_failure_time = time.time()
        logger.warning(f"CircuitBreaker[{self.name}] recorded failure ({self.failure_count}/{self.failure_threshold}): {exc}")
        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
            logger.error(f"CircuitBreaker[{self.name}] tripped to OPEN state.")

    def allow_request(self) -> bool:
        now = time.time()
        if self.state == CircuitState.OPEN:
            if self.last_failure_time and (now - self.last_failure_time >= self.recovery_timeout_sec):
                logger.info(f"CircuitBreaker[{self.name}] transition OPEN -> HALF_OPEN")
                self.state = CircuitState.HALF_OPEN
                return True
            return False
        return True

    def record_success(self):
        self._on_success()

    def record_failure(self, exc: Optional[Exception] = None):
        self._on_failure(exc or Exception("Circuit operation failed"))
