import unittest
import time
from octopussy.resilience.circuit_breaker import CircuitBreaker, CircuitBreakerOpenException, CircuitState
from octopussy.resilience.backoff import ExponentialBackoffRetry, RetryExhaustedError
from octopussy.resilience.rate_limiter import TokenBucketRateLimiter, RateLimitExceededError
from octopussy.resilience.saga import SagaOrchestrator, SagaStep
from octopussy.efficiency.cache import TieredCache
from octopussy.efficiency.event_bus import EventBus

class TestResilienceAndEfficiency(unittest.TestCase):
    def test_circuit_breaker_transitions(self):
        cb = CircuitBreaker("test_cb", failure_threshold=2, recovery_timeout_sec=0.2)
        self.assertEqual(cb.state, CircuitState.CLOSED)

        def failing():
            raise RuntimeError("Service failure")

        with self.assertRaises(RuntimeError):
            cb.execute(failing)
        self.assertEqual(cb.failure_count, 1)

        with self.assertRaises(RuntimeError):
            cb.execute(failing)
        self.assertEqual(cb.state, CircuitState.OPEN)

        with self.assertRaises(CircuitBreakerOpenException):
            cb.execute(lambda: "should block")

        time.sleep(0.25)
        # Half open transition
        res = cb.execute(lambda: "success")
        self.assertEqual(res, "success")
        self.assertEqual(cb.state, CircuitState.CLOSED)

    def test_backoff_retry(self):
        retryer = ExponentialBackoffRetry(max_retries=2, base_delay=0.01, max_delay=0.05)
        attempts = 0
        def intermittent():
            nonlocal attempts
            attempts += 1
            if attempts < 2:
                raise ValueError("Transient error")
            return "recovered"

        res = retryer.execute(intermittent)
        self.assertEqual(res, "recovered")
        self.assertEqual(attempts, 2)

        with self.assertRaises(RetryExhaustedError):
            retryer.execute(lambda: (_ for _ in ()).throw(ValueError("Persistent error")))

    def test_rate_limiter(self):
        limiter = TokenBucketRateLimiter(rate_per_second=100.0, capacity=2.0)
        self.assertTrue(limiter.acquire(1.0))
        self.assertTrue(limiter.acquire(1.0))
        self.assertFalse(limiter.acquire(1.0))
        with self.assertRaises(RateLimitExceededError):
            limiter.require(1.0)

    def test_saga_orchestrator(self):
        log = []
        saga = SagaOrchestrator("order_workflow")
        saga.add_step(SagaStep("reserve_funds", lambda: log.append("funds_reserved"), lambda: log.append("funds_refunded")))
        saga.add_step(SagaStep("book_inventory", lambda: (_ for _ in ()).throw(RuntimeError("Out of stock")), lambda: log.append("inventory_released")))

        with self.assertRaises(RuntimeError):
            saga.execute()

        self.assertIn("funds_reserved", log)
        self.assertIn("funds_refunded", log)

    def test_tiered_cache(self):
        cache = TieredCache(max_size=2, default_ttl_sec=0.2)
        cache.set("a", 100)
        self.assertEqual(cache.get("a"), 100)
        time.sleep(0.25)
        self.assertIsNone(cache.get("a"))

        cache.set("x", 1)
        cache.set("y", 2)
        cache.set("z", 3)
        self.assertIsNone(cache.get("x"))  # LRU evicted
        self.assertEqual(cache.get("y"), 2)

    def test_event_bus(self):
        bus = EventBus()
        events = []
        bus.subscribe("agent_thought", lambda data: events.append(data))
        bus.publish("agent_thought", "Analyzing problem...")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0], "Analyzing problem...")
