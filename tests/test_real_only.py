"""
Guards for the "real systems only" rule: production code has no simulator, channels
really send, unknown work fails instead of pretending success, MCP servers added in the
web UI are really connected. Test doubles live in tests/support and are only used here.
"""
import hashlib
import hmac
import importlib
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from octopussy.channels.gateway import ChannelError, ChannelGateway, WebhookAdapter


class _Receiver:
    """Local HTTP endpoint that records webhook POSTs."""

    def __init__(self, status=200):
        outer = self
        self.hits = []

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                outer.hits.append((dict(self.headers), body))
                self.send_response(status)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                pass

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}/hook"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


class TestNoSimulator(unittest.TestCase):
    def test_simulator_modules_are_gone(self):
        for mod in ("octopussy.llm.local_sim", "octopussy.llm.mock"):
            with self.assertRaises(ImportError):
                importlib.import_module(mod)
        import octopussy.llm.factory as f
        self.assertFalse(hasattr(f, "OfflineFallbackProvider"))


class TestWebhookChannel(unittest.TestCase):
    def test_signed_post_reaches_endpoint(self):
        rx = _Receiver()
        try:
            WebhookAdapter(rx.url, secret_token="s3cret").send("ops", "disk full")
        finally:
            rx.close()
        headers, body = rx.hits[0]
        self.assertEqual(json.loads(body), {"recipient": "ops", "text": "disk full"})
        expected = "sha256=" + hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
        self.assertEqual(headers.get("X-Octopussy-Signature"), expected)

    def test_http_error_is_not_hidden(self):
        rx = _Receiver(status=500)
        try:
            with self.assertRaises(ChannelError):
                WebhookAdapter(rx.url).send("ops", "x")
        finally:
            rx.close()

    def test_unconfigured_channel_refuses(self):
        gw = ChannelGateway.get_instance()
        info = gw.get_adapter_info("webhook")
        if info.get("enabled"):
            self.skipTest("OCTO_WEBHOOK_URL is set in this environment")
        with self.assertRaises(ValueError):
            gw.send_message("webhook", "ops", "x")


class TestNoPretendedSuccess(unittest.TestCase):
    def test_unknown_scheduler_action_fails(self):
        from octopussy.scheduler.engine import TaskScheduler
        s = TaskScheduler()
        s.add_task("t_unknown", "t", "no_such_action", trigger_type="once")
        rec = s.run_task_now("t_unknown")
        self.assertEqual(rec["status"], "failed")
        self.assertIn("No handler", rec["error"])

    def test_wiki_reindex_is_real(self):
        from octopussy.memory.wiki import KarpathyLLMWiki
        from octopussy.scheduler.engine import TaskScheduler
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "Observer_Pattern.md"), "w", encoding="utf-8") as f:
            f.write("# Observer Pattern\n")
        s = TaskScheduler()
        s.add_task("t_wiki", "w", "wiki_index", {"wiki_dir": d}, trigger_type="once")
        rec = s.run_task_now("t_wiki")
        self.assertEqual(rec["status"], "success", rec)
        self.assertIn("[[Observer Pattern]]", open(os.path.join(d, "INDEX.md"), encoding="utf-8").read())

    def test_blackboard_does_not_invent_a_solution(self):
        from octopussy.workflows.blackboard import BlackboardWorkflow

        class Stuck:
            name = "stuck"

            def run(self, task):
                return "still thinking"

        res = BlackboardWorkflow("bb", [Stuck()], max_cycles=2).execute("p")
        self.assertIsNone(res["final_solution"])
        self.assertIn("unresolved", res["status"])

    def test_judge_fails_closed_on_garbage(self):
        from octopussy.agents.judge import LLMAsAJudge
        from tests.support.mock_llm import ScriptedLLM
        report = LLMAsAJudge(ScriptedLLM(["I like it."])).evaluate("task", "answer")
        self.assertEqual(report.verdict, "FAIL")
        self.assertEqual(report.score, 0.0)


class TestSessionPersistence(unittest.TestCase):
    def test_round_trip_without_secrets(self):
        from octopussy.memory.session import SessionManager
        d = tempfile.mkdtemp()
        sm = SessionManager(storage_dir=d)
        s = sm.get_or_create("persist_me", "bob")
        s.llm_config = {"provider": "openrouter", "model": "openai/gpt-4o-mini", "api_key": "sk-secret"}
        s.working_memory.add_turn("user", "hello")
        sm.persist(s)
        raw = "".join(open(os.path.join(d, f), encoding="utf-8").read() for f in os.listdir(d))
        self.assertNotIn("sk-secret", raw)
        s2 = SessionManager(storage_dir=d).get_session("persist_me")
        self.assertEqual(s2.user_id, "bob")
        self.assertEqual(s2.working_memory.get_context()[0]["content"], "hello")


class TestUIMcpConnect(unittest.TestCase):
    """POST /api/mcp/servers starts and connects a real MCP server (Octopussy's own, over stdio)."""

    def setUp(self):
        from tests.support.isolation import IsolatedState
        self._state = IsolatedState(require_login=False)
        self._state.start()
        self.addCleanup(self._state.stop)

    def _post(self, path, payload):
        from octopussy.ui.server import OctopussyHandler
        body = json.dumps(payload).encode()
        h = OctopussyHandler.__new__(OctopussyHandler)
        h.rfile, h.wfile = io.BytesIO(body), io.BytesIO()
        h.client_address = ("127.0.0.1", 1)
        h.request_version = h.protocol_version = "HTTP/1.1"
        h.requestline = f"POST {path} HTTP/1.1"
        h.command, h.path = "POST", path
        h.headers = {"Content-Length": str(len(body))}
        h.log_message = h.log_request = h.log_error = lambda *a, **k: None
        h.do_POST()
        raw = h.wfile.getvalue().decode()
        status = int(raw.split(" ", 2)[1])
        return status, json.loads(raw.split("\r\n\r\n", 1)[1])

    def test_connect_real_stdio_server_and_reject_broken_one(self):
        from octopussy.ui import server
        status, data = self._post("/api/mcp/servers", {
            "name": "selftest", "transport": "stdio",
            "command": [sys.executable, "-m", "octopussy.mcp"]})
        try:
            self.assertEqual(status, 200, data)
            self.assertIn("selftest__calculator", data["server"]["tools"])
            reg = server.get_runtime().registry
            out = reg.execute("selftest__calculator", expression="6 * 7")
            self.assertIn("42", str(out))

            status, data = self._post("/api/mcp/servers", {
                "name": "broken", "transport": "http", "url": "http://127.0.0.1:9/mcp", "timeout": 2})
            self.assertEqual(status, 502, data)
            self.assertNotIn("broken", [s.name for s in server.get_config().mcp.servers])
        finally:
            cfg = server.get_config()
            cfg.mcp.servers[:] = [s for s in cfg.mcp.servers if s.name not in ("selftest", "broken")]
            server.reset_runtime()


if __name__ == "__main__":
    unittest.main()
