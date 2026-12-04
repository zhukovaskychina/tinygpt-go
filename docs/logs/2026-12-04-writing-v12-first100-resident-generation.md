# v12首100篇复用教师实际生成

日期：2026-12-04（原日志+08:00）。问题：沿既定作文课程补量，避免跨批重载教师，同时保留真实停止、题文和来源证据。生成成功不等正文合格。

输入`data/balanced-writing-v1/body-batch-v12/801-900-frozen-v1/`：jobs SHA `0f23a266a006c60bf441787ae5b0373d4a5354c3433572f0938f9c415266202b`、cards `ee46ae81dd22e6a05751551a3fe2435aa0d4014b6a8bb5673b5f80e98fa0c3de`、自然Q `3a088e2cc332cfe910b7022bd0bc31eadb37ee2f234f1d49a90ad2d535583075`。root全量核100card/job/Q精确身份、标签/640零，执行whole-job合同100通过；实际抽读前5+2梗概反思及2游戏完整prompt，不冒全部卡语义独审。卡作者已读旧1500池和受控修改近邻，不能替代成文独立性审。

grade10/13/17/20/20/20，六类35/19/17/13/11/5；15梗概感受、5直接文书、2游戏说明。T0、batch12、seed20261204、rep1.05、native nonthinking，cap500×27/1100×35/1500×38仅生成上限。没有学生训练steps/epoch/init变化。

请求0017_writing_v12_first100于04:51:36开始，04:53:58+08结束，100 EOS、25,703 tokens、142秒。启动30秒内实际首日志确认reused=True/ready elapsed=0.0s；同一实例`8d438529d44442548a2a6acf528da1f5-model1`、load_count1。GPU日志`/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-queue-v5-omp1-control/requests/0017_writing_v12_first100/worker.log`。

本地证据`out/balanced-course-training-20261203/teacher-service-v5-omp1-control/writing-v12-first100-completed-evidence-v1/`：raw SHA `b1ecfb507837ddb26a434553e3bd6e283b088c37897bfe4bb9816e0306f19c64`，meta `40437bc2883ab3a30bfaaa9a18a1ebafaf5b7fd200c63286e481ce77aae45934`，xz `3513f264897a605d831090f327dec0c1233d8d2ca410cba9ff2a9ddd8bf9f4d2`。新输入/结果/归档不覆盖历史。使用既有submit/collect/join任务helper，无新模型加载或教师并行副本。

题文绑定`801-900-paired-review-input-v1/all100.paired-review.input.jsonl` SHA `039f763fc6f9729d58049a1f045d7ec58120fc0d68a4ab5598467d8903c8e718`；前50 `4aa3aa267ebd876b3ac83102d858504fbe3db071fddf2b6c0d29fde059fc4db9`、后50 `3d667287face78335fdb84e7f6e45c1531c5cae961aef1f21b3aa86b4ca901e6`。按父ID和raw/card/Q SHA精确绑定，实际问答任务标签0。

状态：生成及机械题文配对完成，原稿内容独审未完成；root前50、comprehensive后50，必要编辑由非编辑者交叉核。所有training_ready=false/deployment=false，无学生迁移、基线、开训或部署。教师17次请求只观察到1次模型加载；没有把17生成批数当学生能力证据。旧1939另遵用户format-only原文保留，减少旧文工作，不取消本新蒸馏门。

## 前50实际题文阅读与局部编辑

root完整读801–850的50份问题/正文/卡梗概，21原题文接受、26局部编辑候选、3隔离842/846/847。原审`801-850-root-joint-independent-v1/reviews.actual50.joint.jsonl` SHA `33070fdeba4ce428ac7199d5af2a4eadd5b5450435cb7d833f2523f7c782cb64`；26编辑`801-850-root-editor26-v1/pairs.actual26.candidate.jsonl` SHA `877e888ae825ae149cda086f48443a759b7b4922789178c812ee435cc60e934a`。25局部正文+849仅问题换与当前故事一致的题名；849明确不称原卡所有细节落实，不作原来任务成功。三隔离涉及外公袖管/心口解释状态错乱、写同学却全篇我当队长、足球篮球及进球者/助攻者混乱，不大幅替造新剧情。

实际更改包括801出行主客、802同册及无据截止、803年级身份、804家长已知状态、805不凭空给改手稿许可、812电梯楼层/轮次、817拼图图面、826基于梗概比较与读者想象、833盐罐倒水、837尺码及领后位置、843泳镜视线/干燥空间/练习、844台历翻页和850结束地点；若仅文字清楚化不当硬事实错误。所有原/新/SHA、操作正反、完整diff保留；编辑不自批，交comprehensive非作者复核。

802原审及编辑reason中“漏周日下午”是root笔误，原文实际已有此时间。另冻`801-850-root-note-erratum-v1/errata.actual1.json`，原/新消息和原收据不改，26决策不改（其他有据缺陷仍在），0额外原错误计数。已向非作者明确更正，最终合并须关联勘误，不传播错误理由。

复现helper：`python out/balanced-course-training-20261203/review_edit_v12_801_850_root.py`，实际全量50正文/Q身份和25编辑正反、26输出无标签检查通过。新目录不覆盖；无生产代码变化/学生推理，新后50审与编辑交叉审仍pending。

## 当前交叉审进展

comprehensive后50原审16A/29局部/854878881893897五隔离，原审SHA `21c5c1a4017b8f4a1386619638c906a140dab3a9c98e8bbd2e1e5653fb093e9e`，29编辑SHA `1e90663d2d38fdf3efe20c856ae1d3ff82f55d62c30843b7801ff58157fda533`。root实际阅读全文当前29题文、卡与全部原before/after编辑文本，未把原/新相同段落各打印再读一次；程序精确重放全原/新文本和各offset/过程SHA/反向链。27当前pair接受、853仅Q题名待改、899仅原文未给“并未争吵”的断言删除待审，收据`851-900-comp29-root-independent-v1/reviews.actual29.joint.jsonl` SHA `72299b210846a562f56ed9d5cd8b703580f9187df29391e695f4274d2e26f7cb`。未把这些轻微源/语体澄清都说成物理失败。

root前26由comprehensive完整原/新题文复核24A/824837两措辞minor，收据`801-850-root-editor26-independent-v1/reviews.actual26.joint.jsonl` SHA `124a700f0bc3085804156670ed5484b588817c230f3dcd5bf065a56fb0a0cb68`；849新题名配现正文可用，802元理由勘误继承，不新增原错计数。

root新跟进：`small-followups3-v1/pairs.actual3.candidate.jsonl` SHA `1efb6c80493ae64118f212e42904affaafa4e6e4e56f1ca3b71116a40820c761`，824香皂少一块→少一点、837走出教室→离开当前领用处、853仅Q改《书架也想写一本书》，正文不改且准确继承root本次body接受。另`851-900-root-source-followup1-v1/pairs.actual1.candidate.jsonl` SHA `94a483e767ccbe1fc1b27260dd2873cd00e6b6c6a1abcc50163c45fb62e0b180`，899删“并没有争吵，而是”，只保给定共画全景行动。新增4交非作者（prior base由root/comp原准确批准分别继承，不自批自己body）复核，尚未通过，不先合并成最终92。

本轮新正文完整阅读与新Q继承范围分别留档，不重新将未改正文当新增作品。8原隔离持续保留，当前预计92只为待跟进的候选上限，最终未冻结；无学生开训或部署。
