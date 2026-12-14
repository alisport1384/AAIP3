import unittest
import tempfile
from pathlib import Path

from aaip3.contracts import ToolCall
from aaip3.knowledge import JsonlKnowledgeStore, make_chunk
from aaip3.tools import MockSearchProvider, MockTranslationProvider, RestrictedBashExecutor, ToolRouter


class ToolTests(unittest.TestCase):
    def test_search_returns_sources(self):
        router = ToolRouter(MockSearchProvider())
        result = router.execute(ToolCall("1", "web_search", {"query": "CPU build", "limit": 2}))
        self.assertTrue(result.ok)
        self.assertEqual(len(result.value), 2)

    def test_bash_blocks_shell_constructs(self):
        executor = RestrictedBashExecutor(".")
        result = executor.run("echo ok && rm -rf /")
        self.assertFalse(result.ok)
        self.assertIn("blocked", result.error)

    def test_bash_allow_list_runs(self):
        executor = RestrictedBashExecutor(".")
        result = executor.run("pwd")
        self.assertTrue(result.ok)
        self.assertIn("stdout", result.value)

    def test_translation_requires_provider(self):
        router = ToolRouter(MockSearchProvider())
        result = router.execute(ToolCall("1", "translate", {"text": "hello", "target_language": "fa"}))
        self.assertFalse(result.ok)

    def test_translation_provider_runs(self):
        router = ToolRouter(MockSearchProvider(), translation_provider=MockTranslationProvider())
        result = router.execute(ToolCall("1", "translate", {"text": "hello", "target_language": "fa"}))
        self.assertTrue(result.ok)
        self.assertEqual(result.value["text"], "[fa] hello")

    def test_knowledge_tools_propose_and_retrieve(self):
        with tempfile.TemporaryDirectory() as directory:
            store = JsonlKnowledgeStore(Path(directory) / "knowledge.jsonl")
            store.upsert(make_chunk("CPU inference is supported.", status="approved"))
            router = ToolRouter(MockSearchProvider(), knowledge_store=store)
            proposed = router.execute(
                ToolCall("1", "knowledge_propose", {"text": "HF sync requires approval."})
            )
            self.assertTrue(proposed.ok)
            self.assertEqual(proposed.value["status"], "proposed")
            retrieved = router.execute(
                ToolCall("2", "knowledge_search", {"query": "CPU inference", "limit": 5})
            )
            self.assertTrue(retrieved.ok)
            self.assertEqual(retrieved.value[0]["text"], "CPU inference is supported.")


if __name__ == "__main__":
    unittest.main()
