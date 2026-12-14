from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Callable, Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .contracts import Source


class SearchBackendError(RuntimeError):
    pass


JsonOpener = Callable[[Request, float], Any]


def _request_json(
    request: Request,
    *,
    timeout: float,
    opener: JsonOpener | None = None,
) -> dict[str, Any]:
    open_function = opener or (lambda current, current_timeout: urlopen(current, timeout=current_timeout))
    try:
        response = open_function(request, timeout)
        payload = response.read()
    except (HTTPError, URLError, TimeoutError, OSError) as error:
        raise SearchBackendError(f"search backend request failed: {error}") from error
    try:
        value = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise SearchBackendError("search backend returned invalid JSON") from error
    if not isinstance(value, dict):
        raise SearchBackendError("search backend returned a non-object JSON response")
    return value


def _limit(value: int) -> int:
    if value < 1:
        raise ValueError("limit must be at least 1")
    return min(value, 20)


def _source(index: int, item: Mapping[str, Any]) -> Source | None:
    url = str(item.get("url", "")).strip()
    if not url.startswith("https://"):
        return None
    title = str(item.get("title") or item.get("name") or url).strip()
    snippet = str(
        item.get("content")
        or item.get("snippet")
        or item.get("description")
        or item.get("summary")
        or ""
    ).strip()
    return Source(source_id=index, title=title, url=url, snippet=snippet)


@dataclass
class TavilySearchProvider:
    """Live search adapter for Tavily's agent-oriented Search API."""

    api_key: str
    endpoint: str = "https://api.tavily.com/search"
    timeout: float = 15.0
    opener: JsonOpener | None = None

    def search(self, query: str, limit: int = 5) -> list[Source]:
        if not self.api_key:
            raise SearchBackendError("Tavily API key is empty")
        query = query.strip()
        if not query:
            return []
        request = Request(
            self.endpoint,
            data=json.dumps(
                {
                    "query": query,
                    "max_results": _limit(limit),
                    "search_depth": "basic",
                    "include_answer": False,
                    "include_raw_content": False,
                }
            ).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        payload = _request_json(request, timeout=self.timeout, opener=self.opener)
        results = payload.get("results", [])
        if not isinstance(results, list):
            raise SearchBackendError("Tavily response has no results list")
        sources: list[Source] = []
        for item in results:
            if isinstance(item, Mapping):
                source = _source(len(sources) + 1, item)
                if source is not None:
                    sources.append(source)
            if len(sources) >= _limit(limit):
                break
        return sources


@dataclass
class SearxngSearchProvider:
    """Live search adapter for a self-hosted SearXNG JSON endpoint."""

    base_url: str
    timeout: float = 15.0
    opener: JsonOpener | None = None

    def search(self, query: str, limit: int = 5) -> list[Source]:
        query = query.strip()
        if not query:
            return []
        endpoint = self.base_url.rstrip("/") + "/search"
        parameters = urlencode({"q": query, "format": "json", "safesearch": 0})
        request = Request(
            f"{endpoint}?{parameters}",
            headers={"Accept": "application/json"},
            method="GET",
        )
        payload = _request_json(request, timeout=self.timeout, opener=self.opener)
        results = payload.get("results", [])
        if not isinstance(results, list):
            raise SearchBackendError("SearXNG response has no results list")
        sources: list[Source] = []
        for item in results:
            if isinstance(item, Mapping):
                source = _source(len(sources) + 1, item)
                if source is not None:
                    sources.append(source)
            if len(sources) >= _limit(limit):
                break
        return sources


def live_search_provider_from_env(
    environment: Mapping[str, str] | None = None,
    *,
    opener: JsonOpener | None = None,
) -> TavilySearchProvider | SearxngSearchProvider:
    values = os.environ if environment is None else environment
    tavily_key = values.get("TAVILY_API_KEY", "").strip()
    if tavily_key:
        return TavilySearchProvider(tavily_key, opener=opener)
    searxng_url = values.get("SEARXNG_URL", "").strip()
    if searxng_url:
        return SearxngSearchProvider(searxng_url, opener=opener)
    raise SearchBackendError(
        "set TAVILY_API_KEY for hosted search or SEARXNG_URL for self-hosted search"
    )
