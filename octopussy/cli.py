import os
import sys
import argparse
import logging
from typing import List
from octopussy.config import OctopussyConfig, get_config, set_config
from octopussy.jev.client import JevSystem1Proxy, JevConfig
from octopussy.tools.builtin import create_default_registry
from octopussy.doctor.diagnostics import SystemDoctor
from octopussy.doctor.self_diagnosis import SelfDiagnosisEngine
from octopussy.llm.factory import create_llm_provider
from octopussy.llm.base import Message
from octopussy.llm.attachment import Attachment

logger = logging.getLogger("octopussy.cli")

def main(args: List[str] = None):
    log_level = os.environ.get("OCTO_LOG_LEVEL", "INFO").upper()
    logging.basicConfig(
        level=getattr(logging, log_level, logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S"
    )
    parser = argparse.ArgumentParser(
        prog="octopussy",
        description="Octopussy Agentic AI Platform — Enterprise Autonomous Agent Runtime"
    )
    parser.add_argument("-c", "--config", help="Path to config file (e.g. octopussy.json)")
    subparsers = parser.add_subparsers(dest="command")

    # configure-llm
    cfg_llm_p = subparsers.add_parser("configure-llm", help="Interactive and automated LLM setup for primary and fallback providers")
    cfg_llm_p.add_argument("--primary", "-p", help="Primary LLM provider (e.g. openrouter, ollama, lmstudio, llamacpp, mlx, openai, anthropic, generic_anthropic, generic_openai, groq, gemini, azure, aws)")
    cfg_llm_p.add_argument("--primary-model", help="Primary model name")
    cfg_llm_p.add_argument("--primary-url", help="Primary endpoint base URL")
    cfg_llm_p.add_argument("--primary-key", help="Primary API key")
    cfg_llm_p.add_argument("--fallback", "-f", help="Fallback LLM provider")
    cfg_llm_p.add_argument("--fallback-model", help="Fallback model name")
    cfg_llm_p.add_argument("--fallback-url", help="Fallback endpoint base URL")
    cfg_llm_p.add_argument("--fallback-key", help="Fallback API key")
    cfg_llm_p.add_argument("--list-providers", action="store_true", help="List all supported LLM providers and presets")
    cfg_llm_p.add_argument("--output", "-o", default="octopussy.json", help="Destination file (default: octopussy.json)")
    cfg_llm_p.add_argument("--no-jev", action="store_true", help="Disable Jev System-1 reflex decision engine")

    # doctor
    subparsers.add_parser("doctor", help="Run system diagnostics and environment health check")

    # self-diagnose
    self_diag_p = subparsers.add_parser("self-diagnose", help="Run self-diagnosis and autonomous repair")
    self_diag_p.add_argument("--no-repair", action="store_true", help="Do not attempt auto-repairs")

    # ui
    ui_p = subparsers.add_parser("ui", help="Start Octopussy Cybernetic Web UI")
    ui_p.add_argument("--host", default="0.0.0.0", help="Binding host (default: 0.0.0.0)")
    ui_p.add_argument("--port", type=int, default=8080, help="Port to listen on (default: 8080)")

    # help / manual
    help_p = subparsers.add_parser("help", help="Show system documentation manual")
    help_p.add_argument("topic", nargs="?", default=None, help="Help topic (e.g. mcp, tools, harness, skills, multiagent)")

    # run
    run_p = subparsers.add_parser("run", help="Execute an autonomous task directly via CLI")
    run_p.add_argument("-a", "--attach", action="append", default=[], help="Path to attachment file (text, image, audio, video)")
    run_p.add_argument("task", nargs="+", help="Task description string")

    # tools
    tools_p = subparsers.add_parser("tools", help="List tools (name, description, inputSchema) or create a polyglot tool")
    tools_p.add_argument("action", nargs="?", default="list", choices=["list", "new"])
    tools_p.add_argument("name", nargs="?", help="Name of the new tool (tools new)")
    tools_p.add_argument("--lang", default="python", help="python, node, bash or c (tools new)")
    tools_p.add_argument("--dir", default=None, help="Parent folder for the new tool (default: first tools_dirs entry)")
    tools_p.add_argument("--schema", action="store_true", help="Also print each inputSchema")
    tools_p.add_argument("--mcp", action="store_true", help="Also connect the configured MCP servers and list their tools")

    # agent: ReACT agent with harness, polyglot + MCP tools, skills and self-learning
    agent_p = subparsers.add_parser("agent", help="Run the guarded ReACT agent (tools, MCP, skills, self-learning)")
    agent_p.add_argument("--no-learn", action="store_true", help="Do not learn skills from this run")
    agent_p.add_argument("--allow", default=None, help="Comma-separated tool allow list")
    agent_p.add_argument("--max-iterations", type=int, default=8)
    agent_p.add_argument("task", nargs="+", help="Task description")

    # team: multi-agent run
    team_p = subparsers.add_parser("team", help="Run a multi-agent team from a JSON/YAML description")
    team_p.add_argument("file", help="Team description (see octopussy/multiagent/__init__.py)")
    team_p.add_argument("task", nargs="+", help="Task for the team")
    team_p.add_argument("--transcript", action="store_true", help="Print all messages between agents")

    # skills
    skills_p = subparsers.add_parser("skills", help="Agent Skills (agentskills.io): list, validate, review learned skills")
    skills_p.add_argument("action", choices=["list", "show", "validate", "pending", "approve", "reject"])
    skills_p.add_argument("target", nargs="?", help="Skill name or folder")

    # mcp server
    mcp_p = subparsers.add_parser("mcp", help="Serve Octopussy as an MCP 2026-07-28 server (stdio or HTTP)")
    mcp_p.add_argument("mcp_args", nargs=argparse.REMAINDER, help="Options of python -m octopussy.mcp")

    args = parser.parse_args(args)

    if args.config:
        cfg = OctopussyConfig.load(args.config)
        set_config(cfg)
    else:
        # Load from default path if exists
        cfg = OctopussyConfig.load()
        set_config(cfg)

    cfg = get_config()

    if args.command == "configure-llm":
        from octopussy.llm.configurator import LLMConfigurator, SUPPORTED_PROVIDERS
        if args.list_providers:
            print("=======================================================")
            print("  OCTOPUSSY LLM PROVIDER REGISTRY (13 SUPPORTED)      ")
            print("=======================================================")
            for p in LLMConfigurator.list_providers():
                print(f"[{p['category'].upper()}] {p['id']:<18} : {p['display_name']}")
                print(f"   Default Model: {p['default_model']}")
                print(f"   Default URL  : {p['default_base_url']}")
                print(f"   Key Env Var  : {p['env_key_var']} (Required: {p['requires_api_key']})")
                print(f"   Suggested    : {', '.join(p['suggested_models'][:3])}")
                print(f"   Info         : {p['description']}")
                print("-" * 55)
            sys.exit(0)

        p_prov = args.primary or "openrouter"
        f_prov = args.fallback or ("ollama" if p_prov != "ollama" else "lmstudio")

        new_cfg = LLMConfigurator.build_config(
            primary_provider=p_prov,
            primary_model=args.primary_model,
            primary_base_url=args.primary_url,
            primary_api_key=args.primary_key,
            fallback_provider=f_prov,
            fallback_model=args.fallback_model,
            fallback_base_url=args.fallback_url,
            fallback_api_key=args.fallback_key,
            enable_jev=not args.no_jev
        )
        saved_path = LLMConfigurator.save_config(new_cfg, args.output)
        print("=======================================================")
        print(f"[OK] Octopussy LLM Configuration generated successfully!")
        print(f"[*] Saved to: {saved_path}")
        print(f"[*] Primary  : {new_cfg['llm']['provider']} ({new_cfg['llm']['model']}) -> {new_cfg['llm']['base_url']}")
        print(f"[*] Fallback : {new_cfg['llm'].get('fallback_provider', 'none')} ({new_cfg['llm'].get('fallback_model', '')})")
        print(f"[*] Jev Eng. : {'Enabled' if new_cfg['jev']['enabled'] else 'Disabled'}")
        print("=======================================================")
        sys.exit(0)

    if args.command == "doctor":
        print("=== Octopussy Diagnostics ===")
        for r in SystemDoctor.run_diagnostics():
            print(f"[{r['status']}] {r['check']}: {r['details']}")
    elif args.command == "self-diagnose":
        print("=== Octopussy Self-Diagnosis Engine ===")
        rep = SelfDiagnosisEngine.diagnose_and_repair(auto_repair=not args.no_repair)
        print(f"Overall Status: {rep.get('status', rep.get('overall_health', 'healthy'))}")
        for check in rep.get("checks", []):
            print(f"[{check['status']}] {check['component']}: {check['details']}")
    elif args.command == "help":
        from octopussy.help.manual import get_platform_manual
        print(get_platform_manual(args.topic))
    elif args.command == "ui":
        from octopussy.ui.server import run_server
        print(f"\n=======================================================", flush=True)
        print(f"[*] Octopussy Web Console running at http://{args.host}:{args.port}", flush=True)
        print(f"[*] Open http://localhost:{args.port} in your browser", flush=True)
        print(f"[*] Press Ctrl+C to stop", flush=True)
        print(f"=======================================================\n", flush=True)
        run_server(host=args.host, port=args.port)
    elif args.command == "run":
        full_task = " ".join(args.task)
        proxy = JevSystem1Proxy(cfg.jev)
        dec = proxy.decide(full_task)
        print(f"[*] Jev Reflex Action: {dec.action} (confidence: {dec.confidence:.2f}, latency: {dec.latency_ms:.2f}ms)")
        reg = create_default_registry()
        
        lower_t = full_task.lower()
        if "wiki write" in lower_t:
            parts = full_task.split("wiki write", 1)[1].strip().split(" ", 1)
            title = parts[0] if len(parts) > 0 else "Note"
            content = parts[1] if len(parts) > 1 else "Auto-generated note"
            print(f"[*] Wiki Write: {reg.execute('wiki_write', title=title, content=content)}")
        elif "wiki search" in lower_t or ("wiki" in lower_t and "search" in lower_t):
            q = full_task.replace("wiki", "").replace("search", "").strip() or "index"
            print(f"[*] Wiki Search: {reg.execute('wiki_search', query=q)}")
        elif "calc" in lower_t or (any(c in full_task for c in "+-*/") and not any(w in lower_t for w in ["wiki", "agent", "task", "haiku", "poem", "essay", "write"])):
            expr = "".join(c for c in full_task if c in "0123456789+-*/. ()")
            if expr.strip():
                print(f"[*] Tool Execution (calculator): {reg.execute('calculator', expression=expr.strip())}")
        else:
            # Invoke active LLM provider (OpenRouter, Ollama, etc.)
            provider = create_llm_provider(cfg)
            model_display = provider.get_model_name()
            print(f"[*] Querying LLM Provider: {model_display} ...")
            try:
                system_prompt = (
                    "You are Octopussy, a sharp, professional, and capable autonomous AI agent. "
                    "Provide a direct, thorough, high-quality, and complete response to the user's task."
                )
                attachments_list = []
                for attach_path in getattr(args, "attach", []):
                    try:
                        att = Attachment.from_file(attach_path)
                        attachments_list.append(att)
                        print(f"[*] Attached {att.type}: {att.filename} ({att.mime_type})")
                    except Exception as err:
                        print(f"[!] Failed to attach {attach_path}: {err}")

                resp = provider.generate([
                    Message(role="system", content=system_prompt),
                    Message(role="user", content=full_task, attachments=attachments_list)
                ])
                print("\n" + resp.content.strip() + "\n")
                print(f"[*] Task completed: {full_task}")
            except Exception as e:
                print(f"[!] LLM Execution failed: {e}")
                print(f"[*] Task completed with errors: {full_task}")
    elif args.command == "tools":
        return _cmd_tools(args, cfg)
    elif args.command == "agent":
        return _cmd_agent(args, cfg)
    elif args.command == "team":
        return _cmd_team(args, cfg)
    elif args.command == "skills":
        return _cmd_skills(args, cfg)
    elif args.command == "mcp":
        from octopussy.mcp.__main__ import main as mcp_main
        return mcp_main(args.mcp_args)
    else:
        parser.print_help()

def _cmd_tools(args, cfg) -> int:
    import json
    if args.action == "new":
        from octopussy.tools.polyglot import scaffold_tool
        if not args.name:
            print("[!] usage: octopussy tools new <name> [--lang python|node|bash|c] [--dir tools]")
            return 2
        parent = args.dir or (cfg.tools_dirs[0] if cfg.tools_dirs else "tools")
        try:
            path = scaffold_tool(parent, args.name, args.lang)
        except (ValueError, FileExistsError) as e:
            print(f"[!] {e}")
            return 2
        print(f"[OK] Created polyglot tool in {path} (edit tool.json and the program, then run 'octopussy tools')")
        return 0
    from octopussy.runtime import build_runtime
    rt = build_runtime(cfg, connect_mcp=args.mcp, learning=False)
    try:
        print("=== Octopussy Registered Tools ===")
        for t in rt.registry.definitions():
            print(f"- {t.name} [{t.risk}, {t.source}]: {t.description}")
            if args.schema:
                print("  inputSchema: " + json.dumps(t.input_schema, ensure_ascii=False))
        for err in rt.errors:
            print(f"[WARN] {err}")
    finally:
        rt.close()
    return 0


def _print_activity(name):
    def listener(phase, detail):
        if phase in ("THOUGHT", "ACTING", "OBSERVATION", "BLOCKED", "SKILL", "LEARNING_ERROR"):
            text = str(detail).replace("\n", " ")
            print(f"  [{name}:{phase}] {text[:300]}")
    return listener


def _cmd_agent(args, cfg) -> int:
    from octopussy.agents.react import ReACTAgent
    from octopussy.runtime import build_runtime, console_approver
    llm = create_llm_provider(cfg)
    rt = build_runtime(cfg, llm=llm, approver=console_approver(), learning=not args.no_learn)
    try:
        for err in rt.errors:
            print(f"[WARN] {err}")
        allowed = [t.strip() for t in args.allow.split(",") if t.strip()] if args.allow else None
        agent = ReACTAgent("Octopussy", llm, rt.registry, harness=rt.harness, allowed_tools=allowed,
                           skills=rt.skills, learner=rt.learner, max_iterations=args.max_iterations)
        agent.add_listener(_print_activity("octopussy"))
        answer = agent.run(" ".join(args.task))
        print("\n" + answer + "\n")
        if rt.learner is not None:
            pending = rt.learner.list_pending()
            if pending:
                print(f"[*] {len(pending)} learned skill(s) wait for review: octopussy skills pending")
    finally:
        rt.close()
    return 0


def _cmd_team(args, cfg) -> int:
    from octopussy.multiagent import build_team, load_team_file
    from octopussy.runtime import build_runtime, console_approver
    llm = create_llm_provider(cfg)
    rt = build_runtime(cfg, llm=llm, approver=console_approver(), learning=False)
    try:
        team = build_team(load_team_file(args.file), llm, rt.registry, harness=rt.harness, skills=rt.skills,
                          listener=lambda n, p, d: _print_activity(n)(p, d))
        result = team.run(" ".join(args.task))
        print(f"\n=== {result.pattern} result (rounds: {result.rounds}"
              f"{', stopped by budget' if result.stopped_by_budget else ''}) ===\n{result.answer}\n")
        if args.transcript:
            print("=== Transcript ===\n" + team.team.transcript.render())
    finally:
        rt.close()
    return 0


def _cmd_skills(args, cfg) -> int:
    from octopussy.runtime import LEARNED_SKILLS, build_skill_library
    from octopussy.skills.agentskills import validate_skill_dir
    from octopussy.skills.learning import SkillLearner
    if args.action == "validate":
        if not args.target:
            print("[!] usage: octopussy skills validate <folder>")
            return 2
        problems = validate_skill_dir(args.target)
        print("[OK] valid Agent Skill" if not problems else "\n".join(f"[FAIL] {p}" for p in problems))
        return 0 if not problems else 1
    lib = build_skill_library(cfg)
    learner = SkillLearner(llm=None, library=lib, learned_dir=LEARNED_SKILLS)
    if args.action == "list":
        for name in lib.names():
            s = lib.get(name)
            print(f"- {s.name} [{s.trust}]: {s.description}")
        for err in lib.errors:
            print(f"[WARN] {err}")
        return 0
    if args.action == "show":
        s = lib.get(args.target or "")
        if s is None:
            print(f"[!] unknown skill '{args.target}'")
            return 1
        print(s.to_markdown())
        return 0
    if args.action == "pending":
        items = learner.list_pending()
        if not items:
            print("No learned skills wait for review.")
        for p in items:
            print(f"- {p['name']}: {p['description']}\n  {p['path']}/SKILL.md")
        return 0
    if not args.target:
        print(f"[!] usage: octopussy skills {args.action} <name>")
        return 2
    res = learner.approve(args.target) if args.action == "approve" else learner.reject(args.target)
    print(f"[{res.status}] {res.name}: {res.reason or res.path}")
    return 0 if res.status in ("approved",) or (args.action == "reject" and res.path) else 1


if __name__ == "__main__":
    sys.exit(main())
