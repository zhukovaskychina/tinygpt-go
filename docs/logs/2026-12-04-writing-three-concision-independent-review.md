# 三篇旧正文删重复版本独立全文复核

日期：2026-12-04。状态：3篇新正文与对应6query内容适配审核通过；不是全课程ready、正式训练、专家认证或模型成绩。root为编辑，本代理完整读原文/新文/逐字符diff后复核，未编辑候选。无GPU/HTTP/旧373留出阅读。

输入 `data/balanced-writing-v1/body-batch-v5/legacy3-root-concision-v2/bodies.actual3.candidate.jsonl` SHA256 `911f794c752a636a399f8ba5ce0663f2e2f5654df38ea6064479fadb9a57f473`。实际6query来自 **`data/balanced-writing-v1/body-batch-v5/legacy-minor18-editor-v1/query-variants.actual34.candidate.jsonl`**，SHA256 `5ab1693f4d34af2da6fd1382ef9722a7a4408e71b925bab0b56a7c5cddbce6b8`；最初给定相对路径省了body-batch-v5，已依据实际目录定位，没有使用替代数据。

逐条结论：

- `body-v5-5-019`，grade3，276→206字：仍保同学称呼、周三午间12点/教室、家中普通旧物/画图分享、自愿及提前告知、一次期待、展示组与日期；删除重复期待/准备叮嘱后邀请目的完整。两query仍满足。
- `body-v5-5-025`，grade3，255→127字：仍保同学称呼、爱护展品目的、读说明、按允许触摸、松动报告且不擅修、一次维护环境号召及落款日期；不是因短就判成碎片。原`construction-isolated`保持，审核不把它自动转train。两query仍满足。
- `body-v5-0-051`，grade6，388→228字：任务到社区活动室、分工搬查椅子、发现松腿报告管理人而非自己修、收拾结束及满足感形成完整简短叙事；删除两轮成长总结未删因果或实际行动。原grade6不降级，也不认证为高年级长文。两query仍满足。

结果3 accepted、0 minor、0 reject；6query对新正文的fit均accepted。旧3条minor裁决、原正文和34query冻结文件全部保留。6query原row仍绑定旧body SHA；新收据同时保`original_query_bound_body_sha256`与`reviewed_new_body_sha256`，后续须新建派生配对artifact，不能静默声称旧冻结query row已换新正文。3新版本不新增父作品。

新输出 `data/balanced-writing-v1/body-batch-v5/legacy3-root-concision-independent-v1/`：`reviews.actual3.jsonl`完整保候选原新全文/diff、父ID/原grade/scope/split、6个querySHA和逐字证据，`summary.json`记录结束时间。实际核源文件SHA、源原body、前后bodySHA/长度、每个diff片段位置并逆序应用重建新文、6querySHA均通过。全课程split/曝光/内容预算/最终codec与冻结门仍由root另审；`formal_training_ready=false`、`deployment=false`。
