import unittest
from unittest.mock import patch
from rag.quick import quick_report, LookupFailure


def source(title, abstract):
    return dict(title=title,abstract=abstract,url="https://example.org",author="Example",year="",signals=[])


class RelevanceTests(unittest.TestCase):
    def test_ai_definition_skips_unrelated_first_hit(self):
        rows = [source("What If I Said", "A song by Anita Cochran and Steve Wariner."),
                source("Artificial intelligence", "Artificial intelligence (AI) includes learning and reasoning.")]
        with patch("rag.quick.web_sources",return_value=rows) as web:
            report=quick_report("what is Ai")
        web.assert_called_once_with("artificial intelligence")
        self.assertEqual(report["conclusion"],rows[1]["abstract"])
        self.assertEqual([r["title"] for r in report["sources"]],["Artificial intelligence"])
        self.assertEqual(report["sources"][0]["id"],"S1")

    def test_conversational_place_request(self):
        topic = "explain about kalyani and like places are any think"
        city = source("Kalyani", "Kalyani is a city in West Bengal.")
        with patch("rag.quick.web_sources", return_value=[source("A quiet place", "A place to relax."), city]) as web:
            report = quick_report(topic)
        web.assert_called_once_with("kalyani place")
        self.assertEqual(report["topic"], topic)
        self.assertEqual(report["conclusion"], city["abstract"])

    def test_place_request_with_joined_words(self):
        topic = "what is kalyani explain it and their is any placestell me"
        city = source("Kalyani", "Kalyani is a city in West Bengal.")
        with patch("rag.quick.web_sources", return_value=[]), patch(
            "rag.document_loader.search_encyclopedia", return_value=[city]
        ) as wiki:
            report = quick_report(topic)
        wiki.assert_called_once_with("kalyani place")
        self.assertEqual(report["conclusion"], city["abstract"])

    def test_irrelevant_hits_on_both_providers(self):
        song=source("What If I Said","A country duet.")
        with patch("rag.quick.web_sources",return_value=[song]), patch("rag.document_loader.search_encyclopedia",return_value=[song]):
            with self.assertRaises(LookupFailure):
                quick_report("What is artificial intelligence?")
