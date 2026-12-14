from __future__ import annotations

import shlex
import subprocess
from dataclasses import dataclass
from typing import Any, Protocol

from .contracts import Source, ToolCall, ToolResult


class SearchProvider(Protocol):
    def search(self, query: str, limit: int = 5) -> list[Source]:
        ...


class TranslationProvider(Protocol):
    def translate(self, text: str, target_language: str) -> str:
        ...


class KnowledgeStore(Protocol):
    def retrieve(self, query: str, *, limit: int = 5, include_proposed: bool = False) -> list[Any]:
        ...

    def propose(
        self,
        text: str,
        *,
        category: str | None = None,
        source_url: str | None = None,
        tags: tuple[str, ...] = (),
    ) -> Any:
        ...


@dataclass
class MockSearchProvider:
    def search(self, query: str, limit: int = 5) -> list[Source]:
        slug = "".join(character if character.isalnum() else "-" for character in query.lower())[:48]
        return [
            Source(
                source_id=index,
                title=f"Source {index} for {query}",
                url=f"https://example.org/{slug}/{index}",
                snippet=f"Deterministic evidence {index} for {query}.",
            )
            for index in range(1, max(1, min(limit, 5)) + 1)
        ]


@dataclass
class MockTranslationProvider:
    def translate(self, text: str, target_language: str) -> str:
        return f"[{target_language}] {text}"


class RestrictedBashExecutor:
    allowed_commands = {"pwd", "ls", "cat", "grep", "find", "wc", "echo", "uname", "python", "pytest"}
    forbidden_fragments = (";", "&&", "||", "|", ">", "<", "`", "$(", "sudo", "rm", "curl", "wget", "git")

    def __init__(self, workspace: str, timeout: int = 10) -> None:
        self.workspace = workspace
        self.timeout = timeout

    def run(self, command: str) -> ToolResult:
        if any(fragment in command for fragment in self.forbidden_fragments):
            return ToolResult("bash", "bash", False, None, "command contains a blocked shell construct")
        try:
            arguments = shlex.split(command)
        except ValueError as error:
            return ToolResult("bash", "bash", False, None, str(error))
        if not arguments or arguments[0] not in self.allowed_commands:
            return ToolResult("bash", "bash", False, None, "command is not allow-listed")
        try:
            completed = subprocess.run(
                arguments,
                cwd=self.workspace,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            return ToolResult("bash", "bash", False, None, str(error))
        return ToolResult(
            "bash",
            "bash",
            completed.returncode == 0,
            {"stdout": completed.stdout, "stderr": completed.stderr, "exit_code": completed.returncode},
            None if completed.returncode == 0 else "command returned a non-zero exit code",
        )


class ToolRouter:
    def __init__(
        self,
        search_provider: SearchProvider,
        bash_executor: RestrictedBashExecutor | None = None,
        translation_provider: TranslationProvider | None = None,
        knowledge_store: KnowledgeStore | None = None,
    ) -> None:
        self.search_provider = search_provider
        self.bash_executor = bash_executor
        self.translation_provider = translation_provider
        self.knowledge_store = knowledge_store

    def execute(self, call: ToolCall) -> ToolResult:
        if call.name == "web_search":
            query = str(call.arguments.get("query", ""))
            limit = int(call.arguments.get("limit", 5))
            sources = self.search_provider.search(query, limit)
            return ToolResult(call.call_id, call.name, True, sources)
        if call.name == "web_visit":
            url = str(call.arguments.get("url", ""))
            if not url.startswith("https://"):
                return ToolResult(call.call_id, call.name, False, None, "only https URLs are accepted")
            return ToolResult(call.call_id, call.name, True, {"url": url, "status": "fetched-by-provider"})
        if call.name == "bash":
            if self.bash_executor is None:
                return ToolResult(call.call_id, call.name, False, None, "bash executor is disabled")
            result = self.bash_executor.run(str(call.arguments.get("command", "")))
            return ToolResult(call.call_id, call.name, result.ok, result.value, result.error)
        if call.name == "translate":
            if self.translation_provider is None:
                return ToolResult(call.call_id, call.name, False, None, "translation provider is disabled")
            text = str(call.arguments.get("text", ""))
            target = str(call.arguments.get("target_language", "en"))
            translated = self.translation_provider.translate(text, target)
            return ToolResult(call.call_id, call.name, True, {"text": translated, "target_language": target})
        if call.name == "knowledge_search":
            if self.knowledge_store is None:
                return ToolResult(call.call_id, call.name, False, None, "knowledge store is disabled")
            query = str(call.arguments.get("query", ""))
            limit = int(call.arguments.get("limit", 5))
            include_proposed = bool(call.arguments.get("include_proposed", False))
            results = self.knowledge_store.retrieve(query, limit=limit, include_proposed=include_proposed)
            value = [result.to_dict() if hasattr(result, "to_dict") else result for result in results]
            return ToolResult(call.call_id, call.name, True, value)
        if call.name == "knowledge_propose":
            if self.knowledge_store is None:
                return ToolResult(call.call_id, call.name, False, None, "knowledge store is disabled")
            text = str(call.arguments.get("text", ""))
            category = call.arguments.get("category")
            source_url = call.arguments.get("source_url")
            tags = tuple(str(tag) for tag in call.arguments.get("tags", ()))
            chunk = self.knowledge_store.propose(
                text,
                category=str(category) if category else None,
                source_url=str(source_url) if source_url else None,
                tags=tags,
            )
            value = chunk.to_dict() if hasattr(chunk, "to_dict") else chunk
            return ToolResult(call.call_id, call.name, True, value)
        return ToolResult(call.call_id, call.name, False, None, f"unknown tool: {call.name}")
