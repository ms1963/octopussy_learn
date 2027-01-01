from typing import Dict, Any, List
from octopussy.workflows.base import BaseWorkflow
from octopussy.agents.base import BaseAgent

class Blackboard:
    """Shared repository for opportunistic multi-agent problem solving."""
    def __init__(self):
        self.entries: Dict[str, Any] = {}
        self.events: List[str] = []

    def set(self, key: str, value: Any, agent: str):
        self.entries[key] = value
        self.events.append(f"{agent} updated {key}")

    def get(self, key: str, default: Any = None) -> Any:
        return self.entries.get(key, default)

    def snapshot(self) -> Dict[str, Any]:
        return dict(self.entries)

class BlackboardWorkflow(BaseWorkflow):
    """POSA Blackboard Pattern for collaborative multi-agent execution."""
    def __init__(self, name: str, agents: List[BaseAgent], max_cycles: int = 4, subagent_limit: int = 8):
        super().__init__(name, subagent_limit)
        if len(agents) > self.subagent_limit:
            raise ValueError(f"Workflow exceeds subagent limit of {self.subagent_limit}")
        self.agents = agents
        self.max_cycles = max_cycles
        self.blackboard = Blackboard()

    def execute(self, problem: str) -> Dict[str, Any]:
        self.blackboard.set("problem", problem, "System")
        for cycle in range(self.max_cycles):
            for agent in self.agents:
                current_state = str(self.blackboard.snapshot())
                task = f"Current blackboard: {current_state}. Advance solution for problem: {problem}"
                out = agent.run(task)
                self.blackboard.set(f"solution_from_{agent.name}", out, agent.name)
                if "RESOLVED:" in out:
                    self.blackboard.set("final_solution", out.split("RESOLVED:", 1)[1].strip(), agent.name)
                    return self.blackboard.snapshot()
        # No invented solution: report honestly that the agents did not resolve the problem.
        self.blackboard.set("final_solution", None, "System")
        self.blackboard.set("status", f"unresolved after {self.max_cycles} cycles", "System")
        return self.blackboard.snapshot()
