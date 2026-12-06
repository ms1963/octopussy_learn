import unittest
import tempfile
import shutil
from octopussy.skills.spec import AgentSkill
from octopussy.skills.registry import SkillsRegistry
from octopussy.llm.base import BaseLLMProvider, LLMResponse
from octopussy.tools.builtin import create_default_registry
from octopussy.agents.react import ReACTAgent
from octopussy.agents.plan_execute import PlanAndExecuteAgent
from octopussy.agents.judge import LLMAsAJudge
from octopussy.agents.reflection import SelfReflectionEngine

class ScriptedLLM(BaseLLMProvider):
    def __init__(self, responses):
        self.responses = list(responses)
        self.index = 0

    def get_model_name(self) -> str:
        return "scripted"

    def generate(self, messages, **kwargs) -> LLMResponse:
        reply = self.responses[self.index % len(self.responses)]
        self.index += 1
        return LLMResponse(content=reply, model="scripted", provider="scripted")

class TestSkillsAndAgents(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_agentskills_spec_and_registry(self):
        reg = SkillsRegistry(self.test_dir)
        skill = AgentSkill(
            id="unit_test_skill",
            name="Unit Test Generator",
            version="1.0.0",
            description="Generates python unit tests",
            inputs={"code": {"type": "string"}},
            outputs={"tests": {"type": "string"}},
            instructions="Write pytest functions for all methods."
        )
        reg.register_skill(skill)

        # Reload and verify persistence
        new_reg = SkillsRegistry(self.test_dir)
        loaded = new_reg.get_skill("unit_test_skill")
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.name, "Unit Test Generator")

    def test_react_agent_execution(self):
        llm = ScriptedLLM([
            "Thought: I should calculate 5 + 5\nAction: calculator(expression='5 + 5')",
            "Thought: I have the result\nFinal Answer: The answer is 10"
        ])
        tools = create_default_registry()
        agent = ReACTAgent("MathAgent", llm, tools)
        activities = []
        agent.add_listener(lambda phase, detail: activities.append((phase, detail)))

        res = agent.run("Calculate 5 + 5")
        self.assertEqual(res, "The answer is 10")
        phases = [p[0] for p in activities]
        self.assertIn("ACTIVE", phases)
        self.assertIn("THINKING", phases)
        self.assertIn("ACTING", phases)
        self.assertIn("COMPLETED", phases)

    def test_plan_execute_agent(self):
        llm = ScriptedLLM([
            "Step 1: Inspect code\nStep 2: Add tests\nStep 3: Run coverage",
            "Inspected code",
            "Added tests",
            "Verified 100% coverage",
            "Plan and execution completed successfully"
        ])
        tools = create_default_registry()
        agent = PlanAndExecuteAgent("PlannerAgent", llm, tools)
        res = agent.run("Improve test coverage")
        self.assertEqual(res, "Plan and execution completed successfully")

    def test_judge_and_reflection(self):
        judge_llm = ScriptedLLM(["SCORE: 0.95\nVERDICT: PASS\nFEEDBACK: Excellent answer"])
        judge = LLMAsAJudge(judge_llm)
        report = judge.evaluate("Explain POSA", "POSA is Pattern-Oriented Software Architecture")
        self.assertEqual(report.verdict, "PASS")
        self.assertEqual(report.score, 0.95)

        ref_llm = ScriptedLLM(["SKILL_NAME: posa_explainer\nDESCRIPTION: Explains POSA patterns\nINSTRUCTIONS: Detail layers, blackboard, pipes."])
        skills_reg = SkillsRegistry(self.test_dir)
        reflection = SelfReflectionEngine(ref_llm, skills_reg)
        new_skill = reflection.reflect_and_learn("Explain POSA", "Trajectory...", "Success")
        self.assertIsNotNone(new_skill)
        self.assertEqual(new_skill.name, "posa_explainer")
