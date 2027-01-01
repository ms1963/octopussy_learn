import os
import sys
from typing import List, Dict
from octopussy.config import get_config
from octopussy.llm.factory import check_provider_status

class SystemDoctor:
    """Diagnostic tool to inspect environment, tools, storage, and models."""
    @staticmethod
    def run_diagnostics() -> List[Dict[str, str]]:
        reports = []
        # Check Python
        reports.append({
            "check": "Python Version",
            "status": "PASS" if sys.version_info >= (3, 10) else "WARN",
            "details": f"Python {sys.version.split()[0]}"
        })
        # Check storage
        from octopussy.config import get_config
        wiki_dir = get_config().wiki_path()
        try:
            os.makedirs(wiki_dir, exist_ok=True)
            test_f = os.path.join(wiki_dir, ".test_write")
            with open(test_f, "w") as f:
                f.write("ok")
            os.remove(test_f)
            reports.append({"check": "Storage & Wiki", "status": "PASS", "details": f"Writable at {wiki_dir}"})
        except Exception as e:
            reports.append({"check": "Storage & Wiki", "status": "FAIL", "details": str(e)})

        # Check tool registry
        from octopussy.tools.builtin import create_default_registry
        reg = create_default_registry()
        reports.append({
            "check": "Built-in Tools",
            "status": "PASS",
            "details": f"{len(reg.list_tools())} tools registered: {', '.join(reg.list_tools())}"
        })

        # Plugins (plugins_dir): loaded files and import errors
        cfg = get_config()
        try:
            from octopussy.runtime import load_plugins
            manager = load_plugins(cfg)
            if manager is None:
                state = "disabled" if not cfg.plugins_enabled else f"no folder {cfg.plugins_path()}"
                reports.append({"check": "Plugins", "status": "PASS", "details": state})
            else:
                details = (f"{len(manager.loaded_files)} file(s), {len(manager.custom_tools)} tool(s), "
                           f"{len(manager.custom_llm_providers)} provider(s), "
                           f"{len(manager.custom_channel_adapters)} channel(s) from {cfg.plugins_path()}")
                if manager.errors:
                    details += "; errors: " + "; ".join(manager.errors)
                reports.append({"check": "Plugins", "status": "WARN" if manager.errors else "PASS",
                                "details": details})
        except Exception as e:
            reports.append({"check": "Plugins", "status": "WARN", "details": f"Plugin check failed: {e}"})

        # Web console access
        sec = cfg.security
        reports.append({
            "check": "Web Console Login",
            "status": "PASS" if sec.require_login else "WARN",
            "details": ("API key login required" if sec.require_login
                        else "login disabled: only bind the console to 127.0.0.1"),
        })

        # Check configured LLM Provider connectivity
        try:
            status = check_provider_status()
            p_name = status.get("provider", "unknown")
            m_name = status.get("model", "unknown")
            connected = status.get("connected", False)
            details = status.get("details", "")
            reports.append({
                "check": f"LLM Provider ({p_name.upper()} / {m_name})",
                "status": "PASS" if connected else "WARN",
                "details": details or ("Connected" if connected else "Not reachable - no offline substitute is used")
            })
        except Exception as e:
            reports.append({
                "check": "LLM Provider",
                "status": "WARN",
                "details": f"Status check failed: {e}"
            })

        return reports
