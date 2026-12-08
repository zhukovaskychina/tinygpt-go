# 单位同源 trace/direct 1:1 比例修复

## 日期

2026-12-03

## 问题

T1111 全 trace 训练能拟合 6–15，但 16–25 直接迁移 strict 0、数值+单位 70/480；joint/pure numeric 也没有改善。按“同源 trace/direct 比例修复”，把同一批 6–15 的 384 条题分成 192 条 trace、192 条 direct，与 facts/apply 放在**同一个源**，不再增加第三个源；16–25 直接题仍为未见迁移。

## 设置

- 数据：`data/units-format-ratio-v1/train.jsonl`
  - 577 行：apply 145 + facts 48 + trace 192 + direct 192；
  - 6–15 的 trace:direct = 1:1；
  - SHA256 `c35e38f9b4218666e4faabb2baf0263e48580819f6a40bf1832d7f7d1fef260b`；
- 训练：T1111 预算，simple/mixed 配额 5,200/34,796，run1、replay v1、batch 60、lr 1e-4、bf16、seed 42；
- 检查点：`/root/autodl-tmp/unit-course-probe-20261202/ratio-out/candidate.json`，SHA256 `3b54d2f19bf085dfaadefb8d4019236b59afa17fe8b844495a3b4be6650f115a`，`deployment=false`；完成 `2026-12-03T09:59:15+08:00`。

## 证据

### 拟合

| kind | 拟合 |
|---|---:|
| apply | 144/145 |
| fact | 48/48 |
| trace | 176/192（91.7%） |
| direct | 182/192（94.8%） |
| 总 | 550/577（95.3%） |

同源比例下 trace 和 direct 都接近拟合。

### 16–25 直接迁移

| 指标 | ratio |
|---|---:|
| strict | **48/480 (10.0%)** |
| 数值+单位 | **89/480 (18.5%)** |
| 无/歧义答案 | 29 |
| 单位错 | 3 |
| 数值错 | 255 |
| 两者都错 | 104 |

对照：T1111 全 trace strict 0/480、数值+单位 70/480；joint 4/480、72/480；pure numeric 1/480、56/480。比例修复把 strict 从 0 提到 48、数值+单位从 70 提到 89，并减少无答案（29）和单位错（3）；但数值错仍 255/480。

### 其他指标

| 指标 | ratio |
|---|---:|
| 单位 dev | 5/10 |
| canonical 留出 | 11/34 |
| 组合 units | 0/12 |

六能力：math 5、reasoning 68、chat 31/72.60、essay 72.59（截断47）、tools 25、cot 40；仍无单位能力通过。

## 结论

1. **同源 1:1 比例是有效的结构修复**：trace/direct 都拟合，16–25 strict 0→48、数值+单位 70→89。
2. **主要剩余错误是数值计算**：数值错 255/480（53.1%），两者都错 104（21.7%），单位错只有 3（0.6%）；不是单位名或格式为主。
3. **仍不能交付**：18.5% 数值+单位远低于门槛，组合仍 0/12；门槛不放宽。
4. **下一步单因素**：保持 1:1 同源比例与 T1111 预算，只改数值计算监督（如多位数拆解/中间步骤），不要同时再加源或改调度。

## 状态

部分解决：比例修复产生明确信号，但数值计算仍不足；未改生产权重，未提交。

证据：

- `out/unit-course-probe-20261202/ratio/run.json`
- `out/unit-course-probe-20261202/ratio-probes/summary.json`
- `out/unit-course-probe-20261202/split-transfer-ratio.json`
- `out/unit-course-probe-20261202/error-taxonomy-ratio.json`
- `out/unit-course-probe-20261202/six-abilities-ratio.txt`
