from abc import ABC, abstractmethod
from typing import List, Dict, Any

class BaseWorkflow(ABC):
    """Base workflow for multi-agent collaborations."""
    def __init__(self, name: str, subagent_limit: int = 8):
        self.name = name
        self.subagent_limit = subagent_limit

    @abstractmethod
    def execute(self, initial_input: Any) -> Any:
        pass
