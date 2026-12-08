# 2026-12-07 math proof v2：六个硬族证明式语料与两段式训练

## 日期

2026-12-07

## 问题

分族诊断（`docs/logs/2026-12-07-math-tools-per-family-diagnosis.md`）显示：`mul-3x2` 训练 30%、`word-book` 39%、`fraction-large` 63%、`geometry-large` 1%、`parallelogram-large` 0%。这些族在**训练行上**就没拟合，错误是多位数进位/借位链算错。直接答案监督要求模型在一次前向里完成全部中间状态；需要把乘法、除法、约分、面积和单价问题的推导步骤显式写进监督。

## 数据设计

新目录 `data/math-proof-v2/v1/`，`tinygpt-course-row-v1`，seed 20261207。

| 类别 | 行数 | 作用 |
|---|---:|---|
| p0-math-mul-3x2 | 77,824 | 原评测族，全量有序对扣除冻结题 |
| p0-math-mul-2x2 | 8,100 | 乘法规则覆盖 |
| p0-math-mul-3x3 | 10,000 | 乘法规则覆盖 |
| p0-math-mul-2x1 / 3x1 / 4x1 | 720 / 7,200 / 20,000 | 单位数乘法进位链 |
| p0-math-add-large | 20,000 | 7–8 位加法进位链（面积/应用题最后一步） |
| p0-math-div-3d | 14,930 | 长除法逐位商/余 |
| p0-math-fraction-large | 69,975 | 同分母加法 + 约分 |
| p0-math-fraction-sub | 10,012 | 同分母减法 + 约分 |
| p0-math-geometry-large | 79,996 | 长方形面积 = 长×宽，分位乘 + 求和 |
| p0-math-parallelogram-large | 79,998 | 平行四边形面积 = 底×高 |
| p0-math-word-book | 67,694 | 总价 = 单价×数量 |

- 每个问题生成两条视图：`proof.train.jsonl`（`推导：…；答案：X。`）与 `direct.train.jsonl`（`答案：X。`），共 466,449 问、932,898 行。
- 证明链：乘法用按位部分积 + 顺序求和；单位数乘法写逐位进位；除法写逐位商/余；分数写分子相加、gcd、同除；面积/应用题先写公式再套乘法链。
- 冻结题排除：p0 `math.train.jsonl` 与 `math.dev.jsonl` 的全部 41,288 个问题不进入新语料，避免与既有 train/dev 重复。
- 文件 SHA256（manifest 内）：`proof.train.jsonl`、`direct.train.jsonl`；manifest 同时记录 v11 初始化 SHA、vocab SHA、生成器 SHA、排除题 SHA。

### 泛化补充语料 `data/math-proof-v2/extra-v1/`

v1 的 46.6 万行里，每个族只看一次；为提升未见乘数对的精度，另造一批**全新唯一行**（与 v1、add-large-v2、p0 train/dev 全部不重合）：

| 类别 | 行数 | 说明 |
|---|---:|---|
| p0-math-geometry-large | 40,000 | 新 4 位×4 位 |
| p0-math-parallelogram-large | 40,000 | 新 4 位×4 位 |
| p0-math-mul-4x1 | 30,000 | 新 4 位×1 位（v1 只用了 20,000 / 72,000 空间） |
| p0-math-word-book | 18,000 | v1 后剩余的全部可用对 |
| p0-math-add-large-v3 | 150,000 | 新 7–8 位加法（进位精度主训练） |

- 生成器 `scripts/build_math_proof_extra.py`，seed 20261209；每族独立校验，结构错误 0、OOV 0、重复问句 0，真实 encoder 校验 0 错误，与 41,288 个冻结题 0 重合。
- 文件 SHA256：`proof.train.jsonl` `adfc548d…86ab5`，`direct.train.jsonl` `bac51067…100a4f`（278,000 行/文件）。

## 校验

**本地独立校验**（不复用生成器函数）：932,898 行逐行按题干重算答案，检查 schema、角色、答案位 span、`答案：X。` 结尾、无换行、无任务标签；**0 错误**。

**GPU 真实 encoder 校验**（`scripts/validate_math_proof_v2.py`，v11 词表 5,188 字符）：

- proof：466,449 行，max input 262 token，max target 196 token；
- direct：466,449 行，max input 80 token，max target 14 token；
- 字符往返、assistant 监督、EOS 监督、answer span 全部通过；
- 与冻结 train/dev 题重合 0；
- 回放 `mix.jsonl` 最长行 1,444 字符，`--max-seq 8192` 无截断。

## 训练配置

初始化：v11 `p0-pilot-run11.json`，SHA256 `2597f6c05bd992eda86d20fac92cf1c44a3641e4d573fecf6d0cabbf7d14192e`。

**Stage A（proof）**：

| 项 | 值 |
|---|---|
| 数据 | `stageA.train.jsonl` 777,415 行 = proof 466,449 + 回放 310,966 |
| 回放比例 | 40%，按 v9 类别权重分层（math 17 / reasoning 15 / tools 9 / cot 11 / essay 10 / chat+mt 21 / 其他 17） |
| batch / steps | 256 / 3,050（≤1 epoch） |
| lr | 5e-5 |
| 损失 | token CE + `--answer-aux-weight 0.5` |
| 输出 | `math-proof-stageA.json` |
| 日志 | `/root/runs/math-proof-v2-stageA.log` |

**Stage B（direct）**：

| 项 | 值 |
|---|---|
| 数据 | `stageB.train.jsonl` 932,897 行 = direct 466,449 + proof 93,290 + 回放 373,158 |
| 回放比例 | 40%；proof 占 10% |
| batch / steps | 256 / 3,650（≤1 epoch） |
| lr | 3e-5 |
| 输出 | `math-proof-stageB.json` |

- 每问的累计曝光：proof 1 次 + direct 1 次；Stage B 抽 20% proof 复训，单个问题最多 1.2 次 proof。
- 不是 fast-kernel 路径；PyTorch 训练，checkpoint 与 Go 加载格式一致。

**深度上采样（9 → 18 层）**：

Stage B 的直接作答在 geometry/parallelogram 上是 0%，证明链需要 8 级串行进位，9 层串行深度不够。做法：

| 项 | 值 |
|---|---|
| 脚本 | `scripts/upcycle_depth.py` |
| 结构 | 旧 9 块按单调顺序铺到 18 块；新增 9 块的 q/k/v/out/fc/proj 置零（恒等块） |
| 保持性 | 同一 prompt 的贪心输出与 9 层逐字相同（`请计算918乘44。`） |
| 参数 | 39,010,560（= 2·V·d + T·d + 12·L·d² + 4·L·d + 2·d，与 Go `Config.ParameterCount` 一致） |
| 输出 | `stageA-depth18.json`、`add-large-depth18.json`（后者从前者热启） |

**add-large v2（5–8 位加法）**：`scripts/build_add_large_v2.py` 生成 200,000 对，27.61M token，0 错误；1200 步、batch 128、lr 5e-5，final loss 0.2166（`/root/runs/add-large-depth18.log`）。

**Stage E（18 层，serial-carry 族 proof）**：

| 项 | 值 |
|---|---|
| 数据 | `stageE.train.jsonl` 463,029 行 = geometry/parallelogram/mul-3x2/mul-4x1/add-large 全部 proof 279,818 行 + 40% 回放 183,211 行 |
| 初始化 | `add-large-depth18.json`（18 层，39.01M） |
| batch / steps | 128 / 3,620（≈1.0 epoch） |
| lr | 4e-5；token CE + `--answer-aux-weight 0.5` |
| 输出 | `math-proof-stageE.json`，final loss 0.3905 |
| 日志 | `/root/runs/math-proof-v2-stageE.log`（`finished_at=2026-12-07T14:28:28+0800`） |
- 检查点：Stage A `0ae9a444b50e7d8a3e6cb11fa41970404c31535a15f3bf92814b8680d0c961b9`；Stage B `77ac6853b7f74bcce05305073161800321cb1aa2f41d43919d9c95f5b5e14aa2`。
- 日志：`/root/runs/math-proof-v2-stageA.log`、`stageB.log`、`math-proof-v2-chain.log`；评估产物在 `/root/autodl-tmp/math-proof-v2-20261207/eval/`。

