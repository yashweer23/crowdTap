"""Two deterministic fixtures for cutoff isolation, real fits and uncertainty."""
from copy import deepcopy
import json
import math
import unittest

from app.analytics.forecasting import (
    ETS, LAST, MODELS, SARIMA, WEEKLY, analyze_forecasting, interval_metrics,
)
from checks.phase5_check import fixture


class SelectionChecks(unittest.TestCase):
    def test_weekly_selection_and_leakage(self):
        values = [0, 8, 19, 15, 26, 30, 4] * 18
        original = analyze_forecasting(fixture(values), 30)
        self.assertEqual(original["selection"]["status"], "winner")
        self.assertEqual(original["selection"]["selected_model"], WEEKLY)
        self.assertEqual(original["backtest"]["scores"][WEEKLY]["mae"], 0)
        self.assertGreater(original["selection"]["runner_up_mae"], 0)
        values[-15] += 123
        changed = analyze_forecasting(fixture(values), 30)
        self.assertEqual(changed["backtest"], original["backtest"])
        self.assertEqual(changed["selection"], original["selection"])
        a, b = [deepcopy(result["holdout"]["models"]) for result in (original, changed)]
        self.assertEqual(b[WEEKLY]["points"][-15]["error"], 123)
        self.assertEqual(a[WEEKLY]["scores"]["intervals"]["95"]["covered"], 30)
        self.assertEqual(b[WEEKLY]["scores"]["intervals"]["95"]["covered"], 29)
        for model in MODELS:
            for output in (a[model], b[model]):
                del output["scores"]
                for point in output["points"]:
                    del point["actual"], point["error"]
            self.assertEqual(a[model], b[model])

    def test_statistical_models_intervals_and_gaps(self):
        values = [45 + i + [1, 0, 7, 3, 5, 21, 11][i % 7] + ((i*17 + i*i) % 13) for i in range(168)]
        data = analyze_forecasting(fixture(values), 7)
        json.dumps(data, allow_nan=False)
        for model in (ETS, SARIMA):
            output = data["forward"]["models"][model]
            self.assertIsNone(output["reason"], output["reason"])
            self.assertEqual(len(output["points"]), 7)
            self.assertTrue(all(p["bounds"] for p in output["points"]))
            self.assertIsNone(data["backtest"]["scores"][model]["reason"])
        for window in data["backtest"]["windows"] + [data["holdout"], data["forward"]]:
            for output in window["models"].values():
                for point in output["points"]:
                    p = point["prediction"]
                    self.assertTrue(math.isfinite(p) and p >= 0)
                    if bounds := point["bounds"]:
                        small, large = bounds["80"], bounds["95"]
                        self.assertTrue(0 <= large["lower"] <= small["lower"] <= p <= small["upper"] <= large["upper"])
                    else:
                        self.assertTrue(point["interval_reason"])
        evidence = [
            {"actual": 0, "bounds": {"80": {"lower": 0, "upper": 2}, "95": {"lower": 0, "upper": 3}}},
            {"actual": 8, "bounds": {"80": {"lower": 2, "upper": 6}, "95": {"lower": 1, "upper": 8}}},
            {"actual": 3, "bounds": None},
        ]
        levels = interval_metrics(evidence)
        for level, rate, width in [("80", 0.5, 3), ("95", 1, 5)]:
            score = levels[level]
            self.assertEqual((score["denominator"], score["targets"], score["coverage"], score["mean_width"]),
                             (2, 3, rate, width))
        short = analyze_forecasting(fixture(values[:49]), 7)
        self.assertEqual(short["selection"]["shared_origins"], 5)
        for model in (ETS, SARIMA):
            self.assertIn(model, short["selection"]["excluded"])
            self.assertIsNone(short["backtest"]["scores"][model]["mae"])
        for model in (LAST, WEEKLY):
            self.assertEqual(short["backtest"]["scores"][model]["origins"], 5)
            self.assertEqual(len(short["forward"]["models"][model]["points"]), 7)
        self.assertIsNone(short["backtest"]["windows"][0]["models"][WEEKLY]["points"][0]["bounds"])


if __name__ == "__main__":
    unittest.main()
