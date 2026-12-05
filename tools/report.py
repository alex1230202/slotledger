#!/usr/bin/env python3
"""Render an offline campaign report; no JavaScript or third-party dependencies."""
import argparse
import html
import json
import math
from pathlib import Path

COLORS = {"RR":"#64748b","PF":"#1f59a4","Qos":"#9261c6","AgePf":"#007c62","CostPf":"#bf522c"}
LABELS = {"RR":"轮询 RR","PF":"比例公平 PF","Qos":"内置 QoS","AgePf":"等待加权 AgePF","CostPf":"信道门控 CostPF"}


def chart(rows, field, label, pct=False):
    esc = html.escape
    loads = sorted({r["bulk"] for r in rows})
    vals = [r[field] for r in rows if r[field] is not None]
    mx = 100 if pct else max(1, math.ceil(max(vals or [0])))
    X = lambda x: 64 + (x-loads[0]) * 550 / (loads[-1]-loads[0] or 1)
    Y = lambda y: 235 - y * 197 / mx
    out = [f'<svg viewBox="0 0 660 277" role="img" aria-label="{esc(label)}">',
           f'<title>{esc(label)}</title>',
           f'<text x="64" y="23" class="axis">{esc(label)}</text>']
    for i in range(5):
        tick = mx*i/4
        y = Y(tick)
        out.append(f'<path class="grid" d="M64 {y}H614"/><text class="axis" x="56" y="{y+4}" text-anchor="end">{tick:g}</text>')
    for x in loads:
        out.append(f'<text class="axis" text-anchor="middle" x="{X(x)}" y="254">{x:g}</text>')
    out.append('<text class="axis" text-anchor="middle" x="340" y="274">每个大流量用户的送入负载 (Mb/s)</text>')
    for mode in COLORS:
        group = sorted([r for r in rows if r["mode"] == mode and r[field] is not None], key=lambda r: r["bulk"])
        for strength in sorted({r["strength"] for r in group}):
            subset = [r for r in group if r["strength"] == strength]
            points = " ".join(f'{X(r["bulk"]):.2f},{Y(r[field]):.2f}' for r in subset)
            out.append(f'<polyline points="{points}" stroke="{COLORS[mode]}" fill="none" stroke-width="2.8"/>')
            for r in subset:
                name = LABELS[mode] + (f" (gain={strength:g})" if mode in {"AgePf","CostPf"} else "")
                title = esc(f'{name} · {r["bulk"]:g} Mb/s: {r[field]:.2f}')
                out.append(f'<circle tabindex="0" cx="{X(r["bulk"]):.2f}" cy="{Y(r[field]):.2f}" r="4.5" fill="{COLORS[mode]}"><title>{title}</title></circle>')
    return "".join(out) + "</svg>"


def report(doc):
    reveal = []
    cases = sorted({(r["edge"], r["burst"]) for r in doc["groups"]})
    for edge, burst in cases:
        rows = [r for r in doc["groups"] if (r["edge"],r["burst"]) == (edge,burst)]
        rows.sort(key=lambda r: (r["bulk"], list(COLORS).index(r["mode"]), r["strength"]))
        plots = "".join(f'<div class="plot">{chart(rows,k,t,p)}</div>' for k,t,p in (
            ("rt_miss_pct","实时包未按时交付 (%)",True),
            ("total_goodput_mbps","小区 UDP 有效吞吐 (Mb/s)",False),
            ("edge_bulk_mbps","边缘大流量用户吞吐 (Mb/s)",False),
            ("rt_edge_miss_pct","边缘实时包未按时交付 (%)",True),
        ))
        cells = []
        for r in rows:
            name = LABELS[r["mode"]]
            if r["mode"] in {"AgePf","CostPf"}:
                name += f' · {r["strength"]:g}'
            cells.append("<tr>"+"".join(f"<td>{x}</td>" for x in (
                f'{r["bulk"]:g}', name, r["runs"], f'{r["rt_miss_pct"]:.2f}%',
                f'{r["rt_miss_min"]:.2f}–{r["rt_miss_max"]:.2f}%',
                f'{r["rt_edge_miss_pct"]:.2f}%', f'{r["total_goodput_mbps"]:.2f}',
                f'{r["edge_bulk_mbps"]:.2f}',
            ))+"</tr>")
        reveal.append(f'''<section><h2>边缘距离 {edge:g} m · 每次实时突发 {burst} 包</h2>
        <div class="plots">{plots}</div><details><summary>查看全部数值</summary><div class="scroll">
        <table><thead><tr><th>每路负载<br>Mb/s</th><th>调度</th><th>种子数</th><th>未按时</th>
        <th>种子范围</th><th>边缘未按时</th><th>总吞吐<br>Mb/s</th><th>边缘大流吞吐<br>Mb/s</th>
        </tr></thead><tbody>{''.join(cells)}</tbody></table></div></details></section>''')
    legend = "".join(f'<li><i style="background:{v}"></i>{LABELS[k]}</li>' for k,v in COLORS.items())
    return f'''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SlotLedger · 5G NR 下行调度实验</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;color:#162337;background:#f2f5f9;font:16px/1.6 system-ui,sans-serif}}
main{{max-width:1150px;padding:28px;margin:auto}}header{{border-radius:24px;background:#142c46;color:#f6fbff;padding:clamp(20px,4vw,44px)}}
h1,h2,p{{margin:0 0 10px}}h1{{line-height:1.15;font-size:clamp(30px,6vw,55px)}}small{{letter-spacing:.15em;color:#9cdbcd}}
header p{{color:#dae8f3;margin-top:16px}}.legend{{display:flex;gap:12px 22px;flex-wrap:wrap;padding:0;margin:22px 0;list-style:none}}
i{{display:inline-block;width:10px;height:10px;border-radius:100%;margin-right:.45em}}
.plots{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}}
.plot,details,footer{{background:white;border:1px solid #dfe8f0;border-radius:16px;padding:10px;}}
svg{{width:100%;display:block}}.axis{{fill:#334155;font-size:13px}}.grid{{stroke:#e0e7ef}}
section{{margin:26px 0}}details{{margin-top:12px;padding:14px}}summary{{cursor:pointer}}
.scroll{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;min-width:700px;font-size:.9rem;text-align:right}}
td,th{{padding:8px;border-bottom:1px solid #e2e8f0}}th{{color:#334155}}tr:nth-child(even){{background:#f5f8fb}}
footer{{padding:18px}}@media(max-width:680px){{main{{padding:14px}}.plots{{grid-template-columns:1fr}}}}
</style><main><header><small>5G-LENA / NS-3 · PACKET-LEVEL SIMULATION</small>
<h1>SlotLedger</h1><p>同一小区里的实时小包与大流量下载，怎样分享下行资源？</p>
<p>同种子对照 · {doc["deadline_ms"]:g} ms 应用截止时间 · {doc["duration_ms"]:g} ms 发包窗口 · {html.escape(doc.get("condition", "LOS"))} · 合成业务</p>
</header><ul class="legend">{legend}</ul>{''.join(reveal)}
<footer><strong>读图提示</strong><p>未按时交付包含超时接收和未收到，分母为全部实时发包。吞吐只计发包窗口内接收的 UDP 数据。图上是不同种子等权平均；数值表同时给出种子最小和最大值。模拟不代表现网、运营商设备或 3GPP 认证结果。</p></footer>
</main></html>'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("summary", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    a.out.write_text(report(json.loads(a.summary.read_text())), encoding="utf-8")


if __name__ == "__main__":
    main()
