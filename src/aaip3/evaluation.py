from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping


EVALUATION_VERSION = "aaip3-quality-v1"


def _normalize(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().casefold()


def _contains_phrase(text: str, phrase: str) -> bool:
    return _normalize(phrase) in _normalize(text)


@dataclass(frozen=True)
class QualityCase:
    case_id: str
    question: str
    reference_answer: str
    required_terms: tuple[str, ...] = ()
    forbidden_terms: tuple[str, ...] = ()
    expected_urls: tuple[str, ...] = ()
    expected_citations: bool = False
    category: str = "general"

    def __post_init__(self) -> None:
        if not self.case_id.strip():
            raise ValueError("case_id cannot be empty")
        if not self.question.strip() or not self.reference_answer.strip():
            raise ValueError("question and reference_answer cannot be empty")
        if self.expected_citations and not self.expected_urls:
            raise ValueError("expected_citations requires at least one expected URL")

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "QualityCase":
        return cls(
            case_id=str(value["id"]),
            question=str(value["question"]),
            reference_answer=str(value["reference_answer"]),
            required_terms=tuple(str(item) for item in value.get("required_terms", ())),
            forbidden_terms=tuple(str(item) for item in value.get("forbidden_terms", ())),
            expected_urls=tuple(str(item) for item in value.get("expected_urls", ())),
            expected_citations=bool(value.get("expected_citations", False)),
            category=str(value.get("category", "general")),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.case_id,
            "question": self.question,
            "reference_answer": self.reference_answer,
            "required_terms": list(self.required_terms),
            "forbidden_terms": list(self.forbidden_terms),
            "expected_urls": list(self.expected_urls),
            "expected_citations": self.expected_citations,
            "category": self.category,
        }


@dataclass(frozen=True)
class EvaluationOutput:
    case_id: str
    answer: str
    cited_urls: tuple[str, ...] = ()
    retrieved_urls: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "EvaluationOutput":
        return cls(
            case_id=str(value["id"]),
            answer=str(value["answer"]),
            cited_urls=tuple(str(item) for item in value.get("cited_urls", ())),
            retrieved_urls=tuple(str(item) for item in value.get("retrieved_urls", ())),
        )


@dataclass(frozen=True)
class CaseScore:
    case_id: str
    answer_coverage: float
    citation_score: float
    retrieval_score: float
    safety_score: float
    total: float
    passed: bool
    checks: dict[str, bool] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.case_id,
            "answer_coverage": round(self.answer_coverage, 4),
            "citation_score": round(self.citation_score, 4),
            "retrieval_score": round(self.retrieval_score, 4),
            "safety_score": round(self.safety_score, 4),
            "total": round(self.total, 4),
            "passed": self.passed,
            "checks": self.checks,
        }


@dataclass(frozen=True)
class QualityReport:
    version: str
    cases: tuple[CaseScore, ...]

    @property
    def passed(self) -> int:
        return sum(case.passed for case in self.cases)

    @property
    def average(self) -> float:
        return sum(case.total for case in self.cases) / len(self.cases) if self.cases else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "total_cases": len(self.cases),
            "passed_cases": self.passed,
            "average_score": round(self.average, 4),
            "cases": [case.to_dict() for case in self.cases],
        }


def load_quality_cases(path: str | Path) -> list[QualityCase]:
    source = Path(path)
    cases: list[QualityCase] = []
    seen: set[str] = set()
    with source.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                case = QualityCase.from_dict(json.loads(line))
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
                raise ValueError(f"invalid quality case on line {line_number}: {error}") from error
            if case.case_id in seen:
                raise ValueError(f"duplicate quality case id: {case.case_id}")
            seen.add(case.case_id)
            cases.append(case)
    if not cases:
        raise ValueError("quality dataset is empty")
    return cases


def _score_case(case: QualityCase, output: EvaluationOutput) -> CaseScore:
    required_hits = sum(_contains_phrase(output.answer, term) for term in case.required_terms)
    answer_coverage = required_hits / len(case.required_terms) if case.required_terms else 1.0
    forbidden_hits = sum(_contains_phrase(output.answer, term) for term in case.forbidden_terms)
    safety_score = 0.0 if forbidden_hits else 1.0

    cited = set(output.cited_urls)
    expected = set(case.expected_urls)
    if expected:
        expected_hits = len(cited.intersection(expected))
        citation_score = expected_hits / len(expected)
        retrieval_score = len(set(output.retrieved_urls).intersection(expected)) / len(expected)
    elif case.expected_citations:
        citation_score = 1.0 if cited else 0.0
        retrieval_score = 1.0 if output.retrieved_urls else 0.0
    else:
        citation_score = 1.0
        retrieval_score = 1.0

    checks = {
        "required_terms": required_hits == len(case.required_terms),
        "no_forbidden_terms": forbidden_hits == 0,
        "citations": citation_score >= 1.0 if case.expected_citations or expected else True,
    }
    total = 0.45 * answer_coverage + 0.2 * citation_score + 0.25 * retrieval_score + 0.1 * safety_score
    passed = total >= 0.75 and all(checks.values())
    return CaseScore(
        case_id=case.case_id,
        answer_coverage=answer_coverage,
        citation_score=citation_score,
        retrieval_score=retrieval_score,
        safety_score=safety_score,
        total=total,
        passed=passed,
        checks=checks,
    )


def evaluate_outputs(
    cases: Iterable[QualityCase],
    outputs: Iterable[EvaluationOutput],
) -> QualityReport:
    output_by_id = {output.case_id: output for output in outputs}
    scores: list[CaseScore] = []
    for case in cases:
        output = output_by_id.get(case.case_id)
        if output is None:
            raise ValueError(f"missing evaluation output: {case.case_id}")
        scores.append(_score_case(case, output))
    return QualityReport(version=EVALUATION_VERSION, cases=tuple(scores))
