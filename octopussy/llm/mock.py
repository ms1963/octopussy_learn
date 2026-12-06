"""
Mock LLM Provider for high-speed deterministic offline testing.
"""
from typing import List, Iterator, Optional, Dict, Any
from octopussy.llm.base import BaseLLMProvider, Message, LLMResponse

class MockLLMProvider(BaseLLMProvider):
    """Deterministic mock provider for unit testing without external APIs."""
    
    def __init__(self, model_name: str = "mock-llm-v1", canned_responses: Optional[Dict[str, str]] = None):
        self.model_name = model_name
        self.canned_responses = canned_responses or {
            "default": "Mock LLM synthesis response for testing."
        }
        self.call_history: List[List[Message]] = []

    def get_model_name(self) -> str:
        return self.model_name

    def generate(self, messages: List[Message], **kwargs) -> LLMResponse:
        self.call_history.append(messages)
        last_prompt = messages[-1].content if messages else ""
        content = self.canned_responses.get(last_prompt, self.canned_responses.get("default", f"Mock reply to: {last_prompt}"))
        return LLMResponse(content=content, model=self.model_name, provider="mock")

    def chat(self, messages: List[Message], **kwargs) -> LLMResponse:
        return self.generate(messages, **kwargs)

    def generate_stream(self, messages: List[Message], **kwargs) -> Iterator[str]:
        self.call_history.append(messages)
        resp = self.generate(messages, **kwargs)
        for token in resp.content.split(" "):
            yield token + " "
