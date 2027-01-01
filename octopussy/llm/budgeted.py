"""
Token budgets for every agent run.

BudgetedLLMProvider wraps a real provider: before each call it checks the user's and
the global budget (security.per_user_token_budget / global_token_budget), after the
call it books the tokens the provider reported. Providers that report no usage are
booked with an estimate of four characters per token, so a budget can never be
bypassed by a provider without usage data.
"""

import threading
from typing import Dict, Iterator, List, Optional

from octopussy.llm.base import BaseLLMProvider, LLMResponse, Message
from octopussy.security.token_budget import TokenBudgetManager, TokenBudgetExceededError  # noqa: F401

_managers: Dict[str, TokenBudgetManager] = {}
_lock = threading.Lock()


def estimate_tokens(text: str) -> int:
    return max(1, len(text or "") // 4)


def _messages_text(messages: List[Message]) -> str:
    parts = []
    for m in messages or []:
        try:
            parts.append(m.get_full_text())
        except Exception:
            parts.append(str(getattr(m, "content", "")))
    return "\n".join(parts)


def get_budget_manager(cfg=None) -> TokenBudgetManager:
    """The shared, persistent budget manager of a configuration (one per store file)."""
    if cfg is None:
        from octopussy.config import get_config
        cfg = get_config()
    sec = cfg.security
    store = cfg.data_path("security", "token_usage.json")
    key = f"{store}|{sec.budget_period}"
    with _lock:
        mgr = _managers.get(key)
        if mgr is None:
            mgr = TokenBudgetManager(default_user_limit=int(sec.per_user_token_budget),
                                     global_limit=int(sec.global_token_budget),
                                     store_path=store, period=sec.budget_period)
            _managers[key] = mgr
        else:
            # Limits follow the current configuration (usage stays).
            mgr.default_user_limit = int(sec.per_user_token_budget)
            mgr.global_limit = int(sec.global_token_budget)
        return mgr


class BudgetedLLMProvider(BaseLLMProvider):
    """Decorator around a provider that enforces and books the token budget of one user."""

    def __init__(self, inner: BaseLLMProvider, manager: TokenBudgetManager, user_id: str):
        self.inner = inner
        self.manager = manager
        self.user_id = user_id or "anonymous"

    def get_model_name(self) -> str:
        return self.inner.get_model_name()

    def __getattr__(self, name):
        # Attributes of the wrapped provider (base_url, model, ...) stay visible.
        if name == "inner":
            raise AttributeError(name)
        return getattr(self.inner, name)

    def generate(self, messages: List[Message], **kwargs) -> LLMResponse:
        prompt_estimate = estimate_tokens(_messages_text(messages))
        self.manager.ensure_available(self.user_id, prompt_estimate)
        response = self.inner.generate(messages, **kwargs)
        used = int(getattr(response, "total_tokens", 0) or 0)
        if used <= 0:
            used = (int(getattr(response, "prompt_tokens", 0) or 0)
                    + int(getattr(response, "completion_tokens", 0) or 0))
        if used <= 0:
            used = prompt_estimate + estimate_tokens(getattr(response, "content", ""))
        self.manager.record(self.user_id, self.get_model_name(), used)
        return response

    def generate_stream(self, messages: List[Message], **kwargs) -> Iterator[str]:
        prompt_estimate = estimate_tokens(_messages_text(messages))
        self.manager.ensure_available(self.user_id, prompt_estimate)
        produced = []
        try:
            for token in self.inner.generate_stream(messages, **kwargs):
                produced.append(token)
                yield token
        finally:
            self.manager.record(self.user_id, self.get_model_name(),
                                prompt_estimate + estimate_tokens("".join(produced)))


def with_budget(llm: BaseLLMProvider, user_id: str, cfg=None) -> BaseLLMProvider:
    """Wrap `llm` with the budget of `user_id` (no-op when both budgets are unlimited)."""
    if cfg is None:
        from octopussy.config import get_config
        cfg = get_config()
    if isinstance(llm, BudgetedLLMProvider):
        llm = llm.inner
    if int(cfg.security.per_user_token_budget) <= 0 and int(cfg.security.global_token_budget) <= 0:
        return llm
    return BudgetedLLMProvider(llm, get_budget_manager(cfg), user_id)
