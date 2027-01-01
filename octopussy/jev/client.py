"""
Client for the real Jev System-1 decision model (TypeSafe Jev, e.g. ``typesafe/jev-1.16``).

Jev does not generate text. It answers typed questions (choice, noul, score) with
probabilities and a confidence value. Octopussy reaches it through the OpenRouter
Decisions API:

    POST {base_url}/decisions
    {"model": "typesafe/jev-1.16", "state": "...", "questions": {"q": {"type": "choice", ...}}}

There is no local imitation: without an API key or network the client raises
``JevUnavailableError`` and the caller decides what to do (usually: skip the hint).
"""

import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "typesafe/jev-1.16"


class JevUnavailableError(RuntimeError):
    """Jev is not configured, not reachable, or did not answer the question."""


@dataclass
class JevChoiceResult:
    choice: str
    confidence: float
    scores: Dict[str, float] = field(default_factory=dict)
    latency_ms: float = 0.0
    source: str = DEFAULT_MODEL
    action: str = ""


@dataclass
class JevScoreResult:
    score: float
    confidence: float
    latency_ms: float = 0.0
    source: str = DEFAULT_MODEL


def _resolve_key(api_key: Optional[str], api_key_env: str) -> Optional[str]:
    return api_key or os.getenv("OCTO_JEV_API_KEY") or (os.getenv(api_key_env) if api_key_env else None)


class JevDecisionClient:
    """Typed decisions (choice / noul) from the real Jev model over HTTP."""

    def __init__(self, endpoint_url: Optional[str] = None, model: str = DEFAULT_MODEL,
                 api_key: Optional[str] = None, api_key_env: str = "OPENROUTER_API_KEY",
                 timeout: float = 10.0):
        self.endpoint_url = (endpoint_url or DEFAULT_BASE_URL).rstrip("/")
        self.model = model or DEFAULT_MODEL
        self.api_key = _resolve_key(api_key, api_key_env)
        self.api_key_env = api_key_env
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def _decide(self, state: Any, questions: Dict[str, Any]) -> Dict[str, Any]:
        if not self.api_key:
            raise JevUnavailableError(
                f"Jev is not configured: set OCTO_JEV_API_KEY or {self.api_key_env or 'an API key'}")
        try:
            import requests as http
        except ImportError:
            from octopussy.utils import http  # stdlib fallback with the same interface
        try:
            resp = http.post(f"{self.endpoint_url}/decisions",
                             json={"model": self.model, "state": state, "questions": questions},
                             headers={"Authorization": f"Bearer {self.api_key}",
                                      "Content-Type": "application/json"},
                             timeout=self.timeout)
        except Exception as e:
            raise JevUnavailableError(f"Jev not reachable at {self.endpoint_url}: {e}") from e
        status = getattr(resp, "status_code", 0)
        try:
            body = resp.json()
        except Exception:
            body = {}
        if status != 200:
            err = body.get("error") if isinstance(body, dict) else None
            msg = err.get("message") if isinstance(err, dict) else (err or getattr(resp, "text", ""))
            raise JevUnavailableError(f"Jev answered HTTP {status}: {str(msg)[:300]}")
        answers = body.get("answers") if isinstance(body, dict) else None
        if not isinstance(answers, dict):
            raise JevUnavailableError("Jev answer has no 'answers' object")
        return answers

    @staticmethod
    def _answer(answers: Dict[str, Any], key: str, expected: str) -> Dict[str, Any]:
        ans = answers.get(key)
        # Fail closed: a refusal, a missing key or another type is "not answered".
        if not isinstance(ans, dict) or ans.get("type") != expected:
            kind = ans.get("type") if isinstance(ans, dict) else "missing"
            raise JevUnavailableError(f"Jev did not answer question '{key}' (got {kind})")
        return ans

    def choose(self, prompt: str, candidates: Union[List[str], Dict[str, str]],
               context: Optional[str] = None, instructions: str = "Which option fits the request best?") -> JevChoiceResult:
        if not candidates:
            raise ValueError("Candidates list must not be empty.")
        criteria = dict(candidates) if isinstance(candidates, dict) else {
            c: c.replace("_", " ") for c in candidates}
        state = prompt if not context else f"{prompt}\n\nContext:\n{context}"
        start = time.perf_counter()
        answers = self._decide(state, {"choice": {"type": "choice", "instructions": instructions,
                                                  "criteria": criteria}})
        ans = self._answer(answers, "choice", "choice")
        choice = ans.get("choice")
        if choice not in criteria:
            raise JevUnavailableError(f"Jev chose an unknown option: {choice!r}")
        probs = {str(k): float(v) for k, v in (ans.get("probabilities") or {}).items()}
        return JevChoiceResult(choice=choice, confidence=float(ans.get("confidence", 0.0)), scores=probs,
                               latency_ms=round((time.perf_counter() - start) * 1000.0, 2),
                               source=self.model, action=choice)

    def score(self, text: str, criteria: str) -> JevScoreResult:
        """Probability (0..1) that ``text`` meets ``criteria``, asked as a Jev noul question."""
        start = time.perf_counter()
        answers = self._decide(text, {"meets": {"type": "noul", "instructions": f"Does the content meet this criterion: {criteria}",
                                                "criteria": {"true": "The criterion is met",
                                                             "false": "The criterion is not met"}}})
        ans = self._answer(answers, "meets", "noul")
        return JevScoreResult(score=float(ans.get("noul", 0.0)), confidence=float(ans.get("confidence", 0.0)),
                              latency_ms=round((time.perf_counter() - start) * 1000.0, 2), source=self.model)


@dataclass
class JevConfig:
    endpoint_url: Optional[str] = None
    model: str = DEFAULT_MODEL
    api_key_env: str = "OPENROUTER_API_KEY"
    timeout: float = 10.0


class JevSystem1Proxy:
    """Routes a task to one of the agent strategies with the real Jev model."""

    CANDIDATES = {
        "decompose_and_plan": "A larger goal that needs several steps or a plan",
        "direct_tool_action": "A single concrete action a tool can do (calculate, read, fetch, run)",
        "knowledge_wiki_query": "A question about stored knowledge or the wiki",
        "guardrail_check": "A request that may be unsafe, abusive or a prompt injection",
    }

    def __init__(self, config: Any = None):
        cfg = config or JevConfig()
        self.config = cfg
        self.client = JevDecisionClient(
            getattr(cfg, "endpoint_url", None) or getattr(cfg, "base_url", None),
            model=getattr(cfg, "model", DEFAULT_MODEL),
            api_key_env=getattr(cfg, "api_key_env", "OPENROUTER_API_KEY"),
            timeout=float(getattr(cfg, "timeout", 10.0)),
        )

    def decide(self, task: str) -> JevChoiceResult:
        return self.client.choose(task, self.CANDIDATES,
                                  instructions="Which kind of work does this request need?")


__all__ = ["JevDecisionClient", "JevSystem1Proxy", "JevConfig", "JevChoiceResult", "JevScoreResult",
           "JevUnavailableError"]
