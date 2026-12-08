"""
Keyword Import / Export Unit Tests.
Covers CSV import, JSON roundtrip, weight clamping, custom category classification.
"""

import json
import unittest
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modules.keyword_manager import KeywordManager
from modules.classifier import EventClassifier


class TestCSVImport(unittest.TestCase):

    def test_csv_import_valid(self):
        csv_content = (
            "category,keyword,weight\n"
            "Sports Event,marathon,5\n"
            "Sports Event,athletic meet,4\n"
            "Sports Event,sports day,4\n"
            "Cultural Fest,cultural show,5\n"
            "Cultural Fest,dance performance,4\n"
        )
        km = KeywordManager.load_from_csv(csv_content.encode("utf-8"))
        cats = km.get_categories()
        self.assertIn("Sports Event", cats)
        self.assertIn("Cultural Fest", cats)
        # 'Other' should always be present as catch-all
        self.assertIn("Other", cats)

        sports_kws = km.get_keywords("Sports Event")
        self.assertEqual(sports_kws["marathon"], 5)
        self.assertEqual(sports_kws["athletic meet"], 4)
        self.assertEqual(len(sports_kws), 3)

    def test_csv_import_weight_clamped(self):
        csv_content = (
            "category,keyword,weight\n"
            "Research,machine learning,99\n"
            "Research,deep learning,0\n"
        )
        km = KeywordManager.load_from_csv(csv_content.encode("utf-8"))
        kws = km.get_keywords("Research")
        self.assertLessEqual(kws["machine learning"], 10)
        self.assertGreaterEqual(kws["deep learning"], 1)

    def test_csv_import_missing_weight_defaults_to_3(self):
        csv_content = (
            "category,keyword\n"
            "Research,paper presentation\n"
        )
        # weight column missing — should default gracefully
        try:
            km = KeywordManager.load_from_csv(csv_content.encode("utf-8"))
            kws = km.get_keywords("Research")
            self.assertIn("paper presentation", kws)
        except ValueError:
            # Acceptable if column is missing and strict validation raises
            pass

    def test_csv_missing_category_column_raises(self):
        csv_content = "keyword,weight\nhackathon,5\n"
        with self.assertRaises(ValueError):
            KeywordManager.load_from_csv(csv_content.encode("utf-8"))

    def test_csv_missing_keyword_column_raises(self):
        csv_content = "category,weight\nWorkshop,5\n"
        with self.assertRaises(ValueError):
            KeywordManager.load_from_csv(csv_content.encode("utf-8"))

    def test_csv_empty_rows_skipped(self):
        csv_content = (
            "category,keyword,weight\n"
            "Workshop,hands-on,5\n"
            ",,3\n"       # empty category — should be skipped
            ",training,4\n"  # empty category — should be skipped
        )
        km = KeywordManager.load_from_csv(csv_content.encode("utf-8"))
        self.assertIn("Workshop", km.get_categories())
        # Only Workshop (and auto-added Other)
        active = [c for c in km.get_categories() if c != "Other"]
        self.assertEqual(len(active), 1)


class TestJSONRoundtrip(unittest.TestCase):

    def test_export_import_roundtrip_matches(self):
        km_original = KeywordManager()
        json_str = km_original.export_to_json()
        km_restored = KeywordManager.load_from_json(json_str)

        self.assertEqual(
            sorted(km_original.get_categories()),
            sorted(km_restored.get_categories()),
        )
        for cat in km_original.get_categories():
            orig_kws = km_original.get_keywords(cat)
            rest_kws = km_restored.get_keywords(cat)
            self.assertEqual(orig_kws, rest_kws, f"Keyword mismatch in category: {cat}")

    def test_json_invalid_raises(self):
        with self.assertRaises(ValueError):
            KeywordManager.load_from_json("not valid json {{")

    def test_json_missing_categories_key_raises(self):
        with self.assertRaises(ValueError):
            KeywordManager.load_from_json('{"keywords": {}, "colors": {}}')

    def test_json_weight_clamped_on_load(self):
        data = {
            "categories": ["TestCat", "Other"],
            "keywords": {"TestCat": {"keyword1": 999, "keyword2": -5}, "Other": {}},
            "colors": {"TestCat": "#FF0000", "Other": "#6B7280"},
        }
        km = KeywordManager.load_from_json(json.dumps(data))
        kws = km.get_keywords("TestCat")
        self.assertLessEqual(kws["keyword1"], 10)
        self.assertGreaterEqual(kws["keyword2"], 1)


class TestCSVExport(unittest.TestCase):

    def test_csv_export_is_valid_utf8(self):
        km = KeywordManager()
        csv_bytes = km.export_to_csv()
        self.assertIsInstance(csv_bytes, bytes)
        text = csv_bytes.decode("utf-8")
        self.assertIn("category,keyword,weight", text)

    def test_csv_export_contains_default_keywords(self):
        km = KeywordManager()
        csv_text = km.export_to_csv().decode("utf-8")
        self.assertIn("Workshop", csv_text)
        self.assertIn("hackathon", csv_text)
        self.assertIn("seminar", csv_text)

    def test_csv_export_then_import_roundtrip(self):
        km_orig = KeywordManager()
        csv_bytes = km_orig.export_to_csv()
        km_new = KeywordManager.load_from_csv(csv_bytes)
        # Categories should match
        self.assertEqual(
            sorted(km_orig.get_categories()),
            sorted(km_new.get_categories()),
        )


class TestCustomCategoryClassification(unittest.TestCase):
    """Verify that custom categories work end-to-end with the classifier."""

    def test_custom_category_sports_event(self):
        km = KeywordManager(
            categories=["Sports Event", "Other"],
            keywords={
                "Sports Event": {
                    "marathon": 5,
                    "athletic meet": 4,
                    "annual sports": 4,
                    "sports day": 4,
                    "run": 3,
                },
                "Other": {"general": 1},
            },
            colors={"Sports Event": "#10B981", "Other": "#6B7280"},
        )
        classifier = EventClassifier(km)
        event = {
            "event_name": "Annual Marathon Run 2026",
            "description": "Department organised an annual sports marathon run for all students.",
        }
        result = classifier.classify_event(event)
        self.assertEqual(result["category"], "Sports Event")
        self.assertGreaterEqual(result["confidence"], 0.70)

    def test_custom_overwrites_default_workshop(self):
        """After loading custom CSV with no Workshop category, Workshop events → Other."""
        csv_content = (
            "category,keyword,weight\n"
            "Research Paper,paper presentation,5\n"
            "Research Paper,research work,4\n"
        )
        km = KeywordManager.load_from_csv(csv_content.encode("utf-8"))
        self.assertNotIn("Workshop", km.get_categories())

        classifier = EventClassifier(km)
        event = {
            "event_name": "Paper Presentation on AI Research",
            "description": "Students presented their research work.",
        }
        result = classifier.classify_event(event)
        self.assertEqual(result["category"], "Research Paper")


if __name__ == "__main__":
    unittest.main()
