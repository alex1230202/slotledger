#!/usr/bin/env python3
"""Check numerical replay of the archived holdout by comparing parsed results."""
import argparse
import gzip
import json
from pathlib import Path


def parse(path):
    if path.suffix == ".gz":
        return json.loads(gzip.decompress(path.read_bytes()))
    return json.loads(path.read_bytes())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("reference", type=Path)
    ap.add_argument("replay", type=Path)
    ns = ap.parse_args()
    paths = ("native-checks.json",) + tuple(f"{case}/{name}" for case in ("los", "nlos")
        for name in ("runs.json.gz", "summary.json", "paired.json"))
    for path in paths:
        if parse(ns.reference / path) != parse(ns.replay / path):
            raise SystemExit(f"Replay differs from recorded evidence: {path}")
    print("All seven holdout evidence files match")


if __name__ == "__main__":
    main()
