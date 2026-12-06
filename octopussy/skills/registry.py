import os
from typing import Dict, List, Optional
from octopussy.skills.spec import AgentSkill

class SkillsRegistry:
    """Manages user-provided and self-learned skills."""
    def __init__(self, storage_dir: str):
        self.storage_dir = storage_dir
        os.makedirs(self.storage_dir, exist_ok=True)
        self.skills: Dict[str, AgentSkill] = {}
        self.reload()

    def reload(self):
        for fname in os.listdir(self.storage_dir):
            if fname.endswith(".yaml") or fname.endswith(".yml"):
                path = os.path.join(self.storage_dir, fname)
                with open(path, "r", encoding="utf-8") as f:
                    skill = AgentSkill.from_yaml(f.read())
                    self.skills[skill.id] = skill

    def register_skill(self, skill: AgentSkill):
        self.skills[skill.id] = skill
        path = os.path.join(self.storage_dir, f"{skill.id}.yaml")
        with open(path, "w", encoding="utf-8") as f:
            f.write(skill.to_yaml())

    def get_skill(self, skill_id: str) -> Optional[AgentSkill]:
        return self.skills.get(skill_id)

    def list_skills(self) -> List[AgentSkill]:
        return list(self.skills.values())

# Convenience alias
SkillRegistry = SkillsRegistry
