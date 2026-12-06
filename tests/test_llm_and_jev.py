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

    def test_jev_system1_decision(self):
        client = JevDecisionClient()
        # Fast classification
        res = client.choose(
            prompt="Need to analyze system health and memory usage",
            candidates=["diagnostics_tool", "web_search", "music_player"]
        )
        self.assertEqual(res.choice, "diagnostics_tool")
        self.assertGreater(res.confidence, 0.5)
        self.assertLess(res.latency_ms, 500.0)

        # Fast criteria scoring
        score_res = client.score("Python asyncio concurrency", "asyncio Python")
        self.assertGreaterEqual(score_res.score, 0.8)
