import logging
from dataclasses import dataclass
from typing import Callable, Any, List

logger = logging.getLogger("octopussy.resilience.saga")

@dataclass
class SagaStep:
    name: str
    action: Callable[[], Any]
    compensate: Callable[[], Any]

class SagaOrchestrator:
    """
    Saga Pattern for Reliable Multi-step Distributed Operations.
    Executes steps sequentially. If any step fails, earlier steps are compensated in reverse order.
    """
    def __init__(self, name: str):
        self.name = name
        self.steps: List[SagaStep] = []
        self.executed_steps: List[SagaStep] = []

    def add_step(self, step: SagaStep) -> "SagaOrchestrator":
        self.steps.append(step)
        return self

    def execute(self) -> List[Any]:
        results = []
        for step in self.steps:
            try:
                logger.info(f"Saga[{self.name}] action: {step.name}")
                res = step.action()
                results.append(res)
                self.executed_steps.append(step)
            except Exception as exc:
                logger.error(f"Saga[{self.name}] failed on '{step.name}': {exc}. Starting compensation.")
                self._compensate()
                raise
        return results

    def _compensate(self):
        for step in reversed(self.executed_steps):
            try:
                logger.info(f"Saga[{self.name}] compensating: {step.name}")
                step.compensate()
            except Exception as comp_err:
                logger.critical(f"Saga[{self.name}] compensation error in '{step.name}': {comp_err}")
