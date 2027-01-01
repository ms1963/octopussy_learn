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
        wiki_dir = os.environ.get("OCTOPUSSY_DATA_DIR", os.path.join(os.getcwd(), "data", "wiki"))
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
