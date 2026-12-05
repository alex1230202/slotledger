# SlotLedger v1.1 · 5G NR 下行调度

在 **ns-3.46 / 5G-LENA v4.1.1** 的单小区仿真中，对比轮询、比例公平（PF）、内置 QoS、等待加权（AgePF）和信道门控（CostPF）。业务由两路有时限的小包和两路大流量 UDP 组成。

[![遮挡场景对照](evidence/v11/preview.svg)](evidence/v11/nlos/summary.csv)

## v1.1 验证

CostPF 只对 AgePF 的年龄加分做门控：宽带下行 MCS ≤3 时不加分，3 到 13 之间线性恢复，≥13 时保留原加成。基础 PF 不变。不用距离、遮挡标签或未来信息做决策。

570 次留出仿真，覆盖 LOS / NLOS；下表为 NLOS、每路大流量 10 Mb/s、10 ms 截止的 8 种子平均。吞吐只计发包窗口内收到的 UDP 数据。

| 边缘距离 | 实时包未按时率（PF → CostPF） | 小区有效吞吐（AgePF → CostPF） |
| --- | ---: | ---: |
| 220 m | 19.89% → **5.14%** | 14.60 → 14.53 Mb/s |
| 300 m | 49.67% → 48.76% | 11.37 → 11.58 Mb/s |
| 360 m | 49.94% → 49.93% | 7.91 → **10.52 Mb/s** |

360 m 的吞吐恢复到 PF 水平，但边缘实时包仍有 **99.84%** 未按时，门控并没有救回弱覆盖链路。该点内置 QoS 的整体未按时率是 **36.93%**，代价是总吞吐 **7.85 Mb/s**。结果只代表锁定模型下的合成业务，不是现网验证。

[遮挡数值](evidence/v11/nlos/summary.csv) · [视距数值](evidence/v11/los/summary.csv) · [实验设计与出处](docs/EXPERIMENT.md)

## 复跑

Linux / WSL，需 Git、CMake、Ninja、C++ 编译器和 Python 3.10+。

```sh
bash tools/build.sh
bash tools/holdout.sh
python tools/verify.py evidence/v11 build/v11
```

离线图表见 `evidence/v11/nlos/report.html` 和 `evidence/v11/los/report.html`。框架、基线与示例来源：[CTTC 5G-LENA](https://doi.org/10.5281/zenodo.17366429)、[ns-3](https://github.com/nsnam/ns-3-dev-git/tree/ns-3.46)。本仓库新增两种调度策略、合成场景和验证工具，[GPL-2.0-only](LICENSE)。
