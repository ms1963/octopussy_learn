import threading
from typing import Dict, Optional

class TokenBudgetExceededError(Exception):
    pass

class TokenBudgetManager:
    """
    Tracks token budgets for single users, specific LLMs, and global limit.
    Hardened for concurrent enterprise multi-tenant agent execution.
    """
    def __init__(self, default_user_limit: int = 100_000, global_limit: int = 1_000_000, global_budget_tokens: Optional[int] = None, user_budget_tokens: Optional[int] = None):
        self.default_user_limit = user_budget_tokens or default_user_limit
        self.global_limit = global_budget_tokens or global_limit
        self.user_limits: Dict[str, int] = {}
        self.user_usage: Dict[str, int] = {}
        self.model_usage: Dict[str, int] = {}
        self.global_usage: int = 0
        self._lock = threading.Lock()

    def set_user_limit(self, user_id: str, limit: int):
        with self._lock:
            self.user_limits[user_id] = max(0, int(limit))

    def check_and_consume(self, user_id: str, model_name: str, tokens: int):
        tokens_int = int(tokens)
        if tokens_int <= 0:
            return

        with self._lock:
            limit = self.user_limits.get(user_id, self.default_user_limit)
            current = self.user_usage.get(user_id, 0)
            if current + tokens_int > limit:
                raise TokenBudgetExceededError(
                    f"User '{user_id}' exceeded token budget: {current + tokens_int} > {limit}"
                )
            if self.global_usage + tokens_int > self.global_limit:
                raise TokenBudgetExceededError(
                    f"Global token budget exceeded: {self.global_usage + tokens_int} > {self.global_limit}"
                )
            self.user_usage[user_id] = current + tokens_int
            self.model_usage[model_name] = self.model_usage.get(model_name, 0) + tokens_int
            self.global_usage += tokens_int

    def get_user_usage(self, user_id: str) -> int:
        with self._lock:
            return self.user_usage.get(user_id, 0)

    def get_stats(self) -> dict:
        with self._lock:
            return {
                "global_usage": self.global_usage,
                "global_limit": self.global_limit,
                "model_usage": dict(self.model_usage),
                "user_count": len(self.user_usage)
            }

    def get_global_usage(self) -> int:
        with self._lock:
            return self.global_usage

    def get_model_usage(self, model_name: str) -> int:
        with self._lock:
            return self.model_usage.get(model_name, 0)

    def reset_user(self, user_id: str):
        with self._lock:
            self.user_usage[user_id] = 0

    def consume(self, user_id: str, model_name: str, tokens: int) -> bool:
        try:
            self.check_and_consume(user_id, model_name, tokens)
            return True
        except TokenBudgetExceededError:
            return False
