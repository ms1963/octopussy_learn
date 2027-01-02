"""`octopussy budget --set/--clear/--reset/--list` and the shared usage file (real files, real CLI)."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from octopussy.security.token_budget import TokenBudgetExceededError, TokenBudgetManager

ROOT = Path(__file__).resolve().parents[1]


class TestSharedStore(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="octo_budget_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.store = os.path.join(self.dir, "token_usage.json")

    def test_limit_set_elsewhere_is_seen_and_not_overwritten(self):
        server = TokenBudgetManager(default_user_limit=1000, global_limit=0, store_path=self.store, period="monthly")
        server.record("alice", "m", 900)
        admin = TokenBudgetManager(default_user_limit=1000, global_limit=0, store_path=self.store, period="monthly")
        admin.set_user_limit("alice", 5000)
        # The running "server" sees the new limit and keeps it when it books the next call.
        server.ensure_available("alice", 2000)
        server.record("alice", "m", 100)
        data = json.loads(Path(self.store).read_text())
        self.assertEqual(data["user_limits"], {"alice": 5000})
        self.assertEqual(data["user_usage"]["alice"], 1000)

    def test_reset_elsewhere_is_not_undone(self):
        server = TokenBudgetManager(default_user_limit=1000, global_limit=0, store_path=self.store, period="monthly")
        server.record("bob", "m", 1000)
        with self.assertRaises(TokenBudgetExceededError):
            server.ensure_available("bob", 10)
        TokenBudgetManager(default_user_limit=1000, global_limit=0, store_path=self.store,
                           period="monthly").reset_user("bob")
        server.ensure_available("bob", 10)
        server.record("bob", "m", 10)
        self.assertEqual(json.loads(Path(self.store).read_text())["user_usage"]["bob"], 10)

    def test_clear_and_invalid_values(self):
        m = TokenBudgetManager(default_user_limit=1000, store_path=self.store, period="monthly")
        self.assertFalse(m.clear_user_limit("carol"))
        m.set_user_limit("carol", 0)
        self.assertIsNone(m.remaining("carol") if m.global_limit == 0 else None)
        self.assertEqual(m.limit_for("carol"), 0)
        self.assertTrue(m.clear_user_limit("carol"))
        self.assertEqual(m.limit_for("carol"), 1000)
        with self.assertRaises(ValueError):
            m.set_user_limit("carol", -5)


class TestBudgetCommand(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="octo_budget_cli_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.cfg = os.path.join(self.dir, "octopussy.json")
        Path(self.cfg).write_text(json.dumps({"system": {"data_dir": os.path.join(self.dir, "data")},
                                              "security": {"per_user_token_budget": 1000,
                                                           "global_token_budget": 100000}}))

    def cli(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("OCTO_", "OCTOPUSSY_"))}
        env["OLLAMA_BASE_URL"] = "http://127.0.0.1:9"
        r = subprocess.run([sys.executable, "-m", "octopussy.cli", "-c", self.cfg, "budget", *args],
                           cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout

    def test_set_list_reset_clear(self):
        code, out = self.cli("alice", "--set", "500000")
        self.assertEqual(code, 0, out)
        self.assertIn("own limit 500,000", out)
        self.assertIn("Per-user budget : 500,000 (own limit)", out)
        self.assertIn("global budget is smaller", out)
        store = Path(self.dir, "data", "security", "token_usage.json")
        self.assertEqual(json.loads(store.read_text())["user_limits"], {"alice": 500000})

        data = json.loads(store.read_text())
        data["user_usage"] = {"alice": 700}
        data["global_usage"] = 700
        store.write_text(json.dumps(data))
        code, out = self.cli("--list")
        self.assertIn("- alice: used 700 of 500,000 (own limit)", out)

        code, out = self.cli("alice", "--reset")
        self.assertIn("User alice: used 0", out)
        code, out = self.cli("alice", "--clear")
        self.assertIn("default 1,000 applies", out)
        self.assertIn("Per-user budget : 1,000 (default)", out)
        self.assertEqual(json.loads(store.read_text())["user_limits"], {})

    def test_negative_limit_and_exclusive_options(self):
        code, out = self.cli("alice", "--set", "-1")
        self.assertEqual(code, 1)
        self.assertIn("limit must be 0", out)
        code, _ = self.cli("alice", "--set", "5", "--reset")
        self.assertEqual(code, 2)  # argparse: options exclude each other

    def test_unlimited(self):
        code, out = self.cli("root", "--set", "0")
        self.assertIn("own limit unlimited", out)
        self.assertIn("Per-user budget : unlimited (own limit)", out)


if __name__ == "__main__":
    unittest.main()
