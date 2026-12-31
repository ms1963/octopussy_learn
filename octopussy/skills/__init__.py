"""Agent Skills (agentskills.io) and self-learning."""

from octopussy.skills.spec import AgentSkill
from octopussy.skills.registry import SkillsRegistry, SkillRegistry
from octopussy.skills.agentskills import (
    Skill, SkillLibrary, SkillError, validate_skill_dir, render_skill_md,
)
from octopussy.skills.learning import SkillLearner, LearningResult

__all__ = [
    "AgentSkill", "SkillsRegistry", "SkillRegistry",
    "Skill", "SkillLibrary", "SkillError", "validate_skill_dir", "render_skill_md",
    "SkillLearner", "LearningResult",
]
