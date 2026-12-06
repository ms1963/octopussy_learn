from typing import List, Dict, Any, Optional
from octopussy.workflows.base import BaseWorkflow
from octopussy.agents.base import BaseAgent

class TreeNode:
    def __init__(self, agent: BaseAgent, task_desc: str):
        self.agent = agent
        self.task_desc = task_desc
        self.children: List["TreeNode"] = []

    def add_child(self, child: "TreeNode"):
        self.children.append(child)

class TreeWorkflow(BaseWorkflow):
    """Hierarchical Tree multi-agent workflow."""
    def __init__(self, name: str, root_node: TreeNode, subagent_limit: int = 8):
        super().__init__(name, subagent_limit)
        self.root_node = root_node

    def execute(self, initial_input: str) -> str:
        def _exec_node(node: TreeNode, context: str) -> str:
            child_outputs = []
            for child in node.children:
                child_out = _exec_node(child, context)
                child_outputs.append(f"Child [{child.agent.name}]: {child_out}")
            task = f"Context: {context}\nTask: {node.task_desc}\nChildren summaries: {' | '.join(child_outputs)}"
            return node.agent.run(task)

        return _exec_node(self.root_node, initial_input)

# Convenience alias
HierarchicalTreeWorkflow = TreeWorkflow
