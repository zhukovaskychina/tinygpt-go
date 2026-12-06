# 2026-12-04：v8前76中的38份局部改稿独立交叉审

日期：2026-12-04，Asia/Shanghai。

问题：另一作者修改前76篇中的38份，需检查其新稿实际是否解决问题，不能用编辑者自审或删标题机械批准。

范围及身份：本代理未创作、未编辑这38篇；逐篇完整读实际任务卡、原文、新文与diff。原38输入 `data/balanced-writing-v1/body-batch-v8/omp1-first76-legacy-independent-v1/local-edits.actual38.candidate.jsonl`，SHA256 `38949d6cdab5bdd9c9420d9876eff91fed146a95f52bad2e0d10c6e193db5cb8`。序33/72明确替换为同目录 `local-edit-followup.actual2.v2.candidate.jsonl` 的新版，SHA256 `6be9bc1e752eb375cd50e1af880e6ff30b2711b02e944fe07b161970ba7325a8`。始终38份，不是40份，无新增父。

根因与结果：34 accept、4 minor、0 quarantine。仍需小修：

- 序8/body0001：先写爸爸接过小笼包，再写阿姨将托盘拢回递过去，交付先后不清。
- 序21/body0046：同一午后栏杆影子渐短的观察方向不对。
- 序37/body0029：删外婆不可靠护理句后，紧跟李婶点头的“她的眼神”指代漂移，建议明确外婆。
- 序52/body0005：给会咬烂纸筒的猫散放旧毛线球并藏起来找，不宜作为懂照料姐姐的榜样行为。[Cornell猫科健康中心原始建议](https://www.vet.cornell.edu/departments-centers-and-institutes/cornell-feline-health-center/health-information/feline-health-topics/safe-toys-and-gifts)指出，应避免可被咬散吞下的线状玩具部件。这里仅建议改具体玩具选择，不声称猫已经误食或必然受伤。

处理：未自行修改上述4篇，具体逐字引句、11rubric、完整原/新/实际卡/diff、来源哈希与独立身份保留在 `data/balanced-writing-v1/body-batch-v8/omp1-first76-edits-independent-v1/reviews.actual38.jsonl`；汇总同目录 `summary.actual38.json`，哈希索引为 `artifact-sha256.json`。

区分源卡与正文：旅行本的车站改车内、画展从别人注意颜色改自发现阴影、布袋由双袋改单袋双格等，原卡所有细节并非全满足，但可形成自洽新作品。逐篇卡覆盖另写说明，不能把正文接受倒称原卡逐槽通过。后续自然query必须基于实际正文。合理省略、文学比喻、普通抒情与人物年龄没有机械判错；33新版已将棉花常换洗改枕套常换洗，不凭一户拆洗枕芯就声称所有棉芯绝不可洗；72新版的清水显字与平铺干透再卷已明确。本审不认证通用枕芯护理教程或完整高年级长篇。

验证：38实际父无重无漏；指定两新版替换正确；原输入bytes及逐行canonical SHA、实际job及body SHA绑定；38所有编辑操作可重放、字符diff可重建新文；全部逐字证据offset一致，11rubric完整。`scripts/review_writing_v8_other38.py`为归档工具。只有CPU文件一致性验证，无学生模型/GPU加载，无训练/推理源改动。本阶段未重复Go/GPU数值测试。

状态：38有限内容交叉审完成，4条仍待作者显式修并另行复核。34接受仅指本次新正文的有限独立AI内容审阅；不是专家认证、学生能力分数、query/Go单段编码/全局去重/预算或开训许可。所有产物保留 `training_ready=false`、`deployment=false`。原稿及编辑源均未覆盖。

## 阶段二：root后续4修独立复核

root新输入 `omp1-first38-root-followup4-v1/bodies.actual4.candidate.jsonl` SHA256 `1b1868d71b22537165d0247e0abead40a5a67f33e1d0803bfd388e69001c7cd3`。完整重读这4篇实际卡、原文、新文和后续操作，4份内容accept：8先稳递给爸爸；21改水面影子晃动；37明确外婆；52改大小合适、完整的猫玩具在姐姐旁摆。本代理没有编辑这些文本。21不扩成任何经纬度/季节/北京时间午后影子必不变短的全称，修后用可见水纹变化更稳。

发现单独的provenance问题：root新输入中的`complete_character_diff`和`full_unified_diff`仍是legacy上次编辑的diff，不能称当前完整diff。后续`followup_operations`和前后SHA则完整正确，可从旧候选重放到新正文。源文件冻结保留；本审receipt另附从原始raw到当前新文重算的完整字符diff并验证重建，明确旧字段是prior-only，不让内容accept掩盖字段身份问题。已通知root应新衍生版本重命名旧diff或换当前diff。

新输出 `data/balanced-writing-v1/body-batch-v8/omp1-first38-root-followup4-independent-v1/`：`reviews.actual4.jsonl`保完整新输入、11rubric、引句、后续操作验证及重算diff；`summary.json`和`artifact-sha256.json`保输入/输出SHA。4后修替换原4minor，原34A不变，父作品仍38，不是42。内容复核完成；新源diff身份字段还需root处理，query与Go等最终门仍未通过，未GPU/未训练/未改冻结源。

## 阶段三：仅diff身份的v2修复已核验

root新v2输入 `omp1-first38-root-followup4-v2/bodies.actual4.candidate.jsonl` SHA256 `8f28c4079ca7758b4c742632b20b0b1c5f47bf612d2e025830f4b2c80cc64888`。4篇正文raw及单段bytes/哈希与已全文审过的v1逐字相同，本阶段未重新冒称全文读了新作品。逐条验证旧diff迁至`prior_legacy_`字段且与旧内容一致；当前完整字符diff重建和编辑操作全链重放均得到当前正文，统一diff的实际hunk与独立重算结果逐行一致（仅展示header不作正文）。源diff身份问题已修复。

证据 `omp1-first38-root-followup4-independent-v1/diff-v2-verification/receipt.json` SHA256 `5fb2dd60ca8bcfca60ca7d1bd5ad766129e62fec443e6736671687e5d16b66ee`。内容A结论仅继承已读v1，不新增作品或开训许可。
