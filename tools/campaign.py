#!/usr/bin/env python3
"""Run paired, independently seeded 5G-LENA jobs and validate packet accounting."""
import argparse
import concurrent.futures as cf
import csv
import hashlib
import json
import math
import statistics
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

START_US = 400_000
NAMES = ("bulk_near", "bulk_edge", "rt_near", "rt_edge")
FIELDS = ["flow", "seq", "tx_us", "rx_us", "udp_bytes"]


def ratio(n, d):
    if not d:
        raise ValueError("empty denominator")
    return n / d


def q95(xs):
    return sorted(xs)[math.ceil(0.95 * len(xs)) - 1] if xs else None


def analyse(path, duration, deadline):
    stop = START_US + duration * 1000
    packet = [[] for _ in NAMES]
    offered = hashlib.sha256()
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            raise ValueError("invalid CSV header")
        last = -1
        for row in reader:
            if None in row or None in row.values():
                raise ValueError("malformed CSV row")
            flow, seq, tx, rx, nbytes = (int(row[k]) for k in FIELDS)
            if not 0 <= flow < len(packet) or flow < last:
                raise ValueError("invalid flow order")
            last = flow
            if seq != len(packet[flow]) or not START_US <= tx < stop:
                raise ValueError("invalid sequence number or transmit time")
            if packet[flow] and tx <= packet[flow][-1][0]:
                raise ValueError("non-increasing send time")
            if nbytes != (1200 if flow < 2 else 180) or rx != -1 and rx < tx:
                raise ValueError("inconsistent packet data")
            packet[flow].append((tx, rx, nbytes))
            offered.update(f"{flow},{seq},{tx},{nbytes}\n".encode())
    if any(not f for f in packet):
        raise ValueError("missing required input flow")
    stats = {}
    for name, records in zip(NAMES, packet):
        delays = [rx - tx for tx, rx, _ in records if rx != -1]
        good = sum(rx != -1 and rx - tx <= deadline * 1000 for tx, rx, _ in records)
        goodput = sum(nb for _, rx, nb in records if 0 <= rx < stop) * 8 / (duration * 1000)
        stats[name] = dict(sent=len(records), received=len(delays), on_time=good,
                           late=len(delays) - good, undelivered=len(records) - len(delays),
                           goodput_mbps=goodput,
                           received_p95_ms=q95(delays) / 1000 if delays else None)
    rt = [stats[n] for n in NAMES[2:]]
    tx, good = sum(x["sent"] for x in rt), sum(x["on_time"] for x in rt)
    rate = [stats[n]["goodput_mbps"] for n in NAMES[:2]]
    return dict(offered_sha256=offered.hexdigest(), flows=stats, rt_sent=tx, rt_miss=tx-good,
                rt_miss_pct=100 * ratio(tx-good, tx),
                rt_edge_miss_pct=100 * (1 - ratio(rt[1]["on_time"], rt[1]["sent"])),
                total_goodput_mbps=sum(x["goodput_mbps"] for x in stats.values()),
                edge_bulk_mbps=rate[1],
                bulk_fairness=(sum(rate)**2 / (2 * sum(x*x for x in rate))
                               if any(rate) else None))


@dataclass(frozen=True)
class Job:
    mode: str
    bulk: float
    seed: int
    edge: float
    burst: int
    strength: float

    def args(self):
        return [f"--{k}={v}" for k, v in vars(self).items()]


def poll(exe, folder, job, duration, deadline, specimen, condition="LOS", min_mcs=3):
    name = f"{job.mode}-{job.bulk:g}-{job.seed}-{job.edge:g}-{job.burst}-{job.strength:g}"
    path = folder / (name + ".csv")
    cmd = [exe, *job.args(), f"--csv={path}", f"--duration={duration}", f"--deadline={deadline}", f"--condition={condition}", f"--minMcs={min_mcs}"]
    p = subprocess.run(cmd, cwd=folder, text=True, capture_output=True, timeout=240)
    if p.returncode:
        raise RuntimeError(f"{name} failed ({p.returncode}): {p.stdout}\n{p.stderr}")
    data = analyse(path, duration, deadline)
    if specimen and specimen == (job.mode, job.bulk, job.seed, job.edge, job.burst, job.strength):
        specimen_data = path.read_bytes()
    else:
        specimen_data = b""
    path.unlink()
    return {**vars(job), "condition": condition, "min_mcs": min_mcs, **data}, specimen_data


