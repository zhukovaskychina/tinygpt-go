# 交接：多跳规则实验（2026-12-01 夜间，给 Codex）

## 状态

- **已暂停**，2026-12-01 23:41。GPU 上没有训练或评测进程，支线会话也已停手。
- 暂停原因：扩量训练集被查出**留出名字泄漏**（见“已知问题”），开训前被审计拦下。
- 数据已上传完成并校验：`/root/autodl-tmp/rule-multihop/big/train.jsonl`，SHA256 `33bf43e2de723a24ce68a42bfaefa00883b593c506a207683dfa2ff0b74f47ac`，与本地一致。

## 这一晚已经确认的结论

1. **百万名字池下，2 跳传递可学，但上限约 72–75%。**
   - 支线 60k 步（16 epoch）：训练拟合 86.05%、留出名字 72.15%、留出反事实 68.55%，拟合-留出差 13.9 点。
   - 我们 10k 步（批次 32）：训练名新题 75.3%、留出名新题 74.5%，差 0.8 点。
   - 20k 步反而降到 71.0/71.0：不是欠拟合，是决策边界偏移（“是”被改判成“无法确定”的量增加）。

2. **训练行本身能到 87.7%（loss 0.031），新题只有 71%。** 说明模型在背具体题目；名字维度（熟名 71.0 vs 生名 71.0）没有差距。下一步应加题目多样性，而不是加参数。

3. **推导监督（F 编号 + 逐步推导）在同预算下更差**：B 臂 64.9/67.2，答案版胜出。正式格式用答案版。

4. **捷径审计与对齐审计已工具化**：
   - `scripts/audit_rule_shortcuts.py`：v1 语料的全量求和/差值求和捷径 100%，v2 降到 0–1%；关系题“恒为是”的捷径也已修复。
   - 支线的 `scripts/audit_train_eval_alignment.py`：检查事实条数、名字数、分量数、查询名在证据中、题目重叠；第 1 轮硬负例正是被它抓出 3 处错配（4 vs 2 事实），那次训练因结构错配失败（模型 0 次输出“无法确定”）。

## 数据与权重

| 对象 | 路径 | SHA256 | 状态 |
|---|---|---|---|
| 2 跳答案版训练（25k 题，500k… 实为 50k 行） | `data/reasoning-multihop-pool/v1/train.hops2.jsonl` | `342e83c6…` | 有名字泄漏（见下），仅作历史对照 |
| 2 跳评测（熟名/生名各 2,000） | `data/reasoning-multihop-pool/v1/eval-{seen,holdout}.hops2.base.jsonl` | `33152a1d…` / `4c5abb38…` | 部分污染（见下） |
| 2–9 跳训练（各 50k 行） | `data/reasoning-multihop-pool/v1/train.hops2..9.jsonl` | 见 manifest | 同上，名字泄漏 |
| 扩量 2 跳（250k 题，500k 行） | `data/reasoning-multihop-2hop-big/v1/train.jsonl` | `33bf43e2…` | **已确认泄漏，禁止用于训练** |
| 20M 随机初始化 | `/root/runs/elementary-20m/init.json` | `6344819a…` | 可用 |
| 91M 随机初始化（768 维/12 层） | `/root/autodl-tmp/rule-multihop/init-768x12-seed42.json` | `6c6ea125…` | 已生成验证，未使用 |
| 2 跳答案版检查点（10k 步） | `/root/autodl-tmp/rule-multihop/out/answer.json` | — | 对应 75.3/74.5 |
| 2 跳答案版检查点（20k 步） | `/root/autodl-tmp/rule-multihop/out/answer20k.json` | — | 对应 71.0/71.0，训练行 87.7% |
| 第 1 轮硬负例检查点 | `/root/autodl-tmp/rule-multihop/out/hard.json` | — | 结构错配，作废 |
| 推导版检查点 | `/root/autodl-tmp/rule-multihop/out/deriv.json` | — | 64.9/67.2，留作变体 |

## 已知问题（必须先修）

