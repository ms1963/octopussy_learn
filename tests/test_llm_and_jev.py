import unittest
from octopussy.llm.base import BaseLLMProvider, Message, LLMResponse
from octopussy.llm.failover import FailoverLLMProvider
from octopussy.jev.client import JevDecisionClient

class MockProvider(BaseLLMProvider):
    def __init__(self, name: str, should_fail: bool = False, reply: str = "ok"):
        self.name = name
        self.should_fail = should_fail
        self.reply = reply

    def get_model_name(self) -> str:
        return self.name

    def generate(self, messages, **kwargs) -> LLMResponse:
        if self.should_fail:
            raise ConnectionError(f"Provider {self.name} failed")
        return LLMResponse(content=self.reply, model=self.name, provider="mock", total_tokens=10)

class TestLLMAndJev(unittest.TestCase):
    def test_failover_provider(self):
        primary = MockProvider("primary", should_fail=True)
        backup = MockProvider("backup", should_fail=False, reply="backup response")
        failover = FailoverLLMProvider(primary=primary, fallbacks=[backup])

        resp = failover.generate([Message(role="user", content="hello")])
        self.assertEqual(resp.content, "backup response")
        self.assertEqual(resp.model, "backup")

    def _decisions_server(self, answers, status=200):
        """Local HTTP server that answers like the OpenRouter Decisions API (test double)."""
        import http.server, json, threading
        seen = {}

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                seen["path"] = self.path
                seen["auth"] = self.headers.get("Authorization")
                seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                out = json.dumps({"answers": answers} if status == 200 else {"error": {"code": status, "message": "bad key"}}).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            def log_message(self, *a):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}/api/v1", seen

    def test_jev_without_key_raises(self):
        import os
        from unittest import mock
        from octopussy.jev.client import JevUnavailableError
        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "", "OCTO_JEV_API_KEY": ""}):
            client = JevDecisionClient()
            with self.assertRaises(JevUnavailableError):
                client.choose("anything", ["a", "b"])

    def test_jev_choice_and_score_over_http(self):
        url, seen = self._decisions_server({
            "choice": {"type": "choice", "choice": "diagnostics_tool", "confidence": 0.93,
                       "probabilities": {"diagnostics_tool": 0.95, "web_search": 0.03, "music_player": 0.02}},
            "meets": {"type": "noul", "noul": 0.88, "confidence": 0.8}})
        client = JevDecisionClient(url, api_key="test-key")
        res = client.choose("Need to analyze system health", ["diagnostics_tool", "web_search", "music_player"])
        self.assertEqual(res.choice, "diagnostics_tool")
        self.assertAlmostEqual(res.confidence, 0.93)
        self.assertEqual(seen["path"], "/api/v1/decisions")
        self.assertEqual(seen["auth"], "Bearer test-key")
        self.assertEqual(seen["body"]["model"], "typesafe/jev-1.16")
        self.assertEqual(seen["body"]["questions"]["choice"]["type"], "choice")
        self.assertIn("diagnostics_tool", seen["body"]["questions"]["choice"]["criteria"])
        score = client.score("Python asyncio concurrency", "about asyncio")
        self.assertAlmostEqual(score.score, 0.88)

    def test_jev_refusal_and_http_error_fail_closed(self):
        from octopussy.jev.client import JevUnavailableError
        url, _ = self._decisions_server({"choice": {"type": "refusal"}})
        with self.assertRaises(JevUnavailableError):
            JevDecisionClient(url, api_key="k").choose("x", ["a", "b"])
        url2, _ = self._decisions_server({}, status=401)
        with self.assertRaises(JevUnavailableError) as ctx:
            JevDecisionClient(url2, api_key="k").choose("x", ["a", "b"])
        self.assertIn("401", str(ctx.exception))
