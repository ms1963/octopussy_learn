import unittest
from octopussy.workflows.pipeline import PipelineWorkflow
from octopussy.workflows.blackboard import BlackboardWorkflow
from octopussy.workflows.coordinator import CoordinatorWorkerWorkflow
from octopussy.workflows.tree import TreeWorkflow, TreeNode
from octopussy.agents.base import BaseAgent

class DummyAgent(BaseAgent):
    def __init__(self, name: str, prefix: str):
        super().__init__(name)
        self.prefix = prefix

    def run(self, task: str) -> str:
        return f"{self.prefix}({task})"

class ResolvingAgent(BaseAgent):
    def run(self, task: str) -> str:
        return "RESOLVED: Problem solved collaboratively"

class TestWorkflows(unittest.TestCase):
    def test_pipeline_workflow(self):
        a1 = DummyAgent("cleaner", "Cleaned")
        a2 = DummyAgent("formatter", "Formatted")
        pipeline = PipelineWorkflow("data_pipeline", [a1, a2])
        out = pipeline.execute("raw_data")
        self.assertEqual(out, "Formatted(Cleaned(raw_data))")

    def test_blackboard_workflow(self):
        solver = ResolvingAgent("solver")
        bb = BlackboardWorkflow("collaborative_solve", [solver])
        res = bb.execute("Complex theorem")
        self.assertEqual(res.get("final_solution"), "Problem solved collaboratively")

    def test_coordinator_worker_workflow(self):
        coord = DummyAgent("lead", "Synthesized")
        w1 = DummyAgent("w1", "Part1")
        w2 = DummyAgent("w2", "Part2")
        cw = CoordinatorWorkerWorkflow("team_work", coord, [w1, w2])
        res = cw.execute("Build feature")
        self.assertTrue(res.startswith("Synthesized("))

    def test_tree_workflow(self):
        root = DummyAgent("root", "Root")
        child1 = DummyAgent("c1", "Child1")
        child2 = DummyAgent("c2", "Child2")
        root_node = TreeNode(root, "Root task")
        root_node.add_child(TreeNode(child1, "Subtask 1"))
        root_node.add_child(TreeNode(child2, "Subtask 2"))

        tree_wf = TreeWorkflow("hierarchical", root_node)
        out = tree_wf.execute("Initial context")
        self.assertTrue(out.startswith("Root("))
