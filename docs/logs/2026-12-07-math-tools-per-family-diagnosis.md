# 2026-12-07 math/tools 分族诊断：拟合与泛化的真实断点

## 日期

2026-12-07

## 问题

数学六能力评测长期停在 62–63/100，tools 停在 70–71/100。此前的 DPO 迭代（v10 5000 步、v11 自然负例 + EOS 加权）只在 ±2 点内移动，无法判断瓶颈在数据、拟合还是容量。本次按题族拆开，分别对**训练行**和**开发行**报精确准确率，定位到底哪些族没学会、错在什么地方。

评测模型：v11 `p0-pilot-run11.json`，SHA256 `2597f6c05bd992eda86d20fac92cf1c44a3641e4d573fecf6d0cabbf7d14192e`。

## 证据

### 数学：13 族，训练 vs 开发（各抽 100 行，贪心，96 token）

| 族 | 训练 | 开发 | 判断 |
|---|---:|---:|---|
| p0-math-equation-paraphrase | 100% | 100% | 已会 |
| p0-math-word-reading | 100% | 90% | 已会，轻微过拟合 |
| p0-math-compare-7d | 99% | 99% | 已会 |
| p0-math-paraphrase-add | 99% | 91% | 已会 |
| p0-math-add-4d | 98% | 94% | 已会 |
| p0-math-equation-large | 98% | 98% | 已会 |
| p0-math-decimal-3dp | 94% | 89% | 已会 |
| p0-math-div-3d | 94% | **74%** | 拟合但泛化掉 20 点 |
| p0-math-fraction-large | **63%** | 57% | **训练都没拟合** |
| p0-math-word-book | **39%** | 25% | **训练都没拟合** |
| p0-math-mul-3x2 | **30%** | 20% | **训练都没拟合** |
| p0-math-geometry-large | **1%** | 0% | **完全没学会** |
| p0-math-parallelogram-large | **0%** | 0% | **完全没学会** |

六能力 math 的 63/100 由这个分布直接解释：评测前 100 题里 8 长方形 + 8 平行四边形 + 8 乘法 + 8 分数 + 8 元/本应用题 = 40 道硬题，模型只拿到约 4 道。

失败样例（训练行，说明不是过拟合而是没学会）：

```text
长方形 8307×9351   gold 77678757   pred 77279057
平行四边形 9489×7521 gold 71366769  pred 71634409
918×44             gold 40392      pred 40152
697×84             gold 58548      pred 58068
1902÷6             gold 317        pred 337
40分之81 + 40分之83 gold 10分之41   pred 20分之77
```

错误不是格式或取值域，而是**多位数进位/借位链在单次前向里算错**：乘法和面积全部是“外形对、进位错”；除法是商位错；分数是通分/约分错。单步、逐位可并行的族（4 位加法、比较、解方程）都在 94–100%。

### tools：对齐开发集 100%，官方评测 70/100

- 6 个训练族（add-large / mul-large / weather / time / error / no-call）各抽 50 行，训练与开发都是 **full 50/50、final 50/50、turn_acc 1.0**。
- 同一权重在 `tools.generalization.jsonl` 前 100 题（196 个 assistant 轮）只有 **70 行全对**；196 轮里错 42 轮，其中第一轮错 16、第二轮错 26。
- 逐条看失败：主因不是加法/乘法调用，而是**跨轮实体复制失败**。例：

```text
青岛今天天气怎么样？ 调用正确(青岛) → 第二轮答“长沙今天是晴。”
大连今天天气怎么样？ 第一轮调用城市写成“天津”，第二轮继续“天津今天是雪。”
厦门今天天气怎么样？ 第一轮写成“密”，第二轮写成“合肥”
昆明今天天气怎么样？ 第一轮写成“青岛/成都/合肥”
```

- 另有少量同义改写被精确匹配判错（`深夜11点` vs `午夜11点`、`我在上海上学` vs `我在上海上小学`），以及 no-call 闲聊行出现乱码（`今天是班，今天是班…`）。30 个错行里约 3 行是纯判分口径误伤，其余是真实的复制/生成错误。

结论：tools 不是算术能力问题，是**模板记忆压过输入绑定**——模型学会了“城市+天气”的句式先验，却没有稳定复制用户给出的城市；实体越像高频训练城市，越容易被先验替换。

## 根因

