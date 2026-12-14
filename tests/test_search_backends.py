import json
import unittest

from aaip3.search_backends import (
    SearxngSearchProvider,
    SearchBackendError,
    TavilySearchProvider,
    live_search_provider_from_env,
)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class SearchBackendTests(unittest.TestCase):
    def test_tavily_parses_agent_results(self):
        captured = {}

        def opener(request, timeout):
            captured["request"] = request
            captured["timeout"] = timeout
            return FakeResponse({"results": [{"title": "Doc", "url": "https://example.org/doc", "content": "evidence"}]})

        provider = TavilySearchProvider("test-key", opener=opener)
        sources = provider.search("cpu model", limit=3)
        self.assertEqual(sources[0].url, "https://example.org/doc")
        self.assertEqual(sources[0].snippet, "evidence")
        self.assertEqual(captured["request"].get_header("Authorization"), "Bearer test-key")
        self.assertEqual(json.loads(captured["request"].data)["query"], "cpu model")

    def test_searxng_uses_json_endpoint_and_rejects_non_https(self):
        captured = {}

        def opener(request, timeout):
            captured["url"] = request.full_url
            return FakeResponse({"results": [{"title": "HTTP", "url": "http://example.org", "snippet": "skip"}, {"title": "HTTPS", "url": "https://example.org", "snippet": "keep"}]})

        provider = SearxngSearchProvider("https://search.example.org", opener=opener)
        sources = provider.search("llm", limit=5)
        self.assertIn("/search?q=llm&format=json", captured["url"])
        self.assertEqual([source.title for source in sources], ["HTTPS"])

    def test_live_factory_requires_configuration(self):
        with self.assertRaises(SearchBackendError):
            live_search_provider_from_env({})

    def test_live_factory_prefers_tavily(self):
        provider = live_search_provider_from_env({"TAVILY_API_KEY": "key"})
        self.assertIsInstance(provider, TavilySearchProvider)


if __name__ == "__main__":
    unittest.main()
