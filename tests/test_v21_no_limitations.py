"""
Tests for 2.1.0: the former "Known limitations" are gone.

Real HTTP servers, real files and real threads; the only test doubles are the scripted
LLMs of tests/support/mock_llm.py and small channel adapters defined here.
"""
import hashlib
import hmac
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from octopussy.config import OctopussyConfig, get_config, set_config
from octopussy.channels.gateway import BaseChannelAdapter, ChannelGateway
from tests.support.isolation import IsolatedState
from tests.support.mock_llm import ScriptedLLM, FailingLLM

ADMIN_KEY = "test-admin-key-0123456789abcdef"


def _write_config(folder, data, name="octopussy.json"):
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return path


def _http(method, url, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            raw = r.read().decode()
            return r.status, dict(r.headers), raw
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode()


class _InboxAdapter(BaseChannelAdapter):
    """Channel adapter of the tests: messages come from a list, replies go to a list."""
    channel_name = "inbox"

    def __init__(self, messages=None):
        self.messages = list(messages or [])
        self.sent = []

    def send(self, recipient, text, **extra):
        self.sent.append((recipient, text, extra))
        return True

    def receive(self):
        return self.messages.pop(0) if self.messages else None


# ---------------------------------------------------------------------------
# Limitation 2 and 3: configuration is applied (data paths, sections, env expansion)
# ---------------------------------------------------------------------------
class TestConfigurationApplied(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self._old = get_config()
        self.addCleanup(set_config, self._old)

    def test_sections_env_expansion_and_paths(self):
        path = _write_config(self.tmp, {
            "data_dir": "state",
            "llm": {"provider": "ollama", "model": "m1", "fallback_models": ["m2", "m3"]},
            "memory": {"working_memory": {"max_turns": 7}, "auto_synthesis": False},
            "resilience": {"backoff": {"max_retries": 4, "retry_on": ["ConnectionError"]},
                           "rate_limiter": {"max_requests": 9, "window_seconds": 3}},
            "workflows": {"default_engine": "plan_execute", "max_agents": 3, "max_iterations": 5},
            "channels": {"webhook": {"enabled": True, "port": 9999, "secret": "${OCTO_TEST_SECRET}"},
                         "telegram": {"allowed_chat_ids": ["42"]}},
            "scheduler": {"enabled": False, "tick_interval": 2},
            "security": {"require_login": True, "enforce_rbac": True, "user_max_risk": "safe",
                         "per_user_token_budget": 123, "allowed_domains": ["example.org"],
                         "secret_key": "${OCTO_TEST_MISSING:fallback-secret}"},
        })
        with mock.patch.dict(os.environ, {"OCTO_TEST_SECRET": "s3cret"}, clear=False):
            os.environ.pop("OCTOPUSSY_DATA_DIR", None)
            os.environ.pop("OCTO_SECRET_KEY", None)
            cfg = OctopussyConfig.load(path)
        self.assertEqual(cfg.channels.webhook.secret, "s3cret")
        self.assertEqual(cfg.security.secret_key, "fallback-secret")
        self.assertEqual(cfg.channels.webhook.port, 9999)
        self.assertEqual(cfg.channels.telegram.allowed_chat_ids, ["42"])
        self.assertFalse(cfg.scheduler.enabled)
        self.assertEqual(cfg.memory.working_memory_max_turns, 7)
        self.assertEqual(cfg.resilience.max_retries, 4)
        self.assertEqual(cfg.resilience.retry_on, ["ConnectionError"])
        self.assertEqual(cfg.workflows.default_engine, "plan_execute")
        self.assertEqual(cfg.security.user_max_risk, "safe")
        self.assertEqual(cfg.llm.fallback_models, ["m2", "m3"])
        # Relative data_dir is resolved next to the configuration file.
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("OCTOPUSSY_DATA_DIR", None)
            self.assertEqual(cfg.data_path(), os.path.join(self.tmp, "state"))
            self.assertEqual(cfg.wiki_path(), os.path.join(self.tmp, "state", "wiki"))
            self.assertEqual(cfg.agents_path(), os.path.join(self.tmp, "state", "agents"))
        with mock.patch.dict(os.environ, {"OCTOPUSSY_DATA_DIR": os.path.join(self.tmp, "other")}):
            self.assertEqual(cfg.wiki_path(), os.path.join(self.tmp, "other", "wiki"))

    def test_invalid_engine_is_reported(self):
        path = _write_config(self.tmp, {"workflows": {"default_engine": "magic"}})
        with self.assertRaises(ValueError):
            OctopussyConfig.load(path)

    def test_wiki_tools_and_create_agent_use_data_dir(self):
        from octopussy.tools.builtin import wiki_write, wiki_search, create_agent
        data = os.path.join(self.tmp, "data")
        with mock.patch.dict(os.environ, {"OCTOPUSSY_DATA_DIR": data}):
            out = wiki_write("Octopus facts", "Octopuses have three hearts.")
            self.assertTrue(os.path.isdir(os.path.join(data, "wiki")), out)
            self.assertIn("three hearts", wiki_search("hearts"))
            create_agent("Helper", "helper", "helps")
            self.assertTrue(os.path.exists(os.path.join(data, "agents", "helper.json")))

    def test_build_team_respects_workflow_limits(self):
        from octopussy.config import WorkflowsConfig
        from octopussy.multiagent import build_team
        from octopussy.tools.builtin import create_default_registry
        spec = {"pattern": "parallel", "agents": [{"name": f"a{i}", "role": "r"} for i in range(4)]}
        with self.assertRaises(ValueError):
            build_team(spec, ScriptedLLM(["Final Answer: x"]), create_default_registry(),
                       defaults=WorkflowsConfig(max_agents=3))


# ---------------------------------------------------------------------------
# Limitation 1 and 4: login, roles and budgets in the web console (real HTTP)
# ---------------------------------------------------------------------------
class TestWebConsoleLogin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from octopussy.ui.server import OctopussyHandler
        try:
            from http.server import ThreadingHTTPServer
        except ImportError:                          # pragma: no cover
            ThreadingHTTPServer = HTTPServer
        cls.env = mock.patch.dict(os.environ, {"OCTOPUSSY_ADMIN_KEY": ADMIN_KEY})
        cls.env.start()
        cls.state = IsolatedState(require_login=True)
        cls.state.start()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), OctopussyHandler)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.state.stop()
        cls.env.stop()

    def _admin(self):
        return {"Authorization": f"Bearer {ADMIN_KEY}"}

    def test_login_flow_and_cookie(self):
        status, _, body = _http("GET", self.base + "/")
        self.assertEqual(status, 200)
        self.assertIn("Sign in with your API key", body)
        self.assertEqual(_http("GET", self.base + "/health")[0], 200)
        self.assertEqual(_http("GET", self.base + "/api/status")[0], 401)
        self.assertEqual(_http("POST", self.base + "/api/sessions", {"title": "x"})[0], 401)
        self.assertEqual(_http("POST", self.base + "/api/login", {"api_key": "wrong-key-wrong-key"})[0], 401)

        status, headers, body = _http("POST", self.base + "/api/login", {"api_key": ADMIN_KEY})
        self.assertEqual(status, 200, body)
        cookie = headers.get("Set-Cookie", "")
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        token_cookie = cookie.split(";", 1)[0]
        status, _, body = _http("GET", self.base + "/api/me", headers={"Cookie": token_cookie})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["role"], "admin")
        status, _, body = _http("GET", self.base + "/", headers={"Cookie": token_cookie})
        self.assertIn("Octopussy Agentic AI Platform", body)
        # Forged cookie is refused.
        # Change the last signature character to a different hex digit (a fixed suffix could equal the real one).
        forged = token_cookie[:-1] + ("0" if token_cookie[-1] != "0" else "1")
        self.assertEqual(_http("GET", self.base + "/api/me", headers={"Cookie": forged})[0], 401)
        status, headers, _ = _http("POST", self.base + "/api/logout")
        self.assertIn("Max-Age=0", headers.get("Set-Cookie", ""))

    def test_roles_and_user_management(self):
        status, _, body = _http("POST", self.base + "/api/auth/users",
                                {"action": "create", "username": "alice_v21", "role": "user"},
                                headers=self._admin())
        self.assertEqual(status, 200, body)
        alice_key = json.loads(body)["api_key"]
        alice = {"X-API-Key": alice_key}
        status, _, body = _http("GET", self.base + "/api/me", headers=alice)
        self.assertEqual(json.loads(body)["role"], "user")
        # Admin endpoints are refused for role "user".
        self.assertEqual(_http("POST", self.base + "/api/tools/permissions", {"disabled": []}, alice)[0], 403)
        self.assertEqual(_http("GET", self.base + "/api/auth/users", headers=alice)[0], 403)
        self.assertEqual(_http("POST", self.base + "/api/mcp/servers", {"name": "x"}, alice)[0], 403)
        self.assertEqual(_http("POST", self.base + "/api/llm/configure",
                               {"scope": "global", "llm": {"model": "x"}}, alice)[0], 403)
        # A user only sees himself and creates sessions for himself.
        status, _, body = _http("POST", self.base + "/api/sessions", {"user_id": "bob", "title": "t"}, alice)
        self.assertEqual(json.loads(body)["session"]["user_id"], "alice_v21")
        status, _, body = _http("GET", self.base + "/api/users", headers=alice)
        self.assertEqual(json.loads(body)["users"], ["alice_v21"])
        status, _, body = _http("GET", self.base + "/api/sessions?user_id=default_user", headers=alice)
        self.assertTrue(all(s["user_id"] == "alice_v21" for s in json.loads(body)["sessions"]))
        # Sessions of other users are off limits.
        status, _, body = _http("POST", self.base + "/api/sessions", {"user_id": "carol", "title": "c"},
                                self._admin())
        carol_sid = json.loads(body)["session"]["session_id"]
        self.assertEqual(_http("GET", self.base + f"/api/sessions/history?session_id={carol_sid}",
                               headers=alice)[0], 403)
        self.assertEqual(_http("POST", self.base + "/api/execute",
                               {"task": "hi", "session_id": carol_sid}, alice)[0], 403)
        # Rotating the key ends the old one; deactivation ends access.
        status, _, body = _http("POST", self.base + "/api/auth/users",
                                {"action": "rotate", "username": "alice_v21"}, self._admin())
        new_key = json.loads(body)["api_key"]
        self.assertEqual(_http("GET", self.base + "/api/me", headers=alice)[0], 401)
        self.assertEqual(_http("GET", self.base + "/api/me", headers={"X-API-Key": new_key})[0], 200)
        _http("POST", self.base + "/api/auth/users", {"action": "deactivate", "username": "alice_v21"},
              self._admin())
        self.assertEqual(_http("GET", self.base + "/api/me", headers={"X-API-Key": new_key})[0], 401)
        self.assertEqual(_http("POST", self.base + "/api/auth/users",
                               {"action": "deactivate", "username": "admin"}, self._admin())[0], 400)

    def test_users_persist_across_restart(self):
        from octopussy.ui import server
        _http("POST", self.base + "/api/auth/users", {"action": "create", "username": "dave_v21"},
              self._admin())
        server.reset_auth()                        # like a restart: reload users.json
        names = [u["username"] for u in server.get_auth().list_users()]
        self.assertIn("dave_v21", names)
        path = os.path.join(self.state.root, "auth", "users.json")
        with open(path, encoding="utf-8") as f:
            self.assertNotIn("octo_", f.read())    # only digests are stored
        if os.name == "posix":
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)

    def test_execute_uses_role_and_budget(self):
        from octopussy.llm.budgeted import get_budget_manager
        from octopussy.memory.session import Session
        _, _, body = _http("POST", self.base + "/api/auth/users", {"action": "create", "username": "erin_v21"},
                           self._admin())
        erin = {"X-API-Key": json.loads(body)["api_key"]}
        cfg = get_config()
        old_budget = cfg.security.per_user_token_budget
        cfg.security.per_user_token_budget = 20000
        self.addCleanup(setattr, cfg.security, "per_user_token_budget", old_budget)
        llm = ScriptedLLM(['Thought: run it\nAction: {"tool": "shell", "arguments": {"command": "id"}}',
                           "Final Answer: done"])
        with mock.patch.object(Session, "get_llm_provider", return_value=llm):
            status, _, body = _http("POST", self.base + "/api/execute", {"task": "run id"}, erin)
            self.assertEqual(status, 200, body)
            data = json.loads(body)
            self.assertEqual(data["output"], "done")
            self.assertIn("role user", data["reasoning"])
            blocked = [s for s in data["steps"] if s["phase"] == "BLOCKED"]
            self.assertTrue(blocked, data["steps"])          # shell is "dangerous": refused for users
            used = get_budget_manager(cfg).get_user_usage("erin_v21")
            self.assertGreater(used, 0)
            # Budget used up -> 429 before the LLM is called.
            get_budget_manager(cfg).record("erin_v21", "scripted", 50000)
            calls = len(llm.calls)
            status, _, body = _http("POST", self.base + "/api/execute", {"task": "again"}, erin)
            self.assertEqual(status, 429, body)
            self.assertEqual(len(llm.calls), calls)
        status, _, body = _http("GET", self.base + "/api/budget", headers=erin)
        self.assertEqual(json.loads(body)["remaining"], 0)
        self.assertNotIn("stats", json.loads(body))


