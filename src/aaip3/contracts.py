from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Source:
    source_id: int
    title: str
    url: str
    snippet: str


@dataclass(frozen=True)
class ToolCall:
    call_id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    name: str
    ok: bool
    value: Any
    error: str | None = None


@dataclass
class CitationLedger:
    sources: list[Source] = field(default_factory=list)

    def add(self, source: Source) -> None:
        if any(existing.url == source.url for existing in self.sources):
            return
        self.sources.append(source)

    def render(self, answer: str, cited_urls: list[str]) -> str:
        selected = [source for source in self.sources if source.url in cited_urls]
        if not selected:
            return answer
        references = "\n".join(
            f"[{index}] {source.title} — {source.url}"
            for index, source in enumerate(selected, start=1)
        )
        return f"{answer}\n\nSources:\n{references}"
