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
    knowledge_results: list[dict] = field(default_factory=list)


@dataclass
class ThreePartAgent:
    reasoning_model: TextModel
    search_model: TextModel
    tools: ToolRouter

    def run(self, question: str) -> AgentTrace:
        tool_results: list[ToolResult] = []
        knowledge_results: list[dict] = []
        knowledge_evidence = ""
        if self.tools.knowledge_store is not None:
            knowledge_call = ToolCall(
                "knowledge-1",
                "knowledge_search",
                {"query": question, "limit": 5, "include_proposed": False},
            )
            knowledge_result = self.tools.execute(knowledge_call)
            tool_results.append(knowledge_result)
            if knowledge_result.ok and isinstance(knowledge_result.value, list):
                knowledge_results = [item for item in knowledge_result.value if isinstance(item, dict)]
                knowledge_evidence = "\n".join(str(item.get("text", "")) for item in knowledge_results)
        search_call = ToolCall("search-1", "web_search", {"query": question, "limit": 5})
        search_result = self.tools.execute(search_call)
        tool_results.append(search_result)
        search_sources = search_result.value if search_result.ok and isinstance(search_result.value, list) else []
        web_evidence = "\n".join(source.snippet for source in search_sources)
        evidence = "\n".join(part for part in (knowledge_evidence, web_evidence) if part)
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
            tool_results=tool_results,
            answer=final_answer,
            citations=cited_urls,
            knowledge_results=knowledge_results,
        )
