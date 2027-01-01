import unittest
import os
import json
import io
from unittest.mock import patch, MagicMock

from octopussy.config import OctopussyConfig, LLMConfig, JevConfig, MCPConfig, get_config, set_config
from octopussy.llm.base import Message, LLMResponse
from tests.support.mock_llm import MockLLMProvider
from octopussy.llm.factory import create_llm_provider, check_provider_status, LLMNotConfiguredError
from octopussy.llm.failover import FailoverLLMProvider
from octopussy.llm.openrouter import OpenRouterProvider
from octopussy.llm.ollama import OllamaProvider
from octopussy.memory.session import SessionManager, Session
from octopussy.channels.gateway import ChannelGateway, WebhookAdapter, ChannelError
from octopussy.channels.telegram_adapter import TelegramAdapter
from octopussy.channels.email_adapter import EmailAdapter
from octopussy.scheduler.engine import TaskScheduler
from octopussy.utils import http as octo_http
from octopussy.doctor.diagnostics import SystemDoctor
from octopussy.doctor.self_diagnosis import SelfDiagnosisEngine
from octopussy.extensions.manager import ExtensionManager
from octopussy.skills.spec import AgentSkill
from octopussy.skills.registry import SkillsRegistry
from octopussy.tools.builtin import create_default_registry
from octopussy.cli import main
from octopussy.ui.server import OctopussyHandler

