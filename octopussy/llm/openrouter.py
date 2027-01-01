import time
import json
try:
    import requests
except ImportError:
    from octopussy.utils import http as requests
from typing import List, Dict, Any, Optional, Iterator
from octopussy.llm.base import BaseLLMProvider, Message, LLMResponse

class OpenRouterProvider(BaseLLMProvider):
    """Real OpenRouter client connecting to OpenRouter API (OpenAI-compatible)."""
    def __init__(self, api_key: str, model: str = "anthropic/claude-3.5-sonnet", base_url: str = "https://openrouter.ai/api/v1", timeout: Optional[int] = None):
        import os
        resolved_timeout = timeout or float(os.getenv("OPENROUTER_TIMEOUT", os.getenv("OCTO_LLM_TIMEOUT", "60")))
        self.timeout = resolved_timeout
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")

    def get_model_name(self) -> str:
        return f"openrouter/{self.model}"

    def _format_messages_payload(self, messages: List[Message]) -> List[Dict[str, Any]]:
        formatted = []
        for m in messages:
            if not getattr(m, "attachments", None):
                formatted.append({"role": m.role, "content": m.content})
            else:
                parts: List[Dict[str, Any]] = []
                if m.content:
                    parts.append({"type": "text", "text": m.content})
                for att in m.attachments:
                    parts.append(att.to_openrouter_part())
                formatted.append({"role": m.role, "content": parts})
        return formatted

    def generate(self, messages: List[Message], **kwargs) -> LLMResponse:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": "https://octopussy.ai",
            "X-Title": "Octopussy Agentic AI Platform",
            "Content-Type": "application/json"
        }
        payload = {
            "model": self.model,
            "messages": self._format_messages_payload(messages),
            "temperature": kwargs.get("temperature", 0.7),
            "max_tokens": kwargs.get("max_tokens", 4096)
        }
        start = time.perf_counter()
        resp = requests.post(url, json=payload, headers=headers, timeout=self.timeout)
        latency = (time.perf_counter() - start) * 1000.0
        resp.raise_for_status()
        data = resp.json()

        choice = data.get("choices", [{}])[0]
        content = choice.get("message", {}).get("content", "")
        usage = data.get("usage", {})
        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)

        return LLMResponse(
            content=content,
            model=self.model,
            provider="openrouter",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            latency_ms=round(latency, 2),
            raw_response=data
        )

    def generate_stream(self, messages: List[Message], **kwargs) -> Iterator[str]:
        """Stream tokens directly from OpenRouter via Server-Sent Events."""
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": "https://octopussy.ai",
            "X-Title": "Octopussy Agentic AI Platform",
            "Content-Type": "application/json"
        }
        payload = {
            "model": self.model,
            "messages": self._format_messages_payload(messages),
            "temperature": kwargs.get("temperature", 0.7),
            "max_tokens": kwargs.get("max_tokens", 4096),
            "stream": True
        }
        resp = requests.post(url, json=payload, headers=headers, stream=True, timeout=self.timeout)
        resp.raise_for_status()

        for line in resp.iter_lines():
            if not line:
                continue
            line_str = line.decode("utf-8") if isinstance(line, bytes) else line
            if line_str.startswith("data: "):
                data_str = line_str[6:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    chunk = json.loads(data_str)
                    choices = chunk.get("choices", [])
                    if choices:
                        delta = choices[0].get("delta", {})
                        token = delta.get("content")
                        if token:
                            yield token
                except Exception:
                    continue
