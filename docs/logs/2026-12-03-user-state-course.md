# 用户记忆与自然多轮状态课程

日期：2026-12-03。

## 问题

此前多轮库存的存在和 messages 结构合法，不能证明实际训练覆盖用户状态，更不能证明模型利用历史。侧聊提供的 2026-12-03 17:20:27 balanced 候选滚动三轮失败中，用户声明“小明/豆豆”后模型分别输出“我爸爸的名字。”“我爸爸叫zhukovasky。”“我叫乌拉尔的野兔，读小学三年级。”。候选 SHA256 为 `aa71ff57d0655c3db0d82cf7235f4a6b4c86d3fbc78a2687bc565b645746586b`；该观察由主任务提供，本子任务没有重跑模型，单例不能推出全部多轮能力为零。

本次只补可重算的非数学状态课程及验收用例，不训练、不上 GPU、不部署，不修改已发布模型、既有冻结数据或训练/推理代码。

## 根因与语义收口

模型失败的训练根因尚未定位。本次解决的是新增课程缺失，以及程序标签正确但自然语义可能不唯一的问题。

生成时使用独立事件账本，验证时只从实际自然 user 文本重建状态，再逐条核验 assistant 与元数据，不把 generator metadata 当 oracle。开发中真实发现并修复：第三人元数据却使用“我明天”自述、撤回后空状态采样、代词前插入另一位第三人、同一角色“她/他”不一致、同物双持、用户/宠物与第三人角色别名碰撞、非单值“喜欢/装着”被错误覆盖、撤回“刚才的名字”误指附近宠物名的风险。

逐族检查了声明、更新、撤回和查询；偏好明确“最喜欢”，明天计划“只去”，书包/保管物明确“只有/只替我保管”。同桌介绍紧邻首个代词事实，后续代词问句显式返回同桌话题，性别在场景内固定。撤回明确“我自己的名字”或“我家小狗的旧名字”；未知答“目前还不能确定”。确认记忆的文本只限当前对话，没有跨会话永久记忆承诺。

初版及 clear-coreference-v2/v3 在冻结后发现上述语义风险，原文件保留为被替代记录；**只有 clear-coreference-v4/train.jsonl 是本次提供协调者整合的训练入口**。禁止递归合并上级目录中的旧版本。

## 处理与最终数据

文件：`scripts/build_user_state_course.py`、`scripts/validate_user_state_course.py`、`scripts/test_build_user_state_course.py`。最终源快照在 `data/user-state-course-v1/clear-coreference-v4/source/`。

最终目录：`data/user-state-course-v1/clear-coreference-v4`。13 族：用户/助手姓名区别、用户宠物、第三人宠物、第三人位置、第三人偏好、用户偏好、计划、第三人所有物/保管物、更新、纠正、撤回未知、指代、话题返回。所有消息为自然无任务标签 user/assistant 交替文本，内容不含 CR/LF，含 persona/roles/BOS/EOS 的完整编码不超过 2048。

| split | 场景/行数 | 实际完整编码 token | 最长 | 实体和数字归一骨架 | 事件与查询顺序签名 |
|---|---:|---:|---:|---:|---:|
| train | 150000 | 32021310 | 522 | 143196 | 115968 |
| dev | 5200 | 1110422 | 484 | 5164 | 4808 |
| sealed | 5200 | 1115695 | 507 | 5164 | 4809 |

训练 2/3/4–8/9–12 轮分别 37,505 / 37,505 / 37,498 / 37,492。dev 与 sealed 各 13 族 × 4 桶 × 100=5,200。训练/开发/封存实体池为 192/64/64，双向零重叠；独立验证检查实际消息中任何位置的跨池姓名。train 数字归一骨架为 150,000；实体也归一后为 143,196，不把仅换名字当结构变化。train 拒绝 1,422 个完全重复候选。

2 轮版本只支持短回指、同一首轮内纠正/撤回，不能据此声称长程话题返回。3、4–8、9–12 轮含实际跨轮干扰、插入查询和话题返回。每格及模板/顺序计数在 coverage.json 中。

`train-fact-exposure.jsonl` 记录每个 actor/slot/value/op 的事件出现次数、assistant 答案出现次数。本库存拟每行曝光 1 次；最终综合课程配方未冻结，不能把库存生成成功叫作全科曝光均衡。没有训练，所以 batch/steps/epoch/回放比例/六能力矩阵在本任务中均不适用；后续训练仍须由主任务另外冻结并验收。

## 三种历史条件与滚动验收

