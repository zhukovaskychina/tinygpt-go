# 2026-12-04 基础科学100题独立内容筛选

日期：2026-12-04，Asia/Shanghai。范围仅为 `data/knowledge-course-v4/train.jsonl` 的5445题；未读改 opened-dev/test，未重开旧1939作文，未调用教师/GPU、未训练学生或部署。

## 问题与根因

旧知识池的源答案与明确结论一致只证明索引/选项绑定，不证明科学内容正确；旧47题已打开校准也不足以给5445题自动金标。本次检查实际题干、全部选项、源回答和判定条件，区分明确基础事实、条件不足、歧义、题文破损与源答错误。审稿者为AI，独立于CSQ题目作者，但看到了源答案，既非盲审，也非人类或专家认证。

根因有实际例证：第67题把搬运与沉积误作互斥过程，源答将“沙洲的形成与河水的搬运作用无关”判为正确；第52题把爱迪生1879年的电灯说成世界第一盏，虽然能猜出预期人名，题面历史前提仍错。另一些题目没有给分类流程、器材、作物、观测条件或竞标评分规则，不能靠源答补回隐含条件。

## 抽样与身份检查

- 源train SHA256：`9abf62bc886fde1d2e664d66007e5d22517304f92b1583f30ca5a6a2c9f25e32`；实际5445题。
- 源manifest SHA256：`848029f77eca229a6ffb26aa7dcc8fdb1e2a2897d1f77d05d000dc260bcfa945`。
- seed `20261204`，24个实际grade×subject格先各取 `min(4,n)`，余7名给源量最大的7格；格按固定顺序处理，格内 `random.Random(seed).sample`。这是覆盖抽样，不能用79/100外推全库质量率。
- 当前冻结抽样索引：`data/legacy-reviewed-course-v1/knowledge-independent-content-batch001-v1/sample.actual100.source-index-v2.jsonl`，SHA256 `25d37f8876483c5577dc98e1531ffc3cf09f64d21be2ed1b13173ae07190145e`。
- v1样本同题同文，但一项负向布尔字段容易误读；v2仅改为 `is_frozen_official_test=false`，未换样本，v1及更正说明保留，未覆盖历史。
- 源年级1至6分别13/16/17/17/19/18题；源学科地球与宇宙/技术与工程/物质/生命分别22/26/25/27题。源G1地球与宇宙格仅一题，实际内容为糖溶解，已标分类错位；不能据metadata声称G1天文覆盖已补足。
- 与旧47精确同源为位置1/4/5：核了完整源row SHA、题面及有序选项，不是仅按ID猜继承。3题重新读并继承既有身份，97题属本次首次打开内容审，不把100题说成100道全新独立盲测。

## 逐题内容审与有据改答

目录：`data/legacy-reviewed-course-v1/knowledge-independent-content-batch001-v1/`。

最初冻结收据 `reviews.actual100.independent-content.jsonl` SHA256 `e4fa89b1cc4712e70c3fda05fb1dd0e304cd78a2778ef1d9418bb03a7ac35bc6`，逐题含完整Q、选项、源答、原始源行/文件/消息/题面SHA、理由、可见证据、参考资料和审稿身份。初判78原样可选、20隔离、2提议仅改答；原100判定及原2候选均保留，不追改历史成功率。

随后root独立读两条改答的原题、选项、新旧答，并实际核官方来源：

