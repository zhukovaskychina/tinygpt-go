# 2026-12-06 essay v6：标点/EOS 损失权重

## 问题

v5 的 token 级 repeat unlikelihood 把 penalty 下的片段重复从 98/100 行降到 81/100 行，但**贪心截断仍是 63/100**，模型不会自己收句；`。`/EOS 在 500 字作文里只占约 1/500 的损失，没有收句压力。

## 处理

在 v5 基础上只加 essay 行的标点/EOS 损失权重：

- `tools/torch_train.py` 新增 `--essay-punct-weight`（`。！？` 的损失倍数）与 `--essay-eos-weight`（EOS 的损失倍数），只作用于 `essay` 前缀的类别；
- v6 取 `--essay-punct-weight 3 --essay-eos-weight 4`；
- repeat unlikelihood 保持 v5 的权重 0.1 / 窗口 64；数据、初始化、步数、seed 全部不变。

| 项 | 值 |
|---|---|
| 数据 | `/root/autodl-tmp/p0-pilot-20261206-v4/data/mix.jsonl`，189,785 行，SHA `a43c3592…` |
| 初始化 | `mixed-2026-12-05-120249-comprehensive-balanced-course.json`，SHA `a7612171…` |
| steps × batch | 22,000 × 32（3.71 epoch） |
| lr / seed | 1e-4 / 20261206 |
| 额外损失 | UL 0.1；`。！？` ×3；EOS ×4 |
| 输出 | `/root/autodl-tmp/p0-pilot-20261206-v6/data/p0-pilot-run6.json` |
| 日志 | `/root/runs/p0-pilot-20261206-v6.log` |
| 启动脚本 | `scripts/p0-pilot-v6-launch.sh` |
| deployment | false |

## 证据

- 冒烟（20 步 batch 4）：启动头打印 `essay_punct_weight=3.0 essay_eos_weight=4.0 repeat_unlikelihood_weight=0.1`；作文 batch 上 `ul=0.5616`。
- 训练：`started_at=2026-12-06T18:45:19+0800`，`finished_at=2026-12-06T19:44:09+0800`，3,529.5 s；末步 `loss=0.6142 ul=0.2652`；`final_loss=0.5338`。
- 权重：`p0-pilot-run6.json`，SHA256 `1b6524f7f90c94546ed1a61206636174374ebeb0b5810f067ee5164394639a87`，`deployment=false`。
- 评测：`p0-pilot-eval-v6-greedy.json`、`p0-pilot-eval-v6-penalty.json` 及两份 `.full.json`。

### 六能力（v5 vs v6）

| 能力 | v5 贪心 | v6 贪心 | v5 penalty | v6 penalty |
|---|---:|---:|---:|---:|
| math | 58 | 55 | 59 | 55 |
| reasoning | 80 | 80 | 80 | 80 |
| chat | 50 | 50 | 50 | 50 |
| essay rubric（截断） | 79.04（63） | **90.41（49）** | 97.97（16） | **98.72（6）** |
| tools full / final | 67 / 68 | 64 / 64 | 66 / 68 | 64 / 64 |
| cot | 46 | 41 | 44 | 42 |

配对 McNemar（同一批 100 题，v5 vs v6）：math 4/1、reasoning 4/4、cot 12/7、tools 5/2，p 值分别 0.375 / 1.000 / 0.359 / 0.453（penalty 下同样均 >0.2）。下降点估计存在，但**未达到统计显著**，不能归因于标点权重。

### 作文全文（100 篇）

| 指标 | v5 贪心 | v6 贪心 | v5 penalty | v6 penalty |
|---|---:|---:|---:|---:|
| 截断 1024 | 63 | **49** | 16 | **6** |
| 字符中位 | 1024 | 928 | 392 | 418 |
| 零句末标点 | 26 | **1** | 0 | 0 |
| ≥5 句 | 38 | **95** | 99 | 100 |
| 唯一字中位 | 36 | **45** | 104 | **111** |
| 唯一字 ≥80 | 2 | 0 | 79 | **84** |
| 以标点结尾 | 22 | **38** | 77 | 63 |
| 片段重复中位 | 150 | **86** | 18 | 17 |
| ≥10 次片段重复的行 | 100 | 99 | 81 | 86 |
| rubric 均分 | 79.04 | **90.41** | 97.97 | **98.72** |

结论：

