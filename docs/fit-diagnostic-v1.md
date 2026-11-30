# 拟合诊断：先证明能拟合，再谈泛化（v1）

日期：2026-11-29。范围：只回答一个问题——固定模型、词表与输出目标，从 v4 同一批 4032 题的小集开始把训练推进到拟合，再扩大到全量，看训练集能否被拟合、以及拟合后开发集是否迁移。本页不宣称任何推理能力，也不替换生产检查点。

## 固定项

| 项目 | 值 |
|---|---|
| 起点权重 | `out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json` SHA `f298e0bd42b182072d40a2edef5633bf4d2c3bffead129cb2f594b5f800a5d6b` |
| 词表 | 由起点检查点内嵌，`-tokenizer-from-init`，649 个 token |
| 架构 | 3 层 / 64 维 / 4 头 / context 4096 / fused / ReLU |
| 输出目标 | 原 proof 目标（`推导：根据已知信息判断；答案：X。`），`final-answer-weight=1`、`decision-loss-share=0` |
| 优化 | fresh Adam，LR 0.0003，batch 8，workers 4，seed 42，无 LR 调度 |
| 采样 | 类别均匀 → 行均匀 |
| 数据 | `data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl` SHA `8516d229fa7f39aeccaa15ace94e317c314818c4db8d4cece9f89d5cbcc44efd` |
| 小集 | `out/fit-diagnostic-v1/subset-192.proof.jsonl` SHA `b9ecf05225879994c27d1eb0446912c3459cca3e09a03f2eb90ed0dae1203aa8`，每任务每难度 2 组 = 16 组 / 192 题，整组保留 |
| 二进制 | `out/fit-diagnostic-v1/tinygpt.exe` SHA `2b28a4562b0718bf6ac5dd38b9c3041f37de591061847e3db9a51cbfca846428` |

epoch 定义：`steps × 8 ÷ 训练行数`。这是本次诊断的核心度量——项目此前所有推理实验都在 500–2000 步，即 **1–4 个 epoch**。

## 阶段 A：192 题

| 步数 | epoch | 训练题自由生成 | 完整组 | 答案位 argmax | 答案位 CE |
|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 65/192（33.9%） | 0/16 | 65/192 | 1.094 |
| 1000 | 41.7 | 130/192（67.7%） | 0/16 | 130/192 | 0.595 |
| 2000 | 83.3 | 167/192（87.0%） | 6/16 | 167/192 | 0.268 |
| 4000 | 166.7 | **187/192（97.4%）** | **14/16** | 187/192 | **0.080** |

step 4000 分任务：大小 91/96（94.8%）、CE 0.136；信息 96/96（100%）、CE 0.024。格式 192/192 有效。

自由生成与教师强制逐题完全相同（187/192），说明这一阶段瓶颈不在解码。

**同一模型在开发集**：大小 122/384（31.8%，格式 379/384）、信息 163/384（42.4%，格式 379/384），完整组均 0/32。训练 97% → 开发 32%/42%，这是记忆，不是规则。

## 阶段 B：全量 4032 题

| 步数 | epoch | 自由生成 | 教师强制 | 答案位 CE | 完整组 | 大小 | 信息 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 4000 | 7.9 | 1956/4032（48.5%） | 同左 | 0.918 | 0/336 | 36.5% | 60.6% |
| 8000 | 15.9 | 2182/4032（54.1%） | 同左 | 0.814 | 0/336 | 41.4% | 66.8% |
| 12000 | 23.8 | — | 2385/4032（59.2%） | 0.748 | 0/336 | 48.9% | 69.4% |
| 16000 | 31.7 | 2475/4032（61.4%） | 同左 | 0.708 | 0/336 | 51.8% | 71.0% |

自由生成与教师强制在两次实测中逐题完全相等（1956、2182、2475），格式 4032/4032 全部有效、零未知字符。

每 8 epoch 增量：+5.6 → +5.1 → **+2.2**。拟合在明显减速。

16000 步的类别混淆（答案位）：金标"是" 667 对 / 542 错成"否"；金标"否" 745 对 / 455 错成"是"；金标"无法确定" 1063 对（79.1%）。"无法确定"先学会，是/否仍互相混淆。

## 开发集迁移