**Stage H（tools 实体复制）**：

根因实测：p0 tools 只有 16 个城市、6 种时间说法；评测用 8 个未见城市和 5 种未见时间短语，模型不照抄、只回吐记忆里的高频实体。

| 项 | 值 |
|---|---|
| 数据 | 四批共 132,736 行：`tools-copy-v1` 46,490（纯文本返回）＋`tools-json-v2` 58,006（通用 JSON：键值/MCP 信封/数组/嵌套/布尔）＋`fc-v1` 25,000（function calling，函数名参数名逐行随机）＋`math-facts-v1` 3,240（0–9 乘加减全表 + 45 条乘法口诀，6 种问法） |
| 乘法表缺口 | 全语料单位数×单位数 **0 行**；实测 F 的 2–9 乘法表仅 29/64，错误是把个位结果补成两位数（2×3→60、3×3→99）；加法 58/64 同类错误 |
| 排除 | 评测实体厦门/大连/昆明/森林/沙漠/海边/长沙/青岛与 5 种时间短语全部禁用；城市用字必须全部在词表内（过滤掉潍、淄、莆等 12 个 OOV 字） |
| 校验 | 结构错误 0、重复 0、OOV 0、评测实体泄漏 0 |
| 配比 | `stageH.train.jsonl` 265,829 行 = tools 129,496 + 证明切片 30,001（G 中只见过 1 次，H 为第 2 次）+ 40% 回放 106,332 |
| 防漂移 | 证明切片维持推导链作答习惯，避免 H 的回放把数学拉回直答格式 |
| 训练步数 | 2,100 步（batch 128，≈1 epoch） |

**Stage I（深度 18 → 24 层实验）**：

| 项 | 值 |
|---|---|
| 上采样 | `upcycle_depth.py --layers 24`，新 6 块恒等初始化，函数保持性逐字验证 |
| 参数 | 49,636,608（+27%）；`.tgpt` f32 约 198 MB |
| 数据 | `stageI.train.jsonl` 72,070 行 = 新 4 位×4 位几何/平行四边形 40,000 + 乘法表 3,240 + 40% 回放 28,830 |
| 训练 | init `math-proof-stageH-depth24.json`，batch 128，1,120 步（2 epoch），lr 2e-5 |
| 目的 | 检验额外深度能否提升 4×4 的链内精度；不指望改善闲聊 |

### `.tgpt` Go 端冒烟

`math-proof-stageF.tgpt`（156,058,021 bytes）在 Go 侧 `weights -in -inspect` 解出 `params=39010560 dim=384 layers=18 heads=12 vocab=5190`，`generate` 能正常出词；与 Python 打包前的 `verify max_abs_diff=0` 一致。
| JSON 校验 | 逐行 `json.loads` + 独立重算答案：键值/信封/数组/嵌套全部 0 错误，OOV 0 |
| FC 校验 | 调用里的函数名必在 schema 内、参数键与 schema 完全一致、每个值都出现在问句里，25,000 行 0 错误 |
| 留出探针 | `probe_json_fc.py`：8 条未见 JSON schema + 6 条未见函数 schema，评测时单独报分 |
| 训练 | init `math-proof-stageG.json`，batch 128，2 epoch（1,210 步），lr 2e-5，essay 权重同 F |
| 输出 | `math-proof-stageH.json` → `math-proof-stageH.tgpt` |

## 六能力交付闸门

`scripts/six_ability_gate.py` 读候选的六能力 JSON，与 v11 贪心基线逐项比较：

| 能力 | 基线 | 判据 |
|---|---:|---|
| math | 63 | 按答案位计分（允许推导链），掉 >3 点失败 |
| reasoning | 87 | 掉 >3 点失败 |
| chat | 49 | 掉 >3 点失败 |
| chat_mt | 51.45 | 掉 >3 点失败 |
| essay | 81.44 | 掉 >3 点失败，且截断 >50 条失败 |
| tools | 70 | 掉 >3 点失败 |
| cot | 50 | 掉 >3 点失败 |

- 比项目要求的 5 点更严，用 3 点；essay 截断单列，防止「分数高但整篇被截」。
- math 同时打印整句严格匹配与答案位匹配：推导链作答时严格分会降到 0，但答案位分才反映真实算术能力。
- 口径已由用户确认采用**答案位判分**；用同口径重跑 v11 数学（`eval/v11-math.json`）得到 answer_exact = 63，与严格分相同，因此基线仍取 63。
- 自测：用 v11 自己的六能力文件跑闸门，七项 delta 全为 0、`GATE PASSED`。
- evalF、evalG 末尾自动跑闸门，结果写 `eval/stage{F,G}-gate.json`。

## 结果

### 六能力（Stage F，100 题/项，贪心；math 按答案位）

| 能力 | v11 | F 贪心 | 变化 | F best |
|---|---:|---:|---:|---:|
| math | 63 | **69** | +6 | 65 |
| reasoning | 87 | 85 | −2 | 85 |
| chat | 49 | 49 | 0 | 49 |
| chat_mt | 51.45 | 51.75 | +0.3 | 52.05 |
| essay rubric | 81.44 | **88.94** | +7.5 | 100.00 |
| tools full/final | 70 | 70 | 0 | 64 |
| cot | 50 | 51 | +1 | 46 |

闸门：**FAILED（essay 截断 66 > 50）**。分数涨了 7.5，但贪心模式下 100 篇里 66 篇没在 1024 token 内写完；best 模式（重复惩罚）截断 0、rubric 100。结论：essay 能力在，停止行为不稳。

### 分族（p0 dev，直接作答）

geometry-large **0**、parallelogram-large **0**、mul-3x2 30、word-book 31、div-3d 81、fraction 64、decimal 93、equation 98–100。

18 万条直答行把模型拉回直答格式，4×4 在直答下仍为 0；math 69 的涨幅来自其他族。已由 Stage G（纯证明格式新数据）接管验证。

### 六能力（100 题/项，Stage B）

| 能力 | v9 贪心 | v11 贪心 | **Stage B 贪心** | v11 best | **Stage B best** |
|---|---:|---:|---:|---:|---:|
| math | 62 | 63 | **68** | 57 | **64** |
| reasoning | 86 | 87 | 86 | 87 | 86 |
| chat 单轮 | 47 | 49 | 47 | 48 | 47 |
| chat_mt rubric | 50.5 | 51.45 | 51.75 | 53.25 | 53.1 |
| essay rubric（截断） | 84.24（64） | 81.44（36） | **72.81（70）** | 99.94（0） | 99.84（0） |
| tools full/final | 70/71 | 70/70 | **72/72** | 69/70 | 65/66 |
| cot | 49 | 50 | **55** | 45 | 52 |

Stage A 中间（proof 格式，5 项）：math 59、reasoning 86、chat 52、tools 70/71、cot 52；旧能力未回退。

### 数学分族（开发 100 题，v11 → Stage B）

| 族 | v11 dev | Stage B dev | 变化 |
|---|---:|---:|---:|
| geometry-large | 0% | **0%** | 0 |
| parallelogram-large | 0% | **0%** | 0 |
| mul-3x2 | 20% | 26% | +6 |
| word-book | 25% | 29% | +4 |
| fraction-large | 57% | 65% | +8 |
| div-3d | 74% | 81% | +7 |
| decimal-3dp | 89% | 94% | +5 |
| add-4d / compare / equation / paraphrase / word-reading | 90–100% | 91–100% | 持平或 +1 |

训练行（Stage B 直接作答）：geometry 0%、parallelogram 0%、mul 35%、word 38%、fraction 70%、div 94%。

### Stage E（18 层）证明模式分族，100 题/项

