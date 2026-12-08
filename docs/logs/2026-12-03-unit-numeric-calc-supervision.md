# 数值计算监督：16–25 半单位对训练、半单位对留出

## 日期

2026-12-03

## 问题

1:1 同源比例修复把 16–25 迁移提升到 strict 48/480、数值+单位 89/480，但数值错仍 255/480。按“只改数值计算”，在保持 6–15 trace/direct 1:1 的同时，给 16–25 的一半单位对加入“关系+乘除步骤+答案”的 trace，另一半单位对的 16–25 直接换算留出，避免直接教测试题。

## 设置

- 拆分：FACTS 前 12 对训练，后 12 对留出；
- 训练：`data/units-numeric-calc-split-v1/train.jsonl`
  - 240 行，12 对 × 16–25 × 双向，trace 格式；
  - SHA256 `69d9a4f14d5332d27a8e9528190c36c3ab6a335590212c56d4f32d31ba8af935`；
- 留出：`holdout.jsonl`
  - 240 行，另外 12 对 × 16–25 × 双向，direct 格式；
  - SHA256 `81f2f34326f84c2d2f83e7434589147ae8b4948bc717838bcb813de7e42405de`；
- 合并源：ratio 577 + calc 240 = 817 行，SHA256 `becabae96bd4d354ff8cfd293e81ff1a507e1ce93500f5871da368c2b6aaeef9`；
- T1111 预算，simple/mixed 配额 5,200/34,796，run1、replay v1、batch 60、lr 1e-4、bf16、seed 42；
- 检查点：`/root/autodl-tmp/unit-course-probe-20261202/calc-out/candidate.json`，SHA256 `d45ae3e585a87b7849fadc531c09f521a022c5cc3bfd4981d56844a0a1286fb5`，`deployment=false`；完成 `2026-12-03T10:13:11+08:00`。

## 证据

### 训练拟合

| kind | 拟合 |
|---|---:|
| apply | 135/145 |
| fact | 46/48 |
| trace（192 ratio + 240 calc） | 332/432（76.9%） |
| direct | 174/192（90.6%） |
| 总 | 687/817（84.1%） |

计算 trace 的加入稀释了原 1:1 源，trace 从 ratio 的 91.7% 降到 76.9%；direct 仍 90.6%。

### 留出 16–25

| 模型 | strict | 数值+单位 | 无/歧义 | 单位错 | 数值错 | 两者都错 |
|---|---:|---:|---:|---:|---:|---:|
| run1 | 0/240 | 0/240 | — | — | — | — |
| ratio（全 480 中对应 12 对） | 30/240 | 53/240 | — | — | — | — |
| calc | **38/240（15.8%）** | **76/240（31.7%）** | 7 | 7 | 125 | 25 |

数值计算监督把留出 strict 从 30→38、数值+单位从 53→76；但值计算错误仍 125/240（52.1%），两者都错 25（10.4%），单位错 7（2.9%）。

### 其他指标

| 指标 | calc |
|---|---:|
| 单位 dev | 4/10 |
| canonical 留出 | 9/34 |
| 组合 units | 0/12 |

六能力：math 5、reasoning 76、chat 37/74.95、essay 75.35（截断54）、tools 25、cot 36；没有单位能力通过，cot 比 run1 低 6。

## 结论

1. **数值计算监督有正信号**：留出单位对 strict 12.5%→15.8%，数值+单位 22.1%→31.7%。
2. **但训练源被稀释**：trace 76.9% 未完全拟合；value 错误仍 52.1%，说明计算监督还不够或需要更高 trace 曝光。
3. **仍不能交付**：31.7% 远低于门槛，组合 0/12；tools 25 低于绝对门。
4. **下一步单因素**：保持同一数据拆分，只提高 trace/计算行曝光到拟合区间，或把计算步骤拆得更细；不要同时改模型、数据和调度。

## 状态

部分解决：数值计算监督产生可测改善，但未通过；未改生产权重，未提交。

证据：

- `out/unit-course-probe-20261202/calc/run.json`
- `out/unit-course-probe-20261202/calc-probes/summary.json`
- `out/unit-course-probe-20261202/split-holdout-calc.json`
- `out/unit-course-probe-20261202/error-taxonomy-calc.json`
- `out/unit-course-probe-20261202/six-abilities-calc.txt`

后续提高曝光见 `docs/logs/2026-12-03-unit-calc-exposure.md`：同数据同预算，simple 配额 5,200→7,000；trace 76.9%→85.4%，留出 strict 38→44、数值+单位 76→100，仍不通过。
