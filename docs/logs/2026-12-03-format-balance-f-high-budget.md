# F-A/F-B 方向格式平衡：提高预算到 2,500 步

## 日期

2026-12-03

## 问题

F 原 500 步预算两臂均未拟合（F-A 299/817、F-B 253/817），不能判格式干预。按用户授权提高预算，重新跑同数据、同采样契约的 F-A/F-B。

## 设置

- 数据不变：`data/units-format-f-v1/f-a.jsonl` / `f-b.jsonl`，各 817 行；
- 预算：2,500 更新，batch 60，simple/mixed 新行 **7,200 / 82,800**（source pairs 3,600/41,400）；
- run1、replay v1、batch 60、lr 1e-4、seed 42、bf16；
- 两臂 `new_seen_counts` 键和值完全相同（10,669 个键），新行索引/次数一致；唯一变量仍是 384 条格式分配。

| 臂 | 检查点 | SHA256 | 完成 |
|---|---|---|---|
| F-A | `/root/autodl-tmp/unit-course-probe-20261202/f2-a-out/candidate.json` | `37ab1819277707bcfafc3b6d2f39092dce4a8cd7dc20966871f56bc3d1ac1f0f` | 12:07:24 |
| F-B | `/root/autodl-tmp/unit-course-probe-20261202/f2-b-out/candidate.json` | `de7cd72db8c4a7fb8db83f263d8841ce9f53eee14d5f4fbda12420ea4e91887b` | 12:14:18 |

simple 曝光 7,200/817≈8.8 遍，mixed 82,800/9,855≈8.4 遍；这是为进入拟合区间的诊断预算，不是交付训练，且明显高于 AGENTS.md 的 1–2 遍要求，需在结论中保留这个边界。

## 证据

### 拟合

| kind | F-A | F-B |
|---|---:|---:|
| apply | 143/145 | 135/145 |
| fact | 47/48 | 45/48 |
| trace（432） | 374/432（86.6%） | 338/432（78.2%） |
| direct（192） | 179/192（93.2%） | 117/192（60.9%） |
| 总 | **743/817（90.9%）** | **635/817（77.7%）** |

F-A 接近拟合；F-B 仍未拟合，尤其 direct 只有 60.9%。两臂不能作为同一拟合水平的格式因果比较。

### 共同迁移 240（16–25 direct，未见单位对）

| 指标 | F-A | F-B |
|---|---:|---:|
| strict | 33/240（13.8%） | 3/240（1.3%） |
| 最终数值+单位 | **71/240（29.6%）** | **70/240（29.2%）** |
| 无/歧义答案 | 239/240 有答案字段 | 239/240 有答案字段 |
| 单位门 | 60% | 60% |

主指标最终数值+单位几乎相同（71 vs 70）；strict 差异主要来自输出格式。F-B 未拟合，因此不能把这些差异归因于方向平衡。

### 六能力

| 能力 | run1 | F-A | F-B |
|---|---:|---:|---:|
| math | 5 | 6 | 6 |
| reasoning | 67 | 72 | 70 |
| chat exact / rubric | 37 / 75.00 | 33 / 73.35 | 33 / 73.35 |
| essay rubric | 73.76 | 74.08（截断71） | 78.35（截断62） |
| tools rolling | 24 | 24 | 24 |
| cot | 42 | 41 | 42 |

没有能力相对 run1 掉超过 5 点；但 tools 仍低于 50 绝对门，单位门也未通过。

## 结论

1. **提高预算让 F-A 接近拟合，F-B 仍未拟合**：F-A 90.9%，F-B 77.7%，尤其 direct 60.9%；不能把 F-B 的低 strict 归因于方向平衡。
2. **主指标最终数值+单位两臂接近**：71/240 与 70/240，均约 29%，没有显示方向格式平衡带来数值迁移提升。
3. **strict 差异受输出格式影响**：F-A 33 vs F-B 3，但 F-B 的 direct 拟合不足；不能把 strict 差异单独当作能力差异。
4. **仍不能交付**：单位门 60% 未过，组合 0/12，tools 绝对门未过；F-A/F-B 均 `deployment=false`。
5. **不自动进入 L**：交接要求 F 解释清楚、数据冻结并经后续授权；本轮未满足，不能自动串联答案位损失实验。

## 状态

F 高预算完成，结果只能作为“格式分配在本预算下未显示数值迁移收益”的诊断；F-B 欠拟合，不能作因果结论。未改生产权重，未提交。

证据：

- `out/unit-course-probe-20261202/f2-a/run.json`
- `out/unit-course-probe-20261202/f2-b/run.json`
- `out/unit-course-probe-20261202/f2-a-probes/summary.json`
- `out/unit-course-probe-20261202/f2-b-probes/summary.json`
- `out/unit-course-probe-20261202/six-abilities-f2-a.txt`
- `out/unit-course-probe-20261202/six-abilities-f2-b.txt`
