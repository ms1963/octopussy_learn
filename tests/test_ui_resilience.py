import unittest
import urllib.request
import json
import threading
import time
from octopussy.config import OctopussyConfig, LLMConfig
from octopussy.memory.session import Session, SessionManager
from octopussy.llm.factory import check_provider_status
from octopussy.ui.server import run_server

class TestUIResilience(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        cls._state.stop()

    @classmethod
    def setUpClass(cls):
        from tests.support.isolation import IsolatedState
        cls._state = IsolatedState(require_login=False)
        cls._state.start()
        cls.port = 9188
        cls.server_thread = threading.Thread(target=run_server, kwargs={"host": "127.0.0.1", "port": cls.port}, daemon=True)
        cls.server_thread.start()
        time.sleep(0.5)

    def test_concurrent_requests(self):
        results = []
        def req(url):
            try:
                with urllib.request.urlopen(url, timeout=3) as r:
                    results.append(r.status)
            except Exception as e:
                results.append(str(e))

        threads = [
            threading.Thread(target=req, args=(f"http://127.0.0.1:{self.port}/api/status",)),
            threading.Thread(target=req, args=(f"http://127.0.0.1:{self.port}/api/users",)),
            threading.Thread(target=req, args=(f"http://127.0.0.1:{self.port}/api/sessions?user_id=default_user",)),
            threading.Thread(target=req, args=(f"http://127.0.0.1:{self.port}/health",)),
            threading.Thread(target=req, args=(f"http://127.0.0.1:{self.port}/",))
        ]
        for t in threads: t.start()
        for t in threads: t.join()

        self.assertEqual(len(results), 5)
        self.assertTrue(all(r == 200 for r in results), f"Expected all 200, got: {results}")

    def test_custom_session_llm(self):
        sess = Session("test_sess", "alice", "Test Title", llm_config={
            "provider": "openrouter",
            "model": "openai/gpt-4o-mini",
            "api_key": "dummy_key"
        })
        provider = sess.get_llm_provider()
        self.assertIsNotNone(provider)
        self.assertIn("gpt-4o-mini", provider.get_model_name())

    def test_check_provider_status_fast(self):
        t0 = time.time()
        st = check_provider_status()
        dt = time.time() - t0
        self.assertLess(dt, 2.0, "check_provider_status took too long")
        self.assertIn("provider", st)

    def _post_execute(self, payload):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/execute",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        return urllib.request.urlopen(req, timeout=10)

    def test_karpathy_wiki_execution(self):
        # The agent really calls the wiki_search tool; only the LLM is a test double.
        from unittest import mock
        from tests.support.mock_llm import ScriptedLLM
        llm = ScriptedLLM(['Thought: search the wiki\nAction: {"tool": "wiki_search", "arguments": {"query": "index"}}',
                           "Thought: done\nFinal Answer: wiki searched"])
        with mock.patch("octopussy.memory.session.Session.get_llm_provider", return_value=llm):
            with self._post_execute({"task": "wiki search index", "session_id": "ui_res_wiki"}) as r:
                self.assertEqual(r.status, 200)
                data = json.loads(r.read().decode("utf-8"))
        self.assertEqual(data["output"], "wiki searched")
        self.assertTrue(any(s["phase"] == "ACTING" and "wiki_search" in s["detail"] for s in data["steps"]),
                        data["steps"])
        self.assertIn("<tool_output", llm.calls[1][-1].content)

    def test_execute_without_llm_reports_error(self):
        import urllib.error
        from unittest import mock
        from octopussy.llm.factory import LLMNotConfiguredError
        with mock.patch("octopussy.memory.session.Session.get_llm_provider",
                        side_effect=LLMNotConfiguredError("no LLM provider configured")):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self._post_execute({"task": "hello", "session_id": "ui_res_nollm"})
        self.assertEqual(ctx.exception.code, 503)
        data = json.loads(ctx.exception.read().decode("utf-8"))
        self.assertIn("no LLM provider configured", data["error"])
        self.assertEqual(data["output"], "")

if __name__ == "__main__":
    unittest.main()
