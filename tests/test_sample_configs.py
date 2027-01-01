"""The shipped sample configurations must load and use only keys that Octopussy reads."""
import glob
import json
import os
import sys
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading

from octopussy.config import OctopussyConfig, check_config_data, check_config_file
from octopussy.llm.base import Message
from octopussy.llm.ollama import OllamaProvider
from octopussy.llm.universal import OpenAICompatibleProvider
from octopussy.mcp.client import client_from_config

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = sorted(
    glob.glob(os.path.join(ROOT, "octopussy*.json"))
    + glob.glob(os.path.join(ROOT, "examples", "llm_configs", "*.json"))
    + [os.path.join(ROOT, "config.yaml")]
)


class SampleConfigTest(unittest.TestCase):
    def test_all_samples_load_without_problems(self):
        self.assertEqual(len(SAMPLES), 18)
        for path in SAMPLES:
            with self.subTest(os.path.basename(path)):
                OctopussyConfig.load(path)
                self.assertEqual(check_config_file(path), [])

    def test_check_reports_unknown_keys_and_literal_secrets(self):
        problems = "\n".join(check_config_data({"llm": {"api_key": "literal-value-123456"}, "jev": {"mode": "x"},
                                                 "typo": 1}))
        for expected in ("llm.api_key", "jev.mode", "typo"):
            self.assertIn(expected, problems)

    def test_sample_mcp_server_starts_from_another_folder(self):
        cfg = OctopussyConfig.load(os.path.join(ROOT, "octopussy.json"))
        old = os.getcwd()
        os.chdir(os.path.expanduser("~"))
        try:
            client = client_from_config(cfg.mcp.servers[0])
            try:
                client.discover()
                self.assertTrue(client.list_tools())
            finally:
                client.close()
        finally:
            os.chdir(old)


class CurrentModelIdsTest(unittest.TestCase):
    RETIRED = ("gpt-4o", "gpt-35-turbo", "claude-3", "llama-3.3-70b", "gemini-1.5", "gemini-2.0", "mixtral-8x7b")

    def test_no_retired_model_ids_in_code_defaults_or_samples(self):
        files = [os.path.join(ROOT, "octopussy", p) for p in
                 ("config.py", "config/settings.py", "llm/configurator.py", "llm/openrouter.py",
                  "llm/universal.py", "ui/server.py", "ui/static/app.js")] + SAMPLES
        for path in files:
            text = open(path, encoding="utf-8").read()
            for old in self.RETIRED:
                self.assertNotIn(old, text, f"{old} in {path}")

    def test_missing_model_uses_the_providers_default(self):
        import tempfile
        from octopussy.llm.configurator import SUPPORTED_PROVIDERS
        for provider in ("openai", "anthropic", "ollama", "openrouter"):
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
                json.dump({"llm": {"provider": provider}}, f)
            try:
                self.assertEqual(OctopussyConfig.load(f.name).llm.model,
                                 SUPPORTED_PROVIDERS[provider].default_model)
            finally:
                os.unlink(f.name)


class OllamaOptionsTest(unittest.TestCase):
    def test_context_window_and_max_tokens_are_sent(self):
        options = OllamaProvider(model="m")._options(temperature=0.1, max_tokens=9)
        self.assertEqual((options["temperature"], options["num_predict"]), (0.1, 9))
        self.assertGreaterEqual(options["num_ctx"], 8192)


class _StrictTokenServer(BaseHTTPRequestHandler):
    """Test server behaving like OpenAI reasoning models: rejects max_tokens with HTTP 400."""
    seen = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).seen.append(body)
        if "max_tokens" in body:
            status, data = 400, {"error": {"message": "Unsupported parameter: 'max_tokens' is not supported with "
                                                      "this model. Use 'max_completion_tokens' instead.",
                                           "param": "max_tokens", "code": "unsupported_parameter"}}
        else:
            status, data = 200, {"choices": [{"message": {"content": "ok"}}]}
        raw = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass


class MaxCompletionTokensTest(unittest.TestCase):
    def test_retries_with_max_completion_tokens(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _StrictTokenServer)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            provider = OpenAICompatibleProvider(provider_name="openai", base_url=f"http://127.0.0.1:{server.server_port}/v1",
                                                model="m", api_key="k")
            answer = provider.generate([Message(role="user", content="hi")], max_tokens=7)
        finally:
            server.shutdown()
            server.server_close()
        self.assertIn("ok", str(answer))
        self.assertEqual(_StrictTokenServer.seen[-1].get("max_completion_tokens"), 7)


if __name__ == "__main__":
    unittest.main()