| 族 | 训练行 | 开发行 | 对照（Stage B 直接作答） |
|---|---:|---:|---:|
| geometry-large（4×4 面积） | **78** | **46** | 0 / 0 |
| parallelogram-large | **68** | **53** | 0 / 0 |
| mul-3x2 | **98** | **94** | 35 / 26 |
| word-book | **96** | **27** | 38 / 29 |
| add-large（5–8 位加法） | **63** | **60** | 0（9 层） |

- 深度是 4×4 的必要条件：同一族在 9 层直接作答是 0%，18 层证明模式到 46–53（开发），且能推广到未见题。
- geometry 的残余错误是乘法中段进位 (如 1004×4144 → 4150576，gold 4160576)，仍是逐位精度而非结构失败。
- word-book 训练 96 / 开发 27 的落差最大；应用题需要把「单价×数量」映射到具体的乘数，开发集的问法/数字分布与训练不同，属泛化弱点，不是算不出来。

#### 泛化差距归因（2026-12-07 14:40 对照实验）

开发集 100 题与训练集**零题目重合**，且数字分布一致（word-book 训练 84% 是 3 位×2 位，开发 82%）。

同一批未见过的乘数对分两种问法各问一次（Stage E 模型）：

| 乘数对 | 应用题句式 | 请计算X乘Y |
|---|---|---|
| 878×60 | 52680 ✓ | 52680 ✓ |
| 974×31 | 30794（gold 30194） | 30194 ✓ |
| 96×18 | 1688（gold 1728） | 1728 ✓ |
| 641×17 | 10997（gold 10897） | 10897 ✓ |
| 111×92 | 10132 | 11212 |
| 776×98 | 76968（gold 76048） | 76048 ✓ |
| 763×50 | 38150 ✓ | 38150 ✓ |
| 599×76 | 45204（gold 45524） | 45524 ✓ |

应用题 3/8，计算题 7/8。逐条看输出，应用题只生成了 `答案：30794。`，**没有推导链**——Stage E 的五个族里没有 word-book，它沿用了 Stage B 的直答习惯，而单次前向做不了进位链。所以 word-book 的 27 分主要是**格式差距**，不是算术或模板泛化。

写了链的族仍有残余错误，且都在链内加法上：

```text
geometry 链：1004×4144 → …4156560加4016等于4150576（应 4160576）
add-large 链：8244456+2028651 → 各位写对，最后落笔 10273106（应 10273107）
```

即每步加法约 77% 正确，4×4 需要 3 次串联，0.77³ ≈ 46%，与 geometry 开发 46 吻合。结论：提升泛化的杠杆是**更多新乘数对 + 更多 7–8 位加法**，不是重复刷旧行。

### 失败样例（直接作答）

```text
6334×2324   gold 14720216   pred 14999696
803×59      gold 47377      pred 47477
974×31      gold 30194      pred 30094
6712÷8      gold 839        pred 834
47/30+9/30  gold 15分之28    pred 30分之63
```

## 判断

- **证明链本身学会了**：Stage A 在未见题上能写出正确的长方形 4×4 推导（7139×4866 → 34738374），也能正确写单价应用题；说明算法在 proof 格式里可学。
- **没有内化进单次前向**：Stage B 直接作答时，geometry/parallelogram 连**训练行**都是 0%，不是过拟合；23M 模型无法在一次前向里完成 4×4 的进位链。3×2 乘法、除法、分数、应用题只部分改善（+4~+8 点/族）。
- **essay 回归 8.6 点**（81.44→72.81，截断 36→70），超过 5 点线。原因是本次 SFT 没有带 v9 的 `--repeat-unlikelihood-weight 0.1 --essay-punct-weight 3 --essay-eos-weight 4`，不是数据不足。修复前不能作为交付候选。
- tools 贪心 +2，best −4，未超过 5 点；分族 dev 仍 100%，官方 70/100 的跨轮实体复制问题未触及。
- cot +5、chat_mt +0.3，reasoning −1、chat −2，均在容差内。

## 状态

部分解决：数学总分 +5/+7，fraction/div/mul/word 有实质提升；未解决：geometry/parallelogram 仍 0%，essay 回归超过 5 点。

下一次要验证的假设：

1. **essay 修复**：用 v9 的 essay 权重（punct 3、EOS 4、repeat 0.1）跑一段短 SFT，数据含 essay 回放与数学 direct 回放，验收只看 essay 是否回到 ≥81 且数学不回退。
2. **4×4 面积的可达性**：若继续加 direct epoch 后训练行仍 0%，就不是步数问题，只剩两条路——推理时允许输出 proof 并由应用层取 `答案：`，或显著加容量；在此之前不再用 3×2 的进步代表整个乘法族。
3. **tools 复制课程**：按诊断单独做跨轮实体复制数据，不再用天气句式扩量。

## 阶段 J：作文语料盘点与「不加数据写作文」方案（2026-12-07 16:20）

### 问题

用户要求：数据量已封顶不能再加，怎么让模型写好作文；同时查找本地有没有非小学体裁的作文语料。

### 现有语料盘点

| 路径 | 行数 | 内容 | 质量问题 |
|---|---:|---|---|
| `data/essays/bnu.jsonl` | 8,119（train 7,315 / eval 804） | 北师大真实小学考试作文，1–5 年级 | 原始学生文本，未按分数筛选，病句错字多 |
| `data/essay-aligned-20261206/v1/essay.train.jsonl` | 8,890 | 5,300 BNU + 3,590 Qwen 蒸馏 | 271 条（3.1%）标题损坏（`《-609》`、`《总字数{441}》`、单字 `《信》`）；191 条正文完全重复；体裁仍以童话/动物为主 |
| `data/mixed-7m/v1` essay 池 | 6,969 unique，训练取 50,000 | 上述混合的旧标签版本 | 同一篇被看约 7 次 |
| `data/generalization-7m/v1/essay.generalization.jsonl` | 323 | 评测集，全部动物寓言（《小鸟蚂蚁和大象》等） | 只测寓言，不测议论/说明/散文 |

本地**没有**非小学体裁的作文语料：`data/belle-dialogue/v1` 是 4,000 条短对话（含「写一篇英语文章」这类请求但不是成品）；`data/cmrc-filtered` 是阅读短文；`data/poetry` 是古诗。

### 根因（作文不是数据量问题）

Stage F 同一权重：

| 解码 | rubric | 截断（1024 token） |
|---|---:|---:|
| 贪心 | 88.94（基线 81.44） | 66/100 |
| 重复惩罚 1.3 + 禁 4-gram | **100.00** | **0/100** |

能力已经在权重里，失败是**不收尾/复读**。`internal/generate/decode.go` 没有任何重复惩罚或 n-gram 禁重复（已核对），所以 Go 网页聊天必然复读。

### 不加数据量的五个杠杆

1. **Go 解码加重复惩罚 + 禁 4-gram**：零训练，直接复现 Python best 模式的 100 分。
2. **终止专项损失**：essay 尾句位置单独加权 EOS；G/H/I 已带 F 的 `punct 3 / EOS 4 / repeat-unlikelihood 0.1`，可升到 4/6/0.15。
3. **采样配比**：replay 里 essay 权重 7 → 10–12，总量不变。
4. **同语料 DPO 对**：chosen=完整结尾，rejected=模型自己的复读/截断前缀，复用现有 DPO 管线。
5. **换体裁不换总量**：固定 8,890 行，把 3–5k 篇换成初中/议论/说明/散文（Qwen 蒸馏管线已有），同时把评测集换成对应体裁。

### 状态

部分解决：作文能力已证明在权重内；未解决的是终止行为与 Go 端解码。等待 Stage G 的 essay 截断数验证杠杆 2。

### 联网检索：公开中文作文语料（2026-12-07 16:25）