# ---------------------------------------------------------------------------
# Limitation 4: RBAC harness, budgets and allowed domains outside the UI
# ---------------------------------------------------------------------------
class TestRbacBudgetDomains(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.dict(os.environ, {"OCTOPUSSY_DATA_DIR": self.tmp})
        p.start()
        self.addCleanup(p.stop)

    def test_build_harness_caps_users(self):
        from octopussy.runtime import build_harness
        cfg = OctopussyConfig()
        cfg.harness.max_risk = "dangerous"
        cfg.security.user_max_risk = "safe"
        self.assertEqual(build_harness(cfg, approver=lambda *a: True).policy.max_risk, "dangerous")
        user = build_harness(cfg, approver=lambda *a: True, role="user", extra_deny={"calculator"})
        self.assertEqual(user.policy.max_risk, "safe")
        self.assertIsNone(user.policy.approver)
        self.assertIn("calculator", user.policy.deny)
        cfg.security.enforce_rbac = False
        self.assertEqual(build_harness(cfg, role="user").policy.max_risk, "dangerous")

    def test_budget_is_enforced_and_persisted(self):
        from octopussy.llm.budgeted import with_budget, get_budget_manager
        from octopussy.llm.base import Message
        from octopussy.security.token_budget import TokenBudgetExceededError, TokenBudgetManager
        cfg = OctopussyConfig()
        cfg.security.per_user_token_budget = 40
        cfg.security.global_token_budget = 0
        llm = with_budget(ScriptedLLM(["ok " * 10]), "u1", cfg)
        llm.generate([Message(role="user", content="hello " * 10)])
        mgr = get_budget_manager(cfg)
        self.assertGreater(mgr.get_user_usage("u1"), 0)
        with self.assertRaises(TokenBudgetExceededError):
            for _ in range(10):
                llm.generate([Message(role="user", content="hello " * 10)])
        store = cfg.data_path("security", "token_usage.json")
        self.assertTrue(os.path.exists(store))
        reloaded = TokenBudgetManager(default_user_limit=40, global_limit=0, store_path=store,
                                      period=cfg.security.budget_period)
        self.assertEqual(reloaded.get_user_usage("u1"), mgr.get_user_usage("u1"))
        # No budgets configured: the provider is returned unchanged.
        cfg.security.per_user_token_budget = 0
        raw = ScriptedLLM(["x"])
        self.assertIs(with_budget(raw, "u2", cfg), raw)

    def test_allowed_domains(self):
        from octopussy.security.harness import ToolPolicy, PolicyViolation, host_allowed
        from octopussy.tools.builtin import create_default_registry
        self.assertTrue(host_allowed("api.example.org", ["example.org"]))
        self.assertFalse(host_allowed("example.org.evil.com", ["example.org"]))
        reg = create_default_registry()
        policy = ToolPolicy(max_risk="dangerous", allowed_domains=["example.org"])
        policy.check(reg.get("http_request"), {"url": "https://www.example.org/x"})
        with self.assertRaises(PolicyViolation):
            policy.check(reg.get("http_request"), {"url": "https://evil.test/x"})
        cfg = get_config()
        old = list(cfg.security.allowed_domains)
        cfg.security.allowed_domains = ["example.org"]
        self.addCleanup(setattr, cfg.security, "allowed_domains", old)
        from octopussy.tools.builtin import http_request
        with self.assertRaises(PermissionError):
            http_request("https://evil.test/")


# ---------------------------------------------------------------------------
# Limitation 5: plugins are loaded automatically (tools, providers)
# ---------------------------------------------------------------------------
PLUGIN_SOURCE = '''
from octopussy.tools.base import tool
from octopussy.llm.base import BaseLLMProvider, LLMResponse

@tool(name="plugin_echo", description="Echo a text", risk="safe")
def plugin_echo(text: str) -> str:
    return "echo:" + text

class LocalRuleProvider(BaseLLMProvider):
    """Deterministic provider of the test plugin."""
    def __init__(self, model="rules", base_url=None, api_key=None):
        self.model = model
    def get_model_name(self):
        return "localrules/" + self.model
    def generate(self, messages, **kwargs):
        return LLMResponse(content="Final Answer: plugin provider answered", model=self.model, provider="localrules")

octopussy_tools = [plugin_echo]
octopussy_providers = {"localrules": LocalRuleProvider}
'''


class TestPlugins(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        os.makedirs(os.path.join(self.tmp, "plugins"))
        with open(os.path.join(self.tmp, "plugins", "my_plugin.py"), "w", encoding="utf-8") as f:
            f.write(PLUGIN_SOURCE)
        with open(os.path.join(self.tmp, "plugins", "broken.py"), "w", encoding="utf-8") as f:
            f.write("raise RuntimeError('broken plugin')\n")
        p = mock.patch.dict(os.environ, {"OCTOPUSSY_DATA_DIR": os.path.join(self.tmp, "data")})
        p.start()
        self.addCleanup(p.stop)

    def _cfg(self, enabled=True):
        path = _write_config(self.tmp, {"plugins_dir": "plugins", "plugins_enabled": enabled,
                                        "llm": {"provider": "localrules", "model": "r1", "fallback_provider": ""},
                                        "mcp": {"enabled": False}})
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("OCTOPUSSY_PLUGINS_DIR", None)
            return OctopussyConfig.load(path)

    def test_plugin_tools_and_provider(self):
        from octopussy.runtime import build_runtime
        from octopussy.llm.factory import create_llm_provider
        from octopussy.llm.base import Message
        cfg = self._cfg()
        os.environ.pop("OCTOPUSSY_PLUGINS_DIR", None)
        rt = build_runtime(cfg, connect_mcp=False, learning=False)
        try:
            self.assertIn("plugin_echo", rt.registry.list_tools())
            self.assertIn("echo:hi", str(rt.registry.execute("plugin_echo", text="hi")))
            self.assertTrue(any("broken.py" in e for e in rt.errors), rt.errors)
        finally:
            rt.close()
        llm = create_llm_provider(cfg)
        self.assertIn("localrules/r1", llm.get_model_name())
        self.assertIn("plugin provider answered", llm.generate([Message(role="user", content="hi")]).content)

    def test_plugins_can_be_disabled(self):
        from octopussy.runtime import build_runtime
        cfg = self._cfg(enabled=False)
        rt = build_runtime(cfg, connect_mcp=False, learning=False)
        try:
            self.assertNotIn("plugin_echo", rt.registry.list_tools())
        finally:
            rt.close()


# ---------------------------------------------------------------------------
# Limitation 6: inbound webhook and background answering of channels
# ---------------------------------------------------------------------------
class _Receiver:
    """Local HTTP endpoint that records POST bodies (outbound webhook target)."""

    def __init__(self):
        self.bodies = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                outer.bodies.append((self.headers.get("X-Octopussy-Signature"), self.rfile.read(n)))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *a):
                pass

        self.httpd = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/hook"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class TestInboundWebhook(unittest.TestCase):
    def _cfg(self, secret="hook-secret", outbound=None):
        cfg = OctopussyConfig()
        cfg.channels.webhook.enabled = True
        cfg.channels.webhook.bind_host = "127.0.0.1"
        cfg.channels.webhook.port = 0
        cfg.channels.webhook.secret = secret
        cfg.channels.webhook.outbound_url = outbound
        return cfg

    def test_signed_requests_are_answered(self):
        from octopussy.channels.webhook_server import WebhookServer, sign
        receiver = _Receiver()
        self.addCleanup(receiver.close)
        seen = []
        srv = WebhookServer(self._cfg(outbound=receiver.url),
                            answer_fn=lambda text, sender, ch: seen.append((text, sender, ch)) or f"re: {text}")
        url = srv.start()
        self.addCleanup(srv.stop)
        body = json.dumps({"sender": "crm", "text": "status?"}).encode()
        req = urllib.request.Request(url, data=body, method="POST",
                                     headers={"X-Octopussy-Signature": sign(body, "hook-secret")})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read())
        self.assertEqual(data["reply"], "re: status?")
        self.assertTrue(data["forwarded"])
        self.assertEqual(seen, [("status?", "crm", "webhook")])
        sig, fwd = receiver.bodies[0]
        self.assertEqual(json.loads(fwd)["text"], "re: status?")
        self.assertEqual(sig, "sha256=" + hmac.new(b"hook-secret", fwd, hashlib.sha256).hexdigest())
        # Missing / wrong signature, wrong path, health.
        for headers in ({}, {"X-Octopussy-Signature": "sha256=00"}):
            req = urllib.request.Request(url, data=body, method="POST", headers=headers)
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req, timeout=10)
            self.assertEqual(ctx.exception.code, 401)
        self.assertEqual(_http("POST", url.replace("/webhook", "/other"), {"text": "x"})[0], 404)
        self.assertEqual(_http("GET", url.replace("/webhook", "/health"))[0], 200)
        self.assertEqual(len(seen), 1)

    def test_agent_failure_and_missing_secret(self):
        from octopussy.channels.webhook_server import WebhookServer, sign

        def fail(*a):
            raise RuntimeError("no llm")
        srv = WebhookServer(self._cfg(), answer_fn=fail)
        url = srv.start()
        self.addCleanup(srv.stop)
        body = json.dumps({"text": "hi"}).encode()
        req = urllib.request.Request(url, data=body, method="POST",
                                     headers={"X-Octopussy-Signature": sign(body, "hook-secret")})
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=10)
        self.assertEqual(ctx.exception.code, 503)
        with self.assertRaises(ValueError):
            WebhookServer(self._cfg(secret=None), answer_fn=fail).start()

    def test_default_answer_runs_the_agent(self):
        """Without answer_fn the configured agent answers (run_agent_task, scripted LLM)."""
        from octopussy.channels import listener as L
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        cfg = self._cfg()
        cfg.mcp.enabled = False
        llm = ScriptedLLM(["Final Answer: hello from the agent"])
        with mock.patch.dict(os.environ, {"OCTOPUSSY_DATA_DIR": tmp}), \
                mock.patch("octopussy.llm.factory.create_llm_provider", return_value=llm):
            reply = L.default_answer(cfg)("hi", "tester", "webhook")
        self.assertEqual(reply, "hello from the agent")


