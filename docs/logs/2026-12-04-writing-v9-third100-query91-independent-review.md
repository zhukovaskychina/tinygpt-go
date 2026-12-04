# 2026-12-04 v9 第三批自然 91 题文独审

问题：root 从第三批当前 91 份已审正文写自然问题，先前只读标题与文书全文，故必须非问题作者逐篇读实际问题和完整正文，而非据旧 body A 或关键词批准新 pair。comprehensive 是其中 19 正文的编辑，本轮不能自批其内容。

输入 `data/balanced-writing-v1/body-batch-v9/third100-natural-query91-candidate-v1/pairs.actual91.candidate.jsonl` SHA256 `b16fe016f90963eb9ca0668de3c8696e3251227535dc8bc48cf35779b142b51e`；正文身份账本 SHA256 `2342ac7abbe7a110c27ecd463001fc77926af9bc6f4c4640014af71d09040bd2`。

处理：按 30+30+31 批逐篇完整读实际问题与原始正文，保 grade/genre/scope/父身份、原始与去换行衍生正文 SHA、query SHA 与完整 messages。逐 91 核实际正文批准文件、行、规范 row SHA 与被批准文本；自身 19 编辑只引用 root 非编辑者收据 `5a8de5243610ae84b2911ed1c8b7b0212516dc7f91ed74bbb209f044b02d743c`，新正文裁决均 null，不自批。

结果：89 accepted / 2 minor / 0 reject，均为问题的题名支持范围：

- 247 问题《穿着旧围裙的保育阿姨》；正文逐篇读后只见戴手套、整理材料、寻纸船与轻声提醒，没有旧围裙描述。建议问题改为细心收拾材料的保育阿姨。这是题名细节未由实际全文支持，不声称阿姨事实上没有穿围裙。
- 259 问题《允许第二个谜底的舅舅》；正文先否盘子、解释原想钟面、承认线索少后添数字指针，未明确接纳两个正确答案。建议问题改为肯听理由、补清谜面的舅舅。不把整个故事说成算术或科学错误。

5 应用文均实际读字段。204 新问题明确“一人核对桌面无遗漏后签字确认”，因此可配当前正文的签字步骤；这是新问题补给的虚构安排，不宣称旧卡原本已给或旧生成全遵循。203/205 保老师先确认的条件，计划未被当已获许可。年级为阅读目标，不等于人物年龄；幻想、比喻、常规省略不按封闭规则题审。未编辑任何题文。

证据目录 `data/balanced-writing-v1/body-batch-v9/third100-natural-query91-independent-v1`：

- `reviews.actual91.jsonl` SHA256 `132b7e86665502355625fe5220b5decfb47e4a6477ad2f9754834e9da2e5a35e`。
- `summary.actual91.json` SHA256 `dbf6fe98a7d72a4e7ef311a8d6bdec9c225753d5bce5ef1cab0d9a64596212ef`；index SHA256 `1a7985b7db718f77f410db7db7d5c5f0e04e72f89d952a789660cd4b0405a7b2`。
- `prior-body-approval-bindings.json` 保 91 条精确内容批准引用，逐条新正文语义判定 null。收据保全部 actual pair、六项配对 rubric 和逐字证据 offset。

复现：`python scripts/review_writing_v9_third100_query91.py` 只首次准备，三份 notes 脚本按实际读批写收据，`python scripts/review_writing_v9_third100_query91.py --finalize` 严格全覆盖。91 父唯一、原/衍生正文和 query/messages SHA、实际六标签零、quote offset、rubric 与所有旧内容收据 SHA 均验证；四脚本 py_compile 通过。第一次写第二批时一条证据把“这场”误录为“一场”，严格逐字检查拒绝并在文件创建前停下，已核原文更正为“这场”，未伪造引文或覆盖冻结输出。

状态：本 91 配对审完成，两问题修后待非作者复审。0 新父、无 GPU/模型或训练部署；`training_ready=false`、`deployment=false`。不是专家认证或学生成绩，既有正文批准未代替新配对审，也未新增最终编码、停止、全局近重复、split/预算或独立作品认证。按 root 重排，第四批自然 93 仍排队未读，下一项改为 v10 501–550 联合原审。