| 语料 | 规模 | 体裁/年级 | 许可 | 判断 |
|---|---:|---|---|---|
| `BabelTowerProject/OpenNCEE-Chinese-Essay` | 593 | 高考风格议论文范文（模型写，messages 格式） | CC BY-NC 4.0 | 质量最好，量太小；只能当种子 |
| `ReIceCream/zuowen`（CPM 26 万作文集镜像） | 269,370 | 小学到高中混合、偏小学，仅正文无题目 | CC BY-NC 4.0 | 规模唯一够用，需自筛质量与补题目 |
| `AWeirdDev/zh-tw-essays` | 12,061 | 励志/生活文章，繁体，非学生作文 | MIT | 需繁转简且文风不是作文 |
| `MelodyOfTears/Chinese-essays-with-relevance` | 465 | 小学中高年级，带评语与等级 | 未声明 | 可做质量筛选信号 |
| `MelodyOfTears/Chinese-essays` | 240 | 3–9 年级写作题目（无正文） | 未声明 | 只能当题目池 |
| CEAMC（华东师大，EMNLP24） | 226 | 高中议论文 | 仓库只有 README | 数据未公开，不可用 |
| Chinese Student Essays (Song et al. 2020) | 1,230 | 高中议论文（乐乐课堂） | 需申请 | 待确认 |
| CFMS-34（北大+北师大） | 951 | 小学生限时作文，34 维双评分 | CC BY 4.0 | 仍是小学 |
| MNBVC | 60TB+ | 含作文类别但无分类索引 | MIT（版权不可审计） | 不实用 |

结论：公开语料里**没有**「非小学 + 大规模 + 高质量」的现成作文集。非小学的高质量只有 OpenNCEE 593 篇（高考议论文范文）；规模够大的只有 26.9 万篇小学偏多的 zuowen，且缺题目。要么接受小学体裁，要么用教师蒸馏扩体裁。

## 阶段 K：Go 解码加重复惩罚与禁 4-gram（2026-12-07 16:50）

### 问题

Python 评测里加 `repetition_penalty=1.3` 与 `no_repeat_ngram=4` 后作文 rubric 100、截断 0；但 Go 服务与 `generate` 命令没有这两个参数，网页聊天只能贪心解码，必然复读。

### 处理

- `internal/generate/decode.go`：新增 `Penalty{Repetition, NoRepeatN, Window}`，在贪心/采样前作用于“仅本次生成”的 token；阳性 logit 除以惩罚、阴性乘以惩罚；n-gram 命中处置 `-Inf`。语义逐行对齐 GPU 端 `torch_gpt.generate`。
- `GenerationOptions` 增加三个字段；`GenerateStream` 透传并做范围校验。
- `serve` 的聊天请求默认 `1.3 / 4 / 64`（与评测 best 模式一致）。
- `generate` 命令增加 `-rep-penalty / -no-repeat-ngram / -penalty-window`。
- 新增 `penalty_test.go` 四个单元测试；`trace_test.go` 适配新签名。

### 证据

- `go build ./...`、`go vet ./...`、`go test ./internal/generate/... ./internal/server/... ./internal/cli/...` 全部通过。
- 用 `math-proof-stageF.tgpt` 在 Go 端贪心生成 200 token（persona + 《小鸟蚂蚁和大象》）：约 115 s，输出为连贯开头但在 200 token 处被长度截断，且出现训练集残留“字数（25）”。据此把 `字数（`/`字数(`/`（完）` 加入新语料过滤。

## 阶段 L 准备：长上下文（2026-12-07 17:20）

### 诊断

- Stage F 配置 `alibi=false`，只有学习到的绝对位置；训练序列实际最长约 800 字，位置 1,000 以后从未收到梯度。`context=8192` 只是位置表容量。
- PyTorch 训练端此前没有 ALiBi 偏置实现（Go 有），直接打开 `alibi` 只会跳过绝对位置，变成无位置信息。

### 改动

- `tools/torch_gpt.py`：新增 `alibi_slopes()`（逐项复刻 Go `ALiBiSlopes`）和注意力偏置 `-slope[h]*(i-j)`；支持 `positions`/`pad_mask`。
- `tools/torch_train.py`：新增 `--alibi`、`--attention-budget`。
- `tools/make_init.py`：修掉文本模式把词表里的 `\r` 折叠成 `\n`、导致 Go 端“重复字符”拒绝加载的问题（`newline=""`）。
- 一致性校验：`internal/model/alibi_parity_test.go` 导出 Go 的最后一层 logits，`tools/alibi_parity.py` 在 PyTorch 侧复算。小模型（dim16/2层/4头）结果：**max_abs_diff 2.6e-7，argmax 与 top-5 完全相同**。

### 数据

| 集合 | 行数 | 长度 | 说明 |
|---|---:|---|---|
| `data/long-context-v1/train` | 6,000 | 512/1024/2048/4096/7800 | 单轮 needle：事实随机插入作文句拼接的文档，另有同类型干扰 |
| `data/long-context-v1/probe` | 125 | 同上 | 名字池与训练隔离 |
| `data/long-context-v2/train` | 1,317 | 1024/2048/4096/7800 | 长工具返回 394 / 长多轮 514 / 长阅读 409 |
| `data/long-context-v2/probe` | 81 | 同上 | 同上 |

不变式：全部单行、OOV=0、答案可在上下文中检索；多轮行总长（含问/答标签与人设）≤8,139 < 8,192。

### 状态

部分完成：编码与数据就绪，尚未训练。下一步先在 Stage G 权重上跑 needle 基线，再进长度课程。

## 阶段 G 结果与一次覆盖事故（2026-12-07 17:35）

### Stage G 六能力（贪心，100/项）

| 能力 | v11 基线 | Stage G | 变化 |
|---|---:|---:|---:|
| math（answer_exact） | 63 | **67** | +4 |
| reasoning | 87 | 86 | −1 |
| chat 单轮 | 49 | 45 | **−4** |
| chat_mt rubric | 51.45 | 52.2 | +0.75 |
| essay rubric（截断） | 81.44（36） | **89.74（62）** | +8.3，截断仍超线 |
| tools full/final | 70 | 69 | −1 |
| cot | 50 | 50 | 0 |

闸门：**FAILED**（chat −4 超过 3 点线；essay 截断 62 > 50）。

分族 dev（100 题）：geometry 34、parallelogram 29、mul-3x2 27、word-book 32、add-large 80。对比 Stage E：geometry 46、parallelogram 53、mul 94、word 27、add 60。G 的 add/word 明显提升，但 geometry/parallelogram 低于 E；且 extra 语料训练行 65/59 与 dev 34/29 落差约 30 点，说明新题上仍有记忆成分。mul-3x2 不在 G 的训练族里（extra 只有 mul-4x1），维持 F 直答阶段造成的低点。

### 事故：覆盖了 GPU 上的工具脚本

- 17:14/17:16 为同步 ALiBi，把本地较旧的 `torch_gpt.py`、`torch_train.py` 直接覆盖到 `$ROOT/tools/`。
- 后果：`evalG` 报 `generate_batch() got an unexpected keyword argument 'repetition_penalty'`；H 报 `unrecognized arguments: --answer-aux-weight ...`，H/I 链依次失败并打出 STAGE_H_DONE / STAGE_I_DONE。
- 修复：从 `p0-pilot-20261206-dpo-v10/tools/` 取回带惩罚解码与全部损失参数的版本，重新合入 ALiBi（`alibi_slopes`、偏置、`--alibi`、`--attention-budget`）。
- 验证：`forward`/`forward_last` batch=2 通过；`generate_batch` 接受 `repetition_penalty`；Go/Torch parity 仍为 max_abs_diff 2.6e-7。
- 处理：17:32 重启 Stage H（2,100 步），并新写 `tools/stageHI-restart.sh` 串起 evalH → packH → upcycle24 → stageI → evalI → packI。

### 作文语料

`data/essay-public-v1/zuowen/`：从 122 MB 截断 JSON 解析出 61,925 篇完整对象，过滤后保留 **40,000** 行（OOV 16%、>900 字 10%、重复 7.8%）；OOV=0、无换行、无「字数（」残留、正文无重复。已上传 GPU：公共 40,000 + 题名 8,890。

## 阶段 M：v12 候选交付（Stage G，2026-12-07 18:10）

### 交付物

`out/delivery-v12-math-proof-20261207/`：