class TestChannelListener(unittest.TestCase):
    def _setup(self, messages, channel="telegram"):
        cfg = OctopussyConfig()
        cfg.channels.telegram.enabled = channel == "telegram"
        cfg.channels.telegram.allowed_chat_ids = ["100"]
        cfg.channels.email.enabled = channel == "email"
        cfg.channels.email.allowed_senders = ["*@example.org"]
        gw = ChannelGateway(config=cfg)
        adapter = _InboxAdapter(messages)
        adapter.channel_name = channel
        gw.register_adapter(channel, adapter)
        return cfg, gw, adapter

    def test_allow_lists_and_replies(self):
        from octopussy.channels.listener import ChannelListener, sender_allowed, FAILURE_REPLY
        self.assertTrue(sender_allowed("a@example.org", ["*@example.org"]))
        self.assertFalse(sender_allowed("a@example.org.evil", ["*@example.org"]))
        self.assertFalse(sender_allowed("x", []))
        self.assertTrue(sender_allowed("x", ["*"]))
        cfg, gw, adapter = self._setup([{"sender": "100", "text": "hi"}, {"sender": "999", "text": "hi"},
                                        {"sender": "100", "text": "  "}])
        lst = ChannelListener(cfg, gw, answer_fn=lambda t, s, c: f"{c}:{s}:{t}")
        self.assertEqual(lst.channels(), {"telegram": 2.0})
        self.assertEqual(lst.poll_once("telegram")["status"], "answered")
        self.assertEqual(lst.poll_once("telegram")["status"], "refused")
        self.assertEqual(lst.poll_once("telegram")["status"], "ignored")
        self.assertIsNone(lst.poll_once("telegram"))
        self.assertEqual(adapter.sent, [("100", "telegram:100:hi", {})])

        def boom(*a):
            raise RuntimeError("budget")
        adapter.messages.append({"sender": "100", "text": "again"})
        self.assertEqual(ChannelListener(cfg, gw, answer_fn=boom).poll_once("telegram")["status"], "failed")
        self.assertEqual(adapter.sent[-1][1], FAILURE_REPLY)

    def test_email_reply_subject_and_background_thread(self):
        from octopussy.channels.listener import ChannelListener
        cfg, gw, adapter = self._setup([{"sender": "Ann <ann@example.org>", "subject": "Report", "text": "Q?"}],
                                       channel="email")
        cfg.channels.email.poll_interval = 1.0
        lst = ChannelListener(cfg, gw, answer_fn=lambda t, s, c: "A!")
        self.assertEqual(lst.start(), ["email"])
        deadline = time.time() + 5
        while not adapter.sent and time.time() < deadline:
            time.sleep(0.05)
        lst.stop()
        self.assertFalse(lst.running)
        self.assertEqual(adapter.sent, [("ann@example.org", "A!", {"subject": "Re: Report"})])

    def test_inactive_channel_is_reported(self):
        from octopussy.channels.gateway import ChannelError
        from octopussy.channels.listener import ChannelListener
        cfg = OctopussyConfig()
        cfg.channels.telegram.enabled = True
        with mock.patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": ""}):
            gw = ChannelGateway(config=cfg)
        with self.assertRaises(ChannelError):
            ChannelListener(cfg, gw, answer_fn=lambda *a: "x").poll_once("telegram")

    def test_background_services(self):
        from octopussy.services import BackgroundServices
        from octopussy.scheduler.engine import TaskScheduler
        cfg, gw, adapter = self._setup([{"sender": "100", "text": "ping"}])
        cfg.channels.telegram.poll_interval = 0.2
        cfg.channels.webhook.enabled = True
        cfg.channels.webhook.port = 0
        cfg.channels.webhook.secret = "s"
        cfg.plugins_enabled = False
        svc = BackgroundServices(cfg, gateway=gw, scheduler=TaskScheduler(), answer_fn=lambda t, s, c: "pong")
        started = svc.start()
        try:
            self.assertTrue(any("scheduler" in s for s in started), started)
            self.assertTrue(any("telegram" in s for s in started), started)
            self.assertTrue(any("inbound webhook" in s for s in started), started)
            deadline = time.time() + 5
            while not adapter.sent and time.time() < deadline:
                time.sleep(0.05)
            self.assertEqual(adapter.sent[0][:2], ("100", "pong"))
        finally:
            svc.stop()


