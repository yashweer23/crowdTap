"""Two deterministic fixtures. Date tolerance fixed before running: two calendar days."""
from dataclasses import replace
from datetime import date
import json
import unittest

from app.analytics.change_points import Policy, analyze_change_points
from checks.phase5_check import fixture

TOLERANCE = 2


class ChangeChecks(unittest.TestCase):
    def check_boundary(self, result, day, kind):
        self.assertEqual(len(result["findings"]), 1)
        finding = result["findings"][0]
        index = (date.fromisoformat(finding["date"]) - date(2020, 1, 1)).days
        self.assertLessEqual(abs(index - day), TOLERANCE)
        self.assertEqual((finding["change_type"], finding["direction"]), (kind, "up"))
        self.assertEqual(finding["after"]["start"], finding["date"])
        json.dumps(result, allow_nan=False)
        return finding

    def test_saturdays_spike_step(self):
        values = [80 + 30*(i % 7 == 3) + 60*(i >= 49) for i in range(98)]
        values[23] += 1000
        payload = fixture(values)
        policy = Policy()
        normal = self.check_boundary(analyze_change_points(payload), 49, "level_shift")
        stricter = self.check_boundary(analyze_change_points(payload, replace(policy, min_gain_fraction=0.21)), 49, "level_shift")
        self.assertEqual(normal["date"], stricter["date"])
        self.assertAlmostEqual(normal["level"]["difference"], 60, delta=3)

    def test_slope_gap_short_run(self):
        values = [20+i+3*max(0, i-42) for i in range(91)] + [None] + [0]*12
        result = analyze_change_points(fixture(values))
        finding = self.check_boundary(result, 42, "trend_change")
        self.assertAlmostEqual(finding["trend"]["difference"], 3, delta=0.2)
        self.assertEqual((result["eligible_days"], result["observed_days"]), (91, 103))
        self.assertEqual(finding["after"]["end"], result["days"][90]["date"])
        self.assertEqual([d["actual"] for d in result["days"][91:]], [None]+[0]*12)
        self.assertTrue(all(d["baseline"] is None and d["unavailable_reason"] for d in result["days"][91:]))


if __name__ == "__main__":
    unittest.main()