class _FakeBotAPI:
    """Local HTTP test double of the Telegram Bot API (tests only)."""

    def __enter__(self):
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer
        outer = self
        self.requests = []

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(n) or b"{}")
                outer.requests.append((self.path, body))
                result = [] if self.path.endswith("/getUpdates") else {"message_id": 1}
                data = json.dumps({"ok": True, "result": result}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.srv.shutdown()
        self.srv.server_close()


class TestFastTargetedCoverage(unittest.TestCase):
    def setUp(self):
        from tests.support.isolation import IsolatedState
        self._state = IsolatedState(require_login=False)
        self._state.start()

    def tearDown(self):
        self._state.stop()

    def test_mock_llm(self):
        m = MockLLMProvider("mock-v1", {"ping": "pong"})
        self.assertEqual(m.get_model_name(), "mock-v1")
        self.assertEqual(m.generate([Message(role="user", content="ping")]).content, "pong")
        self.assertEqual(m.chat([Message(role="user", content="ping")]).content, "pong")
        stream_tokens = list(m.generate_stream([Message(role="user", content="ping")]))
        self.assertTrue(len(stream_tokens) > 0)

    def test_utils_http(self):
        with patch("urllib.request.urlopen") as mock_open:
            resp = MagicMock()
            resp.read.return_value = b'{"status": "ok"}'
            resp.status = 200
            resp.headers = {"Content-Type": "application/json"}
            mock_open.return_value.__enter__.return_value = resp

            r = octo_http.get("http://example.com", timeout=1)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json(), {"status": "ok"})
            self.assertEqual(r.text, '{"status": "ok"}')

            rp = octo_http.post("http://example.com", json={"a": 1}, timeout=1)
            self.assertEqual(rp.status_code, 200)

    def test_llm_providers_comprehensive(self):
        # OpenRouter
        op = OpenRouterProvider(api_key="key", model="openai/gpt-4o", timeout=1)
        self.assertIn("gpt-4o", op.get_model_name())
        with patch("octopussy.llm.openrouter.requests.post") as mock_p:
            mock_p.return_value.status_code = 200
            mock_p.return_value.json.return_value = {"choices": [{"message": {"content": "op_res"}}]}
            mock_p.return_value.iter_lines.return_value = [b'data: {"choices": [{"delta": {"content": "token"}}]}', b'data: [DONE]']
            self.assertEqual(op.generate([Message(role="user", content="hi")]).content, "op_res")
            self.assertIn("token", list(op.generate_stream([Message(role="user", content="hi")])))

        # Ollama
        ol = OllamaProvider(model="llama3", base_url="http://localhost:11434")
        self.assertIn("llama3", ol.get_model_name())
        with patch("octopussy.llm.ollama.requests.post") as mock_p:
            mock_p.return_value.status_code = 200
            mock_p.return_value.json.return_value = {"message": {"content": "ol_res"}}
            mock_p.return_value.iter_lines.return_value = [b'{"message": {"content": "ol_token"}}']
            self.assertEqual(ol.generate([Message(role="user", content="hi")]).content, "ol_res")
            self.assertIn("ol_token", list(ol.generate_stream([Message(role="user", content="hi")])))

        # Failover
        m1 = MockLLMProvider("m1")
        m2 = MockLLMProvider("m2")
        fail = FailoverLLMProvider(primary=m1, fallbacks=[m2])
        list(fail.generate_stream([Message(role="user", content="test")]))

        # Factory & Status
        stat = check_provider_status()
        self.assertIn("provider", stat)
        # No silent offline simulator: without any provider the factory fails loudly.
        empty = OctopussyConfig()
        empty.llm = LLMConfig(provider="", model="", base_url="", api_key="", fallback_provider="",
                              fallback_model="", fallback_base_url="")
        with self.assertRaises(LLMNotConfiguredError):
            create_llm_provider(empty)

    def test_session_manager(self):
        sm = SessionManager.get_instance()
        s = sm.get_or_create("s_cov_target", "u_cov_target")
        self.assertEqual(s.session_id, "s_cov_target")
        d = s.to_dict()
        self.assertEqual(d["session_id"], "s_cov_target")
        self.assertIn("u_cov_target", sm.list_users())
        self.assertTrue(len(sm.list_sessions("u_cov_target")) > 0)
        sm.delete_session("s_cov_target")

    def test_channels_gateway_and_adapters(self):
        gw = ChannelGateway.get_instance()
        adapters = gw.list_adapters()
        self.assertTrue(len(adapters) >= 2)
        info = gw.get_adapter_info("telegram")
        self.assertEqual(info["name"], "telegram")
        if not info.get("enabled"):
            # Unconfigured channels refuse to send instead of pretending success.
            with self.assertRaises(ValueError):
                gw.send_message("telegram", "chat_123", "test msg")

        with _FakeBotAPI() as api:
            t = TelegramAdapter("token", api_base=api.url)
            self.assertTrue(t.send("chat1", "hi"))
            self.assertEqual(api.requests[-1][0], "/bottoken/sendMessage")
            self.assertEqual(api.requests[-1][1], {"chat_id": "chat1", "text": "hi"})
        e = EmailAdapter(smtp_host="127.0.0.1", smtp_port=1, username="u", password="p", timeout=1)
        with self.assertRaises(ChannelError):
            e.send("to@test.local", "sub\n\nbody")

    def test_scheduler_engine(self):
        sched = TaskScheduler.get_instance()
        sched.add_task(
            task_id="t_cov_interval",
            name="Test Task",
            action_type="system_diagnosis",
            trigger_type="interval",
            interval_seconds=3600
        )
        tasks = sched.list_tasks()
        self.assertTrue(any(t["id"] == "t_cov_interval" for t in tasks))
        sched.toggle_task("t_cov_interval", enabled=False)
        sched.toggle_task("t_cov_interval", enabled=True)
        res = sched.run_task_now("t_cov_interval")
        self.assertIn("status", res)
        sched.remove_task("t_cov_interval")

    def test_extensions_and_skills(self):
        em = ExtensionManager()
        em.discover_and_load_plugins()
        self.assertTrue(isinstance(em.custom_tools, dict))

        spec_yaml = """
id: skill_cov
name: CoverageSkill
version: 1.0.0
description: Skill for coverage
inputs: {}
outputs: {}
instructions: Run test
"""
        skill = AgentSkill.from_yaml(spec_yaml)
        self.assertEqual(skill.id, "skill_cov")
        reg = SkillsRegistry('/tmp/skills_test')
        reg.register_skill(skill)
        self.assertIsNotNone(reg.get_skill("skill_cov"))

    def test_tools_builtin_execution(self):
        reg = create_default_registry()
        reg.execute("calculator", expression="50 * 2")
        reg.execute("file_list", path=".")
        reg.execute("env_var", var_name="PATH")
        reg.execute("regex_search", pattern=r"\w+", text="hello world")
        reg.execute("json_processor", json_string="{\"val\": 42}", query_key="val")

    def test_cli_commands(self):
        with patch("sys.argv", ["octopussy", "tools"]):
            main()
        with patch("sys.argv", ["octopussy", "help"]):
            main()
        with patch("sys.argv", ["octopussy", "run", "calculate", "15", "+", "35"]):
            main()
        with patch("sys.argv", ["octopussy", "doctor"]):
            main()

    def test_ui_server_complete(self):
        class MockSocket:
            def __init__(self, data):
                self.rfile = io.BytesIO(data)
                self.wfile = io.BytesIO()
            def makefile(self, mode, *args, **kwargs):
                if 'r' in mode:
                    return self.rfile
                return self.wfile
            def sendall(self, data):
                self.wfile.write(data)

        def make_h(data):
            s = MockSocket(data)
            h = OctopussyHandler.__new__(OctopussyHandler)
            h.request = s
            h.client_address = ("127.0.0.1", 54321)
            h.server = None
            h.rfile = s.rfile
            h.wfile = s.wfile
            h.headers = {}
            h.request_version = "HTTP/1.1"
            h.requestline = "MOCK / HTTP/1.1"
            h.protocol_version = "HTTP/1.1"
            h.log_request = lambda *a, **kw: None
            h.log_error = lambda *a, **kw: None
            h.log_message = lambda *a, **kw: None
            return h, s

        # GET tests
        for p in ["/", "/health", "/api/status", "/api/diagnose", "/api/users", "/api/sessions?user_id=default_user", "/static/styles.css", "/static/app.js", "/static/missing.xyz", "/unknown"]:
            h, s = make_h(b"")
            h.path = p
            h.command = "GET"
            h.do_GET()
            self.assertTrue(len(s.wfile.getvalue()) > 0)

        # POST tests
        p_exec = json.dumps({"task": "calculate 3+3", "session_id": "default", "stream": False}).encode()
        h, s = make_h(p_exec)
        h.path = "/api/execute"
        h.command = "POST"
        h.headers = {"Content-Length": str(len(p_exec))}
        h.do_POST()
        self.assertTrue(len(s.wfile.getvalue()) > 0)

        p_cfg = json.dumps({"session_id": "default", "mode": "custom", "provider": "mock", "model": "mock-v1"}).encode()
        h, s = make_h(p_cfg)
        h.path = "/api/config"
        h.command = "POST"
        h.headers = {"Content-Length": str(len(p_cfg))}
        h.do_POST()
        self.assertTrue(len(s.wfile.getvalue()) > 0)

        p_sched = json.dumps({"action": "create", "name": "Test", "task_type": "system_diagnosis", "interval_sec": 60}).encode()
        h, s = make_h(p_sched)
        h.path = "/api/scheduler"
        h.command = "POST"
        h.headers = {"Content-Length": str(len(p_sched))}
        h.do_POST()
        self.assertTrue(len(s.wfile.getvalue()) > 0)

    def test_ui_server_all_get_and_post_branches(self):
        class MockSocket:
            def __init__(self, data):
                self.rfile = io.BytesIO(data)
                self.wfile = io.BytesIO()
            def makefile(self, mode, *args, **kwargs):
                if 'r' in mode:
                    return self.rfile
                return self.wfile
            def sendall(self, data):
                self.wfile.write(data)

        def make_h(data):
            s = MockSocket(data)
            h = OctopussyHandler.__new__(OctopussyHandler)
            h.request = s
            h.client_address = ("127.0.0.1", 54321)
            h.server = None
            h.rfile = s.rfile
            h.wfile = s.wfile
            h.headers = {}
            h.request_version = "HTTP/1.1"
            h.requestline = "MOCK / HTTP/1.1"
            h.protocol_version = "HTTP/1.1"
            h.log_request = lambda *a, **kw: None
            h.log_error = lambda *a, **kw: None
            h.log_message = lambda *a, **kw: None
            return h, s

        # Additional GET endpoints:
        endpoints = [
            "/api/sessions/history?session_id=default",
            "/api/scheduler",
            "/api/adapters",
            "/static/styles.css?v=3",
            "/static/app.js?v=3"
        ]
        for ep in endpoints:
            h, s = make_h(b"")
            h.path = ep
            h.command = "GET"
            h.do_GET()
            self.assertTrue(len(s.wfile.getvalue()) > 0)

        # Additional POST endpoints:
        post_cases = [
            ("/api/scheduler", {"action": "run_now", "task_id": "test_id"}),
            ("/api/scheduler", {"action": "toggle", "task_id": "test_id", "enabled": True}),
            ("/api/scheduler", {"action": "delete", "task_id": "test_id"}),
            ("/api/adapters", {"adapter_id": "telegram", "enabled": True, "settings": {"token": "123"}}),
            ("/api/execute", {"task": "help", "session_id": "default", "stream": True}),
            ("/api/execute", {"task": "wiki index", "session_id": "default", "stream": False}),
            ("/api/config", {"session_id": "default", "mode": "default"})
        ]
        for ep, payload in post_cases:
            body = json.dumps(payload).encode()
            h, s = make_h(body)
            h.path = ep
            h.command = "POST"
            h.headers = {"Content-Length": str(len(body))}
            h.do_POST()
            self.assertTrue(len(s.wfile.getvalue()) > 0)

    def test_config_loader_coverage(self):
        c = OctopussyConfig.load()
        self.assertIsNotNone(c)
        c_env = OctopussyConfig.load("non_existent.json")
        self.assertIsNotNone(c_env)

    def test_utils_coverage(self):
        import octopussy.utils as u
        self.assertTrue(hasattr(u, "http"))

    def test_telegram_adapter_coverage(self):
        with _FakeBotAPI() as api:
            t = TelegramAdapter("test_token", api_base=api.url)
            self.assertEqual(t.channel_name, "telegram")
            self.assertTrue(t.send("user", "hi"))
            self.assertIsNone(t.receive())
        with self.assertRaises(ChannelError):
            TelegramAdapter("")

    def test_ui_server_remaining_branches(self):
        class MockSocket:
            def __init__(self, data):
                self.rfile = io.BytesIO(data)
                self.wfile = io.BytesIO()
            def makefile(self, mode, *args, **kwargs):
                if 'r' in mode:
                    return self.rfile
                return self.wfile
            def sendall(self, data):
                self.wfile.write(data)

        def make_h(data):
            s = MockSocket(data)
            h = OctopussyHandler.__new__(OctopussyHandler)
            h.request = s
            h.client_address = ("127.0.0.1", 54321)
            h.server = None
            h.rfile = s.rfile
            h.wfile = s.wfile
            h.headers = {}
            h.request_version = "HTTP/1.1"
            h.requestline = "MOCK / HTTP/1.1"
            h.protocol_version = "HTTP/1.1"
            h.log_request = lambda *a, **kw: None
            h.log_error = lambda *a, **kw: None
            h.log_message = lambda *a, **kw: None
            return h, s

        # Test POST errors, invalid json, and edge branches
        for ep, body in [
            ("/api/execute", b"invalid_json_content"),
            ("/api/config", b"invalid_json_content"),
            ("/api/scheduler", b"invalid_json_content"),
            ("/api/adapters", b"invalid_json_content"),
            ("/api/unknown_post_route", b"{}")
        ]:
            h, s = make_h(body)
            h.path = ep
            h.command = "POST"
            h.headers = {"Content-Length": str(len(body))}
            h.do_POST()
            self.assertTrue(len(s.wfile.getvalue()) > 0)

        # Test address_string
        h, _ = make_h(b"")
        self.assertEqual(h.address_string(), "127.0.0.1")

    def test_cli_remaining_commands(self):
        with patch("sys.argv", ["octopussy"]):
            try: main()
            except SystemExit: pass
        with patch("sys.argv", ["octopussy", "version"]):
            try: main()
            except SystemExit: pass
        with patch("sys.argv", ["octopussy", "unknown_cmd"]):
            try: main()
            except SystemExit: pass
        with patch("sys.argv", ["octopussy", "run"]):
            try: main()
            except SystemExit: pass

    def test_skills_and_tools_edge_branches(self):
        from octopussy.tools.builtin import web_search, web_fetch, csv_query, git_status
        with patch("urllib.request.urlopen", side_effect=OSError("offline")):
            with self.assertRaises(RuntimeError):
                web_search("test query")
        csv_query("test.csv", filter_col="col1", filter_val="val1")
        git_status(".")

    def test_circuit_breaker_and_saga_edges(self):
        from octopussy.resilience.circuit_breaker import CircuitBreaker, CircuitState
        cb = CircuitBreaker("cb_test", failure_threshold=2, recovery_timeout_sec=0.01)
        cb.record_failure()
        cb.record_failure()
        self.assertEqual(cb.state, CircuitState.OPEN)
        self.assertFalse(cb.allow_request())
