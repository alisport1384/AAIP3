import unittest

from aaip3.agent import ThreePartAgent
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


if __name__ == "__main__":
    unittest.main()
