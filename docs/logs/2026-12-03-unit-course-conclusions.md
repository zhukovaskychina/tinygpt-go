# 单位规则与单权重交付：阶段性结论

> 最终停止实验后的汇总见 `docs/logs/2026-12-03-unit-course-final-conclusions.md`（含 128 重评修正与 F-A/F-B 结果）。

## 日期

2026-12-03

## 问题

这一阶段要回答的不是“再加多少数据/参数”，而是：

1. 当前模型在单位规则、基础事实、数值迁移上到底到了什么水平；
2. 失败集中在哪些环节；
3. 哪些做法有证据、哪些没有；
4. 下一步最小有效实验是什么。

本文件只汇总已有实验，不启动新训练。所有候选均为 `deployment=false`，未修改生产 `out/*.json`，未提交。

## 一句话结论

**候选尚未通过单位规则与组合验收，不能交付。** 事实记忆和格式学习已经能做到接近 100%，但多位数单位换算的跨问法/跨数值泛化仍弱；当前最佳数值+单位约 41%（240 条留出）或 18.5%（480 条全迁移），组合 0/12，六能力 tools 也未过绝对门。证据支持“监督/数据分布和数值计算仍不足”，不足以支持“加大模型或继续加训练量”。

## 当前最佳与基线

### run1 基线

带标签提示、每能力 100：

| 能力 | run1 |
|---|---:|
| math | 5/100 |
| reasoning | 67/100 |
| chat exact / rubric | 37/100 / 75.00 |
| essay rubric | 73.76 |
| tools rolling | 24/100 |
| cot | 42/100 |

run1 的单位 dev、canonical、迁移、组合均为 0；tools 24 低于 50 绝对门。因此 run1 只能标为 **basic joint training**，不是有效的多能力交付基线。

### 最佳单位结果

| 口径 | 最佳候选 | strict | 数值+单位 |
|---|---|---:|---:|
| 16–25 全 480 条 | ratio 1:1 | 48/480（10.0%） | 89/480（18.5%） |
| 16–25 留出 240 条 | calc 10k 曝光 | 46/240（19.2%） | 99/240（41.3%） |

两个口径不可直接混用；共同结论是：**仍远低于单位门槛**（计划中的数字迁移门槛为 60%）。

## 实验矩阵

| 阶段 | 数据/改动 | 关键结果 | 结论 |
|---|---|---|---|
| 1k canonical 55 步 | 1k，60/40 | 训练前 100 13%，dev 0，迁移 10/384 | 未拟合，不能判断 |
| 1k canonical 500 步 | 1k | 训练 999/1000，dev 0，迁移 68/384，canonical 9/34 | 拟合但泛化差 |
| 1k 改述 500 步 | 1k v2 | 训练 998/1000，dev 3/10，迁移 60/384，canonical 8/34 | 改述略有帮助，仍非规则 |
| 10k 555 步 | 10k mixed 为主 | 总体 97.9%，simple apply 87/145，曝光 308；dev 2/10，迁移 27 strict/40 数值+单位 | 总体掩盖 simple 欠拟合 |
| D 固定配额 | 10k，simple 2,600/mixed 17,380 | simple 145/145，mixed 9,668/9,855；dev 4/10，迁移 54/82；六能力 chat 32/cot 43 | 恢复 simple 曝光，显著改善拟合 |
| S unseen-first | 同 D，unseen-first | mixed 未见率 17.2%→0；迁移 58 strict/88 数值+单位；六能力 chat 30/cot 35 | 覆盖提升，迁移略升，旧能力 exact 下降 |
| P chat/cot 2× | S + 回放权重 | cot 35→39，chat 30；迁移 57/89 | 权重只修 cot，不修 chat |
| facts R/D/B | fact 原格式 / direct / 两种 | facts 48/48；canonical 24/11/18；迁移数值 68/89/81；无答案 137/31/86 | 格式决定迁移，facts 不是瓶颈 |
| trace T555 | 6–15 trace | trace 254/384；16–25 strict 0/480，数值 45 | 未拟合，不能判断 |
| trace T1111 | 6–15 trace，2× | trace 347/384；strict 0/480，数值 70；dev 5/10 | 训练近拟合，新数值不泛化 |
| pure numeric | 2–25 ×/÷ 源 | numeric 144/144；16–25 strict 1/480，数值 56；trace 被稀释到 68% | 算术会做，不绑定单位 |
| joint arithmetic | `N千米是多少个1000米` | joint 139/144；strict 4/480，数值 72 | 与 trace 基本持平，单位错升 |
| ratio 1:1 | 6–15 192 trace + 192 direct 同源 | trace/direct 均约 92–95%；16–25 strict 48/480，数值 89 | **目前最佳结构修复** |
| calc 5.2k | 16–25 半单位对 trace | trace 76.9%；240 留出 strict 38，数值 76 | 有正信号，欠拟合 |
| calc 7k | 同上，simple 7,000 | trace 85.4%；strict 44，数值 100 | 曝光有效，仍低 |
| calc 10k | 同上，simple 10,000 | trace 91.0%；strict 46，数值 99 | 已进入平台 |
| fine decomposition | 细拆 `16=10+6; ...` | trace 61.6%；strict 24，数值 47 | 细步骤反而不拟合，负结果 |

