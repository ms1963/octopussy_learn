import json
from typing import List, Dict, Any
from octopussy.agents.base import BaseAgent
from octopussy.llm.base import BaseLLMProvider, Message
from octopussy.tools.registry import ToolRegistry

class PlanAndExecuteAgent(BaseAgent):
    """Plan-and-Execute reasoning pattern with dynamic replanning."""
    def __init__(self, name: str, llm: BaseLLMProvider, tool_registry: ToolRegistry):
        super().__init__(name, "Methodical Planner")
        self.llm = llm
        self.tool_registry = tool_registry

    def run(self, task: str) -> str:
        self.notify("PLANNING", f"Generating execution plan for: {task}")
        plan_prompt = f"Decompose this task into 3 sequential steps. Task: {task}. Return step 1, step 2, step 3 as lines."
        plan_resp = self.llm.generate([Message(role="user", content=plan_prompt)]).content
        steps = [s.strip() for s in plan_resp.split("\n") if s.strip()]

        results = []
        for idx, step in enumerate(steps[:3], 1):
            self.notify("EXECUTING", f"Executing Step {idx}: {step}")
            step_resp = self.llm.generate([
                Message(role="system", content=f"Context: {task}. Perform step: {step}. Prior results: {results}"),
                Message(role="user", content="Execute step.")
            ]).content
            results.append(step_resp)

        self.notify("SYNTHESIZING", "Synthesizing step results into final output...")
        final_prompt = f"Synthesize final answer for task: {task} from step outputs: {results}"
        final_resp = self.llm.generate([Message(role="user", content=final_prompt)]).content
        self.notify("COMPLETED", final_resp)
        return final_resp

# Convenience alias
PlanExecuteAgent = PlanAndExecuteAgent
