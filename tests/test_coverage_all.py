import unittest
import os
import io
import sys
import json
import tempfile
import socket
import threading
from http.server import HTTPServer
from unittest.mock import MagicMock, patch

from octopussy.config.settings import AppConfig, LLMConfig, SecurityConfig
from octopussy.ui.server import OctopussyHandler, run_server, HTML_CONTENT
from octopussy.channels.email_adapter import EmailAdapter
from octopussy.channels.telegram import TelegramAdapter
from octopussy.llm.base import BaseLLMProvider, Message, LLMResponse
from octopussy.llm.ollama import OllamaProvider
from octopussy.llm.openrouter import OpenRouterProvider
from octopussy.i18n.locales import I18nManager
from octopussy.workflows.base import BaseWorkflow
from octopussy.mcp.client import MCPClient

class TestAdditionalCoverage(unittest.TestCase):
    def test_settings_module(self):
        cfg = AppConfig.load()
        self.assertEqual(cfg.name, "Octopussy")
        self.assertEqual(cfg.env, "production")
        self.assertIsNotNone(cfg.llm)
        self.assertIsNotNone(cfg.security)

        # Test loading from yaml
        with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as f:
            f.write("""
name: CustomOcto
env: test
log_level: DEBUG
llm:
  provider: ollama
  model: llama3
security:
  token_budget_default: 50000
""")
            yaml_path = f.name
        try:
            custom_cfg = AppConfig.load(yaml_path)
            self.assertEqual(custom_cfg.name, "CustomOcto")
            self.assertEqual(custom_cfg.env, "test")
            self.assertEqual(custom_cfg.llm.provider, "ollama")
            self.assertEqual(custom_cfg.security.token_budget_default, 50000)
        finally:
            if os.path.exists(yaml_path):
                os.remove(yaml_path)

    def test_ui_handler_endpoints(self):
        server = HTTPServer(("127.0.0.1", 0), OctopussyHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()

        try:
            import urllib.request
            # Test /
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as resp:
                self.assertEqual(resp.status, 200)
                body = resp.read().decode("utf-8")
                self.assertIn("Octopussy Agentic AI Platform", body)

            # Test /health
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health") as resp:
                self.assertEqual(resp.status, 200)
                data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(data.get("status"), "healthy")

            # Test 404
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/not_found")
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 404)

            # Test POST /api/execute
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/execute",
                data=json.dumps({"task": "calc 100 / 4"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            with urllib.request.urlopen(req) as resp:
                self.assertEqual(resp.status, 200)
                data = json.loads(resp.read().decode("utf-8"))
                self.assertIn("Calculated Result: 25.0", data.get("output", ""))

            # Test POST /api/diagnose
            req2 = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/diagnose",
                data=b"{}",
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            with urllib.request.urlopen(req2) as resp:
                self.assertEqual(resp.status, 200)
                diag = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(diag.get("overall_status"), "HEALTHY")
        finally:
            server.shutdown()
            server.server_close()

    def test_email_adapter(self):
        email_adapter = EmailAdapter(
            smtp_host="localhost",
            smtp_port=1025,
            imap_host="localhost",
            username="test@example.com",
            password="password"
        )
        # Mock smtplib
        with patch("smtplib.SMTP") as mock_smtp:
            instance = mock_smtp.return_value.__enter__.return_value
            res = email_adapter.send(recipient="user@domain.com", text="Hello email")
            self.assertTrue(res)
            self.assertTrue(instance.send_message.called)

        # Mock imaplib for receive
        with patch("imaplib.IMAP4_SSL") as mock_imap:
            mail_inst = mock_imap.return_value
            mail_inst.search.return_value = ("OK", [b"1"])
            mail_inst.fetch.return_value = ("OK", [(b"1 (RFC822 {10}", b"From: sender@example.com\nSubject: Test\n\nEmail body text")])
            msg = email_adapter.receive()
            self.assertIsNotNone(msg)
            self.assertEqual(msg["sender"], "sender@example.com")

    def test_telegram_adapter(self):
        tg = TelegramAdapter(bot_token="fake_bot_token")

        with patch("urllib.request.urlopen") as mock_url:
            mock_resp = MagicMock()
            mock_resp.read.return_value = json.dumps({"ok": True, "result": {"message_id": 100}}).encode("utf-8")
            mock_url.return_value.__enter__.return_value = mock_resp
            
            res = tg.send(recipient="12345", text="Hello Telegram")
            self.assertTrue(res)

        with patch("urllib.request.urlopen") as mock_url:
            mock_resp = MagicMock()
            mock_resp.read.return_value = json.dumps({
                "ok": True,
                "result": [{
                    "update_id": 1,
                    "message": {
                        "message_id": 42,
                        "chat": {"id": 12345},
                        "text": "Status report",
                        "from": {"first_name": "Bob"}
                    }
                }]
            }).encode("utf-8")
            mock_url.return_value.__enter__.return_value = mock_resp
            msg = tg.receive()
            self.assertIsNotNone(msg)
            self.assertEqual(msg["sender"], "12345")
            self.assertEqual(msg["text"], "Status report")

    def test_llm_providers_coverage(self):
        openrouter = OpenRouterProvider(api_key="mock_key", model="claude-3-5-sonnet")
        self.assertEqual(openrouter.get_model_name(), "openrouter/claude-3-5-sonnet")

        with patch("octopussy.llm.openrouter.requests.post") as mock_post:
            mock_resp = MagicMock()
            mock_resp.json.return_value = {
                "choices": [{"message": {"content": "OpenRouter generated reply"}}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 25}
            }
            mock_resp.raise_for_status = MagicMock()
            mock_post.return_value = mock_resp

            resp = openrouter.generate([Message(role="user", content="Test prompt")])
            self.assertEqual(resp.content, "OpenRouter generated reply")
            self.assertEqual(resp.total_tokens, 45)
            self.assertEqual(resp.provider, "openrouter")

        ollama = OllamaProvider(base_url="http://localhost:11434", model="llama3")
        self.assertEqual(ollama.get_model_name(), "ollama/llama3")

        with patch("octopussy.llm.ollama.requests.post") as mock_post:
            mock_resp = MagicMock()
            mock_resp.json.return_value = {
                "message": {"content": "Ollama generated reply"},
                "prompt_eval_count": 10,
                "eval_count": 20
            }
            mock_resp.raise_for_status = MagicMock()
            mock_post.return_value = mock_resp

            resp = ollama.generate([Message(role="user", content="Hello Ollama")])
            self.assertEqual(resp.content, "Ollama generated reply")
            self.assertEqual(resp.provider, "ollama")

    def test_i18n_locales_coverage(self):
        i18n = I18nManager(default_lang="en")
        self.assertIn("Welcome", i18n.t("welcome"))
        i18n.set_language("de")
        self.assertIn("Willkommen", i18n.t("welcome"))
        self.assertEqual(i18n.t("non_existing_key"), "non_existing_key")

    def test_mcp_client_coverage(self):
        client = MCPClient(endpoint_url="http://localhost:8000/mcp", auth_token="token123")
        with patch("urllib.request.urlopen") as mock_url:
            mock_resp = MagicMock()
            mock_resp.read.return_value = json.dumps({
                "jsonrpc": "2.0",
                "result": {"tools": [{"name": "calculator", "description": "calc"}]}
            }).encode("utf-8")
            mock_url.return_value.__enter__.return_value = mock_resp
            tools = client.list_tools()
            self.assertEqual(len(tools), 1)

            mock_resp2 = MagicMock()
            mock_resp2.read.return_value = json.dumps({
                "jsonrpc": "2.0",
                "result": {"content": [{"type": "text", "text": "42"}]}
            }).encode("utf-8")
            mock_url.return_value.__enter__.return_value = mock_resp2
            content = client.call_tool("calculator", {"expression": "6 * 7"})
            self.assertEqual(content, "42")

    def test_base_workflow(self):
        class DummyWorkflow(BaseWorkflow):
            def execute(self, task: str) -> str:
                return f"executed: {task}"

        dw = DummyWorkflow(name="dummy")
        self.assertEqual(dw.name, "dummy")
        self.assertEqual(dw.execute("foo"), "executed: foo")

if __name__ == "__main__":
    unittest.main()