## 已确定的事实

1. **基础事实可记**：facts 三种格式都做到 48/48；单位关系本身不是不可学。
2. **简单 apply 曝光会显著影响拟合**：10k 中 simple 只占 1.45%、曝光 308 时，simple 拟合只有 87/145；恢复到 2,600 后 145/145。
3. **格式有实质影响**：同一批 6–15 题，trace/direct 1:1 同源后，16–25 strict 从 0 到 48、数值+单位从 70 到 89；全 fact 格式则 canonical 高但迁移无答案多。
4. **主要剩余错误是数值计算**：ratio 的 16–25 错误中，单位错 3，数值错 255，两者都错 104；calc 曝光后留出数值错仍 94–96/240。
5. **继续加曝光已进入平台**：simple 7k→10k，trace 85.4%→91.0%，但留出 strict 44→46、数值+单位 100→99。
6. **细步骤不是自动更好**：同预算下细拆 trace 只有 61.6%，留出 24/47，低于粗拆解。
7. **chat exact 不能直接解释为内容回归**：run1→S/P 的 exact 丢失 17/17 都是同义/拒答变体，没有内容、格式或早停回归；cot 有实际下降，需要单独处理。
8. **评分边界**：essay/chat rubric 只测长度、句号、字符多样性和包含关系，不能替代内容能力验收；tools 滚动 24–25 也低于绝对门。

## 尚未确定的事

- 唯一根因：现有证据支持“数据/监督分布 + 数值计算 + 格式”共同作用，但不足以断言唯一机制。
- 组合能力：8 条可数值化组合题 0 正确，但基础单步仍未稳定，因此不能把组合判为独立瓶颈。
- 模型容量：训练行可拟合（trace 91%、facts/apply 接近 100%），没有证据支持先加容量。
- 真正封存的新题：当前多数池是已打开的开发/迁移集；没有合格的 `unseen_in_init` 组合池，不能宣称“规则已学会”。
- 六能力内容质量：当前 rubric 不可靠，需要人工/内容校准；不能因相对分数不降就说能力保住。

## 下一步（如果继续）

先停扩量。若继续，只做一个单因素：

1. **优先**：把 16–25 的粗拆 trace 拟合推到 ≥95%（在同源 1:1 与 10k 曝光下，缩短每步文本或调整曝光），再比较留出；不要同时改数据、调度、格式和容量。
2. 若仍平台：检查数值错误按“单位对/方向/数值范围/运算”的集中点，针对最集中一类做更短的分步目标。
3. 组合课程暂缓；先把基础单步和 16–25 迁移做稳。
4. 任何交付判断仍需：单一权重、六能力绝对门、tools 滚动门、rubric 有效性/人工复核、真正封存的 unseen 池。

## 证据索引

- 数据/基线：`out/baseline-audit-20261202/{summary.json,thresholds.json}`
- 1k 数据：`data/units-elementary-1k-v1`、`data/units-elementary-1k-v2`
- 10k 数据：`data/units-elementary-10k-v1`
- 格式比例：`data/units-format-ratio-v1`
- 计算拆分：`data/units-numeric-calc-split-v1`、`data/units-numeric-calc-fine-v1`
- 关键日志：
  - `docs/logs/2026-12-03-unit-error-attribution.md`
  - `docs/logs/2026-12-03-unit-basic-supervision-results.md`
  - `docs/logs/2026-12-03-unit-trace-supervision.md`
  - `docs/logs/2026-12-03-unit-numeric-generalization.md`
  - `docs/logs/2026-12-03-unit-joint-arithmetic.md`
  - `docs/logs/2026-12-03-unit-format-ratio.md`
  - `docs/logs/2026-12-03-unit-numeric-calc-supervision.md`
  - `docs/logs/2026-12-03-unit-calc-exposure.md`
  - `docs/logs/2026-12-03-unit-calc-exposure-10k.md`
  - `docs/logs/2026-12-03-unit-fine-decomposition.md`

## 状态

**未解决，不能交付。** 代码/评测/数据测试通过；单位规则与单权重交付未通过。没有修改生产权重，没有提交。