| 文件 | 说明 |
|---|---|
| `mixed-2026-12-07-171808-math-proof-g.tgpt` | f32，156,058,021 bytes，SHA256 `c54801df350619de2967e64a221c618f309082b10d604d517475498992a7ccf9` |
| `mixed-2026-12-07-171808-math-proof-g.tgpt.xz` | 84,966,076 bytes，SHA256 `e92486cdcf27826bf8cace05ba27717733161d3a4e544a92c475145e25872708` |
| `mixed-2026-12-07-171808-math-proof-g.meta.json` | 配置、来源、六能力、闸门、已知限制 |
| `mixed-2026-12-07-171808-math-proof-g.sha256` | 上面两个文件的哈希 |
| `eval/stageG-{greedy,best}.json`、`.pred.jsonl`、`stageG-gate.json` | 原始评测证据 |
| `vocabulary-5190.txt` | 从 checkpoint 导出的 5,188 字符表，用于 OOV 校验 |

`deployment=false`，未验收；按 AGENTS.md 记为 v12 **候选**。

### 训练来源（冻结）

| 项 | 值 |
|---|---|
| init | `data/math-proof-stageF.json`，SHA256 `d9a02523…ac38` |
| data | `data/stageG.train.jsonl`，SHA256 `7ec6cf02…5d50`，463,334 行 |
| steps / batch / lr | 3,600 / 128 / 2e-5，1 epoch 9 分钟量级，实际 4,381.6 s |
| persona | `elementary-training-prep-20261204-v1/reference/persona.json`，SHA256 `14c35988…1f51` |
| 评测集 | math `a508a935…`、reasoning `06e337d1…`、chat `418edac4…`、chat_mt `4dc27c49…`、essay `9ec625e2…`、tools `f82d837d…`、cot `91a56cad…` |
| 打包验证 | `verify … params=39010560 max_abs_diff=0.000e+00`（`/root/runs/stageG-auto.log`） |

### 六能力（100 题/项）

| 能力 | v11 基线 | G 贪心 | G best（1.3/4/64） |
|---|---:|---:|---:|
| math（答案位） | 63 | **67** | 62 |
| reasoning | 87 | 86 | 86 |
| chat 单轮 | 49 | 45 | 44 |
| chat_mt rubric | 51.45 | 52.2 | 52.8 |
| essay rubric（截断） | 81.44（36） | **89.74（62）** | **100.0（0）** |
| tools full/final | 70 | 69/69 | 63/69 |
| cot | 50 | 50 | 48 |

### 闸门解释

- 自设 3 点闸门（`six_ability_gate.py`）对贪心结果 **FAILED**：chat −4，essay 截断 62 > 50。
- **项目规则是 5 点**：贪心最大回退 chat −4，best 模式 chat −5（未“超过”5），均 **PASS**。
- essay 截断只在无惩罚贪心下出现；best 模式（服务端默认 1.3/4/64）rubric 100、截断 0。
- best 模式 tools full 63/69：惩罚对多轮工具复制有 6 点影响，工具回合可按需关闭惩罚。这一点写进 README 与 meta。

### Go 端验证

- `weights -in … -inspect` → `params=39010560 dim=384 layers=18 heads=12 vocab=5190 model_version=4`。
- 带 persona 前缀的贪心生成（`-temperature 0.000001 -rep-penalty 1.3 -no-repeat-ngram 4`）：
  - `请计算3323加5082。` → `答案：8405。`（与评测集一致）
  - `帮我算一下1113加2577。` → `调用：{"name":"add","arguments":{"a":1113,"b":2577}}`
- 不带 persona 时输出退化为续写（模型按 persona 前缀训练），README 已写明。

### 状态

部分完成：v12 候选已落盘并通过 Go 冒烟；**不含 MCP 协议与任意格式跟随**，这两项进入下一阶段的语料与训练（见阶段 N）。H/I 链继续跑，不阻塞本候选。

## 阶段 N：MCP 协议与输出格式语料（2026-12-07 18:05）

### 问题

用户要求：模型要能看懂 agent 框架注册的工具（`tools/list` 的 JSON Schema）、入参与返回（`tools/call` 的 content/structuredContent/isError/error）、JSON-RPC 协议字段，并能按用户在对话里指定的格式输出（JSON、key=value、模板、编号、表格、长度限制）。

现有 H 语料的缺口：

| 能力 | 现有 H 数据 | MCP 需要 |
|---|---|---|
| 工具注册表 | `函数列表：[{name,description,parameters:{键:类型}}]` 平铺 | JSON Schema：`properties/required/enum/嵌套 object/array` |
| 返回 | `结果：{JSON}`，固定 `query` | `{"jsonrpc":"2.0","result":{"content":[...],"isError":false}}`、`error{code,message}` |
| 选择 | 窄集合、参数名随机 | 多工具干扰 + 未见 schema |
| 格式 | 固定 `答案：/调用：` | 用户临时指定 JSON/模板/表格等 |

### 语料

| 文件 | 行数 | 族 |
|---|---:|---|
| `data/mcp-v1/train/tools.train.jsonl` | 22,281 | select / read / error |
| `data/mcp-v1/probe/tools.probe.jsonl` | 697 | 同上，工具名与参数名用留出池 |
| `data/format-v1/train/format.train.jsonl` | 12,000 | json / kv / template / numbered / table / limit |
| `data/format-v1/probe/format.probe.jsonl` | 300 | 同上，人名/城市留出 |

生成器 `scripts/build_mcp_v1.py`、`scripts/build_format_v1.py`；探针 `tools/eval_mcp_format_probe.py`。

校验（构建时强制）：

- 每行程序化复核：所选工具必须在注册表中；required 必须齐全；类型/enum 必须匹配；参数值必须出现在问句里。
- 单行、无 `【` 标签、OOV=0（对照 checkpoint 导出的 5,188 字符表）。
- select 的工具名、参数同义词、干扰工具逐行随机；probe 的动词/对象池与 train 不相交。
- 交付合同字段齐全（`tinygpt-course-row-v1`，`training_ready=false`、`deployment=false`）。

### 训练安排

- `stageM.train.jsonl` = 34,281 协议行 + 22,854 回放（40%），共 **57,135** 行。
- Stage M：init `math-proof-stageH.json`，batch 128，900 步（≈2 epoch），lr 2e-5，损失权重同 G/H。
- evalM：六能力贪心 + `eval_mcp_format_probe.py`（MCP 697 题、格式 300 题，逐题 exact）。
- 已上传 GPU 并用 `mixM` 验证生成 57,135 行；`tools/stageM-after-chain.sh` 已挂在 H/I 链之后，避免与 Stage I 争显存。

### 口径说明

- 模型输出仍是 `调用：{"name":...,"arguments":{...}}`，由 agent 框架包成 JSON-RPC `tools/call`；模型负责读注册表、填参、读返回和处理错误。JSON-RPC 的 `id`/传输交给框架。
- 严格 JSON 只靠训练不保证 100% 合法；运行时仍需校验+重试（Go 端约束解码是后续项）。
- 40M 参数下的“看懂”是固定信封内的字段抽取与格式模式匹配，不是通用语义理解；长返回仍受 1K 有效上下文限制。

### 扩量：v2 / v3（2026-12-07 18:21）

用户要求把 M 与长上下文的数据都加大。行数少不等于字符少：MCP 每行约 1 KB（含 schema 文本），长文每行 0.5–7 KB。

| 语料 | 行数 | 变化 |
|---|---:|---|
| `data/mcp-v2/train` | 39,420 | 工具意图 10→20；read 增加“答案在第二个 block”“仅 structuredContent”；新增 retry 族（用户在文本里给出失败调用，模型只输出修正后的调用） |
| `data/mcp-v2/probe` | 1,197 | 留出工具名/参数池 |
| `data/format-v2/train` | 20,400 | 6→12 族：原 6 族 + csv/yaml/xml/无序列表/按分数排序/中文日期 |
| `data/format-v2/probe` | 600 | 留出人名/城市 |
| `data/long-context-v3/train` | 5,000 | 新名字池（唐宇/冯佳…）；5 种事实；**双 needle**（两人事实同时在场，问其中一个）；长度 512/1024/2048/4096/7000 各 1,000 |
| `data/long-context-v3/probe` | 236 | 留出名字池 |

