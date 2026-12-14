import json
import unittest

from aaip3.search_backends import (
    FallbackSearchProvider,
    SearxngDiscoveryProvider,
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

    def test_live_factory_defaults_to_public_discovery(self):
        provider = live_search_provider_from_env({})
        self.assertIsInstance(provider, SearxngDiscoveryProvider)

    def test_live_factory_wraps_tavily_with_fallback(self):
        provider = live_search_provider_from_env({"TAVILY_API_KEY": "key"})
        self.assertIsInstance(provider, FallbackSearchProvider)
        self.assertIsInstance(provider.primary, TavilySearchProvider)
        self.assertIsInstance(provider.secondary, SearxngDiscoveryProvider)

    def test_fallback_uses_secondary_after_primary_error(self):
        class Failing:
            def search(self, query, limit=5):
                raise SearchBackendError("primary down")

        class Working:
            def search(self, query, limit=5):
                return []

        provider = FallbackSearchProvider(Failing(), Working())
        self.assertEqual(provider.search("query"), [])

    def test_discovery_filters_and_caches_json_endpoint(self):
        instances = {
            "https://good.example/": {
                "network_type": "normal",
                "tls": {"grade": "A"},
                "uptime": {"uptimeMonth": 99},
                "http": {"status_code": 200},
                "timing": {"search": {"success_percentage": 100}},
            },
            "http://bad.example/": {
                "network_type": "normal",
                "tls": {"grade": "A"},
                "uptime": {"uptimeMonth": 99},
                "http": {"status_code": 200},
                "timing": {"search": {"success_percentage": 100}},
            },
        }

        def opener(request, timeout):
            if request.full_url.endswith("/data/instances.json"):
                return FakeResponse({"instances": instances})
            self.assertIn("https://good.example/search", request.full_url)
            return FakeResponse({"results": [{"title": "Found", "url": "https://example.org/found", "snippet": "ok"}]})

        provider = SearxngDiscoveryProvider(opener=opener)
        self.assertEqual(provider.search("query", limit=1)[0].url, "https://example.org/found")
        self.assertEqual(provider.selected_url, "https://good.example/")
        self.assertEqual(provider.search("second query", limit=1)[0].url, "https://example.org/found")


if __name__ == "__main__":
    unittest.main()
