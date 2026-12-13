"""Two synthetic comparison fixtures, used only by these checks."""
import unittest

from app.analytics.comparison import compare_snapshots
from checks.phase5_check import fixture


def snapshot(i, values):
    p = fixture(values)
    p["source"] = dict(project="en.wikipedia", page_id=i, source_title=f"Fixture {i}",
                       access="all-access", agent="user", granularity="daily")
    p["content_hash"] = str(i)
    return dict(id=str(i), policy_version=p["policy_version"], content_hash=str(i), payload=p)


class ComparisonChecks(unittest.TestCase):
    def test_complete(self):
        r = compare_snapshots([snapshot(1, [100]*7 + [110]*7), snapshot(2, [10]*7 + [20]*7)])
        a, b = r["topics"]
        self.assertEqual((r["compared_days"], a["total"], b["total"]), (14, 1470, 210))
        self.assertEqual((a["total_rank"], b["total_rank"]), (1, 2))
        self.assertEqual((a["indexed"][0], a["indexed"][-1], b["indexed"][-1]), (100, 110, 200))
        self.assertAlmostEqual(r["correlations"]["levels"][0][1]["value"], 1)
        self.assertAlmostEqual(b["share"][0], 100/11)
        self.assertAlmostEqual(b["share"][-1], 200/13)
        self.assertEqual([(t["growth"][0]["percentage_change"], t["growth"][0]["absolute_change"],
                           t["growth"][0]["rank"]) for t in (a, b)], [(10, 70, 2), (100, 70, 1)])

    def test_gap_and_constant(self):
        r = compare_snapshots([snapshot(1, [0, 2, None, 4, 7, 8, 8]), snapshot(2, [4]*7)])
        a, b = r["topics"]
        self.assertEqual((a["absolute"][0], a["share"][0], b["share"][0]), (0, 0, 100))
        self.assertEqual((a["absolute"][2], b["absolute"][2], a["share"][2], b["share"][2]), (None, 4, None, None))
        self.assertEqual((r["compared_days"], a["total"], b["total"]), (6, 29, 24))
        self.assertEqual(a["indexed"], [None]*7)
        self.assertEqual(b["indexed"], [100]*7)
        for mode, count in (("levels", 6), ("changes", 4)):
            pair = r["correlations"][mode][0][1]
            self.assertEqual((pair["value"], pair["paired_days"]), (None, count))
            self.assertIn("constant", pair["reason"])
        self.assertAlmostEqual(r["correlations"]["changes"][0][0]["value"], 1)


if __name__ == "__main__":
    unittest.main()
