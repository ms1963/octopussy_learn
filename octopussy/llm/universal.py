"""
Universal LLM Provider Implementations for Octopussy.
Supports:
- OpenAI & Generic OpenAI (Custom base_url)
- Anthropic & Generic Anthropic (Custom base_url)
- LM Studio (OpenAI-compatible local server, default port 1234)
- llama.cpp server (OpenAI-compatible local server, default port 8080)
- MLX-LM server (OpenAI-compatible local server, default port 8080)
- Groq (ultra-fast inference, OpenAI-compatible)
- Google Gemini (v1beta OpenAI-compatible endpoint or Gemini native API)
- Microsoft Azure OpenAI (OpenAI API with api-version parameter and api-key header)
- Amazon AWS Bedrock / AWS OpenAI-compatible Gateway
"""

import os
import time
import json
from typing import List, Dict, Any, Optional, Iterator

try:
    import requests
except ImportError:
    from octopussy.utils import http as requests

from octopussy.llm.base import BaseLLMProvider, Message, LLMResponse


class OpenAICompatibleProvider(BaseLLMProvider):
    """
    Versatile OpenAI-compatible provider.
    Used for OpenAI, Generic OpenAI, LM Studio, llama.cpp, MLX, Groq, Google Gemini, and AWS/Azure gateways.
    """
    def __init__(
        self,
        provider_name: str,
        model: str,
        base_url: str,
        api_key: Optional[str] = None,
        extra_headers: Optional[Dict[str, str]] = None,
        extra_params: Optional[Dict[str, Any]] = None,
        timeout: int = 20
    ):
        self.provider_name = provider_name.lower()
        self.model = model
        self.base_url = base_url.rstrip("/")
        # No implicit environment lookup: a key meant for one vendor must never reach another endpoint.
        self.api_key = api_key or ""
        self.extra_headers = extra_headers or {}
        self.extra_params = extra_params or {}
        self.timeout = float(os.getenv("OCTO_LLM_TIMEOUT", timeout))
        self._use_completion_tokens = False   # learned from an HTTP 400 of the server
        self._dropped_params: set = set()

    def get_model_name(self) -> str:
        return f"{self.provider_name}/{self.model}"

    def _format_messages(self, messages: List[Message]) -> List[Dict[str, Any]]:
        formatted = []
        for m in messages:
            if not getattr(m, "attachments", None):
                formatted.append({"role": m.role, "content": m.content})
            else:
                parts: List[Dict[str, Any]] = []
                if m.content:
                    parts.append({"type": "text", "text": m.content})
                for att in m.attachments:
                    # If attachment has OpenAI part helper
                    if hasattr(att, "to_openrouter_part"):
                        parts.append(att.to_openrouter_part())
                    else:
                        parts.append({"type": "text", "text": f"[{att.type}: {att.filename}]"})
                formatted.append({"role": m.role, "content": parts})
        return formatted

    def _completions_url(self) -> str:
        url = f"{self.base_url}/chat/completions"
        if self.provider_name == "azure" and "api-version=" not in url:
            url += "?api-version=" + os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21")
        return url

    def _headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json", **self.extra_headers}
        if self.api_key:
            if "azure" in self.provider_name and "api-key" not in headers:
                headers["api-key"] = self.api_key
            else:
                headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _payload(self, messages: List[Message], stream: bool, **kwargs) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"model": self.model, "messages": self._format_messages(messages)}
        if "temperature" not in self._dropped_params:
            payload["temperature"] = kwargs.get("temperature", 0.7)
        # OpenAI replaced max_tokens by max_completion_tokens; its current models reject max_tokens.
        token_key = "max_completion_tokens" if (self.provider_name == "openai" or self._use_completion_tokens) \
            else "max_tokens"
        payload[token_key] = kwargs.get("max_tokens", 4096)
        if stream:
            payload["stream"] = True
        payload.update(self.extra_params)
        return payload

    def _adapt_to_rejection(self, payload: Dict[str, Any], resp) -> bool:
        """
        Adjust the payload when the server rejected one of the sampling parameters (HTTP 400),
        e.g. newer OpenAI models: "Unsupported parameter: 'max_tokens' ... use 'max_completion_tokens'"
        or "Unsupported value: 'temperature' ... Only the default (1) value is supported".
        Returns True when the request should be sent again. The adjustment is kept for later calls.
        """
        if getattr(resp, "status_code", 0) != 400:
            return False
        try:
            text = str(resp.text).lower()
        except Exception:
            return False
        if "max_tokens" in payload and "max_tokens" in text and "max_completion_tokens" in text:
            payload["max_completion_tokens"] = payload.pop("max_tokens")
            self._use_completion_tokens = True
            return True
        if "temperature" in payload and "temperature" in text and any(
                w in text for w in ("unsupported", "not supported", "does not support", "only the default")):
            payload.pop("temperature")
            self._dropped_params.add("temperature")
            return True
        return False

    def _post(self, payload: Dict[str, Any], stream: bool = False):
        url, headers = self._completions_url(), self._headers()
        for _ in range(3):                     # at most two parameter adjustments
            if stream:
                resp = requests.post(url, json=payload, headers=headers, stream=True, timeout=self.timeout)
            else:
                resp = requests.post(url, json=payload, headers=headers, timeout=self.timeout)
            if not self._adapt_to_rejection(payload, resp):
                break
        return resp

    def generate(self, messages: List[Message], **kwargs) -> LLMResponse:
        payload = self._payload(messages, stream=False, **kwargs)
        start = time.perf_counter()
        resp = self._post(payload)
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
            provider=self.provider_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            latency_ms=round(latency, 2),
            raw_response=data
        )

    def generate_stream(self, messages: List[Message], **kwargs) -> Iterator[str]:
        resp = self._post(self._payload(messages, stream=True, **kwargs), stream=True)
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


