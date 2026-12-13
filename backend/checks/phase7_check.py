"""Two deterministic in-memory weekly patterns. No network or database."""
import json
import unittest

from app.analytics.anomalies import analyze_anomalies
from checks.phase5_check import fixture


class WeeklyChecks(unittest.TestCase):
    def test_weekly_saturdays(self):
        # 2020-01-01 is Wednesday. Saturdays normally exceed the other weekdays.
        values = [80, 75, 90, 150, 100, 70, 85] * 12
        normal = analyze_anomalies(fixture(values))
        self.assertEqual(normal["events"], [])
        self.assertEqual(normal["weekday_profile"][5], {"weekday": "Saturday", "count": 12, "median": 150})
        values[31] += 200
        values[54] -= 60
        result = analyze_anomalies(fixture(values))
        self.assertEqual(result["eligible_days"], 84)
        self.assertEqual([(e["representative_date"], e["direction"]) for e in result["events"]],
                         [("2020-02-01", "spike"), ("2020-02-24", "drop")])
        for row in result["days"]:
            self.assertEqual(row["trend"] + row["seasonal"], row["expected"])
            self.assertEqual(row["actual"] - row["expected"], row["residual"])
        json.dumps(result, allow_nan=False)

    def test_flat_run_and_gap(self):
        values = [0]*3 + [None] + [20]*42
        values[25] += 80
        result = analyze_anomalies(fixture(values))
        self.assertEqual((result["observed_days"], result["eligible_days"]), (45, 42))
        self.assertEqual([r["actual"] for r in result["days"][:4]], [0, 0, 0, None])
        for row in result["days"][:4]:
            for key in ("trend", "seasonal", "residual", "expected", "robust_score", "direction"):
                self.assertIsNone(row[key])
        self.assertEqual(len(result["events"]), 1)
        event = result["events"][0]
        self.assertEqual((event["start"], event["end"], event["direction"], event["detection_rule"]),
                         ("2020-01-26", "2020-01-26", "spike", "absolute_relative_fallback"))
        self.assertIsNone(result["days"][25]["robust_score"])
        self.assertAlmostEqual(event["difference"], 80)


if __name__ == "__main__":
    unittest.main()
