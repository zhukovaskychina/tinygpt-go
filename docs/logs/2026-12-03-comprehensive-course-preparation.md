# 2026-12-03 自然问答综合课程修正与未通过项

日期：2026-12-03。

问题：用户目标是小学生综合能力和自然问答，旧执行把单位专项与有限回放当成完整课程；唐诗选本、基础算术、阅读、作文及多轮能力的实际覆盖没有得到验证。

根因：目录存在、能力标签、token总量和loss被用来代替实际入选/正确性/目标覆盖。已确认基础算术组合遗漏、实际旧回放缺《静夜思》全文、旧唐诗为随机选诗、阅读因旧词表被大量筛除；多轮与写作的语义质量仍未完全定位，不能概括成纯容量不足。

处理：保留全部历史数据/权重，新增共享自然问答合同、完整320篇唐诗课程、862基础算术事实及综合构建器。所有user轮去已知开头任务标签；metadata保留科目，运行时不做题型路由。综合课程按来源可追踪地交错混合、规范化全局去重；单位含旧conversions一并控制行/token份额。原始CMRC TRAIN为唯一阅读权威，DEV/TRIAL不入训；每道阅读保存金标位置，21处原始首答案位置重算。作文仅保守清理高置信字数尾巴、隔离明显循环；不以这些规则认证全文质量。

首构问题：data/elementary-comprehensive-v1因单位源只有task、无capability而漏选所有新增单位题，已淘汰且原冻结文件不改。out/elementary-comprehensive-20261203/composer-v1-rejection.json绑定原SHA和原因。v2修正来源适配后，后续内容审计发现7条阅读消息含Go禁止的内嵌CR/LF、9篇作文的“总字数”尾巴遗留孤立“总”；v2亦被替代并保留原文件，证据在composer-v2-superseded.json。补真实来源/换行/完整尾巴回归测试，以固定源码快照产出最终data/elementary-comprehensive-v3。不能拿淘汰版训练。

## 最终候选实际选入

|科目|行数|
|---|---:|
|自然对话|58465|
|阅读|10135；7条内嵌换行阅读被拒绝并留证|
|基础知识|189|
|写作|1939|
|唐诗全文|1280，320篇×4问法|
|非单位数学|144182，含1724行/862基础事实|
|单位|29818，旧换算5818+新单位24000|
|工具|71712|
|推理|80000|
|思维链|60000|
|合计|457720|

内容字符35734704（规范化user+assistant字符，不含persona/角色/BOS/EOS，不乘曝光），低于仓库约20M模型40M–60M量级要求；不能复制凑数。单位占行约6.51%、内容约6.09%。基础算术占总行约0.38%，均匀混合仍可能被稀释；必须另冻结分项曝光。全部唐诗和基础事实必选，入选阅读10135题保留原始QA身份，其余7题及原因见rejected-rows.jsonl。已发现的小学适配/脏前缀风险一并留证；拒绝7题不等于其余全文语义已合格。

证据：train.jsonl SHA256为2a7fad82501ee76dd7aee4a07c01e63b450672987b2a3d8cd5549695c589873e；manifest.json SHA256为cd1e03f62c979c1b558f2e3f083c5e18ec1db7e44ced3511df31b5b9f1429082。manifest/roster/provenance/conflicts/rejected-rows记录选入、过滤与来源SHA。实际从out/elementary-comprehensive-20261203/reference/final-v3/build_elementary_comprehensive.py快照以python -u执行、--out data/elementary-comprehensive-v3；固定日志comprehensive-build-v3-final.log，命令/exit_code0/完成时间见build-v3-final.run.json，约107.8秒、finished_at为本地17:33:45；并非模型训练。实际builder SHA为7e814702433ee386d39b7393de8beebbedc5d31db4123ad703316a081875b5b2。

旧词表4159字符ID保持，追加2126字符；最长完整编码1153、要求context2048，最长assistant960。按internal/model/gpt.go参数公式，若保持D384/L9/H12而迁移新词表/上下文，参数将由19528704变为21554688（仅静态测算，约21.55M）；并未初始化或训练，不能静默声称仍是精确19.5M。兼容报告out/elementary-comprehensive-20261203/compatibility-v3.json；原compatibility.json只对应已被替代的v2。必须验证embedding/head与旧position权重保留、新权重初始化；网页max_completion_tokens128不足长诗，旧固定60%单位训练器不适用新课程。

## 验证边界与未通过项

- 新增基础事实、唐诗、来源审计、自然输入、评测策略、综合构建器及多轮审计的43项相关Python测试通过（分模块3+5+6+4+11+10+4）。Go build ./...、go vet ./...、go test ./...通过（现有Go测试可使用缓存）；未改生产模型数学。
- v3最终逐行/来源/散列/字符/无CRLF/无开头任务标签/mandatory完整保留检查通过，报告out/elementary-comprehensive-20261203/final-v3-integrity-audit.json；另一代理独立复核composer-independent-review-v3.json亦PASS。此PASS仅数据结构、来源与覆盖。原v2完整性检查遗漏Go换行约束，不能继续引用为正式可用候选。
- 完整来源/逐篇/金标检查属于数据完整性证据，不等于模型能力通过。数学分项与同事实新问法合同见docs/elementary-math-contract-v1.md；相关两份独立日志分别记录基础数学和唐诗。
- 开放聊天/作文同上下文不同回答可能都合理；当前多目标和保守首问评测重叠隔离会降低覆盖。不得把所有隔离视为矛盾或错标；需语义审查恢复有效参考，外置selection-limits绑定最终SHA说明。
- 基础知识仅189条；缺可核验的完整年级/知识点地图。阅读是通用抽取QA，不等于小学课文教材；作文年级/审题/错别字/内容质量与停止仍待审，诗文版本异文也待校对。
- 用户补充的多轮实际入选、历史依赖、纠正/更新/指代与滚动场景验收独立归档：最终126872条多轮（2轮105015、3轮971、4–8轮20886），全量与v2完整消息及次数一致。multiturn-audit.delta-v3.json的12项增量检查通过：恰好7条单轮阅读删除及9条单轮作文末尾修正，其余不变。旧回放79062条多轮实际全部看过一次，不能说没训多轮；但窄机械检查未找到用户姓名/宠物查询及更新链，未识别语义仍UNVERIFIED，不能以数学/工具历史数量当用户状态记忆合格。侧聊失败只按转交证据记录，不外推全部多轮为零。

状态：统一自然输入、数据覆盖补充和来源修正已落实；综合课程候选已冻结，training_ready=false、deployment=false。全套小学课程质量与能力未解决，本阶段没有训练、没有新checkpoint、没有部署；steps/batch/epoch不适用。下一次须先补课程与语义质量缺口、冻结实际曝光/评测门和迁移方案，不能把本候选直接当开训通过。