`controlled-dev.jsonl` 为 4,800 个已知状态 dev 场景各保留 history/removed/swapped，共 14,400 行。同一 scene 组隔离；移除证据后目标为未知，置换历史时修改证据和历史金标、最终答案必须改变。撤回后未知的 400 个正常 dev 场景不伪造“必须改变”的交换答案，单独保留未知验收。

`fixed-regression-dev.jsonl` 另存明确人工金标的“小明/豆豆”原始三轮及三种历史条件，共 3 行；这是额外 opened-dev，不进入训练，也不冒充随机实体池 dev 或封存留出。后续评测必须逐轮传入真实模型回答，不能给模型注入这些中间金标来替它纠错。

正式模型验收应分别报告内容正确、最新状态保持、同场景整段全对、history/removed/swapped 整组全对、人称混淆、答案位条件 CE、严格 EOS/换行停止及是否触及长度上限，并保存完整逐轮 raw 输出；不能用 chat exact 或相似度替代多轮内容判断。本轮没有跑模型、没有查看封存模型输出。

## 证据

测试先红后绿：最初缺失 builder；其后新增代词局部先行词、gender、单值语义回归门均先实际失败，再修复到通过。当前 9 组 unittest 全绿：

```powershell
python -m unittest discover -s scripts -p test_build_user_state_course.py
python scripts/build_user_state_course.py --out data/user-state-course-v1/clear-coreference-v4
python scripts/validate_user_state_course.py --data-dir data/user-state-course-v1/clear-coreference-v4
```

builder 拒绝覆盖既有目录，validator 拒绝覆盖验证报告；复现应提供新的输出目录/报告路径。最终全量二次独立解析通过：train 315,362 个依赖查询、dev 11,050、sealed 10,996；7 个冻结文件 SHA 验证一致。真实 tools/torch_train.py 的 encode_row 经 AST 提取，在每 split 的全部 52 个族/轮桶检查 assistant 内容、换行、角色掩码与 EOS 监督。

另使用真实 `tools/torch_gpt.py::Encoder` 与现有 `reference/run1-vocab.json` 对 train/dev/sealed 所有消息重编码，不导入 torch、不加载模型。261 个观察字符 OOV=0；全量 token 数与 coverage 完全相等。结果在 vocabulary-audit.json。该课程本身无需扩词，但综合课程的扩词合同仍由主任务验证。

人工开发样本：`data/user-state-course-v1/v4-preflight-reviewed.jsonl`，13×4×3=156 条 dev；审阅了 13 族长样本原文，以及更新/纠正/撤回/代词/所有物的全部轮桶。此抽查不能证明开放域自然聊天或所有程序生成文本的全部语义；主任务仍需独立交叉 review。

| 输入或产物 | SHA256 |
|---|---|
| train.jsonl | `0a3877ef7da445f0c74f2448f574d570cc4f3217798b58345e8a9d91ffb0e06a` |
| dev.jsonl | `0e91d12864629388f9a685ae91b0c5eeb4c5f1ed8ae39adcc91d50d050e857e7` |
| sealed.jsonl | `e3f0c73e83729868b6eeac82770d25da49eb72dfbf02a2f54e5172be937f167d` |
| controlled-dev.jsonl | `722031900ba582261599aff78174635a95b76461ddcdc7abafa649aa6c78bb8d` |
| train-fact-exposure.jsonl | `f89c328b3a694d265145bd598a0460096b4bb28729fae1b5aee1d60d0275a364` |
| fixed-regression-dev.jsonl | `232468d763e0cd123a9293bf58c10206fc931b736a70ae01174fa601327ccedc` |
| vocabulary-audit.json | `c35faf51ba1d389c2347ee21bc999372742eac8ee43f968c9aca68dae956cdfc` |
| validation.json | `7f1e67a933b201d75ea58c3a938132cc3067122900acd7003982ff995a61978f` |
| persona.json | `14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51` |
| build_user_state_course.py | `c196acb7abd70e87b5cf83863a5367a944220037b76c3f0bffd4e58b52ad070e` |
| validate_user_state_course.py | `640c3032bea5fa04e3814924bc345c8041c545d787a2974693c5530668b7f572` |

## 状态与边界

已解决：新增库存与有界语义的离线逐行重算；最终数据和 SHA 已冻结，供协调者选择整合。

未验收：模型用户记忆/自然多轮能力、泛化、真实自由对话、严格生成停止和六能力保持。本课程为受控合成语法，名字池和有限模板有明确边界，32M token 或测试绿不等于模型理解已成。主任务独立交叉 review 与最终配方仍待执行；全项目 Go 检查由协调者在整合后执行，本子任务未改训练/推理路径。
