import unittest
import os
import json
import tempfile
from octopussy.llm.configurator import LLMConfigurator, SUPPORTED_PROVIDERS
from octopussy.llm.factory import create_llm_provider, check_provider_status
from octopussy.config import OctopussyConfig

class TestLLMConfigurator(unittest.TestCase):
    def test_all_13_providers_registered(self):
        providers = LLMConfigurator.list_providers()
        self.assertEqual(len(providers), 13)
        p_ids = [p["id"] for p in providers]
        expected = [
            "openrouter", "ollama", "lmstudio", "llamacpp", "mlx",
            "openai", "anthropic", "generic_anthropic", "generic_openai",
            "groq", "gemini", "azure", "aws"
        ]
        for exp in expected:
            self.assertIn(exp, p_ids)

    def test_build_config_defaults(self):
        cfg = LLMConfigurator.build_config("openai", fallback_provider="ollama")
        self.assertEqual(cfg["llm"]["provider"], "openai")
        self.assertEqual(cfg["llm"]["model"], "gpt-6-luna")
        self.assertEqual(cfg["llm"]["fallback_provider"], "ollama")
        self.assertEqual(cfg["llm"]["fallback_model"], "llama3.1:8b")
        self.assertTrue(cfg["jev"]["enabled"])

    def test_build_config_generic_providers(self):
        cfg_ant = LLMConfigurator.build_config(
            "generic_anthropic",
            primary_base_url="https://custom.corp/anthropic/v1",
            primary_api_key="secret-key"
        )
        self.assertEqual(cfg_ant["llm"]["provider"], "generic_anthropic")
        self.assertEqual(cfg_ant["llm"]["base_url"], "https://custom.corp/anthropic/v1")
        self.assertEqual(cfg_ant["llm"]["api_key"], "secret-key")

        cfg_oai = LLMConfigurator.build_config(
            "generic_openai",
            primary_base_url="http://vllm-node:8000/v1"
        )
        self.assertEqual(cfg_oai["llm"]["provider"], "generic_openai")
        self.assertEqual(cfg_oai["llm"]["base_url"], "http://vllm-node:8000/v1")

    def test_save_and_load_config(self):
        cfg_data = LLMConfigurator.build_config("groq", fallback_provider="lmstudio")
        with tempfile.NamedTemporaryFile("w+", delete=False, suffix=".json") as tf:
            path = tf.name
        try:
            LLMConfigurator.save_config(cfg_data, path)
            loaded = OctopussyConfig.load(path)
            self.assertEqual(loaded.llm.provider, "groq")
            self.assertEqual(loaded.llm.fallback_provider, "lmstudio")
        finally:
            if os.path.exists(path):
                os.remove(path)

    def test_factory_instantiation_with_custom_provider(self):
        cfg = OctopussyConfig.load()
        cfg.llm.provider = "generic_openai"
        cfg.llm.model = "custom-test-model"
        cfg.llm.base_url = "http://localhost:9999/v1"
        provider = create_llm_provider(cfg)
        self.assertIsNotNone(provider)
        status = check_provider_status(cfg)
        self.assertIn("status_label", status)

if __name__ == "__main__":
    unittest.main()
