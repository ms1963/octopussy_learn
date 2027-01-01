"""
Plan-and-Execute agent.

1. The LLM writes a numbered plan (at most ``max_steps`` steps, as many as the task needs).
2. Each step runs in a guarded ReACT agent with the real tools of the registry,
   so steps can call tools (built-in, polyglot, MCP) under the same harness.
3. The LLM combines the step results into the final answer.
"""

import re
from typing import Any, List, Optional

from octopussy.agents.base import BaseAgent
from octopussy.llm.base import BaseLLMProvider, Message
from octopussy.security.harness import AgentHarness
from octopussy.tools.registry import ToolRegistry

_STEP_PREFIX = re.compile(r"^\s*(?:step\s*)?\d+\s*[:.)-]\s*", re.IGNORECASE)


def parse_plan(text: str, max_steps: int) -> List[str]:
    """Numbered or bulleted lines of the plan; unnumbered prose lines are ignored when numbered ones exist."""
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    numbered = [_STEP_PREFIX.sub("", l).strip() for l in lines if _STEP_PREFIX.match(l)]
    bullets = [l.lstrip("-*• ").strip() for l in lines if l[:1] in "-*•"]
    steps = numbered or bullets or lines
    return [s for s in steps if s][:max_steps]


class PlanAndExecuteAgent(BaseAgent):
    """Plan first, then execute each step with tools, then combine."""

    def __init__(self, name: str, llm: BaseLLMProvider, tool_registry: ToolRegistry,
                 harness: Optional[AgentHarness] = None, skills: Any = None,
                 max_steps: int = 5, max_iterations_per_step: int = 5):
        super().__init__(name, "Methodical Planner")
        self.llm = llm
        self.tool_registry = tool_registry
        self.harness = harness or AgentHarness()
        self.skills = skills
        self.max_steps = max_steps
        self.max_iterations_per_step = max_iterations_per_step

    def run(self, task: str, max_iterations: Optional[int] = None,
            context: Optional[List[Message]] = None, attachments: Optional[List[Any]] = None) -> str:
        """`context` (earlier turns) and `attachments` are given to the planner; `max_iterations`
        overrides the ReACT steps per plan step."""
        from octopussy.agents.react import ReACTAgent
        task = self.harness.check_input(task)
        if max_iterations:
            self.max_iterations_per_step = max_iterations
        self.notify("PLANNING", f"Generating execution plan for: {task}")
        history = ""
        if context:
            history = "Conversation so far:\n" + "\n".join(
                f"{m.role}: {m.content}" for m in context if getattr(m, "content", "")) + "\n\n"
        plan_prompt = (f"{history}Break the task into the smallest useful number of sequential steps "
                       f"(at most {self.max_steps}). Answer only with the numbered steps, one per line.\n"
                       f"Task: {task}")
        plan_msg = Message(role="user", content=plan_prompt, attachments=list(attachments or []))
        steps = parse_plan(self.llm.generate([plan_msg]).content, self.max_steps)
        if not steps:
            raise RuntimeError("The LLM returned no plan steps.")

        results: List[str] = []
        for idx, step in enumerate(steps, 1):
            self.notify("EXECUTING", f"Executing Step {idx}/{len(steps)}: {step}")
            prior = "\n".join(f"Step {i} result: {r}" for i, r in enumerate(results, 1)) or "none"
            worker = ReACTAgent(f"{self.name}-step{idx}", self.llm, self.tool_registry, harness=self.harness,
                                skills=self.skills, max_iterations=self.max_iterations_per_step,
                                instructions=f"You carry out one step of a plan for the overall task: {task}\n"
                                             f"Results of earlier steps:\n{prior}")
            for obs in self.observers:
                worker.attach_observer(obs)
            results.append(worker.run(step))

        self.notify("SYNTHESIZING", "Combining step results into the final answer...")
        summary = "\n".join(f"Step {i} ({s}): {r}" for i, (s, r) in enumerate(zip(steps, results), 1))
        final_resp = self.llm.generate([Message(
            role="user", content=f"Task: {task}\nStep results:\n{summary}\nWrite the final answer.")]).content
        final_resp = self.harness.check_output(final_resp)
        self.notify("COMPLETED", final_resp)
        return final_resp


PlanExecuteAgent = PlanAndExecuteAgent
