# 既有v8正文补自然问题：只审新增约束，继承精确全文批准

日期：2026-12-04。

问题：当前写作统一账本有183个已有内容审稿的v8正文，但没有已审自然学生问题。不能把旧生成prompt直接当用户输入，也不该因为补Q把183篇未改正文全部当新作品、重新全文校订或冒新的完整性认证。

处理：legacy针对当前精确版本（非旧stopped原稿或失败版）阅读raw_body/card/grade/scope，给每父仅1自然Q，不改正文。题文实际偏离原卡时问题收窄到已发生行为，涉及旧虚构诗/故事的记叙或写景不伪成未提供全文的读后感。原版、历史flattened、仅去换行的候选三种SHA分别保留，未在Q环节决定Go adapter。

前92冻结`data/balanced-writing-v1/body-batch-v8/natural-query183-current-candidate-v1/first92-frozen-v1/questions.actual.candidate.jsonl` SHA `af86a0691763e6ee542d6474a808277e11fdbf2431313f988b478a76c48c68f8`。root实际逐项阅读全部92新增自然问题、scope/genre、source brief、完整字面支持及题名差异，92接受，0改Q。0006查不确定词而非强称忘记，0083误借小诗而非小故事，0085电量不多而非耗尽，0092朋友自己取画，0099下次仅提议等，均按当前已有正文。0012确认人数可通过询问带队老师，不强求司机独自逐个点名；0053月、0002帆布另对实际正文词项核存在。

**阅读范围如实披露**：本次未把92正文又单独全文通读一次。未改正文逐字/原hash、精确artifact字段、原全文批准及元数据继承链都机械核验；root可能为某prior正文编辑，其正文批准继承原非编辑者的准确收据，不能自批正文。新增Q作者是legacy，root非其新Q作者。字面引用offset全量与当前正文相符。root只对新增问题的要求与现有支持/已审scope作新判断，不把原卡所有细节落实或高年级长作文认证一并升级。

新Q审查收据`first92-root-new-query-review-v1/reviews.actual92.new-query.jsonl` SHA **`f8499debe16f622c8b505adc4654b5f016d9ef7091622f3c64b91b8d92733c06`**。明确92个新Q语义判断、0新正文全文审、92精确既有正文批准继承、0新父。复现helper`python out/balanced-course-training-20261203/review_v8_new_questions_first92_root.py`已实际完整执行；新目录拒绝覆盖，所有引用文件/规范行/文本字段/body/Q/quote/原批准SHA相等。不是只因SHA存在就认新增Q语义正确，新增字段由root实际逐项读过。

后91来源`last91-frozen-v1/questions.actual.candidate.jsonl` SHA `541e12ec2b9922b48af5b2a1a9b80783ba55f94a8b2d6eea57e1ad1a171089e3`由作者完成，root新增Q审尚未完成，不借前92通过推断后91。来源old-current183索引 SHA `2c01f97709cce72550d3630382357e4a8529fbdf29c3775815a57d43eb52c8d3`保持不变。

状态：前92自然问题完成本范围审查，后91待审；最终完整183新版本合并/适配/编码/停止/全局来源分组与曝光未完成。所有training_ready=false/deployment=false，无20M训练/新权重/部署，不宣称新增作品。旧1939继续只format-only保留，未因本任务重启旧文校订。没有生产代码改动，未重复无关Go测试；学生steps/epoch/init等不适用。

## 后91新增提问完成与183合并阶段

后91的新增问题、scope、情境brief、字面支持和题名差异已由root全部实际阅读，91接受。沿用前92相同的精确正文及非编辑者全文批准继承，0次重复正文全文审、0改正文、0新父。收据`last91-root-new-query-review-v1/reviews.actual91.new-query.jsonl` SHA `6d3f22a90a00bc77f172125cb5d69851d87d8b68bfdd141fc36f9a5274db14ae`。0111给虚构影片梗概；0119同桌提醒新叶；0131共同编一篇；0153未录音；0199虚构照片创作，都不假托不存在的外部输入或未发生动作。

完整183题文合并于`newline-only-pairs183-reviewed-v1/pairs.actual183.content-and-query-reviewed.jsonl`，SHA `841bc6797f69f122e70f120fe2d9dcd7ee355e95a839430689df8db639f79597`。G4/5/6=65/60/58；原文87731字符、实际消息93705字符。显式选择仅删除换行的单段适配，原raw全文及SHA保留；六标记、消息内CRLF、替换符、封存640实体命中和精确重复均0。

首次manifest误把114个historical flattening不可用的null也算作差异，报告117。逐行核计实际为66相等、3不等、114不适用；另冻`historical-flat-count-erratum-v1.json`纠正统计身份，冻结rows和原manifest均不覆盖，消息/正文/源版本不变。helper保留该历史错误说明，不冒称117实际变文。最终学生编码、停止、全局来源分组、配额曝光仍未通过；本阶段自然问题及显式适配完成，training_ready=false。
