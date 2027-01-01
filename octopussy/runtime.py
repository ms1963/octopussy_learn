"""
Assembles a guarded agent runtime from the configuration.

    registry  = built-in tools + polyglot tools (tools_dirs) + plugins (plugins_dir)
                + MCP servers (configured and added in the web UI)
    harness   = guardrails (always on, configured from `security`) + tool policy from
                config.harness, narrowed for role "user" when security.enforce_rbac is on
    skills    = Agent Skills from skills_dirs (+ bundled skills of the repo)
    learner   = self-learning into <data_dir>/skills (quarantine unless auto_approve)
    agent     = workflows.default_engine: ReACT or Plan-and-Execute
    budget    = every run books its tokens on the user's budget (security.*_token_budget)

Used by the CLI commands ``run``, ``agent``, ``team``, ``skills`` and ``tools``, the web UI and the scheduler.
"""

import logging
import os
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
LEARNED_SKILLS = "data/skills"  # default only; the real folder is cfg.learned_skills_path()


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


def build_guardrails(cfg: OctopussyConfig):
    """Guardrail pipeline from the `security` section (guardrails cannot be switched off)."""
    from octopussy.security.guardrails import (GuardrailPipeline, MaxLengthGuardrail, PromptInjectionGuardrail,
                                               SensitiveDataGuardrail)
    sec = cfg.security
    return GuardrailPipeline([MaxLengthGuardrail(int(sec.max_input_chars)), PromptInjectionGuardrail(),
                              SensitiveDataGuardrail(redact_emails=bool(sec.redact_pii))])


def build_harness(cfg: OctopussyConfig, approver: Optional[Callable] = None, audit=None,
                  role: str = "admin", extra_deny=None) -> AgentHarness:
    """
    Harness for one run. role "admin" gets config.harness as is. With security.enforce_rbac,
    role "user" is limited to the lower of harness.max_risk and security.user_max_risk and
    never gets an approver (nobody may approve dangerous tools on a user's behalf).
    """
    from octopussy.security.harness import lower_risk
    h = cfg.harness
    sec = cfg.security
    max_risk = h.max_risk
    if role != "admin" and sec.enforce_rbac:
        max_risk = lower_risk(h.max_risk, sec.user_max_risk)
        approver = None
    policy = ToolPolicy(deny=set(h.deny_tools) | set(extra_deny or ()), max_risk=max_risk, approver=approver,
                        max_tool_calls=h.max_tool_calls, max_output_chars=h.max_output_chars,
                        allowed_domains=list(sec.allowed_domains))
    return AgentHarness(guardrails=build_guardrails(cfg), policy=policy, audit=audit,
                        user_role="admin" if role == "admin" else "user")


# Plugins are executed once per folder and content; later runtimes reuse the result.
_plugin_cache: Dict[str, Any] = {}


def _plugin_signature(folder: str) -> str:
    parts = []
    for root, _, files in os.walk(folder):
        for f in sorted(files):
            if f.endswith(".py") and not f.startswith("__"):
                fp = os.path.join(root, f)
                try:
                    st = os.stat(fp)
                    parts.append(f"{fp}:{st.st_mtime_ns}:{st.st_size}")
                except OSError:
                    pass
    return "|".join(sorted(parts))


def load_plugins(cfg: OctopussyConfig):
    """
    Load plugins/*.py (plugins_dir, OCTOPUSSY_PLUGINS_DIR) when plugins_enabled is true.
    Providers are registered in the LLM factory (usable as llm.provider), tools are added
    by build_runtime, channel adapters by the channel gateway. Returns the ExtensionManager
    or None when plugins are disabled or the folder does not exist.
    """
    if not cfg.plugins_enabled:
        return None
    folder = cfg.plugins_path()
    if not os.path.isdir(folder):
        return None
    from octopussy.extensions.manager import ExtensionManager
    from octopussy.llm.factory import register_provider
    sig = _plugin_signature(folder)
    cached = _plugin_cache.get(folder)
    if cached is not None and cached[0] == sig:
        return cached[1]
    manager = ExtensionManager(plugins_dir=folder)
    summary = manager.discover_and_load_plugins()
    for name, cls_ in manager.custom_llm_providers.items():
        register_provider(name, cls_)
    _plugin_cache[folder] = (sig, manager)
    logger.info("Plugins from %s: %s", folder, summary)
    return manager


def apply_plugin_channels(cfg: OctopussyConfig, gateway) -> List[str]:
    """Register the channel adapters of the plugins in a ChannelGateway; returns their names."""
    manager = load_plugins(cfg)
    if manager is None:
        return []
    manager.apply_to_channel_gateway(gateway)
    return sorted(manager.custom_channel_adapters)


