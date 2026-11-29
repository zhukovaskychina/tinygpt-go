# BELLE 简短多轮对话：离线候选集

日期：2026-11-28。用户授权下载、筛选及制定方案；尚未训练模型、修改服务或替换检查点。

## 来源与用途

- 数据：[BelleGroup/multiturn_chat_0.8M](https://huggingface.co/datasets/BelleGroup/multiturn_chat_0.8M)。
- 固定 revision：`dc32eb8955e10ae1cd4189a50a566ef8f8254a65`。
- 原文件：`../../external/belle-multiturn-20261128/multiturn_chat_0.8M.json`，990,032,546 字节，831,036 条 JSONL 记录。
- 原文件 SHA256：`45cd6505d320e6ecb09801ffdb7103809c6ab41fed26e2d514d30469614ea2cc`，实际全文件计算，与上游 LFS 元数据一致。
- 同目录上游存档：`UPSTREAM-README.md`、`UPSTREAM-METADATA.json`。
- 数据卡标记 GPL-3.0，README 另明确仅供研究、禁止商业用途。本项目按用户的研究用途使用，保留来源及上游限制，不将其称为无条件可商用数据。
- 上游说明由 ChatGPT 生成，未经严格验证。83 万条是带历史的训练记录，不是 83 万个互相独立、经过人工验证的完整对话。

## 本次实际交付

**主任务应从 `candidates/` 开始复核，不直接训练 v1 或 `selected/`。**

|文件|保留组数|SHA256|
|---|---:|---|
|`candidates/train.jsonl`|2,986|`7e3f29d8aff1cebdb33932cb948bf838fe693ebd34748ca3113f2a036f67fbf8`|
|`candidates/dev.jsonl`|373|`069f510dd4980e578991dc303d42281d1abc6ef8158888099321b501df864923`|
|`candidates/source-holdout.jsonl`|373|`4695a19ebfb0984998f4118bfd938980dc7bebcb5ccff4db8837ad0289bc62d5`|

合计 **3,732 组**；2 轮 1,294 组、3 轮 1,511 组、4 轮 927 组。一轮指一个 user/assistant 对。每条消息 2～100 个 Unicode 码点，全对话正文不超过 300 个码点，无消息内换行。标点、英文也计入码点，不能把码点数当作模型 token 数。

候选是自动过滤结果，**不是全量人工审核或儿童口吻合格集**。实际抽看了 v2 的 12 组训练预览，排除 4 个组：错误动物知识、成人爱情、危险运动推荐和含错误措辞的旅行用药建议。其 ID 和原因在 `candidates/audit.json`。不能把这个非随机小样本推断成全库错误率；仍需进一步语义和角色适配复核。

## 筛选与分组

1. 用 Go 标准库流式读取完整原包，解析行首 Human:/Assistant:，还原交替消息，将 output 接到最后一个 assistant。非空 input、异常角色顺序、空输出等拒绝。
2. 保留 2～4 轮、简短、中文占比高、有追问表面信号的记录。追问信号是启发式筛选，不证明前后文真实相关。
3. 离线排除明显的成人专业主题、实时天气新闻、工具执行声明、外部助手自称和明显重复、代码/URL/乱码、多行消息。含儿童日常话题信号的记录优先；关键词规则不能保证整段符合儿童场景。
4. 按首个 user/assistant 对去空白后的 SHA256 分组，同组只保留一个最长的合格对话前缀；按固定 hash 次序选取及分配，约 80% train / 10% dev / 10% source-holdout。
5. 所有保留组跨文件无重复，完整消息无重复；首轮分组不能识别全部近义改写或共享后续片段，训练前应继续做近重复检查。
6. 记录来源 revision、原始行号（0 起）、首轮组、轮数、正文长度、追问信号计数和 `automatic-candidate-not-human-verified` 状态。元数据不进入模型提示。

v1 初筛 5,000 组仍包含明显错误和 3 条不符合当前编码器的多行消息，作为被否决的过程产物保留，不投入训练。v2 `selected/` 为 3,736 组自动输出；`candidates/` 又去除了抽查确认的 4 组。只读留存这些中间产物便于追溯，不将其相加充作更多样本。

## 编码与结构检查

`candidates/audit.json` 记录独立 Go 审核结果，不执行模型前向或训练：

- 3,732 组结构检查通过，无跨拆分首轮组重复、无消息内换行、无替换字符。
- 按当前 `rabbit-ascii-4k.json` 的词表/UTF-8 字节回退规则、实际角色前缀、问答标记、换行及 BOS/EOS 计算，完整对话最长 **609 token**，其中 94 组超过 512 token，全部低于 4096。
- 有 **1,240 条 assistant 回答**加一个换行停止符后超过网页默认 128 token 预算；不能把它们的截断当成语义训练失败，主任务需按最终分词器复核输出预算。
- 全候选正文 699,452 个码点中，175,931 次走字节回退（约 25.15%）。训练部分共 3,505 种字符，其中 2,856 种当前不在直接字符词表。
- 审核所用默认检查点 SHA256：`c791edd44615752e347633f0385e7e7ea6ab642a18adc4639eee064c6458f63a`。这是编码审计，不代表这份角色模型已经学会这些词。
- `source-holdout` 只是源数据留出，未经过独立正确性标注，不是正式金标盲测集。

## 复现

新输出目录必须不存在，工具拒绝覆盖。Go 训练与服务代码未改动。

```powershell
cd D:\workspaces\GolandProjects\tinygpt-go
$goSdk = 'C:\Users\zx187\go\go1.27.2\bin\go.exe'
& $goSdk run ./data/belle-dialogue/v2/select.go -source ./data/external/belle-multiturn-20261128/multiturn_chat_0.8M.json -out ./data/belle-dialogue/v2/replay-selected -limit 5000 -max-runes 300
& $goSdk run ./data/belle-dialogue/v2/audit.go -source-dir ./data/belle-dialogue/v2/replay-selected -out ./data/belle-dialogue/v2/replay-candidates -model ./out/rabbit-ascii-4k.json -persona ./data/persona/rabbit.json
```

原始文件下载链接固定到上述 revision：

`https://huggingface.co/datasets/BelleGroup/multiturn_chat_0.8M/resolve/dc32eb8955e10ae1cd4189a50a566ef8f8254a65/multiturn_chat_0.8M.json?download=true`

执行计划：`../../../docs/superpowers/plans/2026-11-28-belle-multiturn-chat.md`。