| 步数 | 大小开发 | 信息开发 | 完整组 |
|---:|---:|---:|---:|
| 12000 | 127/384（33.1%） | 200/384（52.1%） | 0/32、0/32 |
| 16000 | 132/384（34.4%） | 199/384（51.8%） | 0/32、0/32 |

格式均 384/384 有效。大小开发始终在机会水平；信息开发随训练上升，但明显低于训练集的 71%。

## 同一批 192 题的全量对照

| 步数 | 阶段 A（只训这 192 题） | 阶段 B（训全部 4032 题） |
|---:|---:|---:|
| 4000 | 97.4%（166.7 epoch） | 44.8%（7.9 epoch） |
| 8000 | — | 52.1%（15.9 epoch） |
| 12000 | — | 58.3%（23.8 epoch） |
| 16000 | — | 57.3%（31.7 epoch） |

同一批题，阶段 A 在 167 epoch 时拟合到 97.4%，阶段 B 在 32 epoch 时只有 57.3%，且 12000→16000 略有回落。

## 结论

1. **容量与目标不是瓶颈。** 固定模型、词表、输出目标，192 题可以拟合到 97.4% 逐题、14/16 完整组、答案位 CE 0.080。此前"模型表示不了这类推理"的说法被这组数据否定。
2. **拟合所需曝光强烈依赖数据量。** 192 行要 167 epoch 才拟合；4032 行在 32 epoch 时仍只有 61.4%，且减速。项目此前 500–2000 步（1–4 epoch）的协议比拟合阈值低 1–2 个数量级，这解释了为什么二十多种单变量干预全都落在同一个"还没开始学"的区间、结果形状几乎相同。
3. **拟合小集不等于学会规则。** 192 行拟合后开发集 31.8%/42.4%，完整组 0/32，是纯记忆。
4. **部分拟合也不迁移。** 全量 61.4% 时，大小开发仍 34.4%（机会水平），信息开发 51.8%，完整组均 0/32。
5. **两个任务难度不同。** 信息题在同样预算下明显更快（71.0% vs 51.8%，CE 0.479 vs 0.936），大小题更接近接近饱和的慢曲线。

## 附：64 维 vs 128 维的拟合计速度对照

同一份 192 题、同一份词表、随机初始化 seed 42、LR 0.0003、batch 8、workers 8、1000 步，只改 `-dim`。

| 步数 | 64 维耗时 | 64 维 | 128 维耗时 | 128 维 |
|---:|---:|---:|---:|---:|
| 250 | 2m20s | 36.5% | 17m12s | 37.5% |
| 500 | 4m41s | 36.5% | 34m33s | 49.5% |
| 750 | 7m05s | 40.1% | 49m52s | 62.0% |
| 1000 | 9m27s | 40.6% | 1h05m | **71.9%** |

每步成本：64 维 0.57s，128 维 3.92s，**6.9 倍**（参数量只多 2.6 倍，属于超线性）。

三点结论：

1. **同步数下 128 维明显更强**：42 epoch 时 71.9% vs 40.6%。128 维随机初始化甚至超过了 64 维热启动同 epoch 的 67.7%。此前"加宽无用"（`v4-width-contrast-v1`）是在 500 步 = 1 epoch 下做的，属于欠训练区间，没有区分力。
2. **同墙钟时间下 64 维更强**：9 分钟时 64 维 40.6%，128 维只跑到约 145 步（约 37%）。交叉点大约在 **30–40 分钟**（64 维约 3500 步 / 128 维约 500 步），之后 128 维反超。
3. 所有点的严格格式都是 192/192，完整组 64 维 0/16、128 维 1/16。

对统一模型的含义：长时间训练（数小时）下 128 维按 epoch 计更划算；但 6.9 倍每步开销意味着在当前实现上不可行，**应当先把训练内核换成扁平缓冲区，再考虑 128 维**。

## 阶段 C：接续到约 127 epoch（2026-11-29）

阶段 B 结束后从 `c-step64000-step008000.json` 继续，共 40000 步，使用扁平内核（`-fast-kernel`，workers 8），耗时 49 分 08 秒（0.074 秒/步）。连同前面两段，这个检查点在 v4 训练集上累计约 **64000 步 ≈ 127 epoch**。

