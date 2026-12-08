# 60/40 训练器：覆盖率与损失分项统计

## 日期

2026-12-02

## 问题

`scripts/train_binding_course.py` 只记录每个来源被抽到的行数（`new_rows_consumed`）和有效 epoch，无法回答：

- 1,000 条新规则中实际见过多少唯一行、每行重复了几次；
- 未见比例是多少，是否只是“重复少数行”；
- 新数据与六能力回放各自的损失是多少，回放中哪一类在退化。

没有这些字段，1k/55 步的探针无法区分“覆盖不足”和“模型没学会”。

## 根因

训练器按 batch 抽样后只累加计数，没有保留唯一行集合；损失只返回整批总和，没有按来源/能力拆分。`new_rows_consumed` 是行数列表，不能被当成唯一覆盖数。

## 处理

修改 `scripts/train_binding_course.py`：

1. `Corpus` 为回放行记录 `cap_of[idx] = capability`。
2. 新增 `loss_sum_rows`，返回每个样本的 token 平均损失；`loss_sum` 改为其求和，训练数学不变。
3. 每步记录：
   - `new_seen_counts`：`"<来源序号>:<行号>" -> 被抽次数`；
   - `new_unique_ids`：上述键的排序列表；
   - `new_unseen_ratio`：每个新来源中从未被抽到的行比例；
   - `loss_by_source`：`new0...` 与 `replay` 的平均逐样本损失；
   - `loss_by_capability`：六能力回放的平均逐样本损失，外加新数据的 `new`。
4. 所有字段写入每个 `<checkpoint>.meta.json` 和最终 `candidate.json.meta.json`；`new_rows_consumed` 仍是按来源的行数列表，`deployment=false` 不变。

修改 `scripts/test_train_binding_course.py`：在 GPU 梯度契约测试中检查 `source_count`、`new_unique_ids`、`new_seen_counts` 求和守恒，以及 `loss_by_source`/`loss_by_capability` 的键。

## 证据

本地（无 torch，梯度测试按设计 SKIP）：

```powershell
$env:PYTHONPATH="scripts"; python -m unittest test_train_binding_course -v
```

结果：`BatchContract` 通过，`GradientContract` 因本地无 CPU PyTorch 跳过。

GPU 机（`/root/miniconda3/bin/python`，torch 2.12.1+cu130，numpy 2.4.6）：

```bash
cd /root/autodl-tmp/task8-check
PYTHONPATH=scripts /root/miniconda3/bin/python -m unittest test_train_binding_course -v
```

结果：2 个测试全部通过，包括：

- 60/40 精确抽样、微批不丢样本；
- 2 步训练后 `new_rows_consumed=[36]`、`source_count=1`；
- `sum(new_seen_counts.values()) == sum(new_rows_consumed)`；
- `loss_by_source` 含 `new0`/`replay`，`loss_by_capability` 含 `new` 与六能力。

复制的验证目录：`/root/autodl-tmp/task8-check/`（仅测试用，不是训练产物）。

## 状态

已解决（代码与 GPU 梯度测试通过）；未开始正式训练。

下一步：先跑基线审计，确认 run1 的六能力与单位/价格/距离/组合探针分数；再用同一 run1 跑 1k/55 步覆盖率受限探针。训练结果必须同时报唯一覆盖、重复直方图、按来源/能力损失，不能只报总 loss。
