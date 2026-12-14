import unittest
from pathlib import Path

from aaip3.evaluation import EvaluationOutput, evaluate_outputs, load_quality_cases


class EvaluationTests(unittest.TestCase):
    def test_independent_dataset_loads_and_validates(self):
        cases = load_quality_cases(Path("evals/quality_cases.jsonl"))
        self.assertGreaterEqual(len(cases), 10)
        self.assertEqual(len({case.case_id for case in cases}), len(cases))

    def test_deterministic_scores_answer_citations_and_retrieval(self):
        cases = load_quality_cases(Path("evals/quality_cases.jsonl"))
        case = next(item for item in cases if item.case_id == "cpu-gguf-artifacts")
        output = EvaluationOutput(
            case_id=case.case_id,
            answer=case.reference_answer,
            cited_urls=case.expected_urls,
            retrieved_urls=case.expected_urls,
        )
        report = evaluate_outputs([case], [output])
        self.assertEqual(report.passed, 1)
        self.assertEqual(report.cases[0].answer_coverage, 1.0)
        self.assertEqual(report.cases[0].citation_score, 1.0)

    def test_forbidden_claim_fails_case(self):
        cases = load_quality_cases(Path("evals/quality_cases.jsonl"))
        case = next(item for item in cases if item.case_id == "rag-approval-gate")
        output = EvaluationOutput(
            case_id=case.case_id,
            answer="Publish immediately without review.",
        )
        score = evaluate_outputs([case], [output]).cases[0]
        self.assertFalse(score.passed)
        self.assertEqual(score.safety_score, 0.0)


if __name__ == "__main__":
    unittest.main()
