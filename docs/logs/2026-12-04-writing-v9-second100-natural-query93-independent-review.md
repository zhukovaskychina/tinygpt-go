# 2026-12-04 第二批 100 当前 93 自然问题配对独审

问题：root 从已审正文标题起草 93 个自然问题，只读过全体标题和 5 应用文，故不能以旧正文 A 或标题关键词替代问题与实际全文的配对审查。

输入：`data/balanced-writing-v1/body-batch-v9/second100-natural-query93-candidate-v1/pairs.actual93.candidate.jsonl` SHA256 `a4d9691497e9b2c91fb6e1e0c6d1e85e0c17e0f8497215a2bb878ce25cf232c6`；父正文账本 SHA256 `463114c179c9f96080aac9004275041323a922f852be132984ae47f077ff0750`。

实际处理：comprehensive_trainer 为非 query 作者，逐篇全文读完 93 个问题及 35,698 原始正文字符、4,658 问题字符，按 30+30+33 留逐条收据。保原年级、文种、scope、父与原/衍生 whitespace 正文及 SHA，不编辑正文或问题。共有 5 应用文，101–105；不是 6。

根因与结论：89 accepted / 4 minor / 0 reject。

- 103：问题是提议野餐及分工，正文“我们约定好各自的任务”。建议新问题明确虚构家人已经商量好分工、活动时间仍为提议；区分意向与已约定，不把全部虚构细节当事实冲突。
- 119：问题题名“把气球放回地上”，正文开头气球落地、中间拍玩、最终收纸箱，没有实际写放回地上。建议改问题为与姐姐在屋里轻拍并收好气球；不臆定纸箱位置。
- 122：题名“慢慢撕开的包装”，实际用剪刀沿花边剪下，随后打开书。建议问题缩为小心拆开包装或保留包装上的小花。
- 168：问题指定“家门口”，实际客厅对墙排练、玩偶门框旁观看、弟弟回沙发。建议问题改客厅的临时观众或取消固定题名，不把室内门框擅自当住宅入口外。

文学比喻、允许虚构背景与姓名、常规动作省略按开放作品审；不以高年级阅读目标等于主人公年龄、不规定唯一情节。幻想魔法不当现实科普；旧正文接受仍不认证全部源卡细节、现实知识或未知专业机制。本次是问题配对接受，不把正文有旧 A 隐式抬成再次独立正文认证。

证据输出：`second100-natural-query93-independent-v1/reviews.actual93.jsonl` SHA256 `a2fcb4611a97a384e9ec34d92478dd0dd70ace5224214bf7c04d40e21dc23515`；summary SHA256 `7a1079fd34a02de4b1f7aa89e49a66a8ad85839bc7e2af15fb2fb773ad00bb65`；artifact-index SHA256 `7d9d154afdba979784adc6a81ae674cfe9fef1ec0dc60c7ed8a4cd11f8554351`。每行包含完整实际 pair、精确父及 query/body SHA、六项配对 rubric 和逐字 quote offset。

验证：`python scripts/review_writing_v9_second100_query93.py` 仅首次准备，三份 `_notes` 脚本写实际审阅批，`python scripts/review_writing_v9_second100_query93.py --finalize` 冻结。93 行与父账本逐字段一致、question/body/去换行衍生体 SHA、实际 user/assistant 内容与六标签零、逐句证据 offset、唯一父/行/全覆盖均核验。四份脚本 `python -m py_compile` 通过；不改 Go/训练/推理代码，无 GPU/模型操作。

状态：93 实际配对审完成，四个问题修改后另待非作者独审。未改冻结源，0 新父，`training_ready=false`、`deployment=false`。这是 AI 代理内容审，不是专家或学生成绩，最终 Go 编码、停止、分组 split、全局近重复与预算等门未通过。

## 阶段二：root 四问题新版完整配对复审

root 另写 `second100-natural-query-followup4-v2/pairs.actual4.candidate.jsonl`，SHA256 `dbf00f19c31b606385b4f3ff296962bddbe14749d4685242859bd67068846bce`。comprehensive 并非新 query 作者，重新完整读四篇新题与原正文：103 明确家人已约定分工但活动仍为提议，119 改轻拍气球的游戏，122 改拆开礼物包装的时候，168 改客厅里的临时小观众。四篇新配对均 accepted，不编辑任何题文。

严格核四父/年级/genre/scope/卡/正文版本及原始、衍生正文逐字同旧源；old question/旧 SHA 与 prior candidate SHA 完整绑定；新题 SHA、实际 messages、六标签与 quote offset 均通过。当前标题按新 query 局部版本更新，不冒称原 source 标题从来不同。只替四个问题版本，不把 93 变成 97 或添加新作品。

输出 `second100-natural-query-followup4-independent-v1/reviews.actual4.jsonl` SHA256 `e1ff4d2f68e82bcf3089ba8e6d4903887d52fd26e26f62baee95b2a8fea44e0c`；summary `0cfe15dccf7c9bae46f1a12356725d38d6d5d2e9081cd51145279788711448bd`；index `a1c7adc72e1f2e4bc8f7f3d4fdb818799cdcda81fe5ecf9e37cbaabf4b973a35`。执行 `python scripts/review_writing_v9_second100_query_followup4.py` 成功、py_compile 通过，无 GPU/模型操作。旧 89A/4minor 保留，新四 A 另存；后续由 root 严格绑定 89 旧和四新收据，所有正式可训门仍 false。
