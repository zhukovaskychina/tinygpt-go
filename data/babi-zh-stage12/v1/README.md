# bAbI 中文一步 / 两步训练材料

状态：**语料已生成并独立审计；本侧聊没有启动训练或执行模型。**

这是 Facebook bAbI v1-2 `en-10k` 的中文符号化适配，以及明确标注的两约束信息消元扩展。不是官方发布的中文版本，不是模型能力成绩，也不是把旧合成题改名为 bAbI 原题。

## 来源和许可

- 上游项目：<https://github.com/facebookarchive/bAbI-tasks>
- 原包：<https://s3.amazonaws.com/text-datasets/babi_tasks_1-20_v1-2.tar.gz>
- 原包 SHA256：`84f5296ab9a1ad0dc9464e08c491d65cd08830fca3acae9ab86f75e0fb81573c`。
- 本次核验并复用了项目已下载的原包，在 `source/` 保存副本；缓存不存在时准备脚本才重新通过 HTTPS 下载。
- 来源任务：qa18 大小关系、qa9 简单否定、qa10 不确定位置。原始 train/test 六个英文文件均按字节保留。
- 数据按 **CC BY 3.0** 使用，原文在 `source/CC-BY-3.0.txt`，数据卡在 `source/dataset-card.md`。上游生成器的代码许可不能代替数据许可。

来源致谢：Jason Weston、Antoine Bordes、Sumit Chopra、Alexander M. Rush、Bart van Merriënboer、Armand Joulin、Tomas Mikolov 及 Facebook Research bAbI 数据创作者。参考论文：*Towards AI-Complete Question Answering: A Set of Prerequisite Toy Tasks*，<https://arxiv.org/abs/1502.05698>。

改动说明：人物、物品、地点使用一一对应的中文代号；大小题统一为“大于”方向；重复大小事实去重；位置历史整理为每人的最后一条断言快照；候选位置按集合去重。原先后历史仍保存在 reference 压缩文件中。两步信息题是从官方训练世界派生的新约束，**不冒充原题翻译**。

## 词表和长度

`vocabulary.txt` 与现有 `data/reasoning/vocabulary.txt` 完全相同：647 个普通字符，加 BOS/EOS 为 **649 token**。训练输入与目标不引入新字符，避免为接入材料修改 Embedding 或输出层。

例如 Mary → 甲兔，box → 丙球，bathroom → 甲甲地。全部对应关系和便于人阅读的实际中文名称在 `dictionary.json`。代号是语义保持的实体重命名，不是将“浴室”真实翻译为“甲甲地”。这样减少缺字问题，但不保证模型理解新实体组合。

按附带 persona 和当前字符协议计算，完整训练序列（含 BOS/EOS）最长：直答 **148 token**、带短依据 **185 token**。全部小于 256，模型最大上下文仍为 4096。

## 数量（两种输出格式是同一批题）

|任务 / 课程|训练|开发检查|本包留出检查|
|---|---:|---:|---:|
|大小一步|512|138|134|
|大小两步|512|192|192|
|信息一步|768|288|288|
|信息两约束|768|288|288|
|合计|**2560**|**906**|**902**|

共 **4368 道逻辑题**，不能把 direct/proof 两份格式算成 8736 道独立题。训练集含 2161 个不同语义世界、1969 个不同根来源世界、1759 个来源故事；这些是覆盖统计，不保证彼此统计独立。

每个任务、课程、拆分内部标签均衡。大小保持原 qa18 的二分类 **是 / 否**，没有冒充原包提供了“未知”大小题；信息使用 **是 / 否 / 无法确定**。

`curriculum/` 中分别提供：

```text
size-step1.train.direct.jsonl
size-step2.train.direct.jsonl
information-step1.train.direct.jsonl
information-step2.train.direct.jsonl
```

对应 `.dev.`、`.holdout.` 文件，以及只改变助手目标、问题完全相同的 `.proof.jsonl`。`stage1.*` 和 `stage2.*` 是各阶段两任务合并视图，不是额外题目。建议先用 direct 做单任务可学习性检查，proof 只作另一个预声明条件，不混为同一成绩。

## “一步 / 两步”的准确含义

- **大小**：在全部显式关系中重算最短有向路径，而非数官方 support 字段。一步必须路径长度 1，两步必须长度 2；`fits inside` 正确反向转换。全部官方训练 qa18 的 10000 个标签与重算一致，其中 3104 题最短为一步、6896 题为两步，再经过分组与抽样。
- **信息一步**：来自 qa9/qa10 的最后断言；直接位置、明确否定、两个候选位置。不将过去已经失效的位置同时当作静态事实。
- **信息两约束**：显式候选 `{A,B}` ＋ 排除 A，推出 B；对肯定与否定问句分别给出标签。独立审计确认这些确定结论最少需要两条约束。
- **未知控制**：从两个候选扩为三个，再排除一个，剩余仍有两个。这个“三候选”扩展已经标注为派生材料。`curriculum_step=2` 表示检查两条约束，**不声称未知有两步正向证明**；未知 `support_fact_count=null`。信息题统一不填写 `proof_depth`，避免与大小最短路径或旧实验深度混用。

派生题提供两种约束先后顺序，排除项不固定在候选末尾；输出格式没有替代真实标签验证。完整可核验依据在 `facts`、`support`、`augmentation` 和源题定位字段中。

## 拆分与保留集

1. 只用**官方 train** 构建中文课程。先按原始完整故事分组，再按等价语义世界和根来源世界去掉跨集合重复；派生题继承父故事拆分。没有将同故事先后片段或同根世界的改名版本分到不同集合。
2. 训练、开发、本包留出之间，语义世界、根来源世界、来源故事和完整问题均无交叉。
3. 官方 test 原文在 `source/official-test/`，中文参考在 `reference/official-test.zh.jsonl.gz`。**它不参与课程抽样或训练**。本包 holdout 是从官方 train 重新分组所得，不是“原版 bAbI 官方测试分数”。原版基础事实可能在官方 train/test 重复，不能直接等同未见世界泛化。
4. 本包尚未套用主任务所有旧实验的世界血缘排除清单。因此主任务在将它宣布为新的全局盲测之前，仍须做旧世界排除；不要把本包留出集混进训练。

## 隔离异常标注

qa10 存在“在厨房或厨房”却标为 maybe 的情况。按集合语义，重复候选应折叠为一个位置；本转换不悄悄改答案，而将不一致题隔离：官方 train **212** 题、官方 test **18** 题。定位及原标签保存在 `quarantine.json`。

## 验证和复现

准备和审计只使用 Python 标准库，不调用翻译大模型，不修改模型、训练器、服务或已有实验数据。训练依然使用现有 Go 命令。

```powershell
python -m unittest discover -s scripts -p test_prepare_babi_zh_stage12.py -v
python scripts/audit_babi_zh_stage12.py --data data/babi-zh-stage12/v1
# 新输出目录才允许重新生成；拒绝覆盖现有 v1。
python scripts/prepare_babi_zh_stage12.py --out data/babi-zh-stage12/replay-v1
```

7 个手算单元用例通过。准备器用 BFS / 集合交集，独立审计器重新解析中文，用 Floyd–Warshall / 地点赋值枚举验证全部 4368 题、最小支持、固定词表、长度、格式和拆分。结果在 `audit.json`，各数据文件和原始文件哈希在 `manifest.json`。审计通过不等于训练效果通过。

交接入口见 `HANDOFF.md`。