**留出名字泄漏。** 生成器在“无法确定”行里把链外查询名 d 取自**另一个名字池**：训练行的 d 来自留出池，于是 20,000 个留出名字中有 98.5%（19,692 个）出现在训练题里（83,254 次），只是从不作为事实实体出现。同一份逻辑也污染了两套评测：
- eval-seen 中约 23/200 行含留出池名字；
- eval-holdout 中约 35/200 行含训练池名字；
- 扩量数据集的 eval 只生成了 200 行（应为 2,000）。

后果：**“没见过的名字”这个说法不成立**。虽然关系信息没泄漏（d 不参与事实），但名字这一层已经被模型见过，所以不能用这批数据下“名字维度无差异”的强结论。此前 75.3/74.5 的差值结论仍可作为“训练行 vs 新题”的证据，但不能当作“名字泛化”的证据。

## 修复方案

改 `scripts/prepare_multihop_pool.py` 的 `emit()`/`make_problem()`：

1. 训练行的链名与 d 都只从训练池抽；
2. eval-seen 只用训练池；
3. eval-holdout 只用留出池；
4. eval 每套至少 2,000 题；
5. 重生成后先跑 `scripts/audit_train_eval_alignment.py`（结构 + 题目重叠）和名字池隔离检查，再开训。

## 下一步实验（数据修好之后）

1. **扩量 2 跳**：250k 题、500k 行，10k 步 ≈ 0.64 epoch，同时报训练行准确率、熟名新题、生名新题。
   - 训练行下降 + 新题上升 → 背题假设成立，沿“加数据多样性”走；
   - 新题不动且 loss 高 → 欠拟合，加 20k 步（1.28 epoch）；
   - 新题不动且 loss 低 → 规则本身学不全，进入容量或监督强度讨论。
2. **容量对照（可选）**：91M 初始化已就绪，同超参 10k 步约 45–60 分钟；换维度后只横向比“训练行-新题”两个数，不跨模型比绝对值。
3. 2 跳上限推上去之后再进 2→9 跳课程（每档上限 1 万步、训练名与留出名差 ≤5 点、训练名不低于 80%）。

## 不要做的事

- 不要在 `33bf43e2…` 这份泄漏数据上开训。
- 不要用 33bf43e2 里的 200 行 eval 当正式数字。
- 不要改已发布产物 `out/*.json` 的名字（见 AGENTS.md 硬性约定）。
- 实验检查点一律 `deployment=false`。

## 关键脚本与入口

| 用途 | 路径 |
|---|---|
| 多跳数据生成 | `scripts/prepare_multihop_pool.py`（支持 `--hops/--out/--seed`） |
| 硬负例生成（结构有缺陷，仅参考） | `scripts/prepare_multihop_hard.py` |
| 捷径审计 | `scripts/audit_rule_shortcuts.py` |
| 训练/评测对齐审计 | `scripts/audit_train_eval_alignment.py` |
| 批量评测 | `out/reasoning-expansion/speedtest/eval_answer.py`（`--batch-size`、`--tokens`） |
| 分组采样训练器 | `out/reasoning-expansion/speedtest/torch_train_grouped.py`（`--group-length-buckets`） |
| 训练器/模型 | `/root/runs/rules-60-40/torch_train_speed.py`、`torch_gpt.py`（含 `generate_batch`） |
| 远端实验目录 | `/root/autodl-tmp/rule-multihop/{data,hard,big,derivation,out,logs,evals}` |

## 复现本次基线（修好数据后）

```bash
# 训练
PYTHONPATH=. python -u evals/torch_train_grouped.py --init /root/runs/elementary-20m/init.json \
  --data <train.jsonl> --out out/xxx.json --persona /root/runs/elementary-20m-runs/persona.json \
  --steps 10000 --batch 32 --group-batch 16 --rows-per-group 2 --group-length-buckets 8 \
  --attention-budget 5e7 --lr 0.0003 --seed 42 --max-seq 768 --log-every 500 --save-every 2000 \
  --device cuda --amp

# 评测（三组：训练行 / eval-seen / eval-holdout）
PYTHONPATH=. python -u evals/eval_answer.py --model out/xxx.json \
  --samples <train.jsonl> <eval-seen.jsonl> <eval-holdout.jsonl> \
  --limit 2000 --persona /root/runs/elementary-20m-runs/persona.json --batch-size 32 --tokens 96
```
