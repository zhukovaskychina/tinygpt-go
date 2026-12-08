# 单位诊断报告结论修正

## 日期

2026-12-02

## 问题

原报告把三次训练统一归为“已排除训练不足、失败是记忆/结构错配”，并把 10k 的 97.9% 总体拟合当作全任务拟合。复核指出：

- 10k 的 9,000 条新增全部是 mixed，simple apply 实际曝光从 2,663 降到 308，simple apply 训练拟合只有 87/145（60.0%）；总体 97.9% 掩盖了子任务拟合不足。
- 1k 的高训练 fit + 低 dev 支持“拟合—泛化落差”，但不能单独证明内部机制只是背模板。
- 整段 exact 混合了数值、单位、推导和格式；末尾数值+单位诊断分别为 A 98/384、B 83/384、C 40/384，仍不能交付，但错误类型要拆开。
- essay/chat rubric 只测代理特征，不能作为内容能力验收。

复核原文：`docs/logs/2026-12-02-unit-diagnostic-conclusions-review.md`。

## 处理

新增 `scripts/analyze_unit_diagnostics.py` 与测试：

- 按 `kind`、`family`、单位对、方向、问法（canonical/paraphrase）、seen/unseen 拆分；
- 从 metadata 的 `new_seen_counts` 汇总实际曝光，支持 `--source-index`，不再硬编码 `0:{index}`；
- 分别输出 `strict_full`、`numeric_unit_match`、`answer_marker_period`、`derivation_prefix_exact`；
  其中后两者是代理指标，不是数学推导正确或严格格式/EOS 通过；
- 数值提取要求唯一合法 `答案：` 字段、合法单位和结尾句号；多答案字段、草稿尾部、撤回文本、非白名单单位一律返回 `None`；
- 生成 `out/unit-course-probe-20261202/split-{A,B,C}.json` 和 `split-transfer-{A,B,C}.json`，并记录输入/原始输出 SHA256。

修正报告 `docs/logs/2026-12-02-unit-fit-diagnostics.md`：

- 增加 simple apply / mixed 分层表：C simple apply 87/145、曝光 308；
- 增加迁移 strict 与数值+单位对照；
- 把“记忆”改为“明显的拟合—泛化落差”，并保留“不能确定唯一根因”；
- 增加 rubric 有效性边界；
- 下一步实验按“先报告、固定 simple 配额、再单独比较调度/单位对”排列。

修正 `docs/logs/2026-12-02-unit-course-probe.md`：明确 13% 只是训练文件前 100 条的子集，不是全 1,000 行。

修正 `docs/logs/2026-12-02-baseline-audit.md`：注明六能力 rubric 只能证明入口运行，不能证明内容能力可靠性。

## 证据

本地复算（原始输出未重跑）：

| 运行 | simple apply | simple 曝光 | mixed | mixed 曝光 | 迁移 strict | 迁移数值+单位 |
|---|---:|---:|---:|---:|---:|---:|
| A 1k canonical 500 | 144/145 | 2,663 | 855/855 | 15,337 | 68/384 | 98/384 |
| B 1k 改述 500 | 145/145 | 2,663 | 853/855 | 15,337 | 60/384 | 83/384 |
| C 10k 555 | 87/145 | 308 | 9,698/9,855 | 19,672 | 27/384 | 40/384 |

`A` 的迁移数值+单位在旧宽松末尾解析下为 99/384；改为“唯一合法答案字段 + 单位白名单 + 无尾部草稿”后为 98/384，说明旧口径确实多计了 1 条。B/C 仍为 83/40，结论不变。

C 的 kind×exposure 和方向分层：

| 分层 | strict_full |
|---|---:|
| simple apply / seen（曝光 308） | 85/130 |
| simple apply / unseen | 2/15 |
| mixed / seen | 8,370/8,487 |
| mixed / unseen | 1,328/1,368 |
| 全部 to_larger | 35/58 |
| 全部 to_smaller | 9,743/9,933 |

这说明 C 不只是“未见过”，而是已见的 simple apply 也只有 65.4%；同时 `to_larger` 方向只有 60.3%。这张表用于定位，不作为放宽门槛的新分数。

拆分命令：

```powershell
python scripts/analyze_unit_diagnostics.py --new data/units-elementary-10k-v1/train.jsonl --raw out/unit-course-probe-20261202/10k-train-fit/raw.txt --meta out/unit-course-probe-20261202/10k/run.json --out out/unit-course-probe-20261202/split-C.json
```

测试：

```powershell
python -m unittest scripts.test_analyze_unit_diagnostics -v
```

结果：4 个测试通过。未重新训练，未改权重，未改生产产物。

## 状态

已修正报告口径；不能交付的结论不变。当前准确表述：

> 候选尚未通过单位规则与组合验收，不能交付。1k 显示高训练拟合、低跨问法/数值迁移；10k 扩量几乎全部增加 mixed，使 simple apply 曝光由 2,663 降至 308，且该子任务训练拟合仅 60%，总体 97.9% 掩盖了这一不足。分布错配是有直接证据的优先排查项，但尚不能作为唯一根因，也不能据此排除监督格式、知识覆盖和训练预算。

下一步：同一 10k 数据上固定 simple apply 配额，恢复其曝光，其他条件不变；调度与单位对扩展分开做。

配额对照已完成并留档：`docs/logs/2026-12-02-unit-simple-quota-experiment.md`。simple 曝光 308→2,600，拟合 87/145→145/145，dev 2→4/10，迁移 strict 27→54、数值+单位 40→82；仍不能交付。
