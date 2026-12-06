import unittest
import os
import io
import sys
import time
import json
import tempfile
from unittest.mock import MagicMock, patch

from octopussy.security.auth import AuthManager, User
from octopussy.efficiency.event_bus import EventBus
from octopussy.efficiency.cache import TieredCache
from octopussy.scheduler.engine import TaskScheduler
from octopussy.channels.gateway import ChannelGateway, BaseChannelAdapter
from octopussy.workflows.pipeline import PipelineWorkflow
from octopussy.agents.base import BaseAgent
from octopussy.agents.react import ReactAgent
from octopussy.agents.reflection import SelfReflectionEngine
from octopussy.help.manual import HelpSystem
from octopussy.doctor.self_diagnosis import SelfDiagnosisEngine
from octopussy.llm.failover import FailoverLLMProvider
from octopussy.llm.base import BaseLLMProvider, Message, LLMResponse
from octopussy.skills.registry import SkillsRegistry
from octopussy.tools.registry import ToolRegistry
from octopussy.tools.base import tool
from octopussy.mcp.client import MCPClient

# Ensure package root init files are exercised
import octopussy
import octopussy.workflows
import octopussy.skills
import octopussy.agents

class TestDeepCoverage(unittest.TestCase):
    def test_security_auth_direct(self):
        auth = AuthManager()
        admin = auth.authenticate("octo-admin-secret-key-1234")
        self.assertIsNotNone(admin)
        self.assertEqual(admin.username, "admin")
        self.assertTrue(auth.check_permission(admin, "admin"))
        self.assertTrue(auth.check_permission(admin, "user"))

        user = auth.register("charlie", role="user")
        self.assertEqual(user.username, "charlie")
        self.assertFalse(auth.check_permission(user, "admin"))

        self.assertFalse(auth.check_permission(None, "user"))
        user.active = False
        self.assertFalse(auth.check_permission(user, "user"))

        with self.assertRaises(ValueError):
            auth.register("charlie")

    def test_efficiency_event_bus_and_cache(self):
        bus = EventBus()
        events_received = []

        def handler(event):
            events_received.append(event)

        bus.subscribe("task.completed", handler)
        bus.publish("task.completed", {"task_id": "T1", "status": "ok"})
        self.assertEqual(len(events_received), 1)

        bus.unsubscribe("task.completed", handler)
        bus.publish("task.completed", {"task_id": "T2"})
        self.assertEqual(len(events_received), 1)

        # TieredCache eviction and TTL
        cache = TieredCache(max_size=2, default_ttl_sec=10.0)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)  # evicts 'a'
        self.assertEqual(cache.get("c"), 3)
        self.assertEqual(cache.get("b"), 2)
        self.assertIsNone(cache.get("a"))
        cache.invalidate("b")
        self.assertIsNone(cache.get("b"))
        cache.clear()
        self.assertIsNone(cache.get("c"))

    def test_scheduler_comprehensive(self):
        sched = TaskScheduler()
        runs = []

        sched.schedule_once("once_1", lambda: runs.append("once"), delay_seconds=0.01)
        sched.schedule_interval("int_1", lambda: runs.append("interval"), interval_seconds=0.01)
        sched.schedule_on_event("evt_1", lambda msg: runs.append(f"event_{msg}"), event_name="on_ping")

        sched.trigger_event("on_ping", "hello")
        self.assertIn("event_hello", runs)

        time.sleep(0.02)
        sched.tick()
        self.assertIn("once", runs)
        self.assertIn("interval", runs)

    def test_channel_gateway_routing(self):
        gateway = ChannelGateway()
        delivered = []

        class TestAdapter(BaseChannelAdapter):
            def send(self, recipient: str, text: str) -> bool:
                delivered.append((recipient, text))
                return True
            def receive(self):
                return {"sender": "user99", "text": "ping"}

        adapter = TestAdapter()
        gateway.register_adapter("sms", adapter)
        res = gateway.send_message("sms", "+123456789", "Hello SMS")
        self.assertTrue(res)
        self.assertEqual(delivered[0], ("+123456789", "Hello SMS"))

        # Poll and process
        reply = gateway.poll_and_process("sms", lambda t: f"echo:{t}")
        self.assertEqual(reply, "echo:ping")

        with self.assertRaises(KeyError):
            gateway.send_message("unknown_ch", "rec", "txt")

    def test_pipeline_workflow_limits(self):
        class EchoAgent(BaseAgent):
            def run(self, task: str) -> str:
                return f"{self.name}:{task}"

        agents = [EchoAgent(f"A{i}") for i in range(3)]
        pipe = PipelineWorkflow("pipe", agents, subagent_limit=5)
        res = pipe.execute("start")
        self.assertIn("A2:A1:A0:start", res)

        too_many = [EchoAgent(f"B{i}") for i in range(10)]
        with self.assertRaises(ValueError):
            PipelineWorkflow("overflow", too_many, subagent_limit=4)

    def test_react_and_reflection_variations(self):
        class MockLLM(BaseLLMProvider):
            def __init__(self, responses):
                self.responses = list(responses)
            def get_model_name(self): return "mock_llm"
            def generate(self, messages, **kwargs):
                content = self.responses.pop(0) if self.responses else "Final Answer: 42"
                return LLMResponse(content=content, model="mock_llm", provider="mock", total_tokens=10)

        responses = [
            "Thought: Need calculation\nAction: calculator(expression='20 + 22')",
            "Thought: Result computed\nFinal Answer: 42"
        ]
        reg = ToolRegistry()
        @tool(name="calculator", description="calc")
        def calc(expression: str) -> str:
            return str(eval(expression))
        reg.register(calc)

        react = ReactAgent("ReActBot", MockLLM(responses), reg)
        ans = react.run("Compute 20 + 22")
        self.assertEqual(ans, "42")

        reflect_resp = [
            "SKILL_NAME: auto_calc\nDESCRIPTION: Automated arithmetic solver\nINSTRUCTIONS: Step 1 pass expression"
        ]
        temp_dir = tempfile.mkdtemp()
        s_reg = SkillsRegistry(temp_dir)
        refl = SelfReflectionEngine(MockLLM(reflect_resp), s_reg)
        skill = refl.reflect_and_learn("Task 1", "Trajectory 1", "42")
        self.assertIsNotNone(skill)
        self.assertEqual(skill.name, "auto_calc")

    def test_mcp_client_stdio_mock(self):
        client = MCPClient(command=["mock_proc"])
        mock_proc = MagicMock()
        mock_proc.stdin = MagicMock()
        mock_proc.stdout = MagicMock()
        mock_proc.stdout.readline.return_value = json.dumps({
            "jsonrpc": "2.0",
            "result": {"tools": [{"name": "stdio_tool", "description": "Stdio Tool", "inputSchema": {}}]},
            "id": 1
        })
        client._proc = mock_proc

        tools = client.list_tools()
        self.assertEqual(len(tools), 1)
        self.assertEqual(tools[0]["name"], "stdio_tool")

        reg = ToolRegistry()
        names = client.register_remote_tools(reg)
        self.assertIn("stdio_tool", names)

        client.close()
        self.assertIsNone(client._proc)

if __name__ == "__main__":
    unittest.main()
