import json
import os
import threading
import time
from typing import Dict, Optional

class TokenBudgetExceededError(Exception):
    pass

class TokenBudgetManager:
    """
    Tracks token budgets for single users, specific LLMs, and global limit.
    Hardened for concurrent enterprise multi-tenant agent execution.
    """
    def __init__(self, default_user_limit: int = 100_000, global_limit: int = 1_000_000, global_budget_tokens: Optional[int] = None, user_budget_tokens: Optional[int] = None,
                 store_path: Optional[str] = None, period: str = "total"):
        self.default_user_limit = user_budget_tokens or default_user_limit
        self.global_limit = global_budget_tokens or global_limit
        self.user_limits: Dict[str, int] = {}
        self.user_usage: Dict[str, int] = {}
        self.model_usage: Dict[str, int] = {}
        self.global_usage: int = 0
        self._lock = threading.Lock()
        # A limit of 0 means unlimited. Usage is kept per period (daily, monthly, total)
        # and, with a store_path, survives restarts.
        if period not in ("daily", "monthly", "total"):
            raise ValueError("period must be daily, monthly or total")
        self.period = period
        self.store_path = store_path
        self._period_key = self._current_period()
        self._load()

    # -- period and persistence ---------------------------------------------------
    def _current_period(self) -> str:
        if self.period == "daily":
            return time.strftime("%Y-%m-%d")
        if self.period == "monthly":
            return time.strftime("%Y-%m")
        return "total"

    def _roll_period(self) -> None:
        """Start from zero when a new day/month began (lock must be held)."""
        key = self._current_period()
        if key != self._period_key:
            self._period_key = key
            self.user_usage.clear()
            self.model_usage.clear()
            self.global_usage = 0

    def _load(self) -> None:
        if not self.store_path or not os.path.exists(self.store_path):
            return
        with open(self.store_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.user_limits = {k: int(v) for k, v in data.get("user_limits", {}).items()}
        if data.get("period") == self.period and data.get("period_key") == self._period_key:
            self.user_usage = {k: int(v) for k, v in data.get("user_usage", {}).items()}
            self.model_usage = {k: int(v) for k, v in data.get("model_usage", {}).items()}
            self.global_usage = int(data.get("global_usage", 0))

    def _save(self) -> None:
        """Write usage to disk (lock must be held)."""
        if not self.store_path:
            return
        os.makedirs(os.path.dirname(os.path.abspath(self.store_path)), exist_ok=True)
        tmp = f"{self.store_path}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"period": self.period, "period_key": self._period_key, "global_usage": self.global_usage,
                       "user_usage": self.user_usage, "model_usage": self.model_usage,
                       "user_limits": self.user_limits}, f, indent=2)
        os.replace(tmp, self.store_path)

    def _limit_for(self, user_id: str) -> int:
        return self.user_limits.get(user_id, self.default_user_limit)

    def remaining(self, user_id: str) -> Optional[int]:
        """Tokens the user may still spend (None = unlimited)."""
        with self._lock:
            self._roll_period()
            left = []
            limit = self._limit_for(user_id)
            if limit > 0:
                left.append(limit - self.user_usage.get(user_id, 0))
            if self.global_limit > 0:
                left.append(self.global_limit - self.global_usage)
            return max(0, min(left)) if left else None

    def ensure_available(self, user_id: str, estimated_tokens: int = 1) -> None:
        """Raise TokenBudgetExceededError when the next call would not fit the budget."""
        with self._lock:
            self._roll_period()
            limit = self._limit_for(user_id)
            current = self.user_usage.get(user_id, 0)
            if limit > 0 and current + estimated_tokens > limit:
                raise TokenBudgetExceededError(
                    f"User '{user_id}' exceeded token budget ({self.period}): {current} used of {limit}, "
                    f"next call needs about {estimated_tokens}")
            if self.global_limit > 0 and self.global_usage + estimated_tokens > self.global_limit:
                raise TokenBudgetExceededError(
                    f"Global token budget exceeded ({self.period}): {self.global_usage} used of {self.global_limit}")

    def record(self, user_id: str, model_name: str, tokens: int) -> None:
        """Book tokens that were really spent (never raises: the provider already charged them)."""
        tokens_int = int(tokens)
        if tokens_int <= 0:
            return
        with self._lock:
            self._roll_period()
            self.user_usage[user_id] = self.user_usage.get(user_id, 0) + tokens_int
            self.model_usage[model_name] = self.model_usage.get(model_name, 0) + tokens_int
            self.global_usage += tokens_int
            self._save()

    def set_user_limit(self, user_id: str, limit: int):
        with self._lock:
            self.user_limits[user_id] = max(0, int(limit))
            self._save()

    def check_and_consume(self, user_id: str, model_name: str, tokens: int):
        tokens_int = int(tokens)
        if tokens_int <= 0:
            return

        with self._lock:
            self._roll_period()
            limit = self.user_limits.get(user_id, self.default_user_limit)
            current = self.user_usage.get(user_id, 0)
            if limit > 0 and current + tokens_int > limit:
                raise TokenBudgetExceededError(
                    f"User '{user_id}' exceeded token budget: {current + tokens_int} > {limit}"
                )
            if self.global_limit > 0 and self.global_usage + tokens_int > self.global_limit:
                raise TokenBudgetExceededError(
                    f"Global token budget exceeded: {self.global_usage + tokens_int} > {self.global_limit}"
                )
            self.user_usage[user_id] = current + tokens_int
            self.model_usage[model_name] = self.model_usage.get(model_name, 0) + tokens_int
            self.global_usage += tokens_int
            self._save()

    def get_user_usage(self, user_id: str) -> int:
        with self._lock:
            return self.user_usage.get(user_id, 0)

    def get_stats(self) -> dict:
        with self._lock:
            return {
                "period": self.period,
                "period_key": self._period_key,
                "default_user_limit": self.default_user_limit,
                "user_usage": dict(self.user_usage),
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
            self._save()

    def consume(self, user_id: str, model_name: str, tokens: int) -> bool:
        try:
            self.check_and_consume(user_id, model_name, tokens)
            return True
        except TokenBudgetExceededError:
            return False
