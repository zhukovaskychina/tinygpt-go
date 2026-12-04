# 新100篇题文校对与本地旧稿、多轮修订整合

日期：2026-12-04（原始生成/复核日志时区+08:00）。

问题：作文生成并不等于题文合格，旧稿忠实校对不等于课程内容通过；多轮编辑目标也不能冒充教师实际rolling成功。本次继续既有6000独立作品、3000高年级完整作品目标，没有改变课程范围或批准提前训练。

## 新作文701–800

教师请求0016实际证据见同日`2026-12-04-writing-v11-second100-resident-generation.md`。本轮模型仅教师，非20M学生。100 EOS、25,532 token，同一常驻实例/load_count=1；根因仍包含未给文书字段擅加、故事状态/指代及梗概反思中的无据细节，不能用停止或规模掩盖。

root实际完整读701–750的50份最终自然问题、正文、卡梗概：30原题文接受，20局部编辑，无隔离。原审`data/balanced-writing-v1/body-batch-v11/701-750-root-joint-independent-v1/reviews.actual50.joint.jsonl` SHA256 `8b3d00687cfdcc14ddb705dbe3b4e688bc9be6dcf1b3b078415172c26014fa02`。20显式编辑候选`701-750-root-editor20-v1/pairs.actual20.candidate.jsonl` SHA256 `be63326f373f4fefa6419844b48d910f696e574643161491280b18916e18f145`。问题未改；原/新正文、逐操作、完整diff和源身份保留，正反重放通过。交comprehensive非作者独审，不自批。后50原审改由comprehensive承担，root不冒称已读。

局部处理含703/705去未给班号年份，712猜指角色揭晓，721落地后捡起，727梗概事实与读者想象分清，734双方人物外号，738不编叶缘未知解释，741礼物作者，742回抛动作，744叙述视角，748铃声及座位。不把所有清楚化或语体编辑算作原稿硬事实错误。普通幻想、合理省略、不同结尾及作者观点不增新物理/伦理门。

复现：`python out/balanced-course-training-20261203/review_edit_v11_701_750_root.py`。新建冻结目录拒绝重跑覆盖，原输入不改。实际运行完成50源SHA/正文/Q SHA、20正反编辑重放和输出标记检查；无生产训练/推理代码改动，未重复不相关Go检查。

## 多轮16精确版本合并

comprehensive完整独审root编辑10段/54个回复、26处改动接受：`root-editorial-failed10-independent-v1/scene-reviews.actual10.edited.jsonl` SHA `8248a4ae2e204a1dfefd025f94f37e42cdcecdbc8a5c5b514194334925bfe4b7`。原始6段/26轮与此编辑10段合到`data/stepwise-dialogue-course-v1/natural-everyday16-v1/current16-content-reviewed-candidate-v1/dialogues.actual16.content-reviewed.candidate.jsonl` SHA `b4971598a36bca2461b5d8eeb95bc0de0d0d21696fd3af3ac030c064f5a5e452`。16世界、80回复、5996消息内容字符，0新增世界。全部user保持原样，精确收据整行/规范SHA/源身份一致，实际六任务标记及640实体池命中均0。

复现：`python out/balanced-course-training-20261203/merge_natural_everyday16_reviewed.py`。合并不做教师推理；编辑后历史未被教师使用。原始真实rolling有效v2仍内容68/80、strict66/80、strict全段6/16，原80 EOS仅属原始生成。合并候选不是16/16教师成功，不是学生评测；Go编码/停止、历史消融、拆分/曝光未通过。

## 旧稿本地复核

comprehensive指定40篇原/新及编辑链复核全部完成：21文本接受、171片段范围接受，缺图14（9/165/166/170/172/173/174/177/178/184/186/188/192/193），6衔接待核、168标点minor、196《乌塔》年龄/来源待核、200词义张力hold。40忠实校对接受不等40课程合格。总summary SHA `4d82680d1b340bb406f57c6ace08ef53126a8d6333e2d64dba9a1f4f1596be87`，见`2026-12-04-legacy40-local-independent-review.md`。

