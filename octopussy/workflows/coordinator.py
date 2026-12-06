from typing import List, Dict, Any
from octopussy.workflows.base import BaseWorkflow
from octopussy.agents.base import BaseAgent

class CoordinatorWorkerWorkflow(BaseWorkflow):
    """
    Master-Worker Pattern:
    Coordinator agent decomposes task, delegates subtasks to workers, and aggregates results.
    """
    def __init__(self, name: str, coordinator: BaseAgent, workers: List[BaseAgent], subagent_limit: int = 8):
        super().__init__(name, subagent_limit)
        if len(workers) + 1 > self.subagent_limit:
            raise ValueError("Exceeds max subagent limit")
        self.coordinator = coordinator
        self.workers = workers

    def execute(self, task: str) -> str:
        self.coordinator.notify("COORDINATING", f"Decomposing task for {len(self.workers)} workers")
        worker_results = []
        for idx, worker in enumerate(self.workers):
            subtask = f"Subtask for worker {worker.name} regarding: {task}"
            res = worker.run(subtask)
            worker_results.append(f"Worker {worker.name}: {res}")

        synthesis_task = f"Original task: {task}\nWorker outputs:\n" + "\n".join(worker_results) + "\nSynthesize final complete answer."
        return self.coordinator.run(synthesis_task)
