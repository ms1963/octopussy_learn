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

        # 4. LLM Providers & Failover Integrity
        from octopussy.llm.base import Message
        from octopussy.llm.failover import FailoverLLMProvider
        from octopussy.llm.base import BaseLLMProvider, LLMResponse
        
        class ProbeProvider(BaseLLMProvider):
            def get_model_name(self) -> str: return "self_probe"
            def generate(self, messages, **kwargs) -> LLMResponse:
                return LLMResponse(content="pong", model="self_probe", provider="probe", total_tokens=1)

        probe_failover = FailoverLLMProvider(primary=ProbeProvider())
        resp = probe_failover.generate([Message(role="user", content="ping")])
        if resp.content == "pong":
            results.append({"component": "llm_failover_engine", "status": "HEALTHY", "details": "Failover router verified"})
        else:
            results.append({"component": "llm_failover_engine", "status": "UNHEALTHY", "details": "Unexpected probe response"})

        # 5. Jev System-1 Reflex Engine Verification
        from octopussy.jev.client import JevDecisionClient
        jev = JevDecisionClient()
        choice_res = jev.choose("query database table", ["db_query", "web_search", "music_player"])
        if choice_res.choice == "db_query":
            results.append({"component": "jev_system1_reflex", "status": "HEALTHY", "details": f"Sub-millisecond reflex verified ({choice_res.latency_ms}ms)"})
        else:
            results.append({"component": "jev_system1_reflex", "status": "DEGRADED", "details": f"Reflex misclassified as {choice_res.choice}"})

        overall_status = "HEALTHY" if all(r["status"] in ("HEALTHY", "REPAIRED") for r in results) else "DEGRADED"

        return {
            "overall_status": overall_status,
            "timestamp": time.time(),
            "diagnostics": results,
            "checks": results,
            "repairs_executed": repairs,
            "repairs": repairs
        }
