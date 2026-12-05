#!/usr/bin/env python3
"""Print paired AgePF-minus-PF / AgePF-minus-QoS on-time and goodput deltas."""
import argparse
import json
import gzip
import statistics
from collections import defaultdict
from pathlib import Path


def compare(rows):
    keyed = {}
    for r in rows:
        key = (r.get("condition", "LOS"), r["edge"], r["burst"], r["bulk"], r["seed"], r["mode"], r["strength"])
        if key in keyed:
            raise ValueError("duplicate campaign setting")
        keyed[key] = r
    pairs = defaultdict(list)
    for key, new in keyed.items():
        condition, edge, burst, load, seed, mode, gain = key
        if mode not in {"AgePf", "CostPf"}:
            continue
        for baseline in ("PF", "Qos", "RR", "AgePf") if mode == "CostPf" else ("PF", "Qos", "RR"):
            old = keyed.get((condition, edge, burst, load, seed, baseline, gain if baseline == "AgePf" else 0))
            if old is None:
                continue
            if old["offered_sha256"] != new["offered_sha256"]:
                raise ValueError("not a paired comparison")
            dif = tuple(new[k]-old[k] for k in ("rt_miss_pct", "total_goodput_mbps",
                                               "edge_bulk_mbps", "rt_edge_miss_pct"))
            pairs[condition, edge, burst, load, gain, mode, baseline].append(dif)
    for key, ds in sorted(pairs.items()):
        condition, edge, burst, load, gain, mode, baseline = key
        delay, goodput, edge_bulk, edge_delay = zip(*ds)
        yield dict(condition=condition, edge=edge, burst=burst, bulk=load, gain=gain, candidate=mode, baseline=baseline,
                   pairs=len(ds), miss_delta_pp=statistics.mean(delay),
                   miss_delta_min_pp=min(delay), miss_delta_max_pp=max(delay),
                   improving_pairs=sum(d < 0 for d in delay),
                   goodput_delta_mbps=statistics.mean(goodput),
                   edge_bulk_delta_mbps=statistics.mean(edge_bulk),
                   edge_miss_delta_pp=statistics.mean(edge_delay))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("runs", type=Path)
    a = p.parse_args()
    raw = gzip.decompress(a.runs.read_bytes()) if a.runs.suffix == ".gz" else a.runs.read_bytes()
    print(json.dumps(list(compare(json.loads(raw))), indent=2))


if __name__ == "__main__":
    main()