class AnthropicCompatibleProvider(BaseLLMProvider):
    """
    Anthropic & Generic Anthropic provider.
    Connects to native Anthropic API (https://api.anthropic.com/v1) or any custom gateway.
    """
    def __init__(
        self,
        provider_name: str = "anthropic",
        model: str = "claude-3-5-sonnet-20241022",
        base_url: str = "https://api.anthropic.com/v1",
        api_key: Optional[str] = None,
        anthropic_version: str = "2023-06-01",
        timeout: int = 25
    ):
        self.provider_name = provider_name.lower()
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY", "")
        self.anthropic_version = anthropic_version
        self.timeout = float(os.getenv("OCTO_LLM_TIMEOUT", timeout))

    def get_model_name(self) -> str:
        return f"{self.provider_name}/{self.model}"

    def _headers(self) -> Dict[str, str]:
        return {
            "x-api-key": self.api_key,
            "anthropic-version": self.anthropic_version,
            "Content-Type": "application/json"
        }

    def _payload(self, messages: List[Message], **kwargs) -> Dict[str, Any]:
        system_prompt = ""
        chat_messages = []
        for m in messages:
            if m.role == "system":
                system_prompt += (m.content + "\n")
            else:
                chat_messages.append({"role": m.role, "content": m.content})

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": chat_messages,
            "max_tokens": kwargs.get("max_tokens", 4096),
            "temperature": kwargs.get("temperature", 0.7)
        }
        if system_prompt.strip():
            payload["system"] = system_prompt.strip()
        return payload

    def generate(self, messages: List[Message], **kwargs) -> LLMResponse:
        url = f"{self.base_url}/messages"
        payload = self._payload(messages, **kwargs)
        start = time.perf_counter()
        resp = requests.post(url, json=payload, headers=self._headers(), timeout=self.timeout)
        latency = (time.perf_counter() - start) * 1000.0
        resp.raise_for_status()
        data = resp.json()

        content = ""
        for block in data.get("content", []):
            if block.get("type") == "text":
                content += block.get("text", "")

        usage = data.get("usage", {})
        prompt_tokens = usage.get("input_tokens", 0)
        completion_tokens = usage.get("output_tokens", 0)

        return LLMResponse(
            content=content,
            model=self.model,
            provider=self.provider_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            latency_ms=round(latency, 2),
            raw_response=data
        )

    def generate_stream(self, messages: List[Message], **kwargs) -> Iterator[str]:
        """Real server-sent-event streaming of the Anthropic Messages API (content_block_delta events)."""
        payload = self._payload(messages, **kwargs)
        payload["stream"] = True
        resp = requests.post(f"{self.base_url}/messages", json=payload, headers=self._headers(),
                             stream=True, timeout=self.timeout)
        resp.raise_for_status()
        for line in resp.iter_lines():
            if not line:
                continue
            line_str = line.decode("utf-8") if isinstance(line, bytes) else line
            if not line_str.startswith("data:"):
                continue
            try:
                event = json.loads(line_str[5:].strip())
            except ValueError:
                continue
            etype = event.get("type")
            if etype == "content_block_delta":
                text = event.get("delta", {}).get("text")
                if text:
                    yield text
            elif etype == "error":
                raise RuntimeError(f"Anthropic stream error: {event.get('error')}")
            elif etype == "message_stop":
                break
