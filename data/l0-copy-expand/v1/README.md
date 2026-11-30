# L0 copy-expand v1（2026-11-30）

本目录是"复制能力"最小对照的数据，不训练、不部署。目的：验证 2026-11-30 诊断的根因——
原 L0 的 12 个训练实体名让模型学会了闭集查表；全新名字（甚至字符在预训练里见过的名字）
输出 0%，任意数字串也抄不下来。本版把训练名池扩到 **120**，并留出两套名字，先把
"复制 / 字段取值"单独过 gate，不混入比较、多跳或组合。

诊断记录：`docs/logs/2026-11-30-l0-copy-shortcut-diagnosis.md`。

## 名字池

| 池 | 数量 | 定义 |
|---|---:|---|
| `train` | 120 | 常见颜色/植物/动物/自然/器物字，排除原 L0 的 12 个名、模板字、两套留出名字 |
| `dev-seen` | 20 | 字符在 `warm-4161`/L0 检查点的预训练输入里出现过（token 范数 1.65–2.27），但从未做过 L0 实体 |
| `dev-unseen` | 20 | 字符在预训练输入里也没出现过（token 范数 0.45–0.52），只保证在 4,161 词表内 |

`dev-seen`：花 石 水 海 香 粉 兔 苹 蕉 橡 园 房 室 厨 厅 书 客 灰 紫 乌

`dev-unseen`：晶 芝 岩 鹤 星 秋 峰 西 剑 渡 艳 恩 瑟 彼 坤 阁 飞 驹 图 隐

完整 120 个训练名见 `manifest.json` 的 `names.train`。名单是离线按检查点 token 范数筛选后
硬编码的；生成器不读检查点，保证数据可复现。

## 任务

全部 direct 协议（`答案：X。`），题目只依赖"复制"和"字段绑定"：

| 任务 | 模板 | 说明 |
|---|---|---|
| `t00` | `请重复：{s}。` → `{s}` | 纯复制：数字串、单名、两名拼接 |
| `t01` | `{x}球比{y}球大。这句话里比较的是哪两个？` → `{x}球和{y}球` | 实体抽取 + 复制 |
| `t02` | `{x}球比{y}球大。谁更大？` → `{x}球` | 关系方向 + 复制 |
| `t04v` | `{a}的数是{x}，{b}的数是{y}。{a}的数是多少？` → `{x}` | 字段取值 + 复制（不做比较） |

## 文件与行数

| 文件 | train | dev-same | dev-seen | dev-unseen |
|---|---:|---:|---:|---:|
| `t00-*.jsonl` | 4,000 | 1,000 | 500 | 500 |
| `t01-*.jsonl` | 4,000 | 1,000 | 380 | 380 |
| `t02-*.jsonl` | 4,000 | 1,000 | 380 | 380 |
| `t04v-*.jsonl` | 2,000 | 1,000 | 200 | 200 |
| `train-all.jsonl` | 14,000 | — | — | — |
| `dev-all.jsonl` | — | 6,920（三分片合计） | | |

- `dev-same` 是 120 个训练名内部的**未见过无序对**，用来复现原 L0 的"已见名字、新组合"。
- `dev-seen` / `dev-unseen` 是**全新实体身份**；前者字符在预训练里见过，后者连字符都没见过。
- `train-all.jsonl` / `dev-all.jsonl` 只是同一批题的重排视图，不产生新题。

## 核验

```powershell
python -I scripts/prepare_l0_copy_expand.py
python -I scripts/verify_l0_copy_expand.py
```

核验器检查：答案可复算、任务/难度/消息一致、组内配对一致、train/dev 实体对不重叠、
dev 题面不来自 train、名字池正确、160 个名字全部在 `data/vocab/unified-v1/vocabulary.txt`、
无 OOV、ID 唯一、manifest SHA/行数一致。当前结果：**PASS**。

- `manifest.json` SHA256：`c8e6dfca26c00595b3d3ce4e44e7f73be6eb5f807b00218687305cec096784ab`
- `train-all.jsonl` SHA256：`345789f7948e7487abfa4c6797cb04fe83fe922793fb3a5e2362c59933fc3065`
- `dev-all.jsonl` SHA256：`06c6638317b07099557ec5437e4a1e5a2199cf2072f8c3c89e5ad1f1a0b461a0`

## 旧检查点基线（只推理，不是训练）

用原 L0 检查点 `out/l0-entities/l0-entities.json.step2000.json` 对每档前 100 题做
`eval-reasoning -answer-format direct -tokens 16 -limit 100`：

| 任务 | dev-seen | dev-unseen |
|---|---:|---:|
| t00 | 0/100（格式 79） | 0/100（格式 70） |
| t01 | 0/100（格式 78） | 0/100（格式 83） |
| t02 | 0/100（格式 89） | 0/100（格式 100） |
| t04v | 0/100（格式 79） | 0/100（格式 94） |

原始报告：`out/l0-copy-expand-baseline/*.json`。这只证明新名字对**旧**模型是 0%，不代表
新训练的模型也会 0%；新模型必须重新跑完整 dev。

## 训练建议（不在本机执行）

按项目约定，训练下沉到 GPU/独立环境；本机只造数据、核验和推理评测。沿用原 L0 的初始化与
训练口径，只改数据：

```powershell
New-Item -ItemType Directory -Force out/l0-copy-expand | Out-Null
go run . train-chat `
  -data data/l0-copy-expand/v1/train-all.jsonl `
  -init weights/tinygpt-base-v2.tgpt -tokenizer-from-init `
  -batch 128 -workers 8 -steps 10000 -fast-kernel -save-every 2000 `
  -out out/l0-copy-expand/l0-copy-expand.json
```

不传 `-alibi`：`weights/tinygpt-base-v2.tgpt` 与 L0 检查点的配置都是绝对位置；Go 会拒绝
不匹配的配置。`steps × batch ÷ 14,000`：10,000 步 ≈ 91 epoch；如果训练集仍未拟合，再延长，
不要用"某干预无效"解释未拟合的结果。

## 验收门槛（每档单报，禁止用总分掩盖）

1. **T0.0 纯复制**：训练集 ≥99%；`dev-same` 新数字串 ≥95%；`dev-seen`、`dev-unseen`
   的单名/拼接 ≥90%。T0.0 不过，先别解释后面的任务。
2. **T0.1/T0.2**：训练 ≥99%；`dev-same` ≥95%；`dev-seen` ≥90%；`dev-unseen` ≥80–90%。
   三档分开报，并报"同组两个方向全对"的比例。
3. **T0.4v**：训练 ≥99%；`dev-same` ≥95%；`dev-seen` ≥90%；`dev-unseen` ≥80–90%；
   同时报"同一场景问两个字段全对"的比例。
4. 所有档都报严格格式与正常停止；任一档格式异常，先修格式再谈能力。

## 失败判据

- 若 **T0.0** 扩名字池后 `dev-seen` / `dev-unseen` 仍为 0：不是数据多样性问题，按
  `docs/capability-plan-v2.md` 的失败判据换输入表示（显式槽位标记/指针），不先加维度。
- 若 T0.0 通过、T0.1/T0.2 仍失败：问题在"长上下文里复制/绑定"，不是纯复制；下一步减少
  上下文长度或加槽位标记。
- 若 T0.1/T0.2 通过、T0.4v 失败：问题在字段绑定，不是复制；下一步只做字段选择对照。
- 若三档都过：再进入比较（T0.4 的"谁大"）和多设备组合，不要提前混入。
