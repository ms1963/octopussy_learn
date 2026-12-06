import logging
from typing import List, Optional, Iterator
from octopussy.llm.base import BaseLLMProvider, Message, LLMResponse
from octopussy.resilience.circuit_breaker import CircuitBreaker

logger = logging.getLogger("octopussy.llm.failover")

class FailoverLLMProvider(BaseLLMProvider):
    """
    GoF Chain of Responsibility & POSA Layers:
    Tries primary LLM provider. If it fails, falls back sequentially to backup providers.
    Each provider can be protected by its own Circuit Breaker.
    Supports both batch generation and real-time token streaming.
    """
    def __init__(self, primary, fallbacks: Optional[List[BaseLLMProvider]] = None):
        if isinstance(primary, list):
            self.primary = primary[0]
            self.fallbacks = list(primary[1:]) + (fallbacks or [])
        else:
            self.primary = primary
            self.fallbacks = fallbacks or []
        self.breakers = {
            p.get_model_name(): CircuitBreaker(p.get_model_name(), failure_threshold=2, recovery_timeout_sec=15.0)
            for p in [self.primary] + self.fallbacks
        }

    def get_model_name(self) -> str:
        return self.primary.get_model_name()

    def generate(self, messages: List[Message], **kwargs) -> LLMResponse:
        providers = [self.primary] + self.fallbacks
        last_error = None

        for idx, provider in enumerate(providers):
            name = provider.get_model_name()
            breaker = self.breakers[name]
            try:
                logger.info(f"Attempting generation with provider #{idx + 1}: {name}")
                response = breaker.execute(provider.generate, messages, **kwargs)
                return response
            except Exception as e:
                logger.warning(f"Provider {name} failed: {e}. Moving to next fallback if available.")
                last_error = e

        raise RuntimeError(f"All LLM providers in failover chain exhausted. Last error: {last_error}")

    def generate_stream(self, messages: List[Message], **kwargs) -> Iterator[str]:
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
