import unittest
import tempfile
from pathlib import Path

from aaip3.agent import ThreePartAgent
from aaip3.knowledge import JsonlKnowledgeStore, make_chunk
from aaip3.models import MockTextModel
from aaip3.tools import MockSearchProvider, RestrictedBashExecutor, ToolRouter


class AgentTests(unittest.TestCase):
    def test_three_part_trace_has_plan_evidence_and_citations(self):
        agent = ThreePartAgent(
            MockTextModel("reasoning", "plan"),
            MockTextModel("search", "answer"),
            ToolRouter(MockSearchProvider(), RestrictedBashExecutor(".")),
        )
        trace = agent.run("Can this run on CPU?")
        self.assertTrue(trace.plan.startswith("plan:"))
        self.assertTrue(trace.answer.startswith("answer:"))
        self.assertGreaterEqual(len(trace.search_results), 1)
        self.assertIn("Sources:", trace.answer)

    def test_agent_retrieves_approved_knowledge(self):
        with tempfile.TemporaryDirectory() as directory:
            store = JsonlKnowledgeStore(Path(directory) / "knowledge.jsonl")
            store.upsert(make_chunk("CPU-only inference is supported by GGUF.", status="approved"))
            agent = ThreePartAgent(
                MockTextModel("reasoning", "plan"),
                MockTextModel("search", "answer"),
                ToolRouter(MockSearchProvider(), RestrictedBashExecutor("."), knowledge_store=store),
            )
            trace = agent.run("Does CPU-only inference work?")
            self.assertEqual(len(trace.knowledge_results), 1)
            self.assertIn("CPU-only inference", trace.plan)


if __name__ == "__main__":
    unittest.main()
