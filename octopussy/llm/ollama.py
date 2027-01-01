import time
import json
try:
    import requests
except ImportError:
    from octopussy.utils import http as requests
from typing import List, Dict, Any, Optional, Iterator
from octopussy.llm.base import BaseLLMProvider, Message, LLMResponse

class OllamaProvider(BaseLLMProvider):
    """Real Ollama HTTP client connecting to local Ollama instance (default port 11434)."""
    def __init__(self, model: str = "llama3", base_url: str = "http://localhost:11434", timeout: Optional[int] = None):
        import os
        # Local models on CPU need time to load and generate; OCTO_LLM_TIMEOUT / OLLAMA_TIMEOUT override.
        resolved_timeout = timeout or float(os.getenv("OLLAMA_TIMEOUT", os.getenv("OCTO_LLM_TIMEOUT", "180")))
        self.timeout = resolved_timeout
        self.model = model
        self.base_url = base_url.rstrip("/")
        # Ollama's own context window is small and silently truncates long prompts (system prompt + tools).
        self.num_ctx = int(os.getenv("OLLAMA_NUM_CTX", "16384"))
        # Reasoning models (muse-glimmer, qwen3, deepseek-r1, gpt-oss ...) think before they
        # answer when "think" is not set, which can take minutes on local hardware.
        # OLLAMA_THINK=false (default) turns it off, true turns it on, "default" sends nothing.
        think = os.getenv("OLLAMA_THINK", "false").strip().lower()
        self.think: Optional[bool] = {"true": True, "1": True, "yes": True,
                                      "false": False, "0": False, "no": False}.get(think)

    def get_model_name(self) -> str:
        return f"ollama/{self.model}"

    def _options(self, **kwargs) -> Dict[str, Any]:
        options = {"temperature": kwargs.get("temperature", 0.7), "num_ctx": self.num_ctx}
        if kwargs.get("max_tokens"):
            options["num_predict"] = int(kwargs["max_tokens"])
        return options

    def _payload(self, messages: List[Message], stream: bool, **kwargs) -> Dict[str, Any]:
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": stream,
            "options": self._options(**kwargs)
        }
        if self.think is not None:
            payload["think"] = self.think
        return payload

    def _post(self, payload: Dict[str, Any], stream: bool = False):
        resp = requests.post(f"{self.base_url}/api/chat", json=payload, stream=stream, timeout=self.timeout)
        if getattr(resp, "status_code", 200) == 400 and "think" in payload and "think" in (resp.text or "").lower():
            # This Ollama/model combination rejects the think flag: retry without it, once.
            self.think = None
            payload = {k: v for k, v in payload.items() if k != "think"}
            resp = requests.post(f"{self.base_url}/api/chat", json=payload, stream=stream, timeout=self.timeout)
        resp.raise_for_status()
        return resp

    @staticmethod
    def tool_calls_as_action(message: Dict[str, Any]) -> str:
        """Native Ollama tool calls (message.tool_calls) as an ``Action:`` line for the ReACT parser."""
        for tc in message.get("tool_calls") or []:
            fn = tc.get("function") or {}
            args = fn.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    args = {"input": args}
            if fn.get("name"):
                return "Action: " + json.dumps({"tool": fn["name"], "arguments": args}, ensure_ascii=False)
        return ""

    def generate(self, messages: List[Message], **kwargs) -> LLMResponse:
        payload = self._payload(messages, stream=False, **kwargs)
        start = time.perf_counter()
        resp = self._post(payload)
        latency = (time.perf_counter() - start) * 1000.0
        data = resp.json()

        message = data.get("message", {}) or {}
        content = message.get("content", "") or ""
        action = self.tool_calls_as_action(message)
        if action:
            content = (content.strip() + "\n" + action).strip()
        prompt_tokens = data.get("prompt_eval_count", 0)
        completion_tokens = data.get("eval_count", 0)

        return LLMResponse(
            content=content,
            model=self.model,
            provider="ollama",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            latency_ms=round(latency, 2),
            raw_response=data
        )

    def generate_stream(self, messages: List[Message], **kwargs) -> Iterator[str]:
        """Stream tokens directly from Ollama via newline-delimited JSON chunks."""
        resp = self._post(self._payload(messages, stream=True, **kwargs), stream=True)

        for line in resp.iter_lines():
            if not line:
                continue
            line_str = line.decode("utf-8") if isinstance(line, bytes) else line
            try:
                data = json.loads(line_str)
                token = data.get("message", {}).get("content", "")
                if token:
                    yield token
                if data.get("done", False):
                    break
            except Exception:
                continue
