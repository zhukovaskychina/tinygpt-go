# 2026-12-08 Copy 训练全部尝试与负结果

## 问题

在「不新增参数、不新增数据」的约束下，把 MCP 复制/选择能力加到 v12（Stage P，六能力：math 64 / reasoning 85 / chat 49 / chat_mt 51.3 / essay 91.7 / tools 67 / cot 52），同时六能力不掉超过 5 点。今天全部尝试均未同时满足两个条件。

## 结论（决定性的四条）

1. **39M 模型能学会 copy**：全参数诊断（select-copy 20k 行、batch 8、lr 5e-5、10k 步，初始 M）留出 select 90.5%、名字复制 91.5%、参数复制 99.1%。容量不是瓶颈。
2. **同一次训练会摧毁六能力**：无论回放比例、回放数据、lr、batch 还是冻结层，只要更新次数达到千级，六能力就大幅下降（见下表）。
3. **能力保持需要「少更新」**：Stage P 只用 600 次更新（batch 128、lr 2e-5）；3,000–15,000 次更新的任何配置都会漂移，包括**仅回放**训练。
4. **一阶梯度投影在 39M 维空间近似无效**：copy 与回放梯度的余弦仅 ±0.01–0.05，null-space 投影剔除的冲突分量 <0.1%；实测 copy 5.9%、六能力仍崩。

## 全部运行记录

初始化均为 `data/math-proof-stageP.json`（另有注明的除外）；`deployment=false`。

| # | 配置 | 数据 | 步数/batch/lr | copy（select 留出） | 六能力（math/reasoning/chat/chat_mt/essay/tools/cot） | 结果 |
|---|---|---|---|---|---|---|
| 1 | 平衡混音 28% copy token | 22.5k copy + 210k 回放池 | 15k / 8 / 5e-5 | 0%，名字 0%，参数 22–26% | 56/73/40/–/69.6/63/32 | 双失败 |
| 2 | KL 锚定 β=1.0 | 同 #1 | 15k / 8 / 5e-5 | 0%，名字 0%，参数 29–38% | 51/69/44/51.45/92.6/64/43 | essay 保住，其余失败 |
| 3 | 仅回放（回放池 mix.jsonl） | 210k 回放池 | 15k / 8 / 5e-5 | – | 52/72/47/51.75/70.4/63/44 | 能力漂移 |
| 4 | 仅回放（修配方：batch32、lr2e-5、essay 损失） | 210k 回放池 | 4k / 32 / 2e-5 | – | 33/72/43/52.05/82.7/60/39 | 能力漂移 |
| 5 | 仅回放（完整谱系池） | 382k 行、50M 字符 | 3k / 32 / 2e-5 | – | 21/77/28/49.8/58.6/57/27 | 能力漂移 |
| 6 | 冻结下层，只训最后 4 块 + head | select-copy 20k | 10k / 8 / 5e-5 | 0% | 0/0/0/48/54/0/0 | copy 学不会，能力也崩 |
| 7 | 全参数对照（诊断） | select-copy 20k | 10k / 8 / 5e-5 | **90.5%**，名字 91.5%，参数 99.1% | 未评 | 证明可学 |
| 8 | 梯度投影（null-space + 范数匹配） | 382k 谱系回放 + 20k select-copy | 2k / 32+32 / 5e-5 | **5.9%**，名字 7.2%，参数 82.2% | 32/69/32/50.55/60.7/55/24 | 双失败 |

权重合并（未列入训练）：task vector α=0.4/0.6 的 select 准确率均为 0%，技能在低 α 下带不过来，α=1 即诊断权重本身（能力已崩），路线不成立。

## 其他证据

- **回放池 vs 训练谱系**：`mix.jsonl` 是回放**池**，含大量模型未训过的高 loss 行（loss 1.3+）；v12 实际训练数据是 `stageM.train` / `stageP.train`（loss 0.3–0.5）。但即使用完整谱系（add-large → E → F → G → H → M → P，按原始 steps×batch 加权），3k 步仍崩，说明问题不只在数据内容。
- **完整谱系回放池**：`data/lineage-replay/replay.train.jsonl`，382,259 行 / 50,002,336 字符；覆盖审计 math 23.5M、reasoning 1.43M、cot 1.59M、essay 8.56M、tools 7.37M、chat 2.39M、chat_mt 1.18M、planning 1.55M 字符，均 ≥1M。manifest 见 `data/lineage-replay/manifest.json`。
- **梯度余弦**：投影训练器中 copy 与回放梯度余弦为 -0.008 ~ +0.030（39M 维），投影对 copy 梯度的修改 <0.1%。
- **冻结**：只训最后 4 块（9.08M / 39.01M 参数）时 copy 完全学不会（0%），六能力同时归零，说明能力与技能都依赖上层。

## 代码改动

- `tools/torch_train.py`：新增 `--kl-anchor-model` / `--kl-anchor-weight` / `--kl-anchor-skip-prefixes`（冻结参考权重的 KL 锚定）、`--train-last-blocks`（冻结下层）。
- `tools/torch_train_proj.py`：新增梯度投影训练器（null-space / PCGrad、梯度范数匹配、注意力预算裁剪）。
- `tools/build_balanced_copy_mix.py`、`tools/build_lineage_replay.py`、`tools/validate_copy_balance.py`、`tools/check_copy_acceptance.py`、`scripts/copy-balance-stage.sh`、`tools/control-*.sh`、`tools/freeze-copy-probe.sh`、`tools/largebatch-copy-probe.sh`、`tools/projection-copy-2k.sh`。
- `tools/merge_task_vector.py`：权重合并（已判定不采用）。

## 状态

**已决定（2026-12-08）：停在 v12（Stage P），MCP 标记为不支持。** 不实现 MCP 客户端、不做运行时兜底、不启动新的 copy 训练。

此前结论为未解决；按约定，梯度投影是本轮最后一次机制实验，之后不再自行启动训练。当时的剩余选项：
1. 运行时兜底：JSON Schema 约束解码 + 工具名枚举 + 校验失败重试（不解决「选错工具」，按 `docs/mcp-copy-plan.md` 只能标为未达训练验收）。
2. 缩小任务边界：部署时固定工具目录，使选择变成已知集合分类（需用户确认改需求）。
3. 停在 v12（Stage P），MCP 明确列为不支持。