# ---------------------------------------------------------------------------
# Limitation 7: MCP servers, tool permissions and scheduled tasks survive a restart
# ---------------------------------------------------------------------------
class TestPersistence(unittest.TestCase):
    def setUp(self):
        self.state = IsolatedState(require_login=False)
        self.state.start()
        self.addCleanup(self.state.stop)

    def test_mcp_servers_and_tool_permissions(self):
        from octopussy import state
        from octopussy.ui import server
        cfg = OctopussyConfig()
        state.save_mcp_server(cfg, {"name": "files", "transport": "stdio", "command": ["x"], "timeout": 5})
        state.save_mcp_server(cfg, {"name": "files", "transport": "http", "url": "http://127.0.0.1:1/mcp"})
        self.assertEqual(len(state.load_mcp_servers(cfg)), 1)       # same name replaces
        self.assertEqual(state.apply_persisted_mcp_servers(cfg), 1)
        self.assertEqual(cfg.mcp.servers[-1].transport, "http")
        self.assertEqual(state.apply_persisted_mcp_servers(cfg), 0)  # no duplicates
        self.assertTrue(state.remove_mcp_server(cfg, "files"))
        self.assertFalse(state.remove_mcp_server(cfg, "files"))
        # Tool permissions set over the API land on disk.
        h = server.OctopussyHandler.__new__(server.OctopussyHandler)
        body = json.dumps({"disabled": ["shell", "python_repl"]}).encode()
        h.rfile, h.wfile = io.BytesIO(body), io.BytesIO()
        h.client_address = ("127.0.0.1", 1)
        h.request_version = h.protocol_version = "HTTP/1.1"
        h.requestline, h.command, h.path = "POST /api/tools/permissions HTTP/1.1", "POST", "/api/tools/permissions"
        h.headers = {"Content-Length": str(len(body))}
        h.log_message = h.log_request = h.log_error = lambda *a, **k: None
        h.do_POST()
        self.assertEqual(state.load_disabled_tools(get_config()), ["python_repl", "shell"])

    def test_scheduler_tasks_survive_restart(self):
        from octopussy.scheduler.engine import TaskScheduler
        path = os.path.join(self.state.root, "tasks.json")
        s1 = TaskScheduler(persistence_path=path)
        s1.add_task("diag", "Diagnosis", "system_diagnosis", trigger_type="interval", interval_seconds=3600)
        s1.add_task("tmp", "Closure", "system_diagnosis", trigger_type="interval", interval_seconds=3600)
        s1.mark_transient("tmp")
        s1.save()
        s2 = TaskScheduler(persistence_path=path)
        ids = [t["id"] for t in s2.list_tasks()]
        self.assertIn("diag", ids)
        self.assertNotIn("tmp", ids)
        s2.remove_task("diag")
        self.assertEqual(TaskScheduler(persistence_path=path).list_tasks(), [])