1. **数学多步计算缺中间监督。** 训练数据是直接答案（`答案：X。`），模型必须在一次前向的隐状态里完成进位链。对 4×4 乘法这是 8 位答案、跨 8 个位置的进位，23M 参数的单次前向无法稳定做到；证据是训练集本身只有 0–39%，不是泛化失败。仓库已有 `data/arithmetic-two-digit/v1/*.proof.jsonl` 的 `推导：…；答案：X。` 格式（6,975 行，仅 2 位加减），但没有扩展到乘、除、分数、几何、应用题，也没有进入混合训练。
2. **tools 数据只换数字/城市，不考复制。** 训练/开发同模板时 100%，一旦评测里城市重复出现、或需要跨两轮记住实体，模型就用先验城市覆盖输入。需要专门的“跨轮复制 + 干扰实体 + 保留城市池”课程，而不是继续加天气句式。
3. **判分口径把同义答案算错。** tools 的时间词和“上学/上小学”存在多个合法表达，精确匹配会低估真实能力；后续应同时报精确分与语义分。

## 处理

本次只做诊断，未改训练数据、未改生产模型、未启动训练。新增两个只读诊断脚本：

- `scripts/diagnose_math_tools.py`：按族抽训练/开发行，报 exact 与错误样例；输出 `eval/diag-math-tools-v11.json`。
- `scripts/diag_tools_failures.py`：逐轮复现 tools 评测（rolling），报第一轮/第二轮错误与原文；输出 `eval/diag-tools-v11.json`。

复现命令（GPU3，41815）：

```bash
/root/miniconda3/bin/python -u tools/diagnose_math_tools.py \
  --model data/p0-pilot-run11.json --tools tools \
  --persona /root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json \
  --math-train /root/autodl-tmp/p0-aligned-20261206/v1/math.train.jsonl \
  --math-dev   /root/autodl-tmp/p0-aligned-20261206/v1/math.dev.jsonl \
  --tools-train /root/autodl-tmp/p0-aligned-20261206/v1/tools.train.jsonl \
  --tools-dev   /root/autodl-tmp/p0-aligned-20261206/v1/tools.dev.jsonl \
  --device cuda --out eval/diag-math-tools-v11.json

/root/miniconda3/bin/python -u tools/diag_tools_failures.py \
  --model data/p0-pilot-run11.json \
  --data /root/autodl-tmp/chat-multiturn-20261206/eval/tools.generalization.jsonl \
  --persona /root/autodl-tmp/elementary-training-prep-20261204-v1/reference/persona.json \
  --tools tools --limit 100 --out eval/diag-tools-v11.json
```

输入 SHA256：

| 文件 | SHA256 |
|---|---|
| math.train.jsonl | `2a4c49ca651fee4fcdc05af8d9418fc1052d48fd1d63c330ea8b5473d3ba29a2` |
| math.dev.jsonl | `4017e89df4c9f3b5f9b993a2d7e44cd9f69740f3acb559000df624f01ad1be50` |
| tools.train.jsonl | `e616b3b87156dfff033dbce46a55a3f9edcefab99475d532041231edb7627c1c` |
| tools.dev.jsonl | `3d489f1c46f2061ca04108bbc56f26a81f0039a7071b3795ebee1ae5fcfba72a` |
| math.generalization.jsonl | `a508a93517937b362c49a001111e0093ad57329465a4382f88075defbe227060` |
| tools.generalization.jsonl | `f82d837dd40bf64f882dc2fa652256595f6e31730fc6621469f34b3fb4061885` |

## 结论与下一步假设

**已定位，未解决。** 数学的主瓶颈是多步计算的监督形式，不是 DPO、不是数据量小数、也不是单纯容量；tools 的主瓶颈是跨轮实体复制与判分口径。

按根因，根本方案应是数据侧，而不是继续小步 DPO：

1. **扩 proof 语料到全部硬族**：多位乘法（2×2 / 3×2 / 4×4）、长除法、分数加减约分、长方形/平行四边形面积周长、单价×数量应用题。每行写部分积/商位/通分/约分步骤，保留 `推导：…；答案：X。`。
2. **规模与多样性按项目既有证据定**：每宏族 10 万–30 万唯一行、单遍为主；数字位数、进位模式、问法、干扰事实都要变。15k 行 × 128 epoch 会变记忆器，600k 行 × 1 epoch 才学规则（AGENTS.md 2026-12-02 实证）。
3. **两段式训练**：先 proof SFT，再 direct-answer SFT（direct:proof ≈ 7:3），保证评测的直接作答格式不丢；旧能力回放 ≥40%，六能力矩阵同权重验收。
4. **tools 复制课程**：实体从 1–3 轮前复制到答案，插入干扰城市/天气，训练池与留出池隔离；同时给 tools 增加语义判分，单独报告“实体正确率”。
5. **容量只在拟合后仍低时再动**：若 proof SFT 后训练族仍 <90%，再考虑加宽加深；当前证据不支持先加参数。

## 状态

部分解决：根因已定位并有逐族/逐轮证据。未解决：证明式语料与复制课程尚未生成，数学硬族与 tools 复制能力仍未通过。
