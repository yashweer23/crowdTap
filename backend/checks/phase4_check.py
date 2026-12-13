"""Small labelled fixture checks for the pure preparation policy; no live fallback.
Run from backend/: uv run python -m checks.phase4_check
"""
from copy import deepcopy
import json
import unittest

from app.analytics.preparation import PreparationError, prepare_dataset


def fixture(values):
    """Synthetic test observations only; never used by production retrieval."""
    return {
        "source": {"topic_id": "00000000-0000-0000-0000-000000000001", "page_id": 123,
                   "project": "en.wikipedia", "source_title": "Fixture article", "description": "Test fixture",
                   "article_url": "https://en.wikipedia.org/wiki/Fixture_article", "access": "all-access", "agent": "user", "granularity": "daily"},
        "requested_range": {"start": "2020-01-01", "end": "2020-01-04"},
        "observations": [{"date": day, "views": value, "stale": False, "origin": "cache",
                          "retrieved_at": "2020-02-01T00:00:00Z"} for day, value in values],
        "status": "empty" if not values else "complete" if len(values) == 4 else "partial",
        "freshness": "fresh" if values else "unavailable", "origin": "cache" if values else "none",
        "retrieval": {"requested_at": "2020-02-01T00:00:00Z", "upstream_requests": 0},
        "warnings": [{"code": "fixture_warning", "message": "Labelled fixture warning", "ranges": []}],
    }


class PreparationChecks(unittest.TestCase):
    def test_missing_zero_sort_and_segments(self):
        raw = fixture([("2020-01-04", 7), ("2020-01-01", 0), ("2020-01-02", 2)])
        original = deepcopy(raw)
        result = prepare_dataset(raw)
        self.assertEqual(raw, original)
        self.assertEqual(result["observations"], [
            {"date": "2020-01-01", "views": 0, "missing": False},
            {"date": "2020-01-02", "views": 2, "missing": False},
            {"date": "2020-01-03", "views": None, "missing": True},
            {"date": "2020-01-04", "views": 7, "missing": False},
        ])
        quality = result["quality"]
        self.assertEqual((quality["observed_count"], quality["missing_count"], quality["coverage_percentage"]), (3, 1, 75))
        self.assertEqual(quality["longest_observed_segment"], {"start": "2020-01-01", "end": "2020-01-02", "count": 2})
        self.assertFalse(result["readiness"]["complete_daily_series"]["available"])
        self.assertIn("fixture_warning", [warning["code"] for warning in result["warnings"]])
        raw["observations"][0]["views"] = 999
        self.assertEqual(result["observations"][-1]["views"], 7)
        json.dumps(result, allow_nan=False)

    def test_invalid_counts_and_dates(self):
        for invalid in (True, False, -1, 1.5, 1.0, "2", None, float("nan"), float("inf")):
            with self.subTest(value=repr(invalid)), self.assertRaises(PreparationError):
                prepare_dataset(fixture([("2020-01-01", invalid)]))
        for day in ("2020-02-30", "20200101", "2019-12-31", "2020-01-01T00:00:00Z"):
            with self.subTest(day=day), self.assertRaises(PreparationError):
                prepare_dataset(fixture([(day, 1)]))
        with self.assertRaises(PreparationError):
            prepare_dataset(fixture([("2020-01-01", 1), ("2020-01-01", 2)]))
        mismatched = fixture([("2020-01-01", 1)])
        mismatched["observations"][0]["source_title"] = "Different article"
        with self.assertRaises(PreparationError):
            prepare_dataset(mismatched)

    def test_empty_constant_and_all_zero(self):
        empty = prepare_dataset(fixture([]))
        self.assertEqual(empty["quality"]["status"], "empty")
        self.assertIsNone(empty["quality"]["all_zero"])
        self.assertIsNone(empty["quality"]["constant"])
        self.assertIsNone(empty["quality"]["longest_observed_segment"])
        self.assertFalse(empty["readiness"]["observation_preview"]["available"])
        for value in (0, 5):
            result = prepare_dataset(fixture([(f"2020-01-0{i}", value) for i in range(1, 5)]))
            self.assertTrue(result["quality"]["constant"])
            self.assertEqual(result["quality"]["all_zero"], value == 0)
            self.assertTrue(result["readiness"]["complete_daily_series"]["available"])

    def test_hash_stability_and_content_changes(self):
        raw = fixture([("2020-01-01", 0), ("2020-01-03", 2)])
        baseline = prepare_dataset(raw)["content_hash"]
        same = deepcopy(raw)
        same["observations"].reverse()
        same["source"]["topic_id"] = "00000000-0000-0000-0000-000000000002"
        same["source"]["description"] = "Changed mutable metadata"
        same["retrieval"]["requested_at"] = "2021-01-01T00:00:00Z"
        same["observations"][0]["retrieved_at"] = "2021-01-01T00:00:00Z"
        self.assertEqual(prepare_dataset(same)["content_hash"], baseline)
        for mutation in ("value", "missing", "title", "range"):
            changed = deepcopy(raw)
            if mutation == "value": changed["observations"][0]["views"] = 1
            if mutation == "missing": changed["observations"].append({**changed["observations"][0], "date": "2020-01-02"})
            if mutation == "title": changed["source"]["source_title"] = "Other article"
            if mutation == "range": changed["requested_range"]["end"] = "2020-01-05"
            self.assertNotEqual(prepare_dataset(changed)["content_hash"], baseline)

    def test_complete_but_stale(self):
        raw = fixture([(f"2020-01-0{i}", i) for i in range(1, 5)])
        raw["freshness"], raw["status"] = "stale", "partial"
        raw["observations"][0]["stale"] = True
        result = prepare_dataset(raw)
        self.assertEqual(result["quality"]["status"], "complete")
        self.assertEqual(result["quality"]["freshness"], "stale")
        self.assertEqual(result["quality"]["retrieval_status"], "partial")
        self.assertTrue(result["readiness"]["complete_daily_series"]["available"])


if __name__ == "__main__":
    unittest.main()
