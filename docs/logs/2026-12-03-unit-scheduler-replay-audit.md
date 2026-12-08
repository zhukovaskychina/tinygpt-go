# unseen-first 调度候选的 chat/cot 回放审计

## 日期

2026-12-03

## 问题

调度对照 S 的 chat exact 37→30、cot 42→35，均掉 7 点，超过 5 点回归门。先判断这是不是回放比例/回放类别被稀释造成的；不启动新的训练。

## 配置核对

D（固定配额、有放回）和 S（unseen-first）的 metadata：

| 字段 | D | S |
|---|---|---:|
| `replay_rows` | 24,000 | 24,000 |
| `replay_counts` | 六类各 4,000 | 六类各 4,000 |
| `replay_rows_per_cap_per_update` | 4 | 4 |
| `replay_fraction` | 0.4 | 0.4 |
| `effective_replay_epochs_by_cap` | 六类 0.555 | 六类 0.555 |
| 排除的回放类别 | 无 | 无 |
| 新行配额 | simple 2,600 / mixed 17,380 | simple 2,600 / mixed 17,380 |

回放配置完全相同，S 没有少任何类别或比例。

## 回放 loss

最终 `loss_by_capability`：

| 能力 | D | S |
|---|---:|---:|
| chat | 0.5943 | **0.5740** |
| cot | 0.04025 | **0.03676** |
| math | 0.1333 | 0.1451 |
| reasoning | 0.02415 | 0.02401 |
| essay | 2.4264 | 2.4066 |
| tools | 0.001668 | 0.001710 |

S 的 chat/cot 回放 loss 反而低于 D；因此不是“回放样本被新数据挤掉”或“回放拟合变差”。

## 回放评测轨迹

S 的 step 快照上只评 chat/cot（同一 100 题/能力、带标签提示）：

| checkpoint | chat exact / rubric | cot exact |
|---|---:|---:|
| step100 | 38 / 75.15 | 43 |
| step200 | 34 / 73.50 | 37 |
| step300 | 32 / 73.15 | 35 |
| step400 | 31 / 72.55 | 34 |
| step500 | 37 / 74.80 | 36 |
| final 555 | 30 / 72.25 | 35 |
| run1 baseline | 37 / 75.00 | 42 |

回放训练 loss 在下降，但评测指标上下波动；final 相比 step500 又掉 chat 7 点，说明最后 55 步存在晚期漂移/评测敏感性，不是简单的回放稀释。

## step500 对照

| 指标 | step500 | final 555 |
|---|---:|---:|
| 单位 dev | **5/10** | 4/10 |
| 改述留出 | 2/34 | 2/34 |
| canonical 留出 | 10/34 | 10/34 |
| 数字迁移 strict | 56/384 | **58/384** |
| 组合 units | 0/12 | 0/12 |
| chat exact | **37** | 30 |
| cot exact | **36** | 35 |

step500 的 chat 恢复到 baseline 37，单位 dev 还更好；但 cot 36 仍比 baseline 42 低 6 点，低于冻结的 cot 37 门槛，仍不能交付。final 的 58 迁移与 step500 的 56 只差 2 条。

## 结论

1. **回放没有稀释**：D/S 的 24,000 行、每类 4/更新、0.555 epoch 完全相同；S 的 chat/cot 回放 loss 更低。
2. **chat/cot 的下降更像晚期漂移/评测敏感性**：快照间波动，final 比 step500 掉 chat 7 点，而回放 loss 没有对应恶化。
3. **早停 step500 也不够**：chat 恢复但 cot 仍 -6；单位 dev 5/10、迁移 56/384，仍未过单位门。
4. **不能据此改回放比例**：没有证据表明提高回放比例会修复；下一步应做单变量实验（如 old-capability 保护/学习率/早停），而不是同时改回放和单位数据。

## 后续保护实验

按回放审计做的单变量保护见 `docs/logs/2026-12-03-unit-chat-cot-replay-weight.md`：只把 chat/cot 回放损失权重设为 2×，cot 35→39，chat 仍 30（-7），单位 dev 4/10；保护只修了 cot，没有修 chat，仍不能交付。

## 状态

回放审计完成；S 和 step500 都不能交付。后续逐题归因（`docs/logs/2026-12-03-unit-error-attribution.md`）显示 chat 的 exact 下降全部是同义/拒答变体，没有内容/格式/早停回归；cot 仍有实际下降。未修改生产权重，未提交。

证据文件：

- `out/unit-course-probe-20261202/scheduler/run.json`
- `out/unit-course-probe-20261202/snap-chat-cot-{100,200,300,400,500}.txt`
- `out/unit-course-probe-20261202/scheduler-step500-probes/summary.json`
