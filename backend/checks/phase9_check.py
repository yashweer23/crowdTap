"""Two small in-memory fixtures. Expectations calculated independently."""
import math
import unittest

from app.analytics.forecasting import LAST, WEEKLY, analyze_forecasting
from checks.phase5_check import fixture


class BaselineChecks(unittest.TestCase):
    def test_repeating_week_and_holdout_leakage(self):
        pattern = [0, 20, 3, 1, 7, 14, 2]
        data = pattern * 18
        run = analyze_forecasting(fixture(data), 30)
        self.assertEqual([p["prediction"] for p in run["forward"]["models"][WEEKLY]["points"]], (pattern*5)[:30])
        scores = run["backtest"]["scores"][WEEKLY]
        self.assertEqual((scores["mae"], scores["rmse"], scores["mase"], scores["scaled_predictions"]), (0, 0, None, 0))
        old = run["holdout"]
        self.assertEqual(old["scale"]["value"], 0)
        data[-15] += 123
        new = analyze_forecasting(fixture(data), 30)["holdout"]
        self.assertEqual(old["origin"], new["origin"])
        for model in (LAST, WEEKLY):
            a, b = (w["models"][model]["points"] for w in (old, new))
            self.assertEqual([p["prediction"] for p in a], [p["prediction"] for p in b])
            self.assertEqual(b[-15]["error"] - a[-15]["error"], 123)

    def test_weekly_drift_gap_and_holdout(self):
        data = [i + shift for shift in (0, 1, 2, 3, 6, 16) for i in range(7)]
        data[9] = None
        run = analyze_forecasting(fixture(data), 7)
        back = run["backtest"]
        self.assertEqual((back["scored_origins"], back["skipped_count"]), (2, 2))
        self.assertEqual(run["history"][0]["actual"], 0)
        self.assertIsNone(run["history"][9]["actual"])
        scores = back["scores"][WEEKLY]
        # Earlier windows have 7 errors of +1 then 7 of +3, each origin's scale is 1.
        self.assertEqual((scores["mae"], scores["rmse"], scores["mase"], scores["scaled_predictions"]),
                         (2, math.sqrt(5), 2, 14))
        self.assertEqual(run["holdout"]["models"][WEEKLY]["scores"]["mae"], 10)
        self.assertLess(back["windows"][-1]["end"], run["holdout"]["start"])
        short = analyze_forecasting(fixture(data[:14]), 7)
        self.assertEqual(short["forward"]["primary_model"], LAST)
        self.assertTrue(short["forward"]["reason"])
        missing_end = analyze_forecasting(fixture(data[:-1] + [None]), 7)
        self.assertIsNone(missing_end["forward"]["primary_model"])
        self.assertGreater(missing_end["backtest"]["scored_origins"], 0)


if __name__ == "__main__":
    unittest.main()