# ---------------------------------------------------------------------------
# Resilience section: retries, rate limit, failover
# ---------------------------------------------------------------------------
class TestResilience(unittest.TestCase):
    def test_retry_on_names_and_never_retry(self):
        from octopussy.resilience.backoff import ExponentialBackoffRetry
        calls = []

        def flaky():
            calls.append(1)
            if len(calls) < 3:
                raise ConnectionError("down")
            return "ok"
        r = ExponentialBackoffRetry(max_retries=3, base_delay=0.001, jitter=False, retry_on_names=["ConnectionError"])
        self.assertEqual(r.execute(flaky), "ok")
        self.assertEqual(len(calls), 3)
        with self.assertRaises(ValueError):
            r.execute(lambda: (_ for _ in ()).throw(ValueError("no retry")))
        r2 = ExponentialBackoffRetry(max_retries=3, base_delay=0.001, never_retry=(KeyError,))
        n = []
        with self.assertRaises(KeyError):
            r2.execute(lambda: n.append(1) or {}["x"])
        self.assertEqual(len(n), 1)

    def test_sliding_window_rate_limiter(self):
        from octopussy.resilience.rate_limiter import SlidingWindowRateLimiter, RateLimitExceededError
        rl = SlidingWindowRateLimiter(max_requests=2, window_seconds=0.3)
        self.assertTrue(rl.acquire())
        self.assertTrue(rl.acquire())
        with self.assertRaises(RateLimitExceededError):
            rl.acquire(block=False)
        start = time.time()
        self.assertTrue(rl.acquire(timeout=2))
        self.assertGreater(time.time() - start, 0.1)
        self.assertTrue(SlidingWindowRateLimiter(max_requests=0).acquire())

    def test_failover_chain_with_resilience(self):
        from octopussy.llm.factory import wrap_with_resilience
        from octopussy.llm.base import Message
        cfg = OctopussyConfig()
        cfg.resilience.max_retries = 1
        cfg.resilience.base_delay = 0.001
        cfg.resilience.max_requests = 5
        chain = wrap_with_resilience([FailingLLM(), ScriptedLLM(["from fallback"])], cfg)
        self.assertEqual(chain.generate([Message(role="user", content="x")]).content, "from fallback")
        self.assertIsNotNone(chain.retry)
        self.assertIsNotNone(chain.rate_limiter)