def build_skill_library(cfg: OctopussyConfig) -> SkillLibrary:
    learned = Path(cfg.learned_skills_path()).resolve()
    dirs = []
    if BUNDLED_SKILLS.is_dir():
        dirs.append((str(BUNDLED_SKILLS), "bundled"))
    for d in cfg.skills_dirs:
        p = Path(cfg.resolve(d)).resolve()
        if p == learned or p == BUNDLED_SKILLS:
            continue
        dirs.append((str(p), "user"))
    return SkillLibrary(dirs, allow_scripts=cfg.learning.allow_scripts)


def build_runtime(cfg: OctopussyConfig, llm=None, approver: Optional[Callable] = None,
                  connect_mcp: bool = True, learning: Optional[bool] = None, role: str = "admin",
                  extra_deny=None) -> Runtime:
    errors: List[str] = []
    registry = create_default_registry()
    errors += register_polyglot_tools(registry, [cfg.resolve(d) for d in cfg.tools_dirs])
    plugins = load_plugins(cfg)
    if plugins is not None:
        plugins.apply_to_tool_registry(registry)
        errors += plugins.errors
    clients = []
    if connect_mcp and cfg.mcp.enabled:
        from octopussy.state import apply_persisted_mcp_servers
        apply_persisted_mcp_servers(cfg)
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
    harness = build_harness(cfg, approver, role=role, extra_deny=extra_deny)
    skills = build_skill_library(cfg)
    errors += skills.errors
    use_learning = cfg.learning.enabled if learning is None else learning
    learner = None
    if use_learning and llm is not None:
        learner = SkillLearner(llm, skills, cfg.learned_skills_path(), tool_registry=registry,
                               auto_approve=cfg.learning.auto_approve)
    return Runtime(registry, harness, skills, learner, errors, clients)


def create_agent(cfg: OctopussyConfig, llm, rt: Runtime, name: str = "Octopussy", instructions: str = "",
                 engine: Optional[str] = None, max_iterations: Optional[int] = None):
    """The agent of workflows.default_engine (or `engine`): 'react' or 'plan_execute'."""
    engine = (engine or cfg.workflows.default_engine or "react").lower()
    iterations = int(max_iterations or cfg.workflows.max_iterations)
    if engine == "plan_execute":
        from octopussy.agents.plan_execute import PlanAndExecuteAgent
        agent = PlanAndExecuteAgent(name, llm, rt.registry, harness=rt.harness, skills=rt.skills,
                                    max_steps=int(cfg.workflows.max_plan_steps),
                                    max_iterations_per_step=iterations)
        return agent
    if engine != "react":
        raise ValueError(f"workflows.default_engine must be 'react' or 'plan_execute', not '{engine}'")
    from octopussy.agents.react import ReACTAgent
    return ReACTAgent(name, llm, rt.registry, harness=rt.harness, skills=rt.skills,
                      instructions=instructions, max_iterations=iterations)


def run_agent_task(task: str, cfg: Optional[OctopussyConfig] = None, llm=None, instructions: str = "",
                   max_iterations: Optional[int] = None, user_id: str = "scheduler", role: str = "user",
                   context=None) -> str:
    """
    Run one task with the configured agent (workflows.default_engine): real LLM,
    built-in/polyglot/plugin/MCP tools, skills. Used by background work (scheduler,
    channels, webhook). No approver: dangerous tools are refused, because nobody can
    confirm them. Tokens are booked on the budget of `user_id`. Raises
    LLMNotConfiguredError when no LLM is configured and TokenBudgetExceededError when
    the budget is used up.
    """
    from octopussy.config import get_config
    from octopussy.llm.budgeted import with_budget
    from octopussy.llm.factory import create_llm_provider
    cfg = cfg or get_config()
    llm = with_budget(llm or create_llm_provider(cfg), user_id, cfg)
    rt = build_runtime(cfg, llm=llm, approver=None, learning=False, role=role)
    try:
        for err in rt.errors:
            logger.warning(err)
        agent = create_agent(cfg, llm, rt, instructions=instructions, max_iterations=max_iterations)
        if context:
            return agent.run(task, context=context)
        return agent.run(task)
    finally:
        rt.close()


__all__ = ["Runtime", "build_runtime", "run_agent_task", "build_harness", "build_guardrails", "build_skill_library",
           "console_approver", "create_agent", "load_plugins", "apply_plugin_channels",
           "BUNDLED_SKILLS", "LEARNED_SKILLS"]
