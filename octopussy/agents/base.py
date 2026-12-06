from abc import ABC, abstractmethod
from typing import List, Callable, Dict, Any, Optional

class AgentObserver(ABC):
    @abstractmethod
    def on_activity(self, agent_name: str, phase: str, detail: str):
        pass

class BaseAgent(ABC):
    """
    POSA/GoF Base Agent with live thinking and activity stream observer pattern.
    """
    def __init__(self, name: str, personality: str = "Analytical & Efficient"):
        self.name = name
        self.personality = personality
        self.observers: List[AgentObserver] = []

    def attach_observer(self, obs: AgentObserver):
        self.observers.append(obs)

    def add_listener(self, callback: Callable[[str, str], None]):
        class FunctionalObserver(AgentObserver):
            def __init__(self, cb):
                self.cb = cb
            def on_activity(self, agent_name: str, phase: str, detail: str):
                self.cb(phase, detail)
        self.attach_observer(FunctionalObserver(callback))

    def notify(self, phase: str, detail: str):
        for obs in self.observers:
            obs.on_activity(self.name, phase, detail)

    @abstractmethod
    def run(self, task: str) -> str:
        pass