| 指标 | 阶段 B（32 epoch） | **阶段 C（约 127 epoch）** |
|---|---:|---:|
| 训练集自由生成 | 2475/4032（61.4%） | **3670/4032（91.0%）** |
| 答案位条件 CE | 0.708 | **0.215** |
| 训练集完整组 | 0/336 | **175/336** |
| ├ 信息 | 0/168 | **144/168（85.7%）** |
| └ 大小 | 0/168 | **31/168（18.5%）** |
| 信息（训练） | 71.0% | **98.5%**，CE 0.045 |
| 大小（训练） | 51.8% | **83.6%**，CE 0.384 |
| 信息开发集 | 51.8% | **72.7%** |
| 大小开发集 | 34.4% | **37.0%** |

自由生成与教师强制逐题完全相同（都是 3670/4032），格式 4032/4032 全有效。

类别分布：金标"否" 1251/1344、无法确定 1231/1344、是 1188/1344，三类均衡，不再是单类塌缩。

**结论：**

1. 训练不足这条线被排除。同样模型/数据/目标，epoch 从 32 推到 127，训练集从 61.4% 到 91.0%、完整组从 0 到 175。
2. **信息不足任务基本学会**：训练 98.5%、开发 72.7%、三类均衡。这是项目第一个在同分布未见数据上显著超过机会水平的推理任务。
3. **大小比较是独立问题**：训练能拟合到 83.6%、完整组 31/168，但开发集仍在机会水平（37.0%）。增加训练量解决不了它。
4. 信息题训练与开发仍有 26 点差距，说明有记忆成分；大小题差距 47 点，接近纯记忆。

## 边界与未回答

- 本次没有把全量真正训到拟合。61.4% 仍是"部分拟合"，因此"拟合之后能否迁移"**尚未回答**。
- 192 行拟合的组数是 16，统计量很小；开发集是此前已多次使用的内部诊断集，不是盲测。
- 答案位 CE 只对 `是/否/无` 三个首 token 归一化，不等于完整词表损失。
- 未做的对照：把 `-steps` 继续延长到 40k–60k；提高 LR；改 batch；float32。任何一项都可单独再做单变量。

## 复现

```powershell
# 小集
.\out\fit-diagnostic-v1\tinygpt.exe train-chat -data out/fit-diagnostic-v1/subset-192.proof.jsonl -persona data/persona/rabbit.json -init out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json -tokenizer-from-init -dim 64 -layers 3 -batch 8 -workers 4 -lr 0.0003 -seed 42 -steps 4000 -log-every 200 -save-every 1000 -loss-samples 96 -final-answer-weight 1 -decision-loss-share 0 -out out/fit-diagnostic-v1/a-step4000.json
# 全量
.\out\fit-diagnostic-v1\tinygpt.exe train-chat -data data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl -persona data/persona/rabbit.json -init out/reasoning-expansion/v4-all-kinds-coverage-v1/step000500.json -tokenizer-from-init -dim 64 -layers 3 -batch 8 -workers 4 -lr 0.0003 -seed 42 -steps 16000 -log-every 1000 -save-every 4000 -loss-samples 96 -final-answer-weight 1 -decision-loss-share 0 -out out/fit-diagnostic-v1/b-step16000.json
# 自由生成
.\out\fit-diagnostic-v1\tinygpt.exe eval-reasoning -model <checkpoint> -cases <cases.jsonl> -training <cases.jsonl> -persona data/persona/rabbit.json -answer-format proof -tokens 64 -out <report.raw.json>
# 答案位探针（默认跳过，需显式环境变量）
$env:TINYGPT_FIT_CASES="data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl"
$env:TINYGPT_FIT_CHECKPOINTS="b-step16000=out/fit-diagnostic-v1/b-step16000.json"
$env:TINYGPT_FIT_OUT="out/fit-diagnostic-v1/b-probe-16000.json"
go test -run TestFitDiagnosticAnswerPositionProbe -count=1 -timeout 60m -v .
```

## 产物

- 训练日志：`out/fit-diagnostic-v1/a-train.log`、`b-train.log`
- 检查点：`a-step4000*.json`（4 份）、`b-step16000*.json`（4 份）
- 自由生成报告：`a-step*.raw.json`、`b-step*-train.raw.json`、`b-step*-{size,information}-dev.raw.json`、`b-step*-subset.raw.json`
- 答案位探针：`a-probe*.json`、`b-probe-4k8k.json`、`b-probe-16000.json`
- 探针实现：`fit_diagnostic_probe_test.go`（默认 SKIP，不进常规套件）
- 汇总脚本：`scripts/summarize_fit_diagnostic.py`
