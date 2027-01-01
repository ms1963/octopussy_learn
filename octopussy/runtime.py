"""
Assembles a guarded agent runtime from the configuration.

    registry  = built-in tools + polyglot tools (tools_dirs) + MCP servers
    harness   = guardrails (always on) + tool policy from config.harness
    skills    = Agent Skills from skills_dirs (+ bundled skills of the repo)
    learner   = self-learning into data/skills (quarantine unless auto_approve)

Used by the CLI commands ``run``, ``agent``, ``team``, ``skills`` and ``tools``, the web UI and the scheduler.
"""

import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from octopussy.config import OctopussyConfig
from octopussy.security.harness import AgentHarness, ToolPolicy
from octopussy.skills.agentskills import SkillLibrary
from octopussy.skills.learning import SkillLearner
from octopussy.tools.builtin import create_default_registry
from octopussy.tools.polyglot import register_polyglot_tools
from octopussy.tools.registry import ToolRegistry

logger = logging.getLogger("octopussy.runtime")

BUNDLED_SKILLS = Path(__file__).resolve().parent.parent / "skills"
LEARNED_SKILLS = "data/skills"


def console_approver(stream_in=None, stream_out=None) -> Callable:
    """Ask on the terminal before a dangerous tool runs; refuse without a terminal."""
    stream_in = stream_in or sys.stdin
    stream_out = stream_out or sys.stderr

    def approve(t_def, arguments: Dict[str, Any]) -> bool:
        if not getattr(stream_in, "isatty", lambda: False)():
            return False
        stream_out.write(f"\n[approval] tool '{t_def.name}' (risk {t_def.risk}) wants to run with {arguments}\n"
                         "Allow? [y/N] ")
        stream_out.flush()
        return stream_in.readline().strip().lower() in ("y", "yes", "j", "ja")

    return approve


@dataclass
class Runtime:
    registry: ToolRegistry
    harness: AgentHarness
    skills: Optional[SkillLibrary]
    learner: Optional[SkillLearner]
    errors: List[str] = field(default_factory=list)
    mcp_clients: List[Any] = field(default_factory=list)

    def close(self) -> None:
        for c in self.mcp_clients:
            try:
                c.close()
            except Exception:
                pass


def build_harness(cfg: OctopussyConfig, approver: Optional[Callable] = None, audit=None) -> AgentHarness:
    h = cfg.harness
    policy = ToolPolicy(deny=set(h.deny_tools), max_risk=h.max_risk, approver=approver,
                        max_tool_calls=h.max_tool_calls, max_output_chars=h.max_output_chars)
    return AgentHarness(policy=policy, audit=audit)


def build_skill_library(cfg: OctopussyConfig) -> SkillLibrary:
    learned = Path(LEARNED_SKILLS).resolve()
    dirs = []
    if BUNDLED_SKILLS.is_dir():
        dirs.append((str(BUNDLED_SKILLS), "bundled"))
    for d in cfg.skills_dirs:
        p = Path(d).resolve()
        if p == learned or p == BUNDLED_SKILLS:
            continue
        dirs.append((str(p), "user"))
    return SkillLibrary(dirs, allow_scripts=cfg.learning.allow_scripts)


def build_runtime(cfg: OctopussyConfig, llm=None, approver: Optional[Callable] = None,
                  connect_mcp: bool = True, learning: Optional[bool] = None) -> Runtime:
    errors: List[str] = []
    registry = create_default_registry()
    errors += register_polyglot_tools(registry, cfg.tools_dirs)
    clients = []
    if connect_mcp and cfg.mcp.enabled:
        from octopussy.mcp.client import client_from_config
        for srv in cfg.mcp.servers:
            try:
                client = client_from_config(srv)
                client.discover()
                names = client.register_remote_tools(registry, prefix=f"{srv.name}__")
                clients.append(client)
                logger.info("MCP server %s: %d tools imported", srv.name, len(names))
            except Exception as e:
                errors.append(f"MCP server {srv.name}: {e}")
    harness = build_harness(cfg, approver)
    skills = build_skill_library(cfg)
    errors += skills.errors
    use_learning = cfg.learning.enabled if learning is None else learning
    learner = None
    if use_learning and llm is not None:
        learner = SkillLearner(llm, skills, LEARNED_SKILLS, tool_registry=registry,
                               auto_approve=cfg.learning.auto_approve)
    return Runtime(registry, harness, skills, learner, errors, clients)


def run_agent_task(task: str, cfg: Optional[OctopussyConfig] = None, llm=None, instructions: str = "",
                   max_iterations: int = 8) -> str:
    """
    Run one task with the guarded ReACT agent: real LLM, built-in/polyglot/MCP tools, skills.
    Used by background work (scheduler). No approver: dangerous tools are refused, because
    nobody can confirm them. Raises LLMNotConfiguredError when no LLM is configured.
    """
    from octopussy.agents.react import ReACTAgent
    from octopussy.config import get_config
    from octopussy.llm.factory import create_llm_provider
    cfg = cfg or get_config()
    llm = llm or create_llm_provider(cfg)
    rt = build_runtime(cfg, llm=llm, approver=None, learning=False)
    try:
        for err in rt.errors:
            logger.warning(err)
        agent = ReACTAgent("Octopussy", llm, rt.registry, harness=rt.harness, skills=rt.skills,
                           instructions=instructions, max_iterations=max_iterations)
        return agent.run(task)
    finally:
        rt.close()


__all__ = ["Runtime", "build_runtime", "run_agent_task", "build_harness", "build_skill_library", "console_approver",
           "BUNDLED_SKILLS", "LEARNED_SKILLS"]
