import unittest
import os
import shutil
import tempfile
from octopussy.memory.working import WorkingMemory
from octopussy.memory.episodic import EpisodicMemory
from octopussy.memory.wiki import KarpathyLLMWiki

class TestMemoryAndWiki(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_working_memory(self):
        wm = WorkingMemory(max_turns=2)
        wm.add_turn("user", "Hello")
        wm.add_turn("assistant", "Hi")
        wm.add_turn("user", "What is 2+2?")
        ctx = wm.get_context()
        self.assertEqual(len(ctx), 2)
        self.assertEqual(ctx[-1]["content"], "What is 2+2?")

    def test_episodic_memory(self):
        em = EpisodicMemory()
        em.store("Fast sorting algorithm quicksort implementation", {"type": "algorithm"})
        em.store("Postgres database indexing strategies", {"type": "database"})

        res = em.retrieve("quicksort algorithm", top_k=1)
        self.assertEqual(len(res), 1)
        self.assertIn("quicksort", res[0]["content"])

    def test_karpathy_llm_wiki(self):
        wiki = KarpathyLLMWiki(self.test_dir)
        wiki.write_page("ReACT Pattern", "ReACT intertwines reasoning and acting.", tags=["architecture", "agent"])

        content = wiki.read_page("ReACT Pattern")
        self.assertIsNotNone(content)
        self.assertIn("reasoning and acting", content)

        search_results = wiki.search("reasoning")
        self.assertTrue(any(r["title"] == "ReACT Pattern" for r in search_results))

        index_content = wiki.read_page("INDEX")
        self.assertIn("[[ReACT Pattern]]", index_content)
