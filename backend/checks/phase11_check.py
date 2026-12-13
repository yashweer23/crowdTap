"""Two deterministic retrospective lifecycle fixture families."""
import json
import unittest

from app.analytics.lifecycle import analyze_lifecycle, retention_ratio
from checks.phase5_check import fixture


def lifecycle(values):
    result = analyze_lifecycle(fixture(values))
    json.dumps(result, allow_nan=False)
    return result


class LifecycleChecks(unittest.TestCase):
    def test_growth_seasonality_and_temporary_spike(self):
        values = [250+i + [0, 7, 0, 35, 0, 0, 0][i % 7] for i in range(98)]
        values[66] += 350
        r = lifecycle(values)
        self.assertEqual(r["baseline"]["label"], "Sustained growth")
        self.assertEqual(r["seasonality"]["label"], "Weekly pattern present")
        s = r["spike"]
        self.assertEqual(s["label"], "Temporary spike")
        self.assertEqual(s["peak_date"], r["days"][66]["date"])
        self.assertEqual((s["before"]["end"], s["after"]["start"]), (r["days"][65]["date"], r["days"][67]["date"]))
        self.assertAlmostEqual(s["uplift"], 15, delta=2)
        self.assertLess(s["ratio"], .1)
        flat = lifecycle([0]*42)
        self.assertEqual(flat["baseline"]["label"], "Stable attention")
        self.assertIsNone(flat["baseline"]["percentage"])
        self.assertEqual(flat["seasonality"]["label"], "No material weekly pattern")
        self.assertIsNone(retention_ratio(20, 20, 25)[0])

    def test_plateau_followup_and_gap(self):
        values = [100]*64 + [220] + [150]*28
        r = lifecycle(values)
        s = r["spike"]
        self.assertEqual(s["label"], "Elevated attention retained")
        self.assertTrue(r["baseline"]["higher_plateau"])
        self.assertNotEqual(r["baseline"]["label"], "Sustained growth")
        self.assertAlmostEqual(s["ratio"], 50/120, delta=.05)
        shortened = lifecycle(values[:70])["spike"]
        self.assertEqual(shortened["label"], "Insufficient follow-up")
        self.assertEqual(shortened["event"]["start"], s["event"]["start"])
        self.assertGreater(shortened["after"]["future_days"], 0)
        values[74] = None
        gapped = lifecycle(values)
        self.assertIsNone(gapped["days"][74]["adjusted"])
        self.assertEqual(gapped["spike"]["label"], "Insufficient follow-up")
        self.assertEqual(gapped["spike"]["after"]["missing_dates"], [r["days"][74]["date"]])
        self.assertEqual(gapped["spike"]["after"]["future_days"], 0)


if __name__ == "__main__":
    unittest.main()