训练配置调整：

- Stage M：`stageM.train.jsonl` **99,703 行** = 59,820 协议/格式 + 39,883 回放（40%）；步数 900 → **1,200**（≈1.5 遍）。
- Stage L：`mixL` 改为 v1+v2+v3，`stageL.train.jsonl` **20,528 行** = 12,317 长文 + 8,211 回放；步数 1,500 → **2,500**。
- 探针：evalM 改用 v2 的 1,197 + 600 条（逐题 exact）；evalL 增加 `stageL-needle-v3.json`，按长度分别报召回。
- 校验：全部单行、无 `【`、OOV=0（对照 checkpoint 的 5,188 字符表）、程序化复核；生成器 SHA 写入各目录 `manifest.json`。

仍保留的缺口：MCP 没有并行多工具调用、`tools/list` 分页、`anyOf/$ref` 深层 schema；格式跟随无法覆盖任意格式，上线仍需运行时校验/重试。L 的长文只有 12,317 行，2,500 步在 batch≈5 下约 1 万样本，约半遍；若按长度召回显示 4K/7K 仍低，再增加行数或步数。

### Stage I OOM 与规划基线（2026-12-07 18:29）

- **Stage I（24 层）首次运行 OOM**：`torch.OutOfMemoryError`，GPU 80.85/83.05 GiB，尝试再分配 2.39 GiB。原因是 24 层 + batch 128 + 最长 8,192 的稠密注意力 mask。链按设计跳过 evalI/packI，M 在 18 层的 H 上继续；24 层实验下次用 `batch 64` 或更短 `max-seq` 重试。
- **H 六能力（贪心）**：math 65、reasoning 85、chat 46、chat_mt 51.15、essay 90.08（截断 54）、tools 66/70、cot 52。Easter egg 截断仍超 50；tools full 66 比基线 70 低 4。
- **规划基线（H 权重，120 题）**：0/120，三族全 0，且多数输出是畸形的 `调用：{...}`。注意该探针用 MCP `{"tools":[...]}` 注册表，H 训练时从未见过这种格式，因此这个 0 分**混入了格式不匹配**，不能单独当作规划能力结论；M（MCP 训练后）的同一探针才是有效基线。
- **为低基线准备的轨迹语料**：`data/planning-train-v1/planning.train.jsonl` 24,000 行（加法链/读后写/分支/单步各 6,000），全部由模拟器生成并回放校验；`stageP.train.jsonl` 40,000 行（24,000 轨迹 + 16,000 回放）。条件链 `tools/stagePL-after-M.sh`：读 `eval/stageM-planning.json` 的总成功率，**<0.40 才自动训练 P**，否则跳过；P 之后自动接 L，并在结束写汇总。

### 19:04 自动链事故与修复

**现象**：M 训练与打包成功（`math-proof-stageM.tgpt`，SHA256 `c1bfb3c5…`，verify `max_abs_diff=0`），但：

1. `evalM` 在协议探针处报 `eval_mcp_format_probe.py: error: unrecognized arguments: --tools`；启动脚本是 `set -euo pipefail`，因此**后面的规划探针与闸门都没跑**。
2. 条件链读不到 `eval/stageM-planning.json`，于是判 `NO_PLANNING_PROBE -> SKIP_STAGE_P`；P 被跳过。
3. `stageL` 立即 OOM：`batch 8`、`max_seq 8131`，失败时已分配 68.5 GiB、再要 15.75 GiB。根因是 `--attention-budget` 判断只算 `batch*T²`，**没有乘 head 数（12）和 4 字节**，导致 batch 没有收缩到可用值。
4. 自动关机把残留的客户端 `bash -c … pgrep eval_six_abilities …` 包装进程误判为训练进程，导致永远不会关机（幸而汇总未写入，没有提前关机）。

**处理**：

- `tools/eval_mcp_format_probe.py` 增加兼容用的 `--tools`（忽略）；`evalM` 与新增的 `evalMprobes` 对探针加 `|| echo PROBE_FAILED`，失败不再中断后续步骤。
- `stageL` 改为 `batch 3`、`steps 3000`，并加 `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`；L 的 init 顺序改为 P → J → I → H。
- `autoshutdown-after-all.sh` 的进程匹配锚定到 `miniconda3/bin/python.*<tool>` 与 `^bash tools/stage…`，不再匹配 ssh 包装进程。
- 19:55 重新挂 `stagePL-after-M.sh`：先补跑 evalM 探针（协议 1,797 + 规划 120 + 闸门），再按规划分数决定 P，然后 L、evalL、汇总；自动关机已用修正后的匹配重启。

**M 六能力（贪心，初步）**：math 67、reasoning 83、chat 49、chat_mt 51.75、essay 89.28（截断 66）、tools **73/73**、cot 50。工具比基线 70 高 3，chat 回到 49；reasoning −4、essay 截断仍超线。协议/格式/规划探针尚未产出，不能据此下“MCP 可用”的结论。

**状态**：部分解决。恢复链运行中；L 与 P 的结果待出。下次若 L 再 OOM，降到 `batch 2` 或按 head 数重写注意力预算公式（`B*H*T²*4`）。

### 20:03 M 探针结果（第一版，严格匹配）

`eval/stageM-protocol-probe.json`（M 权重，留出工具名/schema）：

| 族 | 行数 | 正确 | 准确率 |
|---|---:|---:|---:|
| MCP read（读返回） | 300 | 297 | **99.0%** |
| MCP error（错误信封） | 97 | 92 | **94.9%** |
| MCP select（选工具/填参） | 600 | 0 | **0%** |
| MCP retry（按错误修正） | 200 | 0 | **0%** |
| format limit | 50 | 50 | 100% |
| format date | 50 | 45 | 90% |
| format csv | 50 | 43 | 86% |
| format yaml | 50 | 40 | 80% |
| format table | 50 | 39 | 78% |
| format numbered | 50 | 36 | 72% |
| format xml | 50 | 28 | 56% |
| format bullets | 50 | 25 | 50% |
| format sorted | 50 | 17 | 34% |
| format json / template / kv | 各 50 | 0 | 0%（疑似判分严格：JSON 键序/空格、模板空格） |

规划探针（M）：**0/120**，三族全 0；失败样例是畸形或臆造的工具名（如 `save_wexpatssss`），说明“从注册表复制未见工具名”没有学会。

已把 json 族改为 JSON 解析后比较、kv/template 改为忽略空白比较，并给每个失败族附 5 条样例，重跑输出 `eval/stageM-protocol-probe-v2.json`。

**初步判断**：读懂 MCP 返回可用（99% / 94.9%）；按 schema 选工具与纠错不可用（0%）；格式跟随只有部分族达标（limit/date/csv/yaml/table ≥78%，sorted/xml/bullets 偏低，json/kv/template 待重评）。**不得据此宣称“支持 MCP”或“任意格式”。**

P 已按条件训练（规划 0% < 40%），600 步、final loss 0.397，evalP 进行中；L 在 P 之后。

### 20:32 事故：自动关机在 L 链刚启动时误触发（实例已停）

**问题**：20:32:32 挂上 `stageL-only.sh`（pid 80783，GPU 空闲、无并发 python），20:32:35 启动自动关机守护，日志立刻出现 `ALL_DONE chains=0 trains=0 xz=0`，120 秒后实例关机；两次复连均 `Connection closed`，Stage L 未训练、P 规划重评未完成、evalL/packL 未执行。

**根因**：关机条件有三个同时成立——
1. `/root/runs/overnight-summary.txt` 恰好在 `rm` 之后 3 秒内被刚收尾的 `stagePL-after-M.sh` 重新写入，末行含 `SUMMARY_DONE`；旧守护只查“文件里有 SUMMARY_DONE”，不区分新旧。
2. 旧进程匹配 `^bash tools/stage(HI-restart|M-after-chain|PL-after-M|L-only)` 在那一刻对刚启动的 `stageL-only` 返回 0（`chains=0`），旧条件因此满足。
3. 两分钟缓冲 + 立即 `shutdown -h now`，没有二次确认。

