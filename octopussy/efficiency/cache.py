import time
from collections import OrderedDict
from typing import Any, Optional

class TieredCache:
    """
    Efficiency Pattern: Multi-tiered LRU Cache with Time-to-Live (TTL).
    Prevents redundant LLM inferences and repeated tool executions.
    """
    def __init__(self, max_size: int = 1000, default_ttl_sec: float = 300.0):
        self.max_size = max_size
        self.default_ttl = default_ttl_sec
        self.store: OrderedDict[str, tuple[Any, float]] = OrderedDict()

    def get(self, key: str) -> Optional[Any]:
        if key not in self.store:
            return None
        value, expiry = self.store[key]
        if time.time() > expiry:
            del self.store[key]
            return None
        self.store.move_to_end(key)
        return value

    def set(self, key: str, value: Any, ttl_sec: Optional[float] = None):
        expiry = time.time() + (ttl_sec if ttl_sec is not None else self.default_ttl)
        if key in self.store:
            del self.store[key]
        elif len(self.store) >= self.max_size:
            self.store.popitem(last=False)
        self.store[key] = (value, expiry)

    def invalidate(self, key: str):
        if key in self.store:
            del self.store[key]

    def clear(self):
        self.store.clear()
