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

    def get_model_name(self) -> str:
        return f"ollama/{self.model}"

    def _options(self, **kwargs) -> Dict[str, Any]:
        options = {"temperature": kwargs.get("temperature", 0.7), "num_ctx": self.num_ctx}
        if kwargs.get("max_tokens"):
            options["num_predict"] = int(kwargs["max_tokens"])
        return options

    def generate(self, messages: List[Message], **kwargs) -> LLMResponse:
        url = f"{self.base_url}/api/chat"
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "options": self._options(**kwargs)
        }
        start = time.perf_counter()
        resp = requests.post(url, json=payload, timeout=self.timeout)
        latency = (time.perf_counter() - start) * 1000.0
        resp.raise_for_status()
        data = resp.json()

        content = data.get("message", {}).get("content", "")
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
        url = f"{self.base_url}/api/chat"
        payload = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
            "options": self._options(**kwargs)
        }
        resp = requests.post(url, json=payload, stream=True, timeout=self.timeout)
        resp.raise_for_status()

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
