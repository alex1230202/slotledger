#!/usr/bin/env python3
"""Render the 10 Mb/s-per-bulk-UE NLOS holdout overview as a GitHub-ready SVG."""
import argparse
import json
from pathlib import Path
from report import COLORS


def preview(doc):
    modes = ("PF", "AgePf", "CostPf", "Qos")
    scenarios = {
        edge: {r["mode"]: r for r in doc["groups"] if r["edge"] == edge and r["bulk"] == 10}
        for edge in (220, 360)
    }
    header = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 358" role="img" aria-label="SlotLedger holdout, 220 and 360 metres">
<title>SlotLedger · NLOS scheduling holdout</title>
<rect width="960" height="358" rx="20" fill="#101e30"/>
<g fill="#e9f3ff" font-family="system-ui,sans-serif">
<text x="31" y="42" font-size="26" font-weight="700">SlotLedger / NLOS holdout</text>
<text x="32" y="67" font-size="13" fill="#b7c9df">10 Mb/s per bulk UE · 10 ms deadline · 8 paired seeds per point</text>"""
    lines = [header]
    for panel, (field, max_value, label, unit) in enumerate((
            ("rt_miss_pct", 100, "Real-time packets not delivered on time", "%"),
            ("total_goodput_mbps", 20, "Cell UDP goodput", " Mb/s"))):
        x = 32 + panel * 466
        lines.append(f'<rect x="{x}" y="89" width="430" height="245" rx="13" fill="#1c3048"/>')
        lines.append(f'<text x="{x+14}" y="117" font-size="15" font-weight="600">{label}</text>')
        for idx, (edge, rows) in enumerate(scenarios.items()):
            y = 141 + idx * 94
            lines.append(f'<text x="{x+14}" y="{y}" font-size="12">{edge} m</text>')
            for i, mode in enumerate(modes):
                at = y+16+i*17
                value = rows[mode][field]
                size = value / max_value * 233
                # Give age methods a brighter ramp than their light-background plot colors.
                ink = {"AgePf":"#48c798","CostPf":"#e88d65"}.get(mode, COLORS[mode])
                lines.append(f'<text x="{x+14}" y="{at+3}" font-size="11">{mode.replace("Pf","PF").replace("Qos","QoS")}</text>')
                lines.append(f'<rect x="{x+74}" y="{at-6}" width="{size:.2f}" height="10" rx="4" fill="{ink}"/>')
                lines.append(f'<text x="{x+82+size:.2f}" y="{at+3}" font-size="11">{value:.2f}{unit}</text>')
    return '\n'.join(lines) + "\n</g></svg>\n"


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("summary", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    a.out.write_text(preview(json.loads(a.summary.read_text())), encoding="utf-8")
