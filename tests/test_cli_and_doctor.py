import unittest
import io
import contextlib
import sys
from octopussy.doctor.diagnostics import SystemDoctor
from octopussy.doctor.self_diagnosis import SelfDiagnosisEngine
from octopussy.help.manual import HelpSystem
from octopussy.cli import main

class TestCLIAndDoctor(unittest.TestCase):
    def test_doctor_diagnostics(self):
        reports = SystemDoctor.run_diagnostics()
        self.assertGreaterEqual(len(reports), 3)
        statuses = [r["status"] for r in reports]
        self.assertIn("PASS", statuses)

    def test_self_diagnosis_engine(self):
        rep = SelfDiagnosisEngine.diagnose_and_repair(auto_repair=True)
        self.assertIn("overall_status", rep)
        self.assertIn(rep["overall_status"], ("HEALTHY", "REPAIRED"))
        self.assertGreaterEqual(len(rep["diagnostics"]), 4)

    def test_help_manual(self):
        overview = HelpSystem.get_topic("overview")
        self.assertIn("Octopussy", overview)
        topics = HelpSystem.list_topics()
        self.assertIn("jev", topics)
        self.assertIn("resilience", topics)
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

            # Test run calc
            stdout_buf2 = io.StringIO()
            sys.argv = ["octopussy", "run", "calc", "50", "*", "2"]
            with contextlib.redirect_stdout(stdout_buf2):
                main()
            out2 = stdout_buf2.getvalue()
            self.assertIn("100", out2)

            # Test run wiki write
            stdout_buf3 = io.StringIO()
            sys.argv = ["octopussy", "run", "wiki", "write", "ArchitecturePattern", "Multi-agent blackboard"]
            with contextlib.redirect_stdout(stdout_buf3):
                main()
            out3 = stdout_buf3.getvalue()
            self.assertIn("Wiki Write", out3)

            # Test run wiki search
            stdout_buf4 = io.StringIO()
            sys.argv = ["octopussy", "run", "wiki", "search", "ArchitecturePattern"]
            with contextlib.redirect_stdout(stdout_buf4):
                main()
            out4 = stdout_buf4.getvalue()
            self.assertIn("ArchitecturePattern", out4)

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
