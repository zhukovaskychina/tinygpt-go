# 百万名字池两跳比较探针（rule-megapool-probe-v1）

- 日期：2026-12-01
- 状态：部分解决

## 问题

验证模型在名字池足够大、每个名字几乎只出现一次时，是学会关系规则还是仍在背名字表。
前序观察：8 名池改名留出 30.5%、反事实 39.1%；1,000 名池改名留出 98.3%。1,000 名仍可能落到"可查表"区间，因此把训练名扩到 1,000,000、留出 20,000 个完全未出现的名字。

## 数据

包：`data/reasoning-diagnostics/rule-megapool-probe-v1`（训练前冻结，hash 见 `manifest.json`）。

- 训练 60,000 行 = 20,000 题 ×（base / rename / counterfactual），1,000,000 个训练名，平均 0.18 题/名，单名最多 11 次。
- 留出 `holdout.jsonl` 2,000 行、`holdout-cf.jsonl` 2,000 行，20,000 个训练中完全未出现的名字。
- 名字来源：`real-entity-bigvocab-v1` 抽出的 46,660 个真实名 + THUOCL 人名/地名 + 统一词表内合成 2–4 字名；长度分布 2 字 495,674 / 3 字 268,859 / 4 字 255,467。
- SHA256：
  - train.jsonl `c6093b5ee0e3845058463675d05139231478deabdd13ffba72791b80e93ebe00`
  - holdout.jsonl `78f4747edfdee37dffb145fcea30521e4830149e4d4ce62e32f0458b574794c9`
  - holdout-cf.jsonl `0259870066f1314f7c3e504d9d1a291a61847db1b9b2a93ba44ccfa9aebdcb5d`
  - train-names.txt `a06551a3d440da7fa1960f6f9398aeed7c7d98e7c8dc57fe72a53552a8c4e994`
  - holdout-names.txt `a075d2a690fc4367668e80543ec1adf004d777ea41dbee41a1b2c85738e615e3`

## 训练

- GPU（RTX 4090 D），`torch_train_speed.py`，随机 20M 初始化 `/root/runs/elementary-20m/init.json`（SHA256 `6344819a97991db3cb12dcb5ad3b5a594c764c83c2c730203e0e4a43d533d6f0`）。
- `-steps 20000 -batch 16 -lr 3e-4`、bf16（`--amp`）、`--sampler rows --loss-normalization sample`、seed 42。
- epoch = 20,000 × 16 ÷ 60,000 = **5.33**。
- 2026-12-01T21:02:54+08:00 开始，2026-12-01T21:23:12+08:00 写出终态，共 1,218 s，final loss 0.0657。
- 日志：`/root/runs/rule-megapool/logs/train.log`；中间检查点 `mega.json.step2000…step20000` 保留在 `/root/autodl-tmp/rule-megapool/out/`。
- 本次未改生产代码，无需 `go test`；结论仅为推理能力实验结论。

## 结果

候选打分（`scripts/score_rule_pool.py`，对「答案：是。/否。/无法确定。」三条候选取 log-prob 最大）：

| 集合 | 正确 | 准确率 |
|---|---:|---:|
| 训练拟合抽样 2,000 行 | 1,511 | **75.55%** |
| 未见名字 holdout 2,000 行 | 1,416 | **70.80%** |
| 反事实 holdout-cf 2,000 行 | 1,407 | **70.35%** |

holdout 分标签：是 485/666、否 529/666、无法确定 402/668（最弱）。

## 结论

- **不是靠查表**：留出名字从未出现，仍拿到 70.8%，只比训练拟合低 4.8 点；随机初始化从头训练，说明两跳传递规则被学到了一部分。
- **但绝对值不高**：1,000 名池曾到 98.3%，本次只有 ~70%，且训练拟合本身只有 75.6%——5.33 epoch 未进入充分拟合区间，不能据此说"规则完全学会"。
- 下一步假设：同一份数据训练到拟合（≥15 epoch，约 60k 步）后重测；若留出仍停在 ~70%，再把名字分布/课程难度作为变量。本次未启动，等确认。

## 交付

- 权重：`/root/autodl-tmp/rule-models/rules-2026-12-01-212312-megapool-1m-2hop-20k.json`
- SHA256：`9d96bc61c8df69fdf1b13fa526436cf090883d473e0ec26e754d528f7a92a084`
- meta：同名 `.meta.json`（`deployment=false`，含 init/data SHA、steps/batch/lr、三组 eval）。
