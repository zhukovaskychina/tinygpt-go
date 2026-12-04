# 科学知识首100中两条改答的独立复核

日期：2026-12-04。

问题：源答和教师答一致不代表科学知识正确，改答本身也不能由改答作者自批。root实际读两条原题、选项、源答、新答及引用证据，另核当前源文件与准确行/规范SHA不变。

65 csq-10965：NASA明确存在不需氧的厌氧生命，但原句“地球上的氧气是生命存在的基本条件之一”未明确所有个体生命或全称必要条件，也可解释为地球整体适居概述。证据不能唯一解决题干隐含范围，因此原答、新错误答均不选，范围歧义隔离，不修改题干救题。[NASA原FAQ厌氧生命段](https://astrobiology.nasa.gov/ask-an-astrobiologist/?linkId=185509293)由root实际find检索阅读。

67 csq-10579：“沙洲的形成与河水的搬运作用无关”可据USGS原研究直接反证：主河道搬运的悬浮沙在低流速回流区沉降成沙洲。仅改回答“正确。”→“错误。”接受，原题及选项不变。[USGS沙洲原研究摘要](https://www.usgs.gov/publications/sandbar-deposition-caused-high-flow-experiments-colorado-river-downstream-glen-canyon)首次open不可访问，随后官方检索结果实际给出该过程，不把失败open当已读。

源`data/knowledge-course-v4/train.jsonl` SHA `9abf62bc886fde1d2e664d66007e5d22517304f92b1583f30ca5a6a2c9f25e32`。新`root-nonauthor-answer-review-v1/reviews.actual2.jsonl` SHA `ba79c2e2d51c0efb15a46f3310957ca2f3b5b6b02f7c74fc0bcc35885697c330`；接受的单条改答`answer-correction.actual1.content-reviewed.jsonl` SHA `d5d3c8e774dbd73febe29190704dfddeb2cfb7c094d6bdc7281d562bdbe9e9ca`，均在`data/legacy-reviewed-course-v1/knowledge-independent-content-batch001-v1/root-nonauthor-answer-review-v1/`。原作者100审与两候选保留，不覆盖；当前首100应为78原答候选+1获独立批准改答+21hold，不能扩大为5445题全通过。

处理helper `review_knowledge_answer_corrections2_root.py`已执行通过。状态：两条候选处置已解决；其余首100原答未由root重复逐条全文审，只是原内容审核身份保留，最终编码/拆分/曝光仍pending。非人类/专家/盲测，不代表学生知识能力。无训练或生产代码变更，deployment=false，学生steps/epoch不适用。