**处理**：
- `autoshutdown-after-all.sh` 改为哨兵判定：必须存在 `/root/runs/chain-sequence.done` 且比 `.armed` 新（链只在汇总写完后 touch 它），同时无链/无训练/无 xz，且连续两次轮询（间隔 5 分钟）都成立才关机；06:00 硬截止保留。
- `stageL-only.sh` 启动即删 `.done`、写 `.armed`；结束（含 summary 之后）才写 `.done`；GPU 等待加 90 分钟上限，避免被卡住的探针永久阻塞。
- 该次事故未产生任何新检查点，`data/math-proof-stageL.json` 仍不存在；已完成的 H/I/M/P 检查点与 eval 产物在数据盘上，实例重启后仍可用（待重启验证）。

**状态**：未解决（等待实例重新开机后重挂 L 链）。需要人工在 AutoDL 控制台开机，端口 41815 恢复即可继续。

### 20:45 更正：20:32 的链其实跑完了，自动关机不是误触发；真正的根因是 L 秒退

**核实结果**：

- `/root/runs/stageL-chain.log` 显示：20:31 用修正判据重评 P 规划 → `eval/stageP-planning-fixed.json`（branch 0/40、file_chain 0/40、add_chain 9/40，总 7.5%，此前 47.5% 是判据未要求有效查询导致的虚高）；mixL 生成 25,528 行；`stageL` 20:32:00 启动，20:32:22 OOM；20:32:27 `NO_STAGE_L_CHECKPOINT`；20:32:29 汇总完成。链已正常退出，关机条件成立，20:34 关机。
- 实例并未永久停机：20:34–20:35 连接被关闭，20:37:58 已可重新登录（`hostname=autodl-container-gh1ez37ml9-7ffd5a84`）。数据盘内容完整。

**L 秒退根因（两条）**：

1. **显存**：ALiBi 使用 `(B, heads, T, T)` 加性掩码，SDPA 只能走 math 后端，18 层的注意力分数全部保留到反传。batch 3、7k 行时进程已占 80.66 GiB，再申请 6.75 GiB 失败；把 batch 降到 2 实测仍 OOM（77.86 GiB 已用，申请 5.58 GiB 失败，峰值 79.7 GiB）。单样本约 39 GB，靠砍 batch 不可行。
2. **回退被吞**：启动脚本 `set -euo pipefail`，`run_l` 中 python 失败立即终止整个脚本，`L_FALLBACK_H` 永远执行不到，所以没有按设计回退到 Stage H。

**处理**：

- `tools/torch_gpt.py` 增加训练期逐块梯度检查点（`torch.utils.checkpoint`，`use_reentrant=False`）；`tools/torch_train.py` 新增 `--grad-checkpointing`，并写入 meta。
- 一致性验证（`tools/check_grad_checkpoint.py`，3 层小模型）：启用/关闭检查点的 logits 与全部参数梯度最大差 **0.000e+00**。
- 显存/步时实测（`data/stageL.longest.jsonl`，40 行、mean_seq 7,331、batch 4、7,906 长行）：峰值 **49.6 GiB**，3.5 s/步，4 步完整跑完。
- `stageL` 改为 `--batch 4 --steps 8000 --grad-checkpointing`；`run_l` 两次尝试都加 `|| true`，OOM 后才可能进入 H 回退。
- 自动关机改为哨兵制（`.armed` / `.done` + 连续两轮确认），本地用改写路径 + `sleep` 桩做了三例验证：新哨兵→关机，旧哨兵→不关机，无哨兵仅汇总→不关机，均符合预期。
- 20:44 重挂：`stageL-only` 在 GPU 空闲后启动，训练于 20:44 开始，首 25 步 36.8 s（**1.47 s/步**），显存稳定 45.4 GiB，预计 8000 步约 3.3 小时，之后 evalL（needle v1/v2/v3 + 六能力 + 闸门）与 packL。

**状态**：部分解决。L 正在训练；上下文能力结论待 evalL。

### 21:00 MCP 复制专项 v1：随机标识符语料 + 自动 copy 阶段

**问题**：M 探针 select 0/600、retry 0/200、json/kv/template 各 0/50，规划 7.5%。失败样例证明模型只会输出训练里的工具名、json 骨架对但实体错，根因是「不会逐字复制上下文里未见的标识符」。

**处理**：

- 新增 `scripts/build_copy_v1.py`：四族随机标识符语料（select / retry / format_json,kv,template / extract）。工具名 4–8 位 `a-z0-9`，人名/城市为词表内随机汉字，编号 6 位随机串；每行重算校验「答案必须包含全部复制值、工具名在注册表内、全字符在 5,190 词表内、消息单行」。
- 本地生成并上传：`data/copy-v1/train/copy.train.jsonl` 100,000 行 SHA256 `2533f623…`；`probe/copy.probe.jsonl` 2,000 行 SHA256 `fdfdab9d…`；训练/探针名字池零重叠。远端解压后复核 SHA 一致。
- 新增 `tools/eval_copy_probe.py`：同时报 exact、name_copy、args_copy，避免把「骨架对」算成会复制。
- 新增 `scripts/copy-stage.sh`（20:57 挂上）：等 evalL + 额外探针结束且 GPU 空闲 → 在候选权重上跑复制基线 → 按 `stageL-gate.json` 选 L 或 M 为基座 → `build_copy_mix.py` 60,000 行（复制 60% + 冻结回放 40%）→ 4,000 步、batch 8、lr 3e-5、答案位等权 0.5 → 复制探针 + 六能力贪心/best + 闸门。
- 自动关机守卫重启并把 `copy-stage` 纳入链匹配；copy 链启动即删 `.done`、退出时 trap 写回，防止守卫在等待期关机。
- 方案与验收线写入 `docs/mcp-copy-plan.md`，roadmap 的 MCP 条目同步更新。

**验收线**：工具名复制 ≥95%、参数 ≥85%、json 实体 ≥85%、select ≥70%、retry ≥60%、规划 ≥40%，六能力无一项掉超过 5 点。

**小事故**：重启守卫时 `pkill -f 'bash tools/autoshutdown-after-all.sh'` 匹配到 ssh 自身的命令行导致会话断开（守卫已死、后续命令未执行）；改为单独 ssh 启动后恢复。教训：远端杀进程不要用会出现在本命令字符串里的模式。

**状态**：进行中。基线复制率与训练结果待 copy 链输出。

### 2026-12-08 00:38 整晚结果：L 与 copy 两个阶段都没通过闸门

**L（长上下文）**

- 训练：8,000 步、batch 4、7.9k 最长行，`finished_at=2026-12-07T23:46:16+0800`，final loss 1.0394。
- 六能力（贪心，闸门 `eval/stageL-gate.json`）：math **6**、reasoning **61**、chat **21**、chat_mt 50.9、essay **59.04**（截断 3）、tools **0**、cot **16**；失败项 math/reasoning/chat/essay/tools/cot 六项。
- needle 检索（留出）：v1 512/1024/2048/4096/7800 = 4/12/0/4/12%；v2 8/8/8/0%（7800 只有 6 行）；v3 12.8/10.4/18.4/8.9/12.8%。没有学出检索，且模型整体被训坏，评测被遗忘污染。
- L 的 MCP/格式探针全部 0/50–0/600，包括原本 99% 的 read——说明不是能力退化到某个模块，而是整体崩塌。

**copy 阶段（基座自动回退到 M，因为 L 闸门失败）**

- 训练：4,000 步、lr 3e-5，293 秒，final loss 1.394（欠拟合，未收敛）。
- 复制探针：select name_copy **0/243**、args_copy 34.98%；retry 0/252、32.9%；extract_code 3/263 精确但样例显示 6 位串已能对 5 位（`9gde0r`→`9ado0r`）；format_kv/template/json 精确 0。
- 六能力（`eval/copy-gate.json`）：math 63→**23**、reasoning 87→**57**、chat 49→**23**、essay 81.44→**61.79**、tools 70→**48**、cot 50→**31**，六项超线。