另legacy完成1939未读部分第一批原序20的原稿全文校对，11候选/9隔离；严格原源阅读累计236/1939，不等236合格。root实际完整读11候选原/新正文并独审：忠实校对11接受，当前8接受、0009标点/语法minor、0010/0017源语义清楚性待核。独审`legacy-remaining-batch001-local-editor-v1/root-independent11-local-v1/reviews.actual11.local-only.jsonl` SHA `6333104cf240843e7cc970e519f15d78dc76255fbd00a557dbd374cd3c5cbd55`。源候选SHA `f7be27ea906d116283caf03f6ae70b0a0ed35faa7d244435fd626ad56e755eb1`。逐操作body SHA/位置正反重放、来源index规范行SHA、全部11完整diff另实际核验。任务helper曾使用一个不能证明diff一致的宽松断言，已收紧为精确相等并单独实际核11通过；冻结收据未改，不把原宽松判断当证据。0009和168交原编辑仅局部修订，非全体重审。

全部旧原/新仅本地，不上传教师/GPU；没有新作品父身份，没有年龄升级或剧情改成统一美德故事。来源、隐私、题文、近重复、拆分/编码等门分别保留。

## 状态

部分解决：准确版本与已读收据已冻结，剩余正文交叉审和旧1939继续进行；6000/3000、普通对话/全文阅读/广泛基础知识、全局独立性/预算/曝光仍未全过。作文20/对话12/用户状态10/阅读12/知识12/诗6/数学12/推理8/工具4/cot4为每更新题级目标系数，未改成数学专项。没有20M迁移、学生开训、基线推理或部署，全部候选`training_ready=false`、`deployment=false`。学生训练行数/batch/steps/epoch/init/fast-kernel不适用，因为未开学生训练。教师常驻批队列继续复用；学生开训前必须批边界停止并核PID/显存释放。

## 后续状态覆盖：用户停止旧文编辑，新100题文91候选完成

上段旧1939继续逐篇编辑的安排已被用户新要求覆盖，已停止，原1939按format-only保留，详见`2026-12-04-legacy1939-user-format-only-retention.md`。本新蒸馏继续质量检查。

comprehensive后50原审16A/25局部/9隔离，原审SHA `f52006b3091265948457dbdb36343500091363fa2be719b1decce5e76377f250`、25编辑SHA `8681f7b7bafdcd9f9bdcae00f0341f4b5f316e9ba96fe04fc86ba96fe3888a10`。root实际完整读25原/新题文及卡、全部编辑链，22A/760796799需梗概与想象补清，收据SHA `f6c3b5e80ef00ddfe0f09848d3d98aa51607f3b3e4176878177d8547320ddd55`。root最新3跟进v2 SHA `d176980662ac9fce2b0a2c9b9a46d4025602f1e652fcc7f86a92d1cae8fab348`，760同时明确生活中另一位同学施助，未混故事角色；796补想物品/迷路，799未给汗水标想象、去平时一马当先的无据断言。

root前20编辑由comprehensive完整非作者复核18A/736742措辞minor，收据SHA `1d4bb1efcb9d2d5352a1864fa4a4f533daa7b8c2e4dd705dc708031f1f1675cf`。root2跟进SHA `d665790ccce84ce098f4147b9e0520bd4bdfe0d9fbae6676fae25fa286bf2bf7`：桌上排队→桌旁，明天和它们玩→和小明玩飞盘。非作者最新2+3独审全5A，`root-followup5-independent-v1/reviews.actual5.joint.jsonl` SHA `fd4c05da9d74e7335a62bcfe9a648e2b81d06452d7f3c1a019f799b80eeb9b0e`；编辑过prior25的复核者只独审root新增3，原base继承root准确全文独审，不自批自己的原25。

最终精确版本`data/balanced-writing-v1/body-batch-v11/701-800-content-and-query-reviewed91-v1/pairs.actual91.content-and-query-reviewed.jsonl` SHA **`afd6c469b99b90d981c5185f47bfd7583de673a148a8279941d400796307ccf9`**。30+16原正文接受、18+22局部接受、5跟进接受=91；46教师原正文+45编辑体，0问题变化、91父。年级G1–6=10/14/15/19/17/16，原始正文35,172字符；六标签/640命中0。9隔离756/758/776/778/782/783/784/792/795，完整理由保原审。原稿/收据/编辑整体精确相等、SHA及metadata身份在合并时再核；不是91全局认证独立作品或学生通过，split/codec/停止/曝光仍pending。

合并复现`python out/balanced-course-training-20261203/merge_v11_second100_reviewed91.py`，实际完成、拒绝覆盖。无生产训练/推理代码改动，无额外模型调用或旧文重审。v11两批共188当前题文候选（97+91），不能用200生成数替代188，更不能把188当最终train合格数。
