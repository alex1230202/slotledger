#!/usr/bin/env python3
"""Native smoke test: check the zero-gain control and deterministic replay."""
import argparse
import json
import tempfile
from pathlib import Path

from campaign import Job, poll, verify_pairs


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("exe", type=Path)
    p.add_argument("result", type=Path, nargs="?")
    ns = p.parse_args()
    exe = str(ns.exe.resolve(strict=True))
    base = dict(bulk=6., seed=19, edge=220., burst=8)
    with tempfile.TemporaryDirectory() as d:
        configs = [("PF", 0), ("AgePf", 0), ("AgePf", 16),
                   ("AgePf", 16), ("RR", 0), ("Qos", 0)]
        results = []
        for mode, strength in configs:
            key = (mode, base["bulk"], base["seed"], base["edge"], base["burst"], strength)
            result, raw = poll(exe, Path(d), Job(mode=mode, strength=strength, **base),
                               600, 20, key)
            results.append((result, raw))
        verify_pairs([r for r, _ in results])
        assert results[0][1] == results[1][1], "Zero strength did not collapse to upstream PF"
        assert results[2][1] == results[3][1], "Same-seed native replay was not byte-identical"
        assert results[0][1] != results[2][1], "Candidate did not change any deliveries"
        assert all(sum(f["received"] for f in r["flows"].values()) > 0 for r, _ in results)
        shadow = dict(bulk=10., seed=19, edge=360., burst=28)
        new_results = []
        for mode, strength in [("PF", 0), ("CostPf", 0), ("AgePf", 16),
                               ("CostPf", 16), ("CostPf", 16)]:
            key = (mode, shadow["bulk"], shadow["seed"], shadow["edge"], shadow["burst"], strength)
            new_results.append(poll(exe, Path(d), Job(mode=mode, strength=strength, **shadow),
                                    600, 10, key, "NLOS"))
        verify_pairs([r for r, _ in new_results])
        assert new_results[0][1] == new_results[1][1], "Zero guarded strength did not collapse to PF"
        assert new_results[3][1] == new_results[4][1], "Guarded replay was not byte-identical"
        assert new_results[2][1] != new_results[3][1], "No change vs. unguarded AgePF"
        checks = {
            "zero_strength_vs_pf_byte_identical": True,
            "same_seed_repeat_byte_identical": True,
            "candidate_changes_delivery_trace": True,
            "paired_offered_traffic": True,
            "rr_and_qos_smoke": True,
            "guarded_zero_strength_vs_pf_byte_identical": True,
            "guarded_repeat_byte_identical": True,
            "guarded_changes_delivery_trace": True,
            "observations": [r for r, _ in results + new_results],
        }
        print("8 native checks passed")
        if ns.result:
            ns.result.write_text(json.dumps(checks, indent=2) + "\n")


if __name__ == "__main__":
    main()
