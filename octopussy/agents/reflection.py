import uuid
from typing import Optional
from octopussy.llm.base import BaseLLMProvider, Message
from octopussy.skills.spec import AgentSkill
from octopussy.skills.registry import SkillsRegistry

class SelfReflectionEngine:
    """
    Self-reflection at task completion: derives learnings and synthesizes
    new AgentSkills.io skills automatically.
    """
    def __init__(self, llm: BaseLLMProvider, skills_registry: SkillsRegistry):
        self.llm = llm
        self.skills_registry = skills_registry

    def reflect_and_learn(self, task: str, trajectory: str, outcome: str) -> Optional[AgentSkill]:
        prompt = (
            f"Analyze task trajectory and outcome.\nTask: {task}\nTrajectory:\n{trajectory}\nOutcome:\n{outcome}\n"
            "Extract a reusable skill from this successful pattern. Format:\n"
            "SKILL_NAME: <short_name>\n"
            "DESCRIPTION: <description>\n"
            "INSTRUCTIONS: <step-by-step instructions>"
        )
        resp = self.llm.generate([Message(role="user", content=prompt)]).content
        s_name, desc, instructions = None, None, None
        for line in resp.split("\n"):
            if line.startswith("SKILL_NAME:"):
                s_name = line.replace("SKILL_NAME:", "").strip()
            elif line.startswith("DESCRIPTION:"):
                desc = line.replace("DESCRIPTION:", "").strip()
            elif line.startswith("INSTRUCTIONS:"):
                instructions = line.replace("INSTRUCTIONS:", "").strip()

        if not (s_name and desc and instructions):
            # The answer does not have the required format: learn nothing instead of guessing.
            return None
        skill = AgentSkill(
            id=f"skill_{uuid.uuid4().hex[:6]}",
            name=s_name,
            version="1.0.0",
            description=desc,
            inputs={"input": {"type": "string"}},
            outputs={"output": {"type": "string"}},
            instructions=instructions,
            metadata={"origin": "self_learning_reflection"}
        )
        self.skills_registry.register_skill(skill)
        return skill
