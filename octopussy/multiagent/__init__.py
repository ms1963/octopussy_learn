"""
Multi-agent approaches for Octopussy: supervisor, sequential, parallel,
review loop, debate, blackboard and handoff (see ``patterns``).

A team can be described in JSON or YAML::

    {"pattern": "review", "writer": "wanda", "reviewer": "rita",
     "budget": {"max_rounds": 3},
     "agents": [
       {"name": "wanda", "role": "writer", "instructions": "...", "tools": []},
       {"name": "rita", "role": "reviewer", "tools": ["wiki_search"]}]}

and run with ``octopussy team <file> "<task>"``.
"""

import json
from pathlib import Path
from typing import Any, Dict, Optional

from octopussy.multiagent.core import AgentSpec, Budget, BudgetExceeded, Team, Transcript, as_data
from octopussy.multiagent.patterns import (
    APPROVED, PATTERNS, BlackboardTeam, DebateTeam, HandoffTeam, ParallelTeam, ReviewLoop,
    SequentialTeam, SupervisorTeam, TeamResult,
)

_ROLE_KEYS = {
    "supervisor": ("supervisor",), "parallel": ("aggregator",), "review": ("writer", "reviewer"),
    "debate": ("debaters", "judge"), "blackboard": ("controller",), "handoff": ("entry",),
    "sequential": (),
}


def build_team(config: Dict[str, Any], llm, tool_registry, harness=None, skills=None, listener=None,
               defaults=None):
    """
    Create a pattern object from a team description (dict). `defaults` is the `workflows`
    section of the configuration (WorkflowsConfig): it caps the team size (max_agents),
    sets the threads of the parallel pattern and the budget values a team file does not set.
    """
    pattern = config.get("pattern")
    if pattern not in PATTERNS:
        raise ValueError(f"pattern must be one of {sorted(PATTERNS)}")
    d_rounds = int(getattr(defaults, "max_rounds", 6))
    d_deleg = int(getattr(defaults, "max_delegations", 12))
    d_secs = float(getattr(defaults, "max_seconds", 600))
    d_iter = int(getattr(defaults, "max_iterations", 6)) if defaults is not None else 6
    max_agents = int(getattr(defaults, "max_agents", 0) or 0)
    if max_agents and len(config.get("agents") or []) > max_agents:
        raise ValueError(f"team has {len(config.get('agents') or [])} agents, workflows.max_agents allows {max_agents}")
    specs = []
    for a in config.get("agents") or []:
        tools = a.get("tools", [])
        specs.append(AgentSpec(
            name=str(a["name"]), role=str(a.get("role", a["name"])), instructions=str(a.get("instructions", "")),
            allowed_tools=None if tools == "*" else list(tools), max_iterations=int(a.get("max_iterations", d_iter)),
            skills=skills if a.get("skills", False) else None,
        ))
    team = Team(specs, llm, tool_registry, harness=harness, listener=listener)
    b = config.get("budget") or {}
    budget = Budget(max_rounds=int(b.get("max_rounds", d_rounds)), max_delegations=int(b.get("max_delegations", d_deleg)),
                    max_seconds=float(b.get("max_seconds", d_secs)))
    kwargs = {k: config[k] for k in _ROLE_KEYS[pattern] if k in config}
    missing = [k for k in _ROLE_KEYS[pattern] if k not in kwargs]
    if missing:
        raise ValueError(f"pattern '{pattern}' needs: {', '.join(missing)}")
    if pattern == "sequential" and config.get("order"):
        kwargs["order"] = list(config["order"])
    if pattern == "debate" and "rounds" in config:
        kwargs["rounds"] = int(config["rounds"])
    if pattern == "parallel":
        kwargs["max_threads"] = int(config.get("max_threads") or getattr(defaults, "parallel_workers", 4))
    return PATTERNS[pattern](team, budget=budget, **kwargs)


def load_team_file(path: str) -> Dict[str, Any]:
    text = Path(path).read_text(encoding="utf-8")
    if path.endswith((".yaml", ".yml")):
        try:
            import yaml
            return yaml.safe_load(text)
        except ImportError:
            from octopussy.utils import yaml as mini
            return mini.safe_load(text)
    return json.loads(text)


__all__ = [
    "AgentSpec", "Team", "Transcript", "Budget", "BudgetExceeded", "as_data", "TeamResult",
    "SupervisorTeam", "SequentialTeam", "ParallelTeam", "ReviewLoop", "DebateTeam", "BlackboardTeam",
    "HandoffTeam", "PATTERNS", "APPROVED", "build_team", "load_team_file",
]
