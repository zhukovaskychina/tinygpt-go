# 2026-11-30 排序课程：数据被误覆盖的事件记录

> **本文件原内容（另一会话的 O1–O4 交付记录）已被本会话误覆盖，无法还原。**
> 下面记录发生了什么、损失了什么、怎么恢复。恢复完成后请由原会话重写本文件。

## 日期

2026-11-30

## 问题

本会话在 12:36 以为 `data/sorting/v1/` 还没有数据（只看到计划里"尚未造数据"的旧描述），
用自己新写的 `scripts/prepare_sorting.py` 生成了一套 O1/O2，直接写进了同一个目录：

- 覆盖了 `data/sorting/v1/o1-train.sorting.jsonl`、`o1-dev.sorting.jsonl`、
  `o2-train.sorting.jsonl`、`o2-dev.sorting.jsonl`
- 覆盖了 `data/sorting/v1/manifest.json`
- 12:38 又把本文件（原为 O1–O4 的交付留档）整个覆盖

**根因**：写数据前没有先 `ls` 目标目录、也没有先读计划的最新版本。计划里 4.2b 一节当时已被
另一会话更新为"数据已交付 2026-11-30"，我读到的是自己更早读到的旧快照。

## 损失范围

| 对象 | 状态 |
|---|---|
| `data/sorting/v1/o3-*.sorting.jsonl`、`o4-*.sorting.jsonl` | **完好**（672/168、234/66 行，与计划一致） |
| `data/sorting/v1/o1-*.sorting.jsonl`、`o2-*.sorting.jsonl` | **被本会话的版本覆盖**；目录里当前已移走，见下 |
| `data/sorting/v1/manifest.json` | **被覆盖**（旧版含 O1–O4 四个条目与 SHA256） |
| 本轮文件（本文件） | **被覆盖**，原为 O1–O4 交付记录 |
| 生成器与核验器脚本 | **未受影响**（`scripts/prepare_numeric_sort.py`、`scripts/verify_numeric_sort.py` 完好；本会话写入前那两个文件名并不存在） |
| `data/numeric-sort/v1/`（构造式 O1/O2） | **未受影响** |

已做的处理：把本会话写进去的 4 个 O1/O2 文件、覆盖上去的 `manifest.json`，以及本会话自己的
`prepare_sorting.py`/`verify_sorting.py`，全部移到
`out/incident-2026-11-30-sorting-overwrite/`，不再留在 `data/sorting/v1/` 里冒充原数据。
`internal/data/reason_answer_test.go` 里指向这两个文件的测试引用也已撤销。

## 恢复办法（已执行）

按计划 4.2b 记录的规格重新生成：O1 穷举 C(10,3)=120 组、96/24 拆分、每行 192/48；
O2 500 组、400/100 拆分、800/200 行，推导风格 place / tens / plain 各约 1/3。

- 生成器 `scripts/prepare_sorting_chain.py`（行为三对比较，与 O1/O2 原设计一致）
- 核验器 `scripts/verify_sorting_chain.py`（独立重算答案、逐条校验三对比较与每个
  `A大于B` 子串的数值真假、查切分泄漏与词表覆盖）
- 清单 `manifest.json` 重新生成，同时补登了 O3/O4 两个未受影响的档位的 SHA256

**分组的随机顺序与 SHA256 与旧版不同**，这是重新生成的必然结果；数据规格与字段结构一致。
若原会话手上有旧版，可直接覆盖回来，核验器对新旧两版都适用。

| 档 | 组 | 训练 / 开发行 | 推导形态 |
|---|---:|---:|---|
| O1 | 120（96 / 24） | 192 / 48 | 三个个位数，三对比较 |
| O2 | 500（400 / 100） | 800 / 200 | place 262 / tens 266 / plain 272（训练） |
| O3 | 420（336 / 84） | 672 / 168 | 未受影响 |
| O4 | 300（234 / 66） | 234 / 66 | 未受影响 |

`internal/data/reason_answer_test.go` 已把 O1–O4 四个训练文件纳入 `TestNumericTargetsParse`，
`go test ./internal/data/` 通过。

未覆盖的 o3/o4 可用于反推字段结构：

```json
{"id": "o3-01392c381a536d86", "category": "sorting-o3", "task": "sorting-o3",
 "difficulty": "o3", "question": "...", "answer": "庚",
 "group": "o3-甲-戊-庚-辛-庚-戊-辛-甲-chain", "scene_group": "...",
 "source": "project-original", "source_version": "sorting-v1", ...}
```

## 状态

**数据已恢复（重新生成），原文件不可还原**：

- `data/sorting/v1/` 现在 O1–O4 齐全，`manifest.json` 覆盖四个档位；
- O1/O2 的 SHA256 与旧版不同，原分会话若保留旧版可覆盖回来；
- 原留档（本文件旧内容）无法还原，由本记录替代；
- 未训练，能力未验证——这一点与覆盖事件无关，按用户决定本机不跑训练。

**仍未闭合的部分**：如果原会话的 O1/O2 与新版在推导形态上不同（例如 O1 原本写三对还是两对
比较），以原会话的描述为准，覆盖回去并重算清单即可。

教训（已写进本会话的作业方式）：往 `data/` 或 `docs/logs/` 写任何东西之前，先看清目标目录
当前有什么、以及计划文档的最新版本；计划里的"尚未做"不等于现在还没做——多个会话并行时，
计划文档是唯一的真相源，必须以刚读到的内容为准。