- 位置67 `csq-10579`：USGS原研究描述河道悬浮搬运的沙在低流速区沉积成沙洲，反驳“与搬运无关”；源“正确。”改为“错误。”。题干、选项、年级和源train身份不变。新答案由非作者root复核接受。[USGS原研究摘要](https://www.usgs.gov/publications/sandbar-deposition-caused-high-flow-experiments-colorado-river-downstream-glen-canyon)
- 位置65 `csq-10965`：原文“地球上的氧气是生命存在的基本条件之一。”未写所有、一切或必须。NASA证明存在厌氧生命，但不足唯一确定原题是“所有个体的必要条件”还是“地球总体适居条件”概述。原编辑先按全称理解提出“错误”，复议撤回强改，原答和新答均hold；不编“人类”条件救题。[NASA厌氧生命段](https://astrobiology.nasa.gov/ask-an-astrobiologist/?linkId=185509293)

root收据 `root-nonauthor-answer-review-v1/reviews.actual2.jsonl` SHA256 `ba79c2e2d51c0efb15a46f3310957ca2f3b5b6b02f7c74fc0bcc35885697c330`；实际67新成品 `root-nonauthor-answer-review-v1/answer-correction.actual1.content-reviewed.jsonl` SHA256 `d5d3c8e774dbd73febe29190704dfddeb2cfb7c094d6bdc7281d562bdbe9e9ca`。65的作者复议另存 `scope-adjudication-supplement-v2.jsonl`，未覆盖原判。

**当前版本为78原题原答＋1非作者已审改答＋21hold，共100父；0新题、0改题、0改选项。** 这79是本批可选择内容，不等于正式训练ready。78原样候选SHA256 `2934e50a300d1161fa07ab9cf385a89e409845271a0391439831b579734cd260`；非作者对新增答案的复核不冒称又全文复审了其余78题。

当前唯一选择索引 `current-source-selection.actual100.index-v3.jsonl` SHA256 `0551ec870ffdab96a240322605242d20bb714918f4265565e84613edf835755c`，精确绑定root两行收据/行SHA及67新成品。v2索引在root正式文件到达前记录pending，仍保留；使用v3，不把v2 pending误作当前状态。`current_source_version.file` 以 `data/` 开头则相对仓库，否则相对本索引目录。

当前79题按源年级1至6为8/13/13/11/17/17；按源学科地球与宇宙/技术与工程/物质/生命为18/20/18/23。源分类口径保持，并另记实际错位。79实际QA内容5171字符，单行内容最高137字符；这是消息字符预算，不是已完成Go编码、词表或最终监督token预算。

## 隔离口径

初20隔离位置：3/6/7/8/13/15/23/26/36/37/39/45/47/50/52/54/57/62/76/91；复议增加65。逐题原因在收据，主要是：

- 流程/评分上下文未给：分类编号顺序、岩石标本清理与鉴别先后、竞标要点。
- 实物或实验条件不足：玻璃/桌面粗糙比较、测长工具标准、温度计印刷面、测体温仪器及完成状态、小球斜面运动、观察花蕊尺度。
- 不唯一或范围不清：热带植物特征、地球家园边界、感官数量、庄稼夏季生长阶段、潮湿插座的直接与间接后果、根向水的无条件概括、65生命范围。
- 专业限定不足：气孔可见性取决于器材和叶种；生鸡蛋白点准确名为胚盘，未受精也有，不可无条件称胚。[SAPS实际气孔观察材料](https://www.saps.org.uk/teaching-resources/resources/299/measuring-stomatal-density/)、[UF/IFAS禽业作者资料](https://ask.ifas.ufl.edu/publication/vm262)
- 题文破损：47“痕造”、76“鱼棚”；未静默修题。52为明确错误历史前提，[原专利档案说明](https://www.archives.gov/milestone-documents/thomas-edisons-patent-application-for-the-light-bulb)。

21hold不能统称21道已证伪科学错题。本批没有明确引用却缺失图像的题目；观察样品未给与“原图已丢失”分开。普通比喻、俗语类比、常规课堂语境及可成立的工程选择未仅因存在极端例外而全部拒绝；例如79按普通地面发芽实验接受，85不把圆形或球形的模型解释误读为二维影像唯一证明球体。

## 来源核实的边界

实际来源URL、支持点、读取方式写在 `external-references.actual-used.json` 和每题收据。官方研究、馆藏自身说明、教学材料、NASA/CNSA任务机构、NIH/NLM及NHS资料分别支持相应窄主张，不是全库专家认证。部分官方PDF直接open报错，仅有可见官方索引摘要时明确记录，未把failed open说成全文成功。此后实际打开SAPS并读其29/55行、NASA Moonlight并读296行，只补读取证据，不改变已冻结论。

健康相关只核题目实际基础命题，没有增设关键词拒绝门或生成个人诊疗建议。例如维生素缺乏有影响由[NIH/NLM](https://medlineplus.gov/ency/article/002399.htm)支持；测体温一题由[NHS保持厂家规定测量时间](https://www.nhs.uk/baby/health/how-to-take-your-babys-temperature/)支持必须区分完成状态，未据此翻成一概错误。

旧5529教师jobs的源assistant答案可见，存在答案确认偏差风险；据root实际全量prompt审计，`source_thought_audit_only` 未进入这些teacher payload。manifest保留该字段不等于教师看到了；本任务未重新造或启动这些jobs，不报thought泄漏。CPU审阅同样看到了源答，均显式标非盲。

## 机械核验与重放

命令：

```powershell
python scripts/prepare_knowledge_independent_batch001.py
python scripts/freeze_knowledge_independent_batch001.py
python scripts/verify_knowledge_independent_batch001.py
python data/legacy-reviewed-course-v1/knowledge-independent-content-batch001-v1/build_scope_supplement.py
python data/legacy-reviewed-course-v1/knowledge-independent-content-batch001-v1/bind_parent_review_index_v3.py
```

冻结脚本新文件专用、拒绝覆盖；已存在输出不可原地重跑。原样审阅笔记 `review-notes.author-v1.txt` 是实际人工式AI逐题判定，脚本只绑定和校验，不把脚本当科学语义oracle。

独立机械readback于05:54:28+08:00通过：重hash7源文件、100精确源行及canonical SHA、100完整题面与有序选项绑定、78原messages逐字不改、原2答候选只改assistant、3旧47精确继承重放、100题选项组合无精确重复，三组互斥完备。六标签、CR/LF、替换字符、640保留名字在实际候选输入均0。05:56:52+08:00再精确核v3所指全部79版本、root两行收据与67新成品，100父与79/21划分完备。常规生产代码/训练推理路径未改，本次没有用Go测试结果冒充内容正确性，也没有开启训练。

## 状态

本批100已完成内容筛选与精确版本重放；79可选内容、21隔离。5445中另5345本批未抽到，不能称已审或自动放行；3旧47交集不算新增独立证据。全部仍 `training_ready=false`、`deployment=false`，正式normalizer/adapter、Go编码、整体split/近重和比例曝光留给主任务统一完成。没有修改学生、教师模型、旧冻结来源或1939 format-only保留范围。
