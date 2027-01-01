import unittest
import os
import sys
import tempfile
import shutil
import json
import io
from unittest.mock import MagicMock, patch

from octopussy.help.manual import HelpSystem
from octopussy.security.token_budget import TokenBudgetManager
from octopussy.multimodal.speech import SpeechEngine, SpeechUnavailableError
from octopussy.channels.email_adapter import EmailAdapter
from octopussy.channels.gateway import ChannelError
from octopussy.channels.telegram_adapter import TelegramAdapter
from octopussy.doctor.self_diagnosis import SelfDiagnosisEngine
from octopussy.llm.failover import FailoverLLMProvider
from octopussy.llm.base import BaseLLMProvider, Message, LLMResponse
from octopussy.llm.tool import llm_generate, set_active_llm_provider
from octopussy.tools.builtin import (
    create_default_registry, web_search, web_fetch, create_agent,
    csv_query, git_status, env_var
)
from octopussy.extensions.manager import ExtensionManager
from octopussy.tools.base import tool
from octopussy.channels.gateway import BaseChannelAdapter, ChannelGateway

class TestCoverageBoost(unittest.TestCase):
    def test_help_system_full(self):
        topic = HelpSystem.get_topic("architecture")
        self.assertIn("Architecture", topic)
        unknown = HelpSystem.get_topic("unknown_topic")
        self.assertIn("Topic not found", unknown)
        overview = HelpSystem.get_overview()
        self.assertIn("Octopussy Platform Manual", overview)

    def test_token_budget_full(self):
        manager = TokenBudgetManager(global_budget_tokens=500, user_budget_tokens=200)
        self.assertTrue(manager.consume("alice", "gpt-4", 100))
        self.assertEqual(manager.get_user_usage("alice"), 100)
        self.assertEqual(manager.get_global_usage(), 100)
        self.assertEqual(manager.get_model_usage("gpt-4"), 100)
        self.assertFalse(manager.consume("alice", "gpt-4", 150))
        manager.reset_user("alice")
        self.assertEqual(manager.get_user_usage("alice"), 0)
        self.assertTrue(manager.consume("bob", "gpt-4", 150))
        self.assertFalse(manager.consume("bob", "gpt-4", 300))

    def test_speech_engine(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out_wav = os.path.join(tmpdir, "test.wav")
            engine = SpeechEngine(stt_command="")
            engine.stt_command = None
            import shutil
            if not any(shutil.which(b) for b in ("espeak-ng", "espeak", "pico2wave")):
                # No engine installed: a clear error, never a fake audio file.
                with self.assertRaises(SpeechUnavailableError):
                    engine.synthesize("Hello world", out_wav)
                self.assertFalse(os.path.exists(out_wav))
            else:
                res = engine.synthesize("Hello world", out_wav)
                self.assertGreater(os.path.getsize(res), 0)

    def test_email_adapter(self):
        adapter = EmailAdapter(smtp_host="localhost", smtp_port=25, user="test@example.com", password="pwd")
        # No IMAP host configured: an error instead of a silent empty inbox.
        with self.assertRaises(ChannelError):
            adapter.receive()

    def test_doctor_self_diagnosis_actions(self):
        report = SelfDiagnosisEngine.diagnose_and_repair(auto_repair=True)
        self.assertIn("overall_status", report)
        self.assertIn("checks", report)
        self.assertIn("repairs", report)

    def test_failover_llm_provider_all_fail(self):
        class BrokenLLM(BaseLLMProvider):
            def __init__(self, name): self.name = name
            def get_model_name(self): return self.name
            def generate(self, messages, **kwargs):
                raise RuntimeError("Service down")

        prov1 = BrokenLLM("p1")
        prov2 = BrokenLLM("p2")
        failover = FailoverLLMProvider([prov1, prov2])
        self.assertEqual(failover.get_model_name(), "p1")
        with self.assertRaises(RuntimeError):
            failover.generate([Message(role="user", content="ping")])

    def test_expanded_builtin_tools(self):
        # 1. web_search
        from unittest import mock
        html = ('<a class="result__a" href="https://duckduckgo.com/l/?uddg=https%3A%2F%2Fdocs.python.org%2F3.12%2F">'
                'Python <b>3.12</b> notes</a><a class="result__snippet" href="x">What is new</a>')
        class _Resp(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False
        with mock.patch("octopussy.tools.builtin.urllib.request.urlopen", return_value=_Resp(html.encode())):
            res_search = web_search("Python 3.12 release notes")
        self.assertIn("https://docs.python.org/3.12/", res_search)
        self.assertIn("Python 3.12 notes", res_search)
        with mock.patch("octopussy.tools.builtin.urllib.request.urlopen", side_effect=OSError("offline")):
            with self.assertRaises(RuntimeError):
                web_search("anything")

        # 2. web_fetch error and parsing
        res_fetch = web_fetch("https://invalid-non-existent-site-xyz-123.com")
        self.assertIn("Error", res_fetch)

        # 3. create_agent (into a temporary data folder, not the repository's data/agents)
        agents_tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, agents_tmp, True)
        with mock.patch.dict(os.environ, {"OCTOPUSSY_DATA_DIR": agents_tmp}):
            res_agent = create_agent(
                name="DataAnalyst",
                role="Data Specialist",
                description="Analyzes tabular datasets and produces charts",
                skills=["calculator", "csv_query"]
            )
        self.assertIn("DataAnalyst", res_agent)

        # 4. csv_query
        with tempfile.NamedTemporaryFile("w", delete=False, suffix=".csv") as tmp:
            tmp.write("name,role,dept\nAlice,Lead,Engineering\nBob,Dev,Sales\n")
            tmp_csv = tmp.name

        try:
            csv_res = csv_query(tmp_csv, filter_col="dept", filter_val="Engineering")
            parsed = json.loads(csv_res)
            self.assertEqual(parsed["matches_count"], 1)
            self.assertEqual(parsed["sample_rows"][0]["name"], "Alice")
        finally:
            if os.path.exists(tmp_csv):
                os.remove(tmp_csv)

        # 5. git_status
        git_res = git_status(".")
        self.assertIsInstance(git_res, str)

        # 6. env_var
        with mock.patch.dict(os.environ, {"OCTO_TEST_VAR": "test_value_123",
                                          "OCTO_SECRET_KEY": "super_secret_secret"}):
            self.assertIn("test_value_123", env_var("OCTO_TEST_VAR"))
            self.assertIn("REDACTED", env_var("OCTO_SECRET_KEY"))

        # 7. llm_generate tool without and with provider
        set_active_llm_provider(None)
        unconfigured = llm_generate("test prompt")
        self.assertIn("not configured", unconfigured)

        class EchoLLM(BaseLLMProvider):
            def get_model_name(self): return "echo"
            def generate(self, messages, **kwargs):
                return LLMResponse(content=f"LLM_ANSWER: {messages[-1].content}", model="echo", provider="mock", total_tokens=5)

        set_active_llm_provider(EchoLLM())
        configured = llm_generate("What is 2+2?", system_prompt="Be concise")
        self.assertIn("LLM_ANSWER: What is 2+2?", configured)

    def test_extension_manager(self):
        with tempfile.TemporaryDirectory() as plugin_dir:
            # Write a plugin file
            plugin_code = """
from octopussy.tools.base import tool
from octopussy.channels.gateway import BaseChannelAdapter

@tool(name="custom_echo", description="Echos text with a prefix")
def custom_echo(text: str) -> str:
    return f"ECHO:{text}"

class CustomChannel(BaseChannelAdapter):
    def send(self, recipient: str, text: str) -> bool:
        return True
    def receive(self):
        return None

octopussy_tools = [custom_echo]
octopussy_channels = {"custom_chan": CustomChannel()}
"""
            plugin_file = os.path.join(plugin_dir, "my_custom_plugin.py")
            with open(plugin_file, "w") as f:
                f.write(plugin_code)

            manager = ExtensionManager(plugins_dir=plugin_dir)
            stats = manager.discover_and_load_plugins()
            self.assertEqual(stats["tools"], 1)
            self.assertEqual(stats["channels"], 1)
            self.assertIn("custom_echo", manager.custom_tools)
            self.assertIn("custom_chan", manager.custom_channel_adapters)

            # Inject into ToolRegistry and ChannelGateway
            registry = create_default_registry()
            manager.apply_to_tool_registry(registry)
            self.assertIn("custom_echo", registry.list_tools())
            self.assertEqual(registry.invoke("custom_echo", text="world"), "ECHO:world")

            gateway = ChannelGateway()
            manager.apply_to_channel_gateway(gateway)
            self.assertTrue(gateway.send_message("custom_chan", "alice", "hi"))

if __name__ == "__main__":
    unittest.main()
