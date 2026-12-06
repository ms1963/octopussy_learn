import re
from typing import List, Optional
from octopussy.agents.base import BaseAgent
from octopussy.llm.base import BaseLLMProvider, Message
from octopussy.tools.registry import ToolRegistry

class ReACTAgent(BaseAgent):
    """
    ReACT Reasoning & Action Loop with live thinking streaming.
    """
    def __init__(self, name: str, llm: BaseLLMProvider, tool_registry: ToolRegistry, personality: str = "Inquisitive"):
        super().__init__(name, personality)
        self.llm = llm
        self.tool_registry = tool_registry

    def run(self, task: str, max_iterations: int = 5) -> str:
        self.notify("ACTIVE", f"Agent initialized with goal: {task}")
        history = [Message(role="system", content=f"You are {self.name}, personality: {self.personality}. Available tools: {', '.join(self.tool_registry.list_tools())}. Format: Thought: <reason>\nAction: tool_name(param='val') OR Final Answer: <answer>")]
        history.append(Message(role="user", content=task))

        for step in range(1, max_iterations + 1):
            self.notify("THINKING", f"Cycle {step}: Analyzing problem state...")
            resp = self.llm.generate(history).content

            if "Final Answer:" in resp:
                answer = resp.split("Final Answer:", 1)[1].strip()
                self.notify("COMPLETED", answer)
                return answer

            thought_match = re.search(r"Thought:\s*(.*?)(?=(?:Action:|$))", resp, re.DOTALL)
            if thought_match:
                self.notify("THOUGHT", thought_match.group(1).strip())

            action_match = re.search(r"Action:\s*(\w+)\((.*?)\)", resp)
            if action_match:
                tool_name = action_match.group(1)
                tool_args = action_match.group(2)
                self.notify("ACTING", f"Invoking tool {tool_name} with {tool_args}")
                try:
                    out = self.tool_registry.invoke(tool_name, tool_args)
                except Exception as e:
                    out = f"Tool Error: {e}"
                self.notify("OBSERVATION", str(out))
                history.append(Message(role="assistant", content=resp))
                history.append(Message(role="user", content=f"Observation: {out}"))
            else:
                self.notify("COMPLETED", resp)
                return resp

        return "Max iterations reached without resolution."

# POSA / GoF convenience alias
ReactAgent = ReACTAgent
