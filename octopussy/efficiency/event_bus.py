import asyncio
import logging
from collections import defaultdict
from typing import Callable, Any, Dict, List

logger = logging.getLogger("octopussy.efficiency.event_bus")

class EventBus:
    """
    POSA Publisher-Subscriber Event Bus.
    Supports both synchronous listeners and asynchronous subscribers
    for streaming agent activity, thinking, and channel events.
    """
    def __init__(self):
        self.subscribers: Dict[str, List[Callable[[Any], Any]]] = defaultdict(list)

    def subscribe(self, topic: str, handler: Callable[[Any], Any]):
        self.subscribers[topic].append(handler)

    def unsubscribe(self, topic: str, handler: Callable[[Any], Any]):
        if handler in self.subscribers[topic]:
            self.subscribers[topic].remove(handler)

    def publish(self, topic: str, data: Any):
        for handler in self.subscribers.get(topic, []):
            try:
                if asyncio.iscoroutinefunction(handler):
                    asyncio.create_task(handler(data))
                else:
                    handler(data)
            except Exception as e:
                logger.error(f"Error notifying subscriber for topic '{topic}': {e}")