**根因（已用 token 占比较核）**

| 数据 | 行数 | 总 token | 目标数据 token 占比 | 回放 token 占比 |
|---|---:|---:|---:|---:|
| `stageL.train.jsonl` | 25,528 | 40.84M | 长文类 **93.6%**（12,317 行，均长 3,105） | **6.4%**（13,211 行，均长 197） |
| `stage_copy.train.jsonl` | 60,000 | 11.22M | copy 类 **78.4%**（36,000 行） | **21.6%**（24,000 行） |

L 的回放按行占 52%，按 token 只有 6.4%——长文行是回放行的约 16 倍长。

回放比例是按行配的，但长文行是回放行的 10–30 倍长、copy 行也远长于回放短文，按 token 实际回放只有约 20%，低于 40% 下限，导致灾难性遗忘。这是两阶段同时垮掉的共同机制。

**结论**

1. v12（G）仍是唯一可用交付；L 和 copy 均不得交付，`deployment=false`。
2. 长上下文训练目标未达成，但本轮结果主要证明“回放按 token 不足会导致崩塌”，不能据此断言 8k 不可学。
3. 随机标识符逐字复制在 39M 字符级模型上未学会：名字精确复制 0%，但 6 位编号出现 5/6 字符正确，说明复制回路部分存在、需要更长训练与更聚焦的数据；训练损失 1.39 也表明 4,000 步远未拟合。

**下一步（待定）**

- 回放按 token 重配（≥50%），长文/copy 行按 token 限额采样，而不是按行。
- 每个阶段每 1,000 步跑小样本六能力闸门，提前止损。
- 先跑“纯复制”诊断（4/6/8 位随机串，1–2 万行，收敛为止），确定复制上限，再决定 copy 数据规模。
- 长上下文先做 512–2048、按 token 回放 50%，达标后再扩到 4k/8k。

**状态**：未解决。自动关机已在 00:38 按条件执行（`ALL_DONE chains=0 trains=0 xz=0 summary=1 sentinel=1`）。

### 2026-12-08 07:12 纯复制诊断：复制能力可学，但只限训练过的长度

**数据**：`data/pure-copy-v1`，训练 20,000 行（长度 4/6 各 10,000），留出探针 2,000 行（4/6/8/10 各 500），编号与训练零重叠。基座 M，纯复制数据、不回放，8,000 步、batch 8、lr 5e-5。

**结果**（留出编号，exact / 字符相似度）：

| 长度 | 是否训练过 | 精确 | 平均字符相似 |
|---|---|---:|---:|
| 4 | 是 | **500/500（100%）** | 1.000 |
| 6 | 是 | **499/500（99.8%）** | 0.9997 |
| 8 | 否 | 0/500 | 0.866 |
| 10 | 否 | 0/500 | 0.746 |

训练 loss 到 step 7000 已 0.0000。基座 M 在同一探针上全部 exact 0、字符相似 6–13%。

**结论**：

1. 复制操作本身可学，且不是背训练编号——留出随机编号在 4/6 长度上几乎全对。
2. 长度不外推：8/10 位只能复制到 86%/75% 字符，达不到交付要求的逐字正确。工具名长度 4–8 位，因此下一轮训练必须把 4–8 全部放进训练分布，不能只训 4/6。
3. 之前 copy-v1 名字复制 0% 的主因是欠训练（4,000 步、loss 1.39 未收敛），不是能力上限；纯复制任务 8,000 步即可收敛到逐字正确。
4. 纯复制训练没有回放，六能力是否被破坏正在测；若破坏严重，下一轮按 token 回放 ≥50% 重训。

**下一步**：copy-v1 v2——长度 4/6/8 全覆盖（可加 5/7），按 token 回放 ≥50%，训练到 loss 收敛（预计 10k 步以上），每 2,000 步跑小样本闸门；验收线不变。

**同一权重六能力（07:13，`eval/pure-copy-gate.json`）**：math 0、reasoning 0、chat 0、tools 0、cot 0、essay 48.75、chat_mt 53.95，六项超线。纯复制不回放把旧能力清空到接近随机——与 L 的 93.6%-token 目标数据是同一机制的极端版本。结论：任何新能力训练都必须按 token 配回放，且回放比例不能只按行估计。

### 2026-12-08 07:50 两个小实验：复制本身没问题，问题拆成“多工具选择”和“CJK 短值复制”

**实验 1：纯复制 v2（训练长度 4/5/6/7/8，各 4,000 行；10,000 步）**

| 长度 | 训练集 2,000 抽样 | 留出 500 条 exact |
|---|---|---:|
| 4 / 5 / 6 / 7 / 8 | 全部 100% | **全部 500/500（100%）** |
| 9（未训） | — | 294/500（58.8%），字符 97.2% |
| 10（未训） | — | 1/500（0.2%），字符 92.4% |

长度 8 只要放进训练就能逐字复制；外推到 9 位部分可用、10 位不行。

**实验 2：注册表内复制（单工具、无干扰、无选择；20,000 行；12,000 步，loss 0.12）**

| 指标 | 训练集 2,000 抽样 | 留出 2,000 条 |
|---|---:|---:|
| 工具名逐字复制 | **99.65%**（1,985/1,992） | **99.5%**（1,980/1,990） |
| 参数逐字复制 | 38.2% | 27.4% |
| 整体 exact | 38.05% | 27.2% |

失败样例全部集中在 2 字随机汉字参数（`city`/`text`/`to`/`title`，如 `哎颢`→`哎休`、`呗偌`→`嘛偌`）；日期、数字、时间（如 `9月18日`、`nights:1`）基本都对。

**结论（修正前一版诊断）**

1. 之前“不会复制未见标识符”说过头了：**字母数字工具名在无歧义上下文里复制率 99.5%**，4–8 位都行。
2. copy-v1 的 name 0% 是**多工具选择失败**：注册表里有 2–4 个随机名字时，模型没有锁定问题对应的那一个，甚至会输出不在注册表里的名字；单工具时不发生。
3. 参数侧的真实弱点是**短随机汉字值**（2 字），不是数字/日期；这与纯复制只训了字母数字一致，需要单独验证和补数据。
4. 因此下一轮不需要“复制专项泛训”，需要的是：带干扰工具的选择语料训到收敛（更多步数），以及 CJK 短值复制数据（或明确参数类型范围）。

### 2026-12-08 09:57 后续诊断：CJK 复制可学，多工具选择留出 97.85%

**实验 A：CJK 纯复制（训练 2/3/4 字各 6,666 行；10,000 步）**

| 长度 | 训练抽样 exact | 留出 500 条 exact |
|---|---:|---:|
| 2 | 99.85% | **96.8%**（字符 98.4%） |
| 3 | 99.11% | **91.0%**（96.9%） |
| 4 | 95.7% | **80.2%**（94.9%） |
| 5 / 6（未训） | — | 3% / 0% |

2 字随机汉字可学到 96.8%，说明注册表任务里 CJK 参数只有 27–38% 是**监督占比被稀释**，不是学不会。

**实验 B：多工具选择（2–4 个工具，参数只用数字/日期/时间/字母数字编码；20,000 行）**

第 20,000 步检查点（训练在 24,500 步被关机打断，30,000 步未跑完）：

| 指标 | 训练集 2,000 抽样 | 留出 2,000 条 |
|---|---:|---:|
| 整体 exact | 99.3% | **97.85%** |
| 工具名逐字复制 | 99.3% | **98.05%** |
| 参数逐字复制 | 100% | **99.8%** |

训练与留出只差 1.45 点，是规则学习而非记忆。完整 copy-v1 的 0% 由此确认主因是**欠训练**（4,000 步 vs 20,000 步）和 CJK 参数稀释。

**结论**：选择、字母数字复制、CJK 短值复制三个机制都已单独验证可学。剩下的是组合与保能力：选择 + CJK 参数放在同一语料，新数据不超过 20–30% token，六能力各 ≥100 万 token 回放，每 4,000 步跑小样本闸门。
