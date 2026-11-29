# v3 覆盖对照数据审查

2026-11-28。**限定范围规格 PASS，数据/实现质量 PASS；无阻断或 actionable finding。** 仅审查数据准备，不代表训练有效或模型能力达标。未启动训练、模型预测或封存答题。

审查对象为 `cmd/reasoning-curriculum`、`data/reasoning-expansion/v3` 及其明确列出的旧数据排除来源。独立 Python 标准库审计退出码均为0；没有用生成器自己的审计结果充当预期值。

|每个任务的集合|题数|cohort|实际world|每类标签数|
|---|---:|---:|---:|---:|
|train|768|64|128|256|
|train-small|96|8|16|32|
|共同dev|384|32|64|128|
|大小test|528|44|88|176|
|信息test|816|68|136|272|

核验结果：

- 两种输出格式的small均逐行等于large前96题；不是另抽的8组。每cohort恰12题、两个world、每类4题。train/dev只含basic、模板0，未混入新深度或模板课程。
- direct/proof的全部非助手内容和元数据一致；proof只有中性输出包装差异。完整源问题由facts/rules/query重建一致。独立BFS求大小路径、集合约束求信息真值，全部6528条direct记录（含nested/paired重复）标签及实际深度正确。
- 独立枚举三个声明来源目录，恰47个旧JSONL；当前SHA全部与manifest一致。按保留实际名称、排序事实、排序or候选重算，恰5965个旧world，与manifest排除集完全相等，包括实际旧派生及probe。
- 新train/dev/test的world及cohort跨split无交集（small与large的显式嵌套除外）；全部新world与旧排除集无交集。没有把相同拓扑的所有一步题合并为同一world。
- 特别核验test-renamed：大小88、信息136个world，与旧world、新train/dev和新test-base均无交集。test-reordered规范化world集合与base完全相同，保留原组；每个parent恰好对应一个派生题，gold不变，changed标记与文本比较一致。重排/改名均全部改变输入。
- 实际只导出base/reordered/renamed新test，没有no-noise新盲测。不能把未导出的任意名称排列或去干扰版本宣称已被排除/验证。
- 24个JSONL的实际文件集、行数和SHA全部与manifest吻合；生成器四份来源hash、起始检查点和固定词表hash吻合。647普通字符、加BOS/EOS共649；所有新问题及两种监督答案零OOV。
- 旧v2生成器来源及实际数据文件仍与其原manifest记录一致，没有发现本次复制改动旧版的情况。

当前manifest SHA256：`bf9ea3aa9f2531bdbb48938cd289de010ec0c896e5992d5215b9705c7f9f07fb`。

边界：world身份采用本轮已确认的“任务+实际名称保留+事实/or候选排序”，不作完全去名称图同构排除。共享抽象拓扑不等于已出现的同名world。此次允许读取新test标签做离线审计，没有读取或产生任何新模型test预测。未重跑广域测试或扩大到训练器/模型；后续是否改善泛化须由预声明8→64对照验证。
