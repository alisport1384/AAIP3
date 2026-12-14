from __future__ import annotations

import hashlib
import json
import math
import re
import tempfile
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


CATEGORIES = (
    "general",
    "technical",
    "research",
    "operational",
    "policy",
    "project",
)
VALID_STATUSES = {"proposed", "approved"}

_CATEGORY_TERMS = {
    "technical": {
        "api",
        "cpu",
        "code",
        "gguf",
        "model",
        "python",
        "quantized",
        "runtime",
        "tool",
        "training",
        "web",
        "برنامه",
        "داده",
        "کد",
        "مدل",
        "وب",
    },
    "research": {
        "benchmark",
        "evidence",
        "experiment",
        "paper",
        "research",
        "result",
        "study",
        "بررسی",
        "پژوهش",
        "نتیجه",
        "مطالعه",
        "یافته",
    },
    "operational": {
        "deploy",
        "github",
        "pipeline",
        "runner",
        "workflow",
        "build",
        "builds",
        "install",
        "عملیات",
        "اجرا",
        "ساخت",
        "گیت‌هاب",
        "ورک‌فلو",
    },
    "policy": {
        "approval",
        "consent",
        "privacy",
        "security",
        "token",
        "permission",
        "policy",
        "امنیت",
        "اجازه",
        "حریم",
        "توکن",
        "سیاست",
    },
    "project": {
        "aaip3",
        "agent",
        "architecture",
        "component",
        "design",
        "memory",
        "rag",
        "پروژه",
        "معماری",
        "حافظه",
    },
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def tokenize(text: str) -> list[str]:
    return [token.casefold() for token in re.findall(r"\w+", text, flags=re.UNICODE)]


def classify_category(text: str) -> str:
    tokens = set(tokenize(text))
    scores = {
        category: len(tokens.intersection(terms))
        for category, terms in _CATEGORY_TERMS.items()
    }
    best_category, best_score = max(scores.items(), key=lambda item: item[1])
    return best_category if best_score else "general"


def chunk_id(text: str, source_url: str | None = None) -> str:
    value = f"{normalize_text(text)}\n{source_url or ''}".encode("utf-8")
    return hashlib.sha256(value).hexdigest()[:20]


@dataclass(frozen=True)
class KnowledgeChunk:
    id: str
    text: str
    category: str = "general"
    source_url: str | None = None
    tags: tuple[str, ...] = ()
    status: str = "proposed"
    created_at: str = field(default_factory=_now)

    def __post_init__(self) -> None:
        clean_text = normalize_text(self.text)
        if not clean_text:
            raise ValueError("knowledge text cannot be empty")
        if self.category not in CATEGORIES:
            raise ValueError(f"category must be one of {CATEGORIES}")
        if self.status not in VALID_STATUSES:
            raise ValueError(f"status must be one of {sorted(VALID_STATUSES)}")
        object.__setattr__(self, "text", clean_text)
        object.__setattr__(self, "tags", tuple(dict.fromkeys(tag.strip() for tag in self.tags if tag.strip())))

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "text": self.text,
            "category": self.category,
            "source_url": self.source_url,
            "tags": list(self.tags),
            "status": self.status,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "KnowledgeChunk":
        return cls(
            id=str(value["id"]),
            text=str(value["text"]),
            category=str(value.get("category", "general")),
            source_url=value.get("source_url"),
            tags=tuple(value.get("tags", ())),
            status=str(value.get("status", "proposed")),
            created_at=str(value.get("created_at", _now())),
        )


def make_chunk(
    text: str,
    *,
    category: str | None = None,
    source_url: str | None = None,
    tags: Iterable[str] = (),
    status: str = "proposed",
    created_at: str | None = None,
) -> KnowledgeChunk:
    clean_text = normalize_text(text)
    return KnowledgeChunk(
        id=chunk_id(clean_text, source_url),
        text=clean_text,
        category=category or classify_category(clean_text),
        source_url=source_url,
        tags=tuple(tags),
        status=status,
        created_at=created_at or _now(),
    )


@dataclass(frozen=True)
class RetrievalResult:
    chunk: KnowledgeChunk
    score: float

    def to_dict(self) -> dict[str, Any]:
        value = self.chunk.to_dict()
        value["score"] = round(self.score, 6)
        return value


class BM25Retriever:
    """Small dependency-free BM25 index suitable for CPU-only retrieval."""

    def __init__(self, chunks: Iterable[KnowledgeChunk]) -> None:
        self.chunks = list(chunks)
        self._tokens = [tokenize(chunk.text + " " + " ".join(chunk.tags)) for chunk in self.chunks]
        self._document_frequency: Counter[str] = Counter()
        for tokens in self._tokens:
            self._document_frequency.update(set(tokens))
        self._average_length = (sum(map(len, self._tokens)) / len(self._tokens)) if self._tokens else 0.0

    def search(
        self,
        query: str,
        *,
        limit: int = 5,
        include_proposed: bool = False,
    ) -> list[RetrievalResult]:
        if limit < 1:
            return []
        query_tokens = tokenize(query)
        if not query_tokens or not self.chunks:
            return []
        document_count = len(self.chunks)
        results: list[RetrievalResult] = []
        k1 = 1.5
        b = 0.75
        for chunk, tokens in zip(self.chunks, self._tokens):
            if not include_proposed and chunk.status != "approved":
                continue
            frequencies = Counter(tokens)
            score = 0.0
            for token in query_tokens:
                frequency = frequencies.get(token, 0)
                if not frequency:
                    continue
                document_frequency = self._document_frequency.get(token, 0)
                inverse_frequency = math.log(
                    1 + (document_count - document_frequency + 0.5) / (document_frequency + 0.5)
                )
                denominator = frequency + k1 * (
                    1 - b + b * len(tokens) / (self._average_length or 1)
                )
                score += inverse_frequency * (frequency * (k1 + 1)) / denominator
            if score:
                results.append(RetrievalResult(chunk, score))
        results.sort(key=lambda result: (-result.score, result.chunk.id))
        return results[:limit]


class JsonlKnowledgeStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def ensure_exists(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(exist_ok=True)

    def load(self) -> list[KnowledgeChunk]:
        self.ensure_exists()
        chunks: list[KnowledgeChunk] = []
        seen: set[str] = set()
        with self.path.open(encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    chunk = KnowledgeChunk.from_dict(json.loads(line))
                except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
                    raise ValueError(f"invalid knowledge row {line_number}: {error}") from error
                if chunk.id in seen:
                    continue
                seen.add(chunk.id)
                chunks.append(chunk)
        return chunks

    def _write(self, chunks: Iterable[KnowledgeChunk]) -> None:
        self.ensure_exists()
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        with temporary.open("w", encoding="utf-8") as handle:
            for chunk in chunks:
                handle.write(json.dumps(chunk.to_dict(), ensure_ascii=False) + "\n")
        temporary.replace(self.path)

    def upsert(self, chunk: KnowledgeChunk) -> KnowledgeChunk:
        chunks = {item.id: item for item in self.load()}
        chunks[chunk.id] = chunk
        self._write(chunks.values())
        return chunk

    def get(self, chunk_id: str) -> KnowledgeChunk | None:
        return next((chunk for chunk in self.load() if chunk.id == chunk_id), None)

    def propose(
        self,
        text: str,
        *,
        category: str | None = None,
        source_url: str | None = None,
        tags: Iterable[str] = (),
    ) -> KnowledgeChunk:
        chunk = make_chunk(
            text,
            category=category,
            source_url=source_url,
            tags=tags,
            status="proposed",
        )
        existing = self.get(chunk.id)
        return self.upsert(existing or chunk)

    def categorize(self, chunk_id: str) -> KnowledgeChunk:
        chunk = self.get(chunk_id)
        if chunk is None:
            raise KeyError(chunk_id)
        updated = replace(chunk, category=classify_category(chunk.text))
        return self.upsert(updated)

    def approve(self, chunk_id: str) -> KnowledgeChunk:
        chunk = self.get(chunk_id)
        if chunk is None:
            raise KeyError(chunk_id)
        return self.upsert(replace(chunk, status="approved"))

    def retrieve(
        self,
        query: str,
        *,
        limit: int = 5,
        include_proposed: bool = False,
    ) -> list[RetrievalResult]:
        return BM25Retriever(self.load()).search(
            query,
            limit=limit,
            include_proposed=include_proposed,
        )

    def counts(self) -> dict[str, int]:
        chunks = self.load()
        counts = {"total": len(chunks), "proposed": 0, "approved": 0}
        for chunk in chunks:
            counts[chunk.status] += 1
        return counts


class HuggingFaceKnowledgeStore:
    """Optional publisher for a private Hugging Face Dataset repository.

    The class never stores a token in the repository. Callers should pass a
    fine-grained token through an environment variable or GitHub Actions secret.
    """

    def __init__(
        self,
        repo_id: str,
        *,
        token: str | None = None,
        private: bool = True,
    ) -> None:
        self.repo_id = repo_id
        self.token = token
        self.private = private

    def _api(self) -> Any:
        try:
            from huggingface_hub import HfApi
        except ImportError as error:
            raise RuntimeError("huggingface_hub is required for HF sync") from error
        return HfApi(token=self.token)

    def sync(self, store: JsonlKnowledgeStore, *, commit_message: str = "Update approved knowledge") -> dict[str, Any]:
        chunks = [chunk for chunk in store.load() if chunk.status == "approved"]
        api = self._api()
        api.create_repo(repo_id=self.repo_id, repo_type="dataset", private=self.private, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="aaip3-knowledge-") as directory:
            folder = Path(directory)
            with (folder / "knowledge.jsonl").open("w", encoding="utf-8") as handle:
                for chunk in chunks:
                    handle.write(json.dumps(chunk.to_dict(), ensure_ascii=False) + "\n")
            (folder / "README.md").write_text(
                "# AAIP3 approved knowledge\n\nThis dataset contains human-approved retrieval chunks.\n",
                encoding="utf-8",
            )
            (folder / "manifest.json").write_text(
                json.dumps({"format": "aaip3-knowledge-v1", "approved_chunks": len(chunks)}, indent=2) + "\n",
                encoding="utf-8",
            )
            api.upload_folder(
                repo_id=self.repo_id,
                repo_type="dataset",
                folder_path=str(folder),
                commit_message=commit_message,
            )
        return {"repo_id": self.repo_id, "approved_chunks": len(chunks), "private": self.private}

    def pull(self, store: JsonlKnowledgeStore) -> int:
        try:
            from huggingface_hub import snapshot_download
        except ImportError as error:
            raise RuntimeError("huggingface_hub is required for HF pull") from error
        with tempfile.TemporaryDirectory(prefix="aaip3-knowledge-pull-") as directory:
            snapshot = Path(
                snapshot_download(
                    repo_id=self.repo_id,
                    repo_type="dataset",
                    token=self.token or False,
                    local_dir=directory,
                )
            )
            source = snapshot / "knowledge.jsonl"
            if not source.exists():
                raise FileNotFoundError(f"{self.repo_id} has no knowledge.jsonl")
            imported = [KnowledgeChunk.from_dict(json.loads(line)) for line in source.read_text(encoding="utf-8").splitlines() if line.strip()]
        for chunk in imported:
            store.upsert(chunk)
        return len(imported)
