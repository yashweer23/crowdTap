"""Known event windows on the weekly-adjusted scale, independent of detector timing."""
from datetime import date, timedelta
import json
import unittest

from app.analytics.decay import analyze_event_window


def window(values, event_length=3):
    dates = [(date(2020, 1, 1)+timedelta(days=i)).isoformat() for i in range(len(values))]
    rows = [dict(date=d, actual=v, adjusted=v) for d,v in zip(dates, values)]
    gap = next((i for i,v in enumerate(values) if v is None), len(values))
    return analyze_event_window(dict(days=rows, events=[dict(start=dates[20], end=dates[19+event_length], direction="spike")],
                                     runs=[dict(start=dates[0], end=dates[gap-1])]))


class DecayChecks(unittest.TestCase):
    def test_known_four_days(self):
        # Preset tolerance: 0.02 day on exact observations.
        r = window([1000]*20 + [1000+4000*2**(-t/4) for t in range(50)])
        self.assertEqual(r["crossing"]["threshold"], 3000)
        self.assertEqual(r["crossing"]["elapsed_days"], 4)
        self.assertEqual(r["selected"]["sample_count"], 43)
        self.assertEqual(r["selected"]["excess"], 4000)
        self.assertEqual(r["fit"]["status"], "Supported estimate")
        self.assertAlmostEqual(r["fit"]["amplitude"], 4000, delta=.05)
        self.assertAlmostEqual(r["fit"]["half_life"], 4, delta=.02)
        self.assertIsNone(r["days"][-1]["fitted"])
        json.dumps(r, allow_nan=False)

    def test_plateau_and_gap(self):
        values = [100]*20 + [220] + [150]*30
        r = window(values, 1)
        self.assertEqual(r["crossing"]["elapsed_days"], 1)
        self.assertIsNone(r["fit"]["half_life"])
        self.assertIn("plateau", r["fit"]["reason"])
        values[25] = None
        cut = window(values, 1)
        self.assertEqual(cut["selected"]["end_reason"], "Missing observation")
        self.assertEqual(cut["selected"]["followup"], 4)
        self.assertEqual(cut["fit"]["status"], "Insufficient follow-up")
        self.assertIsNone(cut["days"][25]["adjusted"])
        self.assertEqual(cut["crossing"]["elapsed_days"], 1)


if __name__ == "__main__":
    unittest.main()
