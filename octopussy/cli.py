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
    help_p.add_argument("topic", nargs="?", default=None, help="Help topic (e.g. jev, architecture)")

    # run
    run_p = subparsers.add_parser("run", help="Execute an autonomous task directly via CLI")
    run_p.add_argument("-a", "--attach", action="append", default=[], help="Path to attachment file (text, image, audio, video)")
    run_p.add_argument("task", nargs="+", help="Task description string")

    # tools
    subparsers.add_parser("tools", help="List all registered tools and their specifications")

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
        print(get_platform_manual())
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
        reg = create_default_registry()
        print("=== Octopussy Registered Tools ===")
        for t_name in reg.list_tools():
            t = reg.get(t_name)
            print(f"- {t.name}: {t.description}")
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
