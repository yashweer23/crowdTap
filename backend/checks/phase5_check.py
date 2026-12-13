"""Independent, hand-checkable analytics fixtures; never production fallback."""
from copy import deepcopy
from datetime import date, timedelta
import json
import math
import unittest

from app.analytics.explorer import AnalyticsError, describe_dataset


def fixture(values):
    first = date(2020, 1, 1)
    observed = sum(value is not None for value in values)
    return {
        "policy_version": "daily-calendar-v1",
        "requested_range": {"start": first.isoformat(), "end": (first + timedelta(days=len(values) - 1)).isoformat()},
        "observations": [{"date": (first + timedelta(days=i)).isoformat(), "views": value, "missing": value is None} for i, value in enumerate(values)],
        "quality": {"observed_count": observed, "expected_count": len(values),
                    "status": "empty" if not observed else "complete" if observed == len(values) else "partial"},
        "warnings": [],
    }


class AnalyticsChecks(unittest.TestCase):
    def test_complete_summaries_and_growth(self):
        raw = fixture(list(range(1, 61)))
        original = deepcopy(raw)
        result = describe_dataset(raw)
        self.assertEqual(raw, original)
        metrics = result["metrics"]
        self.assertEqual(metrics["total_observed_views"], 1830)
        self.assertEqual(metrics["mean_observed_daily_views"], 30.5)
        self.assertEqual(metrics["median_observed_daily_views"], 30.5)
        self.assertAlmostEqual(metrics["daily_variability"], math.sqrt(3599 / 12))
        self.assertEqual((metrics["peak_views"], metrics["peak_date"], metrics["tied_peak_count"]), (60, "2020-02-29", 1))
        self.assertEqual(result["series"][6]["moving_average_7"], 4)
        self.assertEqual(result["series"][29]["moving_average_30"], 15.5)
        self.assertEqual(result["series"][-1]["moving_average_7"], 57)
        seven, thirty = result["growth"]
        self.assertEqual((seven["current_total"], seven["previous_total"], seven["absolute_change"], seven["percentage_change"]), (399, 350, 49, 14))
        self.assertEqual(seven["current_range"], {"start": "2020-02-23", "end": "2020-02-29"})
        self.assertEqual(seven["previous_range"], {"start": "2020-02-16", "end": "2020-02-22"})
        self.assertEqual((thirty["current_total"], thirty["previous_total"], thirty["absolute_change"]), (1365, 465, 900))
        self.assertAlmostEqual(thirty["percentage_change"], 100 * 900 / 465)

    def test_missing_versus_zero_and_calendar_windows(self):
        result = describe_dataset(fixture([0, None, 2, 4] + [6] * 26))
        self.assertEqual(result["metrics"]["observed_days"], 29)
        self.assertEqual(result["metrics"]["total_observed_views"], 162)
        self.assertAlmostEqual(result["metrics"]["mean_observed_daily_views"], 162 / 29)
        self.assertEqual(result["series"][0]["views"], 0)
        self.assertIsNone(result["series"][1]["views"])
        self.assertIsNone(result["series"][6]["moving_average_7"])
        self.assertEqual(result["series"][6]["moving_average_7_reason"], "missing_days")
        self.assertEqual(result["series"][8]["moving_average_7"], 36 / 7)
        self.assertIsNone(result["series"][29]["moving_average_30"])
        recent_gap = describe_dataset(fixture([1] * 13 + [None]))["growth"][0]
        self.assertEqual(recent_gap["reason"]["code"], "missing_days")
        self.assertIsNone(recent_gap["current_total"])
        self.assertEqual(recent_gap["current_range"]["end"], "2020-01-14")

    def test_short_history_and_zero_baseline(self):
        result = describe_dataset(fixture([0] * 7 + [2] * 7))
        growth = result["growth"][0]
        self.assertTrue(growth["available"])
        self.assertEqual(growth["absolute_change"], 14)
        self.assertIsNone(growth["percentage_change"])
        self.assertEqual(growth["reason"]["code"], "zero_baseline")
        self.assertFalse(result["growth"][1]["available"])
        self.assertEqual(result["growth"][1]["reason"]["code"], "insufficient_history")
        self.assertIsNone(result["series"][5]["moving_average_7"])
        self.assertEqual(describe_dataset(fixture([8]))["metrics"]["daily_variability"], 0)

    def test_empty_constant_ties_and_policy(self):
        empty = describe_dataset(fixture([None] * 7))
        for name in ("total_observed_views", "mean_observed_daily_views", "median_observed_daily_views", "peak_views", "peak_date", "tied_peak_count", "daily_variability"):
            self.assertIsNone(empty["metrics"][name])
        for value in (0, 5):
            result = describe_dataset(fixture([value] * 14))
            self.assertEqual(result["metrics"]["daily_variability"], 0)
            self.assertEqual(result["metrics"]["peak_date"], "2020-01-01")
            self.assertEqual(result["metrics"]["tied_peak_count"], 14)
            self.assertEqual(result["series"][6]["moving_average_7"], value)
            json.dumps(result, allow_nan=False)
        unsupported = fixture([1])
        unsupported["policy_version"] = "unknown-policy"
        with self.assertRaises(AnalyticsError):
            describe_dataset(unsupported)


if __name__ == "__main__":
    unittest.main()