# ---------------------------------------------------------------------------
# CLI: users, budget, serve
# ---------------------------------------------------------------------------
class TestCliCommands(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.dict(os.environ, {"OCTOPUSSY_DATA_DIR": self.tmp, "OCTOPUSSY_USER": "cli:test"})
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(set_config, get_config())

    def _run(self, argv):
        from octopussy.cli import main
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            code = main(argv)
        return code, out.getvalue()

    def test_users_and_budget(self):
        code, out = self._run(["users", "add", "zoe", "--role", "user"])
        self.assertEqual(code, 0, out)
        self.assertIn("API key (shown once)", out)
        code, out = self._run(["users", "list"])
        self.assertIn("zoe [user] active", out)
        self.assertEqual(self._run(["users", "deactivate", "zoe"])[0], 0)
        self.assertIn("zoe [user] inactive", self._run(["users", "list"])[1])
        self.assertEqual(self._run(["users", "rotate", "nobody"])[0], 1)
        code, out = self._run(["budget"])
        self.assertIn("cli:test", out)

    def test_ui_default_host_is_local(self):
        from octopussy import cli
        import argparse
        captured = {}
        with mock.patch("octopussy.ui.server.run_server", side_effect=lambda host, port: captured.update(host=host)):
            self._run(["ui", "--no-services"])
        self.assertEqual(captured["host"], "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
