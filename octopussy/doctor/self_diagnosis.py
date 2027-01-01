import os
import sys
import time
import shutil
from typing import Dict, Any, List

class SelfDiagnosisEngine:
    """
    Self-Diagnosis & Autonomous Repair Engine for Octopussy.
    Checks runtime health, file systems, permissions, memory integrity,
    LLM availability, and automatically executes repair hooks if necessary.
    """

    @classmethod
    def diagnose_and_repair(cls, auto_repair: bool = True) -> Dict[str, Any]:
        results: List[Dict[str, Any]] = []
        repairs: List[str] = []

        # 1. Environment & Python Runtime Check
        py_ver = sys.version_info
        if py_ver >= (3, 10):
            results.append({"component": "python_runtime", "status": "HEALTHY", "details": f"Python {sys.version.split()[0]}"})
        else:
            results.append({"component": "python_runtime", "status": "DEGRADED", "details": "Python < 3.10 recommended upgrade"})

        # 2. Storage Directory Check & Self-Repair
        data_dir = os.environ.get("OCTOPUSSY_DATA_DIR", os.path.join(os.getcwd(), "data"))
        wiki_dir = os.path.join(data_dir, "wiki")
        memory_dir = os.path.join(data_dir, "memory")

        for d_name, d_path in [("Wiki Store", wiki_dir), ("Memory Store", memory_dir)]:
            if not os.path.exists(d_path):
                if auto_repair:
                    os.makedirs(d_path, exist_ok=True)
                    repairs.append(f"Created missing directory: {d_path}")
                    results.append({"component": d_name, "status": "REPAIRED", "details": f"Directory created at {d_path}"})
                else:
                    results.append({"component": d_name, "status": "UNHEALTHY", "details": f"Missing directory at {d_path}"})
            else:
                # Test write and delete
                test_file = os.path.join(d_path, ".diag_test")
                try:
                    with open(test_file, "w") as f:
                        f.write("health_ok")
                    os.remove(test_file)
                    results.append({"component": d_name, "status": "HEALTHY", "details": f"Read/write verified at {d_path}"})
                except Exception as e:
                    results.append({"component": d_name, "status": "UNHEALTHY", "details": f"Permission error: {e}"})

        # 3. Built-in Tool Registry Integrity
        from octopussy.tools.builtin import create_default_registry
        reg = create_default_registry()
        registered = reg.list_tools()
        expected = ["shell_execute", "file_read", "file_write", "calculator", "python_repl"]
        missing = [t for t in expected if t not in registered]
        if not missing:
            results.append({"component": "tool_registry", "status": "HEALTHY", "details": f"{len(registered)} tools loaded"})
        else:
            results.append({"component": "tool_registry", "status": "DEGRADED", "details": f"Missing core tools: {missing}"})

        # 4. Configured LLM provider: real reachability / authentication probe
        from octopussy.llm.factory import check_provider_status
        try:
            st = check_provider_status()
            label = st.get("status_label", "UNKNOWN")
            detail = f"{st.get('provider')}/{st.get('model')}: {label}"
            if st.get("details"):
                detail += f" ({st['details']})"
            if label == "ACTIVE":
                results.append({"component": "llm_provider", "status": "HEALTHY", "details": detail})
            elif label == "FALLBACK ACTIVE":
                results.append({"component": "llm_provider", "status": "DEGRADED", "details": detail})
            else:
                results.append({"component": "llm_provider", "status": "UNHEALTHY", "details": detail})
        except Exception as e:
            results.append({"component": "llm_provider", "status": "UNHEALTHY", "details": f"Status check failed: {e}"})

        # 5. Jev System-1 decision model (real call, only when Jev is enabled)
        from octopussy.config import get_config
        jev_cfg = get_config().jev
        if jev_cfg.enabled:
            from octopussy.jev.client import JevSystem1Proxy, JevUnavailableError
            try:
                res = JevSystem1Proxy(jev_cfg).decide("Check the system health and memory usage")
                results.append({"component": "jev_system1", "status": "HEALTHY",
                                "details": f"{jev_cfg.model} answered '{res.choice}' ({res.confidence:.2f}) in {res.latency_ms} ms"})
            except JevUnavailableError as e:
                results.append({"component": "jev_system1", "status": "DEGRADED", "details": str(e)})
        else:
            results.append({"component": "jev_system1", "status": "DISABLED", "details": "Jev is disabled in the configuration"})

        overall_status = "HEALTHY" if all(r["status"] in ("HEALTHY", "REPAIRED", "DISABLED") for r in results) else "DEGRADED"

        return {
            "overall_status": overall_status,
            "timestamp": time.time(),
            "diagnostics": results,
            "checks": results,
            "repairs_executed": repairs,
            "repairs": repairs
        }
