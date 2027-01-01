import logging
from typing import List, Optional, Iterator
from octopussy.llm.base import BaseLLMProvider, Message, LLMResponse
from octopussy.resilience.circuit_breaker import CircuitBreaker

logger = logging.getLogger("octopussy.llm.failover")


class FailoverLLMProvider(BaseLLMProvider):
    """
    GoF Chain of Responsibility & POSA Layers:
    Tries primary LLM provider. If it fails, falls back sequentially to backup providers.
    Each provider is protected by its own Circuit Breaker; an optional retry policy
    (ExponentialBackoffRetry) retries a provider before the next one is tried, and an
    optional rate limiter (SlidingWindowRateLimiter) caps requests over the whole chain.
    The values come from the `resilience` section of the configuration.
    Supports both batch generation and real-time token streaming.
    """
    def __init__(self, primary, fallbacks: Optional[List[BaseLLMProvider]] = None,
                 failure_threshold: int = 2, recovery_time: float = 15.0,
                 retry=None, rate_limiter=None, defaults: Optional[dict] = None):
        if isinstance(primary, list):
            self.primary = primary[0]
            self.fallbacks = list(primary[1:]) + (fallbacks or [])
        else:
            self.primary = primary
            self.fallbacks = fallbacks or []
        self.retry = retry
        # Generation defaults of the configuration (llm.temperature, llm.max_tokens); a caller's value wins.
        self.defaults = {k: v for k, v in (defaults or {}).items() if v is not None}
        self.rate_limiter = rate_limiter
        self.breakers = {}
        for p in [self.primary] + self.fallbacks:
            name = p.get_model_name()
            if name not in self.breakers:
                self.breakers[name] = CircuitBreaker(name, failure_threshold=failure_threshold,
                                                     recovery_timeout_sec=float(recovery_time))

    def get_model_name(self) -> str:
        return self.primary.get_model_name()

    def _call(self, provider: BaseLLMProvider, messages, **kwargs) -> LLMResponse:
        if self.retry is None:
            return provider.generate(messages, **kwargs)
        return self.retry.execute(provider.generate, messages, **kwargs)

    def generate(self, messages: List[Message], **kwargs) -> LLMResponse:
        kwargs = {**self.defaults, **kwargs}
        if self.rate_limiter is not None:
            self.rate_limiter.acquire()
        providers = [self.primary] + self.fallbacks
        last_error = None

        for idx, provider in enumerate(providers):
            name = provider.get_model_name()
            breaker = self.breakers[name]
            try:
                logger.info(f"Attempting generation with provider #{idx + 1}: {name}")
                return breaker.execute(self._call, provider, messages, **kwargs)
            except Exception as e:
                cause = e.__cause__ or e
                logger.warning(f"Provider {name} failed: {cause}. Moving to next fallback if available.")
                last_error = cause

        raise RuntimeError(f"All LLM providers in failover chain exhausted. Last error: {last_error}")

    def generate_stream(self, messages: List[Message], **kwargs) -> Iterator[str]:
        kwargs = {**self.defaults, **kwargs}
        if self.rate_limiter is not None:
            self.rate_limiter.acquire()
        providers = [self.primary] + self.fallbacks
        last_error = None

        for idx, provider in enumerate(providers):
            name = provider.get_model_name()
            breaker = self.breakers[name]
            try:
                if not breaker.allow_request():
                    continue

                # Acquire the stream from provider
                stream = provider.generate_stream(messages, **kwargs)
                try:
                    first_token = next(stream)
                except StopIteration:
                    return

                breaker.record_success()
                yield first_token
                for token in stream:
                    yield token
                return
            except Exception as e:
                breaker.record_failure()
                logger.warning(f"Provider {name} streaming failed: {e}. Moving to next fallback.")
                last_error = e

        raise RuntimeError(f"All LLM providers in failover chain exhausted for streaming. Last error: {last_error}")
