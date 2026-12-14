from __future__ import annotations

from dataclasses import dataclass, field

from .contracts import CitationLedger, Source, ToolCall, ToolResult
from .models import TextModel
from .tools import ToolRouter


@dataclass
class AgentTrace:
    question: str
    plan: str
    search_results: list[Source]
    tool_results: list[ToolResult]
    answer: str
    citations: list[str] = field(default_factory=list)


@dataclass
class ThreePartAgent:
    reasoning_model: TextModel
    search_model: TextModel
    tools: ToolRouter

    def run(self, question: str) -> AgentTrace:
        search_call = ToolCall("search-1", "web_search", {"query": question, "limit": 5})
        search_result = self.tools.execute(search_call)
        search_sources = search_result.value if search_result.ok and isinstance(search_result.value, list) else []
        evidence = "\n".join(source.snippet for source in search_sources)
        plan = self.reasoning_model.generate(
            f"Create a short evidence-first plan for this question: {question}\nEvidence:\n{evidence}"
        )
        answer = self.search_model.generate(
            f"Answer only from the evidence and list source URLs.\nQuestion: {question}\nEvidence:\n{evidence}"
        )
        ledger = CitationLedger()
        for source in search_sources:
            ledger.add(source)
        cited_urls = [source.url for source in search_sources[:2]]
        final_answer = ledger.render(answer, cited_urls)
        return AgentTrace(
            question=question,
            plan=plan,
            search_results=search_sources,
            tool_results=[search_result],
            answer=final_answer,
            citations=cited_urls,
        )
