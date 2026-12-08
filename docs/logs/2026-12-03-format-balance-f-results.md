# F-A/F-B 方向内格式平衡：500 步诊断结果

## 日期

2026-12-03

## 问题与范围

按交接文档 F 跑同预算 A/B：只重新分配 384 条旧数域题的 trace/direct，使 F-B 每单位对每方向 4 trace/4 direct；其余 facts/apply、240 条 calc trace、mixed、回放、题目和损失不变。两臂从同一 run1、相同 seed/采样索引开始。

本实验已获用户明确开训；仅训练 500 步，不部署、不提交、不改生产产物。

## 输入与产物

| 项 | F-A | F-B |
|---|---|---|
| 数据 | `data/units-format-f-v1/f-a.jsonl` | `data/units-format-f-v1/f-b.jsonl` |
| SHA256 | `becabae96bd4d354ff8cfd293e81ff1a507e1ce93500f5871da368c2b6aaeef9` | `e07048c7758738586ab38c3b6c33a07c4019586d8ddbd5cfee7b6bf826d010d8` |
| 检查点 | `/root/autodl-tmp/unit-course-probe-20261202/f-a-out/candidate.json` | `/root/autodl-tmp/unit-course-probe-20261202/f-b-out/candidate.json` |
| SHA256 | `e3ef276f487d91ba5fdcd1bb1cd7738d7488650b0f1dc91b234d92c4b4a0437a` | `9059582f401a9146885bef903b2939804e5e0ecaaf6e562b53c4a743ba423452` |
| 完成 | 2026-12-03T11:48:06+08:00 | 2026-12-03T11:52:01+08:00 |

共同输入：run1 `d3f19ca27bf0cb08d27ec8844d7ee2e194a439cbc25dc1e5577af0f7ef6b422e`；回放 24,000 行；问题集合 SHA256 `d8ac20634f35aa0cf62bf7af55b605843e40a9bcc6793df81771570d851975e2`。

### 采样契约

两臂 `new_rows_consumed=[1200,16800]`，`new_unseen_ratio=[0.2228,0.1825]`；`new_seen_counts` 的键集合和值完全相同（8,691 个键）。即每步新行索引、源配额和回放一致，只有 384 条格式目标不同。

## 结果

### 拟合（1,113 条评测口径中的 817 条训练）

| kind | F-A | F-B |
|---|---:|---:|
| apply | 75/145 | 84/145 |
| fact | 30/48 | 33/48 |
| trace（432） | 74/432 | 33/432 |
| direct（192） | 120/192 | 103/192 |
| 总 | **299/817（36.6%）** | **253/817（31.0%）** |

**两臂都没有拟合**；500 步、simple 1,200/mixed 16,800 的预算不足。按交接，不能据此判格式干预无效，也不能把 F-B 的低分归因于方向平衡。

### 共同迁移 240（16–25 direct，未见单位对）

| 指标 | F-A | F-B |
|---|---:|---:|
| strict | 18/240 | 19/240 |
| 最终数值+单位 | 19/240（7.9%） | 19/240（7.9%） |
| 数字迁移门槛 | 60% | 60% |

两臂最终数值+单位相同、strict 差 1 条；在未拟合状态下不构成格式效应证据。

### 六能力

| 能力 | run1 | F-A | F-B |
|---|---:|---:|---:|
| math | 5 | 6 | 6 |
| reasoning | 67 | 75 | 76 |
| chat exact / rubric | 37 / 75.00 | 35 / 74.15 | 33 / 73.35 |
| essay rubric | 73.76 | 77.81（截断6） | 73.38（截断19） |
| tools rolling | 24 | 25 | 24 |
| cot | 42 | 41 | 40 |

没有能力相对 run1 掉超过 5 点；但 tools 仍低于 50 绝对门，单位门也未通过。

## 结论

1. **F 预算未拟合**：F-A 36.6%、F-B 31.0%，不能判格式干预有效或无效。
2. **采样契约成立**：两臂新行索引/次数完全一致，只有 384 条格式不同；F-B 不靠新采样差异。
3. **共同迁移无可判信号**：两臂 19/240 数值+单位；在未拟合情况下不解释方向平衡。
4. **仍不能交付**：单位门、组合 0/12、tools 绝对门均未过。

## 提高预算后续
高预算 2,500 步结果见 `docs/logs/2026-12-03-format-balance-f-high-budget.md`：F-A 拟合 90.9%，F-B 77.7%；共同迁移最终数值+单位 71/240 vs 70/240，仍无单位迁移收益。

## 下一步

交接文档规定：未拟合只能报告“本预算未拟合”，不得擅自加 epoch，也不得直接与历史 1,111 步 coarse 作因果比较。若继续 F，必须重新获得用户授权，并先选择提高预算或缩小诊断范围；不能自动串联 F→L。任何新训练仍需固定日志、完成时间戳和 meta。

## 状态

F 已按授权执行并完成；结果无效（未拟合），候选 `deployment=false`。未改生产权重，未提交。

证据：

- `out/unit-course-probe-20261202/f-a/run.json`
- `out/unit-course-probe-20261202/f-b/run.json`
- `out/unit-course-probe-20261202/f-a-probes/summary.json`
- `out/unit-course-probe-20261202/f-b-probes/summary.json`
- `out/unit-course-probe-20261202/six-abilities-f-a.txt`
- `out/unit-course-probe-20261202/six-abilities-f-b.txt`
