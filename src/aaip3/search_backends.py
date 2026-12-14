from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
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


@dataclass
class SearxngDiscoveryProvider:
    """Discover and probe a small number of public SearXNG JSON endpoints.

    Discovery is intentionally limited: it reads the searx.space inventory,
    filters for normal HTTPS instances with strong TLS/uptime signals, and
    probes at most `max_attempts` endpoints sequentially.
    """

    discovery_url: str = "https://searx.space/data/instances.json"
    timeout: float = 15.0
    opener: JsonOpener | None = None
    max_candidates: int = 8
    max_attempts: int = 3
    min_uptime_month: float = 80.0
    selected_url: str | None = None

    def _candidate_urls(self) -> list[str]:
        request = Request(
            self.discovery_url,
            headers={"Accept": "application/json", "User-Agent": "AAIP3-Discovery/0.1"},
            method="GET",
        )
        payload = _request_json(request, timeout=self.timeout, opener=self.opener)
        instances = payload.get("instances")
        if not isinstance(instances, Mapping):
            raise SearchBackendError("searx.space response has no instances object")
        ranked: list[tuple[float, str]] = []
        for url, item in instances.items():
            if not isinstance(item, Mapping):
                continue
            url = str(url).strip()
            if not url.startswith("https://") or item.get("network_type") != "normal":
                continue
            tls = item.get("tls")
            if not isinstance(tls, Mapping) or tls.get("grade") not in {"A+", "A", "A-"}:
                continue
            uptime = item.get("uptime")
            uptime_month = float(uptime.get("uptimeMonth", 0)) if isinstance(uptime, Mapping) else 0.0
            if uptime_month < self.min_uptime_month:
                continue
            http = item.get("http")
            if isinstance(http, Mapping) and http.get("status_code") not in (None, 200):
                continue
            timing = item.get("timing")
            search_timing = timing.get("search") if isinstance(timing, Mapping) else None
            search_success = float(search_timing.get("success_percentage", 0)) if isinstance(search_timing, Mapping) else 0.0
            ranked.append((uptime_month + search_success, url))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        return [url for _, url in ranked[: self.max_candidates]]

    def search(self, query: str, limit: int = 5) -> list[Source]:
        query = query.strip()
        if not query:
            return []
        candidates = ([self.selected_url] if self.selected_url else []) + [
            url for url in self._candidate_urls() if url != self.selected_url
        ]
        errors: list[str] = []
        for url in candidates[: self.max_attempts]:
            try:
                results = SearxngSearchProvider(
                    url,
                    timeout=self.timeout,
                    opener=self.opener,
                ).search(query, limit=limit)
            except SearchBackendError as error:
                errors.append(f"{url}: {error}")
                self.selected_url = None
                continue
            self.selected_url = url
            return results
        detail = "; ".join(errors) if errors else "no eligible instances"
        raise SearchBackendError(f"no discovered SearXNG endpoint returned valid JSON ({detail})")


@dataclass
class FallbackSearchProvider:
    """Try the primary provider, then a configured/discovered fallback."""

    primary: Any
    secondary: Any
    last_provider: str | None = field(default=None, init=False, repr=False)

    def search(self, query: str, limit: int = 5) -> list[Source]:
        self.last_provider = type(self.primary).__name__
        try:
            return self.primary.search(query, limit=limit)
        except SearchBackendError as primary_error:
            self.last_provider = type(self.secondary).__name__
            try:
                return self.secondary.search(query, limit=limit)
            except SearchBackendError as secondary_error:
                raise SearchBackendError(
                    f"primary search failed and fallback failed: {primary_error}; {secondary_error}"
                ) from secondary_error


def live_search_provider_from_env(
    environment: Mapping[str, str] | None = None,
    *,
    opener: JsonOpener | None = None,
) -> TavilySearchProvider | SearxngSearchProvider | SearxngDiscoveryProvider | FallbackSearchProvider:
    values = os.environ if environment is None else environment
    tavily_key = values.get("TAVILY_API_KEY", "").strip()
    searxng_url = values.get("SEARXNG_URL", "").strip()
    fallback = (
        SearxngSearchProvider(searxng_url, opener=opener)
        if searxng_url
        else SearxngDiscoveryProvider(opener=opener)
    )
    if tavily_key:
        return FallbackSearchProvider(
            TavilySearchProvider(tavily_key, opener=opener),
            fallback,
        )
    return fallback
