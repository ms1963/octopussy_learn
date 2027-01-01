import unittest
import io
import contextlib
import sys
import os
import shutil
import tempfile
from unittest import mock
from octopussy.doctor.diagnostics import SystemDoctor
from octopussy.doctor.self_diagnosis import SelfDiagnosisEngine
from octopussy.help.manual import HelpSystem
from octopussy.cli import main

class TestCLIAndDoctor(unittest.TestCase):
    def setUp(self):
        # Budgets, wiki checks and learned skills write into a temporary data folder.
        self.data_dir = tempfile.mkdtemp(prefix="octo_cli_")
        patcher = mock.patch.dict(os.environ, {"OCTOPUSSY_DATA_DIR": self.data_dir})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, self.data_dir, True)

    def test_doctor_diagnostics(self):
        reports = SystemDoctor.run_diagnostics()
        self.assertGreaterEqual(len(reports), 3)
        statuses = [r["status"] for r in reports]
        self.assertIn("PASS", statuses)

    def test_self_diagnosis_engine(self):
        rep = SelfDiagnosisEngine.diagnose_and_repair(auto_repair=True)
        self.assertIn("overall_status", rep)
        # Without a reachable LLM the report must say so (no simulated "pong").
        self.assertIn(rep["overall_status"], ("HEALTHY", "REPAIRED", "DEGRADED"))
        llm_rows = [d for d in rep["diagnostics"] if d["component"] == "llm_provider"]
        self.assertEqual(len(llm_rows), 1)
        self.assertGreaterEqual(len(rep["diagnostics"]), 4)

    def test_help_manual(self):
        overview = HelpSystem.get_topic("overview")
        self.assertIn("Octopussy", overview)
        topics = HelpSystem.list_topics()
        self.assertIn("jev", topics)
        self.assertIn("resilience", topics)
        for t in ("scheduler", "channels", "security", "toolcalls"):
            self.assertIn(t, topics)
        self.assertNotIn("{topics}", overview)
        self.assertIn("scheduler", overview)
        self.assertIn("llm_generate", HelpSystem.get_topic("toolcalls"))
        # Test unknown topic fallback
        unknown = HelpSystem.get_topic("nonexistent_topic")
        self.assertIn("not found", unknown)

    def test_cli_doctor_command(self):
        stdout_buf = io.StringIO()
        orig_argv = sys.argv
        try:
            sys.argv = ["octopussy", "doctor"]
            with contextlib.redirect_stdout(stdout_buf):
                main()
            out = stdout_buf.getvalue()
            self.assertIn("Octopussy Diagnostics", out)
            self.assertIn("Built-in Tools", out)
        finally:
            sys.argv = orig_argv

    def test_cli_self_diagnose_command(self):
        stdout_buf = io.StringIO()
        orig_argv = sys.argv
        try:
            sys.argv = ["octopussy", "self-diagnose"]
            with contextlib.redirect_stdout(stdout_buf):
                main()
            out = stdout_buf.getvalue()
            self.assertIn("Octopussy Self-Diagnosis Engine", out)
            self.assertIn("Overall Status:", out)
        finally:
            sys.argv = orig_argv

    def test_cli_help_command(self):
        stdout_buf = io.StringIO()
        orig_argv = sys.argv
        try:
            sys.argv = ["octopussy", "help", "jev"]
            with contextlib.redirect_stdout(stdout_buf):
                main()
            out = stdout_buf.getvalue()
            self.assertIn("Jev", out)
        finally:
            sys.argv = orig_argv

    def test_cli_tools_and_run(self):
        stdout_buf = io.StringIO()
        orig_argv = sys.argv
        try:
            # Test tools command
            sys.argv = ["octopussy", "tools"]
            with contextlib.redirect_stdout(stdout_buf):
                main()
            out = stdout_buf.getvalue()
            self.assertIn("calculator", out)
            self.assertIn("wiki_search", out)

            # `run` goes through the real agent path; the LLM is a test double here.
            from unittest import mock
            from tests.support.mock_llm import ScriptedLLM
            llm = ScriptedLLM(['Thought: calculate\nAction: {"tool": "calculator", "arguments": {"expression": "50 * 2"}}',
                               "Thought: done\nFinal Answer: The result is 100"])
            stdout_buf2 = io.StringIO()
            sys.argv = ["octopussy", "run", "calc", "50", "*", "2"]
            with mock.patch("octopussy.cli.create_llm_provider", return_value=llm), \
                    contextlib.redirect_stdout(stdout_buf2):
                rc = main()
            out2 = stdout_buf2.getvalue()
            self.assertEqual(rc, 0)
            self.assertIn("calculator", out2)
            self.assertIn("The result is 100", out2)
            observation = llm.calls[1][-1].content
            self.assertIn("100", observation)

            # Without any LLM the command fails clearly instead of simulating an answer.
            from octopussy.llm.factory import LLMNotConfiguredError
            stdout_buf3 = io.StringIO()
            sys.argv = ["octopussy", "run", "hello"]
            with mock.patch("octopussy.cli.create_llm_provider", side_effect=LLMNotConfiguredError("no provider")), \
                    contextlib.redirect_stdout(stdout_buf3):
                rc = main()
            self.assertEqual(rc, 2)
            self.assertIn("no provider", stdout_buf3.getvalue())

            # Test default help fallback
            stdout_buf5 = io.StringIO()
            sys.argv = ["octopussy"]
            with contextlib.redirect_stdout(stdout_buf5):
                main()
            out5 = stdout_buf5.getvalue()
            self.assertIn("usage:", out5)
        finally:
            sys.argv = orig_argv

if __name__ == "__main__":
    unittest.main()
