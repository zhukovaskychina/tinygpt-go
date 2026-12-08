# 数值计算监督：继续提高曝光到 10,000 simple

## 日期

2026-12-03

## 问题

7,000 simple 曝光时，trace 拟合 85.4%、留出数值+单位 100/240（41.7%）。按“继续提高曝光”，保持同一数据、同一 1,111 步和评测，把 simple 7,000→10,000、mixed 32,996→29,996，观察是否继续提升。

## 设置

- 数据不变：`data/units-format-ratio-calc-v1/train.jsonl` 817 行；
- simple/mixed：10,000 / 29,996；
- 留出不变：`data/units-numeric-calc-split-v1/holdout.jsonl` 240 行；
- T1111，run1、replay v1、batch 60、lr 1e-4、bf16、seed 42；
- 检查点：`/root/autodl-tmp/unit-course-probe-20261202/calc-exp2-out/candidate.json`，SHA256 `d33791d6403e745514d6e7a755867ecc5a8e97d893f8aa6e8300ad3eea0ec760`，`deployment=false`；完成 `2026-12-03T10:39:51+08:00`。

## 证据

### 拟合

| kind | 拟合 |
|---|---:|
| apply | 144/145 |
| fact | 48/48 |
| trace（192 ratio + 240 calc） | 393/432（91.0%） |
| direct | 186/192（96.9%） |
| 总 | 771/817（94.4%） |

### 留出 16–25

| 模型 | strict | 数值+单位 | 无/歧义 | 单位错 | 数值错 | 两者都错 |
|---|---:|---:|---:|---:|---:|---:|
| 7,000 simple | 44/240 | 100/240（41.7%） | 8 | 6 | 96 | 30 |
| 10,000 simple | **46/240（19.2%）** | **99/240（41.3%）** | 12 | 7 | 94 | 28 |

7k→10k：strict +2，数值+单位 -1（在 240 条上近似噪声）；trace 85.4%→91.0%，但留出已平台化。

### 其他指标

| 指标 | 10k |
|---|---:|
| 单位 dev | 4/10 |
| canonical 留出 | 9/34 |
| 组合 units | 0/12 |

六能力：math 5、reasoning 72、chat 35/74.05、essay 76.00（截断40）、tools 25、cot 40；仍无单位能力通过。

## 结论

1. **曝光继续提高只改善训练拟合**：trace 85.4→91.0、总 90.4→94.4；留出 strict 44→46、数值+单位 100→99，没有实质提升。
2. **数值留出在约 41% 平台**：继续加 simple 曝光收益递减；不能靠“再训久一点”通过。
3. **下一步不是继续加曝光**：要在同一拆分下改变拆解/步骤监督（例如更细的中间步骤或分步目标），或检查错误集中在哪些数值对；不同时改容量、数据和调度。

## 状态

部分解决：数值留出平台已确认，仍不能交付；未改生产权重，未提交。

证据：

- `out/unit-course-probe-20261202/calc-exp2/run.json`
- `out/unit-course-probe-20261202/calc-exp2-probes/summary.json`
- `out/unit-course-probe-20261202/error-taxonomy-calc-exp2.json`
- `out/unit-course-probe-20261202/six-abilities-calc-exp2.txt`

后续细拆解见 `docs/logs/2026-12-03-unit-fine-decomposition.md`：同一 10k 曝光下 trace 只有 266/432（61.6%），留出 strict 24/240、数值+单位 47/240，反而低于粗拆解。