- 标点/EOS 权重把**截断**明显压下来（贪心 63→49，penalty 16→6），句读结构大幅改善（零句号 26→1，≥5 句 38→95）。
- **内容复读没有解决**：贪心仍有 99/100 行 ≥10 次片段重复；penalty 下反而 81→86，片段重复中位 18→17 基本不变。样例仍是“小鸟、小鸟、……”“小花开开心心……”，“蜗牛爬呀爬呀”。
- 因此标点权重是结构修复，不是复读修复；下一步应做 4-gram unlikelihood。

## 状态

部分解决：截断基本解决（penalty 只剩 6/100），复读仍未清除；v6 仍不是交付候选。下一步：4-gram unlikelihood（当目标 token 会续写已出现的 4-gram 时压概率），单变量重训。

## 追加：no-repeat 解码与 4-gram UL 的负结果

### no-repeat 4-gram / 3-gram（v6 权重，六项同时加 penalty 1.15）

| 解码 | essay rubric | 截断 | math | reasoning | chat | tools full/final | cot |
|---|---:|---:|---:|---:|---:|---:|---:|
| penalty | 98.72 | 6 | 55 | 80 | 50 | 64/64 | 42 |
| penalty + no-repeat 4 | **99.75** | **0** | 55 | 80 | 50 | 63/64 | 42 |
| penalty + no-repeat 3 | **100.0** | **0** | 55 | 80 | 50 | **54/64** | 42 |

no-repeat 4-gram 是可用解：零截断、100/100 有 ≥5 句、唯一字中位 124，4/5/6-gram 最大重复都是 1；代价是 tools 只掉 1 题（full 63、final 64 不变）。no-repeat 3-gram 虽然 essay 100 分，但 **tools full_correct 从 64 掉到 54**，约束过强会改坏工具 JSON，不采用。

残余问题：no-repeat 4 下 2-gram 重复中位 16、最高 60，85/100 行仍有 ≥10 次 2-gram 重复（“蜗蜗蜗牛”“小鸟和小鸟”）；作文中位长度从 500 降到 378，最短 126 字。rubric 99.75 仍然高估可读性。

### 4-gram unlikelihood 的训练信号

`tools/torch_train.py` 已加 `--ngram-unlikelihood-weight/--ngram-size/--ngram-window`，冒烟可运行。但统计 essay 训练语料：

- 4-gram 在窗口 64 内重复的位置只占 **2.27%**（中位 1.25%，8,890 行中 6,508 行至少一处）；
- 同一口径 token 级重复占 **42.9%**（中位 44.6%）。

gold 文本里重复 4-gram 很稀，且多数是合法的“小蜗牛在/小蜗牛爬”。按 0.1 权重训练，梯度只覆盖约 0.16% 的总 token，预期接近无效；强行提高权重会惩罚合法重复。因此 **v7 按原设计不启动**，除非改成 on-policy 生成负样本（用模型自己生成的循环片段做 unlikelihood），那是更大的实现。

当前 essay 的最优组合是 v6 权重 + penalty 1.15 + no-repeat 4-gram；结构问题基本解决，内容层面的 2–3 字结巴和短作文仍是未解决问题。

### 追加：penalty 1.3 + no-repeat 4-gram

为避免 2 字结巴，测试更强 penalty（窗口 64、1.3）：

| 解码 | essay 字符中位 | 2-gram 重复中位/最大 | 2-gram ≥10 行 | 3-gram 最大 | 唯一字中位 | math | cot | tools |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1.15 + nr4 | 373 | 16 / 60 | 85 | 27 | 124 | 55 | 42 | 63/64 |
| **1.3 + nr4** | **433** | **6 / 14** | **13** | **6** | **158** | 52 | 39 | 63/64 |

配对 McNemar（1.15 → 1.3）：math 3 失 0 得（p=0.250）、cot 3 失 0 得（p=0.250）、tools 完全一致、reasoning 不变。math/cot 的 −3 不显著，essay 的 2-gram 结巴从 85/100 行降到 13/100，代价可接受。

**结论：v6 权重 + penalty 1.3 + no-repeat 4-gram 是当前的 essay-best 解码。** 残余问题从“复读”转为“内容不连贯”：样例里角色和事件会跳（小狗/大象/小猴混在一起），这是 20M 模型容量与作文语料的问题，不是 n-gram 解码能修的。

`scripts/p0-pilot-v6-launch.sh` 的 eval 已改为 `--repetition-penalty 1.3 --no-repeat-ngram 4`。
