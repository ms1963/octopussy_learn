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
    def setUpClass(cls):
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

    def test_karpathy_wiki_execution(self):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/execute",
            data=json.dumps({"task": "wiki search index"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=5) as r:
            self.assertEqual(r.status, 200)
            data = json.loads(r.read().decode("utf-8"))
            self.assertIn("output", data)

if __name__ == "__main__":
    unittest.main()
