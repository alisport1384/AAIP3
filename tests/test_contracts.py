import unittest

from aaip3.contracts import CitationLedger, Source


class CitationTests(unittest.TestCase):
    def test_duplicate_sources_are_ignored(self):
        ledger = CitationLedger()
        source = Source(1, "One", "https://example.org/1", "evidence")
        ledger.add(source)
        ledger.add(source)
        self.assertEqual(len(ledger.sources), 1)

    def test_rendered_answer_contains_sources(self):
        ledger = CitationLedger()
        ledger.add(Source(1, "One", "https://example.org/1", "evidence"))
        output = ledger.render("answer", ["https://example.org/1"])
        self.assertIn("Sources:", output)
        self.assertIn("https://example.org/1", output)


if __name__ == "__main__":
    unittest.main()
