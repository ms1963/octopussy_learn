import json
from dataclasses import dataclass, field
from typing import Dict, Any, List, Optional

try:
    import yaml
except ImportError:
    from octopussy.utils import yaml

@dataclass
class AgentSkill:
    """Conforms strictly to AgentSkills.io specification."""
    id: str
    name: str
    version: str
    description: str
    inputs: Dict[str, Any]
    outputs: Dict[str, Any]
    instructions: str
    preconditions: List[str] = field(default_factory=list)
    postconditions: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_yaml(cls, yaml_content: str) -> "AgentSkill":
        if yaml is not None:
            data = yaml.safe_load(yaml_content)
        else:
            # Fallback parser: supports JSON directly or basic key-value YAML
            try:
                data = json.loads(yaml_content)
            except Exception:
                data = {}
                for line in yaml_content.splitlines():
                    if ":" in line and not line.strip().startswith("#"):
                        k, v = line.split(":", 1)
                        data[k.strip()] = v.strip().strip('"').strip("'")
        return cls(
            id=data.get("id", "skill_unknown"),
            name=data.get("name", "Unknown Skill"),
            version=data.get("version", "1.0.0"),
            description=data.get("description", ""),
            inputs=data.get("inputs", {}),
            outputs=data.get("outputs", {}),
            instructions=data.get("instructions", ""),
            preconditions=data.get("preconditions", []),
            postconditions=data.get("postconditions", []),
            metadata=data.get("metadata", {})
        )

    def to_yaml(self) -> str:
        data = {
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "instructions": self.instructions,
            "preconditions": self.preconditions,
            "postconditions": self.postconditions,
            "metadata": self.metadata
        }
        return yaml.dump(data, sort_keys=False)
