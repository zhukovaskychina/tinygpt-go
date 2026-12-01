# mixed-7m v1

给 20M 统一模型（4,161 字表 / dim 384 / 9 层 / 12 头 / context 1024）的六能力混合训练集。

## 规模

| 能力 | 前缀 | 训练行 | 开发行 | 泛化行 | 可用池 |
|---|---|---:|---:|---:|---:|
| 解题 math | 【解题】 | 600,000 | 30,000 | 0 | 600,000（20 个家族各 30k） |
| 推理 reasoning | 【推理】 | 120,000 | 6,000 | 0 | 229,662（含传递关系） |
| 对话 chat | 【对话】 | 200,000 | 10,000 | 14,944 | 301,248（含短/长多轮） |
| 作文 essay | 【作文】 | 50,000 | 363 | 323 | 6,969 |
| 工具 tools | 【工具】 | 300,000 | 15,000 | 0 | 560,701（含两/三工具与条件分支） |
| 推导 cot | 【推导】 | 120,000 | 5,000 | 0 | 68,533 |
| **合计** | | **1,390,000** | **66,363** | **15,267** | |

- 文件：`train.jsonl`、`dev.jsonl`、`gen.jsonl`
- `gen.jsonl`：对话和作文按文本哈希 5% 切出的行，已从 train 排除
- 体积约 1.4 GB
- 构建脚本：`scripts/build_mixed_corpus.py`
- 冻结信息：`manifest.json`
  - train `1e71908497e5bd3f88c33c22dcf8d27f42a009434a356067c1003eaf19aea94c`
  - dev `f2b5c276d28f9d8f0aee60c737168f2bb0c46a055f8f47e3f2948e0c230beca1`
  - gen `8cd99943402a05abd1dfec189917bb96297b9819a1eec6d569cc094b5c77c0a2`

## 规则

- 任务前缀只加在**第一条 user 消息**开头；工具轨迹里的 `结果：` 消息不加前缀。
- 所有字符必须属于 4,161 字统一词表；整条消息总字符数 ≤ 900（含前缀）。
- 作文只保留 ≤800 字的 G01–G05；BELLE 只做词表/长度过滤。
- 解题从 20 个家族各抽 30,000 行；推理来自 bAbI-zh v2-large + reasoning-v4 + transitive-7m；对话来自 persona + BELLE + multiturn + multiturn-long；工具来自 brute-force tools + toolchain + toolchain3 + toolchain-cond；推导来自 `data/cot-7m/v1`。
- 开发集优先使用源数据自带的 dev 文件；对话和作文按文本哈希 5% 开发、5% 泛化。

## 训练开关

用 `tools/torch_train.py` 时显式指定：

```
--sampler rows --loss-normalization sample
```

- `--sampler rows`：按文件行均匀抽，保持本文件的能力配比。
- `--loss-normalization sample`：每条样本先算自身平均损失再对 batch 平均，避免长作文主导。

## 注意

- 本文件是训练语料，不是评测集；`dev.jsonl` 只用于训练侧监控。
- 直答和推导是两种输出格式，题面前缀不同（【解题】/【推理】 vs 【推导】），不能混算一个指标。
- 泛化评估请使用 `data/generalization-7m/v1`。
