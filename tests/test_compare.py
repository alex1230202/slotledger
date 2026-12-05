import unittest
from tools.compare import compare
from tools.report import report


class ComparisonTest(unittest.TestCase):
    def setUp(self):
        self.common = dict(edge=220, burst=8, bulk=3, seed=1, offered_sha256="x",
                           rt_miss_pct=10, total_goodput_mbps=5, edge_bulk_mbps=2,
                           rt_edge_miss_pct=20)

    def test_signs(self):
        a = {**self.common, "mode": "AgePf", "strength": 16, "rt_miss_pct": 2,
             "total_goodput_mbps": 4}
        b = {**self.common, "mode": "PF", "strength": 0}
        row, = compare([a, b])
        self.assertEqual(row["miss_delta_pp"], -8)
        self.assertEqual(row["goodput_delta_mbps"], -1)
        self.assertEqual(row["improving_pairs"], 1)

    def test_mismatch(self):
        a = {**self.common, "mode": "AgePf", "strength": 16, "offered_sha256": "y"}
        b = {**self.common, "mode": "PF", "strength": 0}
        with self.assertRaisesRegex(ValueError, "paired"):
            list(compare([a,b]))

    def test_condition_isolation(self):
        a = {**self.common, "mode": "CostPf", "strength": 16, "condition": "NLOS"}
        b = {**self.common, "mode": "PF", "strength": 0, "condition": "LOS"}
        self.assertEqual(list(compare([a,b])), [])
        c = {**a, "mode": "AgePf", "rt_miss_pct": 20}
        row, = compare([a,c,b])
        self.assertEqual((row["candidate"], row["baseline"], row["miss_delta_pp"]),
                         ("CostPf", "AgePf", -10))

    def test_report(self):
        group = {**self.common, "mode": "PF", "strength": 0, "runs": 1,
                 "rt_miss_min": 10, "rt_miss_max": 10}
        rendered = report({"groups":[group], "duration_ms":1200, "deadline_ms":20})
        self.assertEqual(rendered.count("<svg "), 4)
        self.assertIn("10.00%", rendered)
        self.assertNotIn("<script", rendered)


if __name__ == "__main__":
    unittest.main()
