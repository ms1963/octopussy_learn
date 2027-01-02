import os
import sys
import argparse
import logging
from typing import List
from octopussy.config import OctopussyConfig, get_config, set_config
from octopussy.jev.client import JevSystem1Proxy, JevConfig, JevUnavailableError
from octopussy.doctor.diagnostics import SystemDoctor
from octopussy.doctor.self_diagnosis import SelfDiagnosisEngine
from octopussy.llm.factory import create_llm_provider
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
    ui_p.add_argument("--host", default="127.0.0.1",
                      help="Binding host (default: 127.0.0.1; 0.0.0.0 makes the console reachable from the network)")
    ui_p.add_argument("--port", type=int, default=8080, help="Port to listen on (default: 8080)")
    ui_p.add_argument("--no-services", action="store_true",
                      help="Do not start channel listeners and the inbound webhook with the console")

    # Background services (scheduler, channel listener, inbound webhook) without the web console
    subparsers.add_parser("serve", help="Run scheduler, Telegram/e-mail listeners and the inbound webhook in the foreground")

    # Users and API keys of the web console
    users_p = subparsers.add_parser("users", help="Manage web console users and API keys")
    users_p.add_argument("action", choices=["list", "add", "rotate", "deactivate", "activate"])
    users_p.add_argument("username", nargs="?", help="User name (add, rotate, deactivate, activate)")
    users_p.add_argument("--role", default="user", choices=["user", "admin"], help="Role of a new user (default: user)")

    # Scheduler
    sched_p = subparsers.add_parser(
        "schedule", help="Scheduled tasks: list, add, remove, pause, resume, run, history",
        description="Examples:\n"
                    "  octopussy schedule add news --every 3600 --task \"Summarize today's AI news\"\n"
                    "  octopussy schedule add report --at 16:00 --task \"Write the status report\"\n"
                    "  octopussy schedule add morning --daily 08:00 --days mon-fri --task \"Plan my day\"\n"
                    "  octopussy schedule history morning --full",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sched_p.add_argument("action", choices=["list", "add", "remove", "pause", "resume", "run", "history"])
    sched_p.add_argument("task_id", nargs="?", help="Task id (add, remove, pause, resume, run, history)")
    sched_p.add_argument("--task", "--description", dest="description", default="",
                         help="Task description: the exact instruction for the agent (agent tasks)")
    sched_p.add_argument("--name", default="", help="Display name (default: the task id)")
    sched_p.add_argument("--type", dest="action_type", default="agent_task",
                         choices=["agent_task", "system_diagnosis", "wiki_index"], help="What the task runs")
    when = sched_p.add_mutually_exclusive_group()
    when.add_argument("--every", type=float, metavar="SECONDS", help="Run every N seconds")
    when.add_argument("--at", metavar="TIME", help="Run once: HH:MM (next occurrence) or 'YYYY-MM-DD HH:MM'")
    when.add_argument("--daily", metavar="HH:MM", help="Run every day at HH:MM")
    sched_p.add_argument("--days", default="", help="With --daily: weekdays, e.g. mon,wed,fri or mon-fri")
    sched_p.add_argument("--limit", type=int, default=10, help="history: number of runs (default 10)")
    sched_p.add_argument("--full", action="store_true", help="history: print the full result text")

    # Token budgets
    budget_p = subparsers.add_parser(
        "budget", help="Show token usage; admin: set, clear or reset the budget of one user",
        description="Without options: show the budget of one user. The options change "
                    "<data_dir>/security/token_usage.json; running servers pick the change up "
                    "with their next request. Budget users: web login name, cli:<login> or "
                    "OCTOPUSSY_USER, scheduler, telegram:<chat id>, email:<address>, webhook:<sender>.")
    budget_p.add_argument("user", nargs="?", help="Budget user (default: the CLI user cli:<login>)")
    budget_act = budget_p.add_mutually_exclusive_group()
    budget_act.add_argument("--set", dest="set_limit", type=int, metavar="TOKENS",
                            help="Give the user an own limit per period (0 = unlimited)")
    budget_act.add_argument("--clear", action="store_true",
                            help="Remove the user's own limit; the default applies again")
    budget_act.add_argument("--reset", action="store_true",
                            help="Set the user's usage of the current period to zero")
    budget_act.add_argument("--list", action="store_true",
                            help="List all users with usage or an own limit")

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
    agent_p.add_argument("--max-iterations", type=int, default=None,
                         help="Iteration limit (default: workflows.max_iterations)")
    agent_p.add_argument("--engine", choices=["react", "plan_execute"], default=None,
                         help="Agent engine (default: workflows.default_engine)")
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
        services = None
        if not args.no_services:
            from octopussy.services import BackgroundServices
            services = BackgroundServices(cfg)
            for line in services.start():
                print(f"[*] {line}", flush=True)
            for err in services.errors:
                print(f"[WARN] {err}", flush=True)
        print(f"\n=======================================================", flush=True)
        print(f"[*] Octopussy Web Console running at http://{args.host}:{args.port}", flush=True)
        print(f"[*] Open http://localhost:{args.port} in your browser", flush=True)
        if cfg.security.require_login:
            print(f"[*] Login required: API key from OCTOPUSSY_ADMIN_KEY or <data_dir>/auth/admin_key.txt", flush=True)
        print(f"[*] Press Ctrl+C to stop", flush=True)
        print(f"=======================================================\n", flush=True)
        try:
            run_server(host=args.host, port=args.port)
        finally:
            if services is not None:
                services.stop()
    elif args.command == "serve":
        return _cmd_serve(cfg)
    elif args.command == "users":
        return _cmd_users(args, cfg)
    elif args.command == "budget":
        return _cmd_budget(args, cfg)
    elif args.command == "schedule":
        return _cmd_schedule(args, cfg)
    elif args.command == "run":
        full_task = " ".join(args.task)
        if cfg.jev.enabled:
            try:
                dec = JevSystem1Proxy(cfg.jev).decide(full_task)
                print(f"[*] Jev routing hint: {dec.action} (confidence: {dec.confidence:.2f}, {dec.latency_ms:.2f} ms)")
            except JevUnavailableError as e:
                print(f"[*] Jev hint skipped: {e}")
        attachments = []
        for attach_path in getattr(args, "attach", []):
            try:
                att = Attachment.from_file(attach_path)
                attachments.append(att)
                print(f"[*] Attached {att.type}: {att.filename} ({att.mime_type})")
            except Exception as err:
                print(f"[!] Failed to attach {attach_path}: {err}")
                return 2
        return _run_agent(cfg, full_task, attachments=attachments, learning=False)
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

def _expand_days(text: str) -> str:
    """'mon-fri' -> 'mon,tue,wed,thu,fri'."""
    names = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    out = []
    for part in [p.strip().lower() for p in text.replace(";", ",").split(",") if p.strip()]:
        if "-" in part:
            a, b = (x.strip()[:3] for x in part.split("-", 1))
            if a in names and b in names:
                i, j = names.index(a), names.index(b)
                out.extend(names[i:j + 1] if i <= j else names[i:] + names[:j + 1])
                continue
        out.append(part)
    return ",".join(out)


def _cmd_schedule(args, cfg) -> int:
    import datetime as _dt
    from octopussy.scheduler.engine import TaskScheduler
    sched = TaskScheduler(persistence_path=cfg.scheduler_path(), tick_interval=cfg.scheduler.tick_interval,
                          timezone=cfg.scheduler.timezone or None)

    def when(ts):
        return _dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M") if ts else "-"

    def need_id():
        if not args.task_id:
            print(f"[!] usage: octopussy schedule {args.action} <task_id>")
            return False
        if args.action != "add" and args.task_id not in sched.tasks:
            print(f"[!] no task with id '{args.task_id}'. See: octopussy schedule list")
            return False
        return True

    if args.action == "list":
        tasks = sched.list_tasks()
        if not tasks:
            print("No scheduled tasks. Add one with: octopussy schedule add <id> --daily 08:00 --task \"...\"")
        for t in tasks:
            state = "" if t["enabled"] else " [paused]"
            print(f"{t['id']}{state}: {t['name']} ({t['action_type']})")
            print(f"    when: {t['schedule']}   next: {when(t['next_run'])}   last: {when(t['last_run'])} "
                  f"{t['last_status']}   runs: {t['run_count']}")
            if t.get("description"):
                print(f"    task: {t['description']}")
            if t.get("last_result"):
                print(f"    last result: {t['last_result'][:200].replace(chr(10), ' ')}")
        print(f"\nTasks: {sched.persistence_path}\nHistory: {sched.history_path}")
        return 0
    if args.action == "add":
        if not need_id():
            return 2
        kw = dict(task_id=args.task_id, name=args.name or args.task_id, action_type=args.action_type,
                  description=args.description)
        if args.at:
            kw.update(trigger_type="once", at=args.at)
        elif args.daily:
            kw.update(trigger_type="daily", time_of_day=args.daily, weekdays=_expand_days(args.days))
        else:
            kw.update(trigger_type="interval", interval_seconds=args.every or 3600.0)
        try:
            t = sched.add_task(**kw)
        except ValueError as e:
            print(f"[!] {e}")
            return 2
        print(f"[+] '{t.id}' scheduled: {t.schedule_text(sched.tz)}, next run {when(t.execute_at)}")
        print("    A running 'octopussy ui' or 'octopussy serve' picks it up within a second.")
        return 0
    if not (args.action == "history" and not args.task_id) and not need_id():
        return 2
    if args.action == "remove":
        sched.remove_task(args.task_id)
        print(f"[-] '{args.task_id}' removed")
    elif args.action in ("pause", "resume"):
        sched.toggle_task(args.task_id, args.action == "resume")
        print(f"[*] '{args.task_id}' {'resumed' if args.action == 'resume' else 'paused'}")
    elif args.action == "run":
        print(f"[*] running '{args.task_id}' now ...")
        rec = sched.run_task_now(args.task_id)
        print(f"[{'+' if rec['status'] == 'success' else '!'}] {rec['status']} in {rec['duration_s']} s")
        print(rec.get("result") or rec.get("error") or "(no output)")
        return 0 if rec["status"] == "success" else 1
    elif args.action == "history":
        runs = sched.history(args.task_id, limit=args.limit)
        if not runs:
            print("No runs yet.")
        for r in runs:
            print(f"--- {when(r['timestamp'])}  {r['status']}  ({r.get('trigger', 'schedule')}, "
                  f"{r.get('duration_s', '?')} s)")
            text = r.get("error") and f"Error: {r['error']}" or r.get("result") or "(no output)"
            print(text if args.full else (text[:300] + (" ..." if len(text) > 300 else "")))
    return 0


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


def cli_user() -> str:
    """Budget user of CLI runs: OCTOPUSSY_USER or cli:<login name>."""
    import getpass
    explicit = os.getenv("OCTOPUSSY_USER")
    if explicit:
        return explicit
    try:
        return f"cli:{getpass.getuser()}"
    except Exception:
        return "cli:unknown"


def _cmd_agent(args, cfg) -> int:
    allowed = [t.strip() for t in args.allow.split(",") if t.strip()] if args.allow else None
    return _run_agent(cfg, " ".join(args.task), allowed=allowed, learning=not args.no_learn,
                      max_iterations=args.max_iterations, engine=args.engine)


def _run_agent(cfg, task, attachments=None, allowed=None, learning=True, max_iterations=None,
               engine=None) -> int:
    """
    Run the configured agent (workflows.default_engine, or `engine`) with the real LLM,
    tools, MCP servers and skills. The CLI user is the local operator: role admin (console
    approver for dangerous tools); tokens are booked on the budget of cli_user().
    """
    from octopussy.llm.budgeted import with_budget
    from octopussy.llm.factory import LLMNotConfiguredError
    from octopussy.runtime import build_runtime, console_approver, create_agent
    try:
        llm = with_budget(create_llm_provider(cfg), cli_user(), cfg)
    except LLMNotConfiguredError as e:
        print(f"[!] {e}")
        return 2
    print(f"[*] LLM: {llm.get_model_name()}")
    rt = build_runtime(cfg, llm=llm, approver=console_approver(), learning=learning)
    try:
        for err in rt.errors:
            print(f"[WARN] {err}")
        try:
            agent = create_agent(cfg, llm, rt, "Octopussy", engine=engine, max_iterations=max_iterations)
        except ValueError as e:
            print(f"[!] {e}")
            return 2
        if allowed is not None and hasattr(agent, "allowed_tools"):
            agent.allowed_tools = allowed
        if rt.learner is not None and hasattr(agent, "learner"):
            agent.learner = rt.learner
        agent.add_listener(_print_activity("octopussy"))
        from octopussy.security.token_budget import TokenBudgetExceededError
        try:
            answer = agent.run(task, attachments=attachments)
        except TokenBudgetExceededError as e:
            print(f"[!] {e}")
            return 2
        except Exception as e:
            print(f"[!] Agent run failed: {e}")
            return 1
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
    from octopussy.llm.factory import LLMNotConfiguredError
    from octopussy.runtime import build_runtime, console_approver
    from octopussy.llm.budgeted import with_budget
    try:
        llm = with_budget(create_llm_provider(cfg), cli_user(), cfg)
    except LLMNotConfiguredError as e:
        print(f"[!] {e}")
        return 2
    rt = build_runtime(cfg, llm=llm, approver=console_approver(), learning=False)
    try:
        try:
            team = build_team(load_team_file(args.file), llm, rt.registry, harness=rt.harness, skills=rt.skills,
                              listener=lambda n, p, d: _print_activity(n)(p, d), defaults=cfg.workflows)
        except ValueError as e:
            print(f"[!] {e}")
            return 2
        result = team.run(" ".join(args.task))
        print(f"\n=== {result.pattern} result (rounds: {result.rounds}"
              f"{', stopped by budget' if result.stopped_by_budget else ''}) ===\n{result.answer}\n")
        if args.transcript:
            print("=== Transcript ===\n" + team.team.transcript.render())
    finally:
        rt.close()
    return 0


def _cmd_skills(args, cfg) -> int:
    from octopussy.runtime import build_skill_library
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
    learner = SkillLearner(llm=None, library=lib, learned_dir=cfg.learned_skills_path())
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


def _cmd_serve(cfg) -> int:
    """Run the background services in the foreground until Ctrl+C."""
    import time
    from octopussy.services import BackgroundServices
    services = BackgroundServices(cfg)
    started = services.start()
    for line in started:
        print(f"[*] {line}", flush=True)
    for err in services.errors:
        print(f"[!] {err}", flush=True)
    if not started:
        print("[!] Nothing to run: enable scheduler, channels.telegram, channels.email, "
              "channels.poll_adapters or channels.webhook in the configuration.")
        return 2
    print("[*] Octopussy services running. Press Ctrl+C to stop.", flush=True)
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        print("\n[*] Stopping services...")
    finally:
        services.stop()
    return 0


def _cmd_users(args, cfg) -> int:
    from octopussy.security.auth import AuthManager
    auth = AuthManager(store_path=cfg.data_path("auth", "users.json"))
    if auth.generated_admin_key_file:
        print(f"[*] First start: admin API key written to {auth.generated_admin_key_file}")
    if args.action == "list":
        for u in auth.list_users():
            print(f"- {u['username']} [{u['role']}] {'active' if u.get('active') else 'inactive'}")
        return 0
    if not args.username:
        print(f"[!] usage: octopussy users {args.action} <username>")
        return 2
    try:
        if args.action == "add":
            user = auth.register(args.username, role=args.role)
            print(f"[OK] User '{user.username}' ({user.role}) created. API key (shown once):\n{user.api_key}")
        elif args.action == "rotate":
            print(f"[OK] New API key for '{args.username}' (shown once):\n{auth.rotate_key(args.username)}")
        elif args.action == "deactivate":
            if not auth.deactivate(args.username):
                print(f"[!] unknown user '{args.username}'")
                return 1
            print(f"[OK] User '{args.username}' deactivated.")
        else:
            if not auth.activate(args.username):
                print(f"[!] unknown user '{args.username}'")
                return 1
            print(f"[OK] User '{args.username}' activated.")
    except KeyError:
        print(f"[!] unknown user '{args.username}'")
        return 1
    except ValueError as e:
        print(f"[!] {e}")
        return 1
    return 0


def _fmt_tokens(n) -> str:
    return "unlimited" if n is None or n == 0 else f"{int(n):,}"


def _cmd_budget(args, cfg) -> int:
    """Show a budget; --set/--clear/--reset/--list are admin actions of the local operator."""
    from octopussy.llm.budgeted import get_budget_manager
    sec = cfg.security
    mgr = get_budget_manager(cfg)
    if args.list:
        stats = mgr.get_stats()
        users = sorted(set(stats["user_usage"]) | set(stats["user_limits"]))
        print(f"=== Token budgets ({sec.budget_period}, period {stats['period_key']}) ===")
        print(f"Default per user: {_fmt_tokens(sec.per_user_token_budget)}   "
              f"Global: {_fmt_tokens(sec.global_token_budget)} (used {stats['global_usage']:,})")
        if not users:
            print("No user has used tokens or an own limit in this period.")
        for u in users:
            own = u in stats["user_limits"]
            print(f"- {u}: used {stats['user_usage'].get(u, 0):,} of {_fmt_tokens(mgr.limit_for(u))}"
                  f"{' (own limit)' if own else ''}")
        return 0
    user = args.user or cli_user()
    try:
        if args.set_limit is not None:
            mgr.set_user_limit(user, args.set_limit)
            print(f"[OK] {user}: own limit {_fmt_tokens(args.set_limit)} tokens per {sec.budget_period} period")
        elif args.clear:
            if mgr.clear_user_limit(user):
                print(f"[OK] {user}: own limit removed, default {_fmt_tokens(sec.per_user_token_budget)} applies")
            else:
                print(f"[*] {user} has no own limit; default {_fmt_tokens(sec.per_user_token_budget)} applies")
        elif args.reset:
            mgr.reset_user(user)
            print(f"[OK] {user}: usage of the current period set to 0 (global usage unchanged)")
    except ValueError as e:
        print(f"[!] {e}")
        return 1
    limit = mgr.limit_for(user)
    remaining = mgr.remaining(user)
    print(f"=== Token budget ({sec.budget_period}) ===")
    print(f"Per-user budget : {_fmt_tokens(limit)}"
          f"{' (own limit)' if mgr.has_own_limit(user) else ' (default)'}")
    print(f"Global budget   : {_fmt_tokens(sec.global_token_budget)}")
    print(f"User {user}: used {mgr.get_user_usage(user):,}, remaining "
          f"{'unlimited' if remaining is None else f'{remaining:,}'}")
    print(f"All users       : used {mgr.get_global_usage():,}")
    if sec.global_token_budget and limit and limit > sec.global_token_budget:
        print("[*] The global budget is smaller than this limit and stops the user first.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
