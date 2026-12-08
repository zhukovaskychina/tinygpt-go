# 数值计算监督：提高 trace/计算曝光

## 日期

2026-12-03

## 问题

calc 低曝光候选的训练源只拟合 84.1%，留出 strict 38/240、数值+单位 76/240；按“只提高 trace/计算行曝光”，保持同一数据、模型、1,111 步和评测不变，把 simple 配额 5,200→7,000、mixed 34,796→32,996。

## 设置

- 数据不变：`data/units-format-ratio-calc-v1/train.jsonl` 817 行（ratio 577 + calc 240）；
- simple/mixed 新行：7,000 / 32,996（原 5,200 / 34,796）；
- 留出不变：`data/units-numeric-calc-split-v1/holdout.jsonl` 240 行（12 个未见单位对，16–25 direct）；
- T1111，run1、replay v1、batch 60、lr 1e-4、bf16、seed 42；
- 检查点：`/root/autodl-tmp/unit-course-probe-20261202/calc-exp-out/candidate.json`，SHA256 `113ea9d3845b042bb401db60fdc2f02b4fefa435eeeb8cb043f2e6b1e3e2bc74`，`deployment=false`；完成 `2026-12-03T10:26:59+08:00`。

## 证据

### 拟合

| kind | 拟合 |
|---|---:|
| apply | 141/145 |
| fact | 47/48 |
| trace（192 ratio + 240 calc） | 369/432（85.4%） |
| direct | 182/192（94.8%） |
| 总 | 739/817（90.4%） |

对比低曝光 calc：trace 332/432（76.9%）、总 687/817（84.1%）。

### 留出 16–25

| 模型 | strict | 数值+单位 | 无/歧义 | 单位错 | 数值错 | 两者都错 |
|---|---:|---:|---:|---:|---:|---:|
| run1 | 0/240 | 0/240 | — | — | — | — |
| ratio | 30/240 | 53/240 | — | — | — | — |
| calc 低曝光 | 38/240 | 76/240 | 7 | 7 | 125 | 25 |
| calc 高曝光 | **44/240（18.3%）** | **100/240（41.7%）** | 8 | 6 | 96 | 30 |

提高曝光把 strict 38→44、数值+单位 76→100；数值错从 125 降到 96。

### 其他指标

| 指标 | calc 高曝光 |
|---|---:|
| 单位 dev | 4/10 |
| canonical 留出 | 8/34 |
| 组合 units | 0/12 |

六能力：math 6、reasoning 73、chat 33/73.45、essay 76.03（截断56）、tools 24、cot 41；没有单位能力通过。

## 结论

1. **曝光是有效变量**：trace 76.9%→85.4%，留出 strict 38→44、数值+单位 76→100。
2. **仍不能交付**：41.7% 远低于门槛，组合 0/12；数值错仍 96/240（40%），两者都错 30（12.5%）。
3. **下一步单因素**：继续保持同一拆分，只把 trace/计算拟合推到 95% 以上（或在同一源中细化拆解步骤），不要同时改数据、调度、格式或容量。

## 状态

部分解决：提高曝光产生目前最佳数值留出，但仍未通过；未改生产权重，未提交。

证据：

- `out/unit-course-probe-20261202/calc-exp/run.json`
- `out/unit-course-probe-20261202/calc-exp-probes/summary.json`
- `out/unit-course-probe-20261202/error-taxonomy-calc-exp.json`
- `out/unit-course-probe-20261202/six-abilities-calc-exp.txt`

后续继续提高曝光见 `docs/logs/2026-12-03-unit-calc-exposure-10k.md`：simple 10,000、trace 91.0%，留出 strict 44→46、数值+单位 100→99，已进入平台。
