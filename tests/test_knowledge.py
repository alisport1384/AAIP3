import tempfile
import unittest
from pathlib import Path

from aaip3.knowledge import JsonlKnowledgeStore, classify_category, make_chunk


class KnowledgeTests(unittest.TestCase):
    def test_category_and_approval_lifecycle(self):
        with tempfile.TemporaryDirectory() as directory:
            store = JsonlKnowledgeStore(Path(directory) / "knowledge.jsonl")
            chunk = store.propose(
                "The CPU workflow runs the model without GPU layers.",
                source_url="https://example.org/cpu",
                tags=("cpu",),
            )
            self.assertEqual(chunk.category, "technical")
            self.assertEqual(chunk.status, "proposed")
            updated = store.categorize(chunk.id)
            self.assertEqual(updated.category, "technical")
            approved = store.approve(chunk.id)
            self.assertEqual(approved.status, "approved")
            self.assertEqual(store.counts(), {"total": 1, "proposed": 0, "approved": 1})

    def test_retrieval_excludes_proposed_by_default(self):
        with tempfile.TemporaryDirectory() as directory:
            store = JsonlKnowledgeStore(Path(directory) / "knowledge.jsonl")
            approved = make_chunk("BM25 retrieval is CPU friendly.", status="approved")
            proposed = make_chunk("BM25 retrieval is only proposed.", status="proposed")
            store.upsert(approved)
            store.upsert(proposed)
            results = store.retrieve("BM25 retrieval", limit=5)
            self.assertEqual([result.chunk.id for result in results], [approved.id])
            all_results = store.retrieve("BM25 retrieval", limit=5, include_proposed=True)
            self.assertEqual(len(all_results), 2)

    def test_jsonl_upsert_preserves_latest_state(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "knowledge.jsonl"
            store = JsonlKnowledgeStore(path)
            chunk = make_chunk("A versioned fact about AAIP3.", category="project")
            store.upsert(chunk)
            store.approve(chunk.id)
            self.assertEqual(store.load()[0].status, "approved")
            self.assertEqual(classify_category("security token policy"), "policy")


if __name__ == "__main__":
    unittest.main()
