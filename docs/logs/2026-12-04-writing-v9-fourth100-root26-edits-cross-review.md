# 2026-12-04 第四批后 50 中 26 改稿及 2 后续稿交叉审阅

日期：2026-12-04，Asia/Shanghai。

问题：root 原审后 50 的 18 接受、26 待改、6 隔离中，仅对其明确编辑的 26 份做非作者独立全文审阅。原稿、改稿、实际卡/job、操作与 SHA 全部保留；不把教师 EOS 或机械可读视为内容通过。

根因：26 改稿大部分已修正角色、物品状态或源合同称呼。独立逐篇阅读后仍有两处局部问题：392 妈妈称“水退去”，紧接“确实”段却写“缓慢地向岸边爬行”；398 笑与同意已经区分，但实际 job 禁止额外起姓名，正文仍用未给定张/李称呼。前者是当前阶段方向不清，后者是称呼合同，不把两篇都归为科学硬错。

处理与证据，阶段一：

- 输入 `data/balanced-writing-v1/body-batch-v9/351-400-root-editor-v1/edits.actual26.candidate.jsonl`，SHA256 `1a84756c63d9b873e152fe4a1f87788b73df035c221d9ca6b2723f91001cbb5c`。
- 原后 50 输入 SHA256 `5c148455c813c1353fd5ebb8e580845a593ce6987a3563ccd12d39a4b4189c14`；26 对全部原文 13,514 字符、改文 13,219 字符逐篇读完。结论 24 accept / 2 minor（392、398），未读/未另判 root 的原 18 接受与 6 隔离。
- 收据 `351-400-root-editor26-independent-v1/reviews.actual26.jsonl`，SHA256 `c670e94e15753762074230fc8e5fcf78b41a63541537c04fdebfcd7f0877e896`；汇总 SHA256 `b39af357e502e8b402179e0cc6411103a888ce47a6c4d97c3ba744faac615ad6`；artifact-index SHA256 `1a01d086e17af364d7caa36a6182454345adc4787c3b10735d0b92e7805f9e22`。
- 每行保留 11 rubric、逐字证据与 offset、完整原文/新文/卡/job、root 操作链和审阅者重算字符 diff。374 明确为 `source-based synthetic scene reconstruction`，不是原教师轻微标点修改。377、380、382、387、397 的源卡适配或未详述细节单列，不用内容接受认证原卡所有槽位。
- 文学拟人、比喻、常规交接/脱鞋等省略不被机械判错；未添加未经证实的食品、医疗或交通型号门。

阶段二：root 另写新版 392/398，本审阅者不参与编辑，再完整读原文、前版、新文与卡。

- 新输入 `351-400-root-followup2-v2/edits.actual2.candidate.jsonl`，SHA256 `5fe67c3e070cdd349584a7cd27ad69ece346f50c8df46433143bb7944e6f86af`。
- 392 改“随着退水慢慢向海面退去”，与当前退水阶段及后续新一波区分；398 改老大爷/大爷/阿姨，保点头后点色、天黑前还原。两篇最新版均 accept。
- 独立收据 `351-400-root-followup2-independent-v1/reviews.actual2.jsonl`，SHA256 `8b0e893657801a99c123de615f07a53be157eef41c250ea2ce64fbec55e6c7b7`；汇总 SHA256 `e37aaddba0c96db4fe30b3a38ac390c20d06e232c3cc17314334b1751b3c810f`；index SHA256 `5a7a23bccb13e48de7e0fc1c91811412b2e4c72862a7032d40af7d35cfff644f`。
- 新输入 `operations` 是保留的前版操作，不能单独重放到最新版。实际验证 `prior_operations + operations_from_prior` 全链，原→当前 unified diff 逐字相同；收据明确这一区别，不冒称旧字段生成当前文本。

复核命令：`python scripts/review_writing_v9_root26.py`（仅初次准备）、`python scripts/review_writing_v9_root26_notes.py`、`python scripts/finalize_writing_v9_root26_review.py`、`python scripts/review_writing_v9_root_followup2.py`。以上冻结输出拒绝覆盖。另用 `python -m py_compile` 验证四份脚本可解析。26 与 2 的输入 SHA、原始 raw/job SHA、操作 count/前后 SHA、完整 diff 重建、rubric 完整性、quote offset、实际六 TASK_LABELS 均通过；仅 CPU 证据检查，未改训练/推理代码，未运行 GPU、模型或学生能力测试。

状态：本范围内容审阅完成。保留第一阶段 24A/2minor，不覆盖成原版 26A；两最新版只替同两父，不新增到 28，也不增加作品数。本审是 AI 代理全文审，不是专家认证或学生成绩。`training_ready=false`、`deployment=false`；自然 query、最终 Go 编码、全局去重、独立作品账本及预算等门未由本记录放行。