def verify_pairs(rows):
    pairs = {}
    for row in rows:
        key = (row.get("condition", "LOS"), row["bulk"], row["seed"], row["edge"], row["burst"])
        old = pairs.setdefault(key, row["offered_sha256"])
        if old != row["offered_sha256"]:
            raise ValueError(f"offered traffic diverges: {key}")


def aggregate(rows):
    group = {}
    for r in rows:
        group.setdefault((r["edge"], r["burst"], r["bulk"], r["mode"], r["strength"]), []).append(r)
    lines = []
    for (edge, burst, bulk, mode, strength), seq in sorted(group.items()):
        misses = [r["rt_miss_pct"] for r in seq]
        line = dict(edge=edge, burst=burst, bulk=bulk, mode=mode, strength=strength,
                    runs=len(seq), rt_miss_pct=round(statistics.mean(misses), 6),
                    rt_miss_min=round(min(misses), 6), rt_miss_max=round(max(misses), 6))
        for k in ("rt_edge_miss_pct", "total_goodput_mbps", "edge_bulk_mbps", "bulk_fairness"):
            vs = [r[k] for r in seq if r[k] is not None]
            line[k] = round(statistics.mean(vs), 6) if vs else None
        lines.append(line)
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("exe", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--loads", default="1,3,6,10,16")
    ap.add_argument("--seeds", default="101,102,103,104,105")
    ap.add_argument("--edges", default="220")
    ap.add_argument("--burst", default=8, type=int)
    ap.add_argument("--strengths", default="16")
    ap.add_argument("--modes", default="RR,PF,Qos,AgePf")
    ap.add_argument("--condition", choices=["LOS","NLOS"], default="LOS")
    ap.add_argument("--min-mcs", type=int, choices=range(13), default=3)
    ap.add_argument("--deadline", default=20, type=float)
    ap.add_argument("--duration", default=1200, type=int)
    ap.add_argument("--jobs", default=4, type=int)
    ns = ap.parse_args()
    unique = lambda typ, s: list(dict.fromkeys(map(typ, s.split(","))))
    jobs = [Job(m, l, s, e, ns.burst, a) for e in unique(float, ns.edges)
            for l in unique(float, ns.loads) for s in unique(int, ns.seeds)
            for m in unique(str, ns.modes)
            for a in (unique(float, ns.strengths) if m in {"AgePf", "CostPf"} else [0.0])]
    ns.out.mkdir(parents=True, exist_ok=True)
    exe = str(ns.exe.resolve(strict=True))
    with tempfile.TemporaryDirectory(prefix="nr-campaign-") as tmp, \
         cf.ThreadPoolExecutor(max_workers=ns.jobs) as pool:
        rows = []
        work = [pool.submit(poll, exe, Path(tmp), j, ns.duration, ns.deadline,
                            ("AgePf", 6, 101, 220, ns.burst, 16), ns.condition, ns.min_mcs) for j in jobs]
        for i, f in enumerate(cf.as_completed(work), 1):
            row, specimen = f.result()
            rows.append(row)
            if specimen:
                (ns.out / "sample-packets.csv").write_bytes(specimen)
            if i % 10 == 0 or i == len(work):
                print(f"{i}/{len(work)} complete", flush=True)
    verify_pairs(rows)
    rows.sort(key=lambda x: (x["edge"], x["burst"], x["bulk"], x["mode"], x["strength"], x["seed"]))
    summary = aggregate(rows)
    with (ns.out / "summary.csv").open("w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(summary[0]))
        wr.writeheader()
        wr.writerows(summary)
    for name, data in (("runs", rows), ("summary", {"deadline_ms": ns.deadline,
                                                   "duration_ms": ns.duration, "condition": ns.condition, "min_mcs": ns.min_mcs,
                                                   "groups": summary})):
        (ns.out / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    main()
