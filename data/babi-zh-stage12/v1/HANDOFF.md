# 给主任务：bAbI 中文一步 / 两步材料

用户在侧聊明确要求：下载并整理适合当前小模型的 bAbI 中文语料，先做一步、两步大小比较和信息不足判断，交给主任务继续训练。

本交接只新增独立材料和离线脚本，没有修改主任务模型/训练器、原有数据、服务或实验；没有运行任何模型或启动训练。

## 已完成

- 原包、来源数据卡及 CC BY 3.0 许可已核验并独立保存。原包 SHA256 `84f5296ab9a1ad0dc9464e08c491d65cd08830fca3acae9ab86f75e0fb81573c`。
- qa18 原题逐条方向及最短路径校验；qa9/qa10 时序保留为可追溯原文与中文快照。
- 两约束候选消元明确标为派生题；未知控制不冒充有限证明深度。
- 2560 train / 906 dev / 902 本包 holdout，标签均衡；同一批数据同时提供 direct / proof 协议。
- 全部兼容现有 649 词表，附同词表及 persona；完整对话最长 148 / 185 token。
- 独立语义审计全部通过；未运行模型，未取得任何训练能力成绩。

## 请按独立实验接续

不要静默替换正在冻结/运行的 8 vs 64 覆盖对照数据，否则同时改变数据来源、词汇、场景数和表达。安全完成当前阶段后，先建立独立 bAbI 来源基线并保留模型、Adam、种子和数据哈希。用户已授权继续训练，不需要再次确认是否开始。

可先使用现有通用 CLI；下列只是可执行参数示例，不是已完成训练，也不替代主任务的预声明预算与选择规则：

```powershell
cd D:\workspaces\GolandProjects\tinygpt-go
.\run.ps1 train-chat -data data/babi-zh-stage12/v1/curriculum/size-step1.train.direct.jsonl -persona data/babi-zh-stage12/v1/persona.json -vocab data/babi-zh-stage12/v1/vocabulary.txt -init out/reasoning-4k.json -dim 64 -layers 3 -batch 8 -workers 4 -steps 500 -lr 0.001 -seed 42 -final-answer-weight 1 -loss-samples 96 -save-state -out out/babi-zh-stage12/v1/size-step1.json
.\run.ps1 eval-reasoning -model out/babi-zh-stage12/v1/size-step1.json -persona data/babi-zh-stage12/v1/persona.json -cases data/babi-zh-stage12/v1/curriculum/size-step1.dev.direct.jsonl -training data/babi-zh-stage12/v1/curriculum/size-step1.train.direct.jsonl -answer-format direct -tokens 32 -out out/babi-zh-stage12/v1/size-step1-dev.json
```

信息一步对应 `information-step1.*`。不要直接用旧诊断脚本的固定“每任务三类、96题、8组”假设：本包大小是官方 qa18 的二分类，信息是三分类，组数/组内题数也不同；报告使用实际分母。

一步可学习性与新世界泛化分别报告；不要把训练拟合当作留出能力。之后再用 `*-step2.*`，保留预声明比例的一步回放。`stage1.*`、`stage2.*` 可用于两任务合并，但它们不是额外独立数据。若比较 direct / proof，保持同一问题、拆分和预算。

## 接入前务必保持的边界

- 先核验所选起点的完整词表与本包字节一致。当前 `out/reasoning-4k.json` 是 649 词表、64维、3层起点；不要忽略校验强行加载默认角色检查点。
- 本包采用中文符号代号以避免新增字符，字典明确对应实际人物/物品/地点。这只是消除缺字，不保证消除新词组合与名称绑定问题。
- `proof_depth` 只用于大小最短路径；信息课程用 `curriculum_step`、`constraint_count`、`support_fact_count`，未知支持数为 null。不能把信息两约束全部算作两步正向证明。
- 官方 train 是所有课程的唯一原始来源；官方 test/reference 不用于训练或参数选择。本包 holdout 还须按主任务已有世界/派生血缘清单审计排除，才能当作新的全局封存测试。旧测试不重开调参。
- 不导入离线标签求解器到运行时、不写关键词路由或固定兜底；能力成绩必须来自模型自由生成并严格比较最终答案。
- 不覆盖旧角色、作文、位置及服务检查点；不因整理了“专业语料”而宣称模型已经获得推理能力。

出处、课程统计、异常隔离和复现命令详见本目录 `README.md`、`manifest.json`、`audit.json`。
