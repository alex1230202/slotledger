import tempfile
import unittest
from pathlib import Path

from tools.campaign import analyse, aggregate, verify_pairs


class MetricsTest(unittest.TestCase):
    default = """flow,seq,tx_us,rx_us,udp_bytes
0,0,401000,402000,1200
1,0,401000,510000,1200
2,0,401000,421000,180
2,1,402000,422001,180
3,0,402000,-1,180
"""

    def run_csv(self, s):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "trace.csv")
            p.write_text(s)
            return analyse(p, 100, 20)

    def test_conservation(self):
        result = self.run_csv(self.default)
        self.assertEqual((result["rt_sent"], result["rt_miss"]), (3, 2))
        self.assertEqual(result["flows"]["rt_near"]["on_time"], 1)
        self.assertEqual(result["flows"]["rt_near"]["late"], 1)
        self.assertEqual(result["flows"]["rt_edge"]["undelivered"], 1)
        self.assertIsNone(result["flows"]["rt_edge"]["received_p95_ms"])

    def test_drain_excluded_from_goodput(self):
        r = self.run_csv(self.default)
        self.assertEqual(r["flows"]["bulk_edge"]["received"], 1)
        self.assertEqual(r["flows"]["bulk_edge"]["goodput_mbps"], 0)
        self.assertEqual(r["bulk_fairness"], 0.5)

    def test_different_receive_schedule_is_paired(self):
        a = self.run_csv(self.default)
        b = self.run_csv(self.default.replace("421000", "-1"))
        self.assertEqual(a["offered_sha256"], b["offered_sha256"])
        self.assertNotEqual(a["rt_miss"], b["rt_miss"])

    def test_input_drift_is_rejected(self):
        def row(trace):
            return {**self.run_csv(trace), "bulk": 1, "seed": 1, "edge": 220, "burst": 8}
        with self.assertRaisesRegex(ValueError, "diverges"):
            verify_pairs([row(self.default), row(self.default.replace("402000,-1", "403000,-1"))])

    def test_bad_records_are_rejected(self):
        cases = [("2,1,402", "2,9,402"), ("421000,", "400000,"),
                 ("3,0,402000,-1,180", "3,0,402000,-1,1200"),
                 ("3,0,402000,-1,180\n", "")]
        for before, after in cases:
            with self.subTest(case=before), self.assertRaises(ValueError):
                self.run_csv(self.default.replace(before, after))

    def test_aggregation_per_seed(self):
        b = {**self.run_csv(self.default), "edge": 220, "burst": 8, "bulk": 3,
             "mode": "PF", "strength": 0}
        x = aggregate([b, {**b, "rt_miss_pct": 0}])[0]
        self.assertEqual(x["runs"], 2)
        self.assertAlmostEqual(x["rt_miss_pct"], 100 / 3, places=5)


if __name__ == "__main__":
    unittest.main()
