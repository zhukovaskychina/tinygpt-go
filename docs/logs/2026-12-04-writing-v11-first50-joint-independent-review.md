# v11 601–650 原稿及自然问题联合独审

日期：2026-12-04（Asia/Shanghai）。

## 问题、范围与根因

实际全文读前50的卡、正负system/job、自然question与原body，一次联合做内容和配对判断；普通文/文书/阅读感受三种实际system均读，未用关键词或teacher EOS代替内容。Qwen写原正文、essay_scale写原题，本代理非两者作者。后50由root审，不重复算入本50。

原稿38接受、12局部修改、0重隔离：601、602、604、612、617、618、625、634、638、639、644、646。分别是文书家长在家被加成两位父母都在，老师姓名/班号/组名/年份额外字段；举旗我/他角色；放学把书放校桌肚却回家拿书的衔接；跟牌/持牌；走路措辞；中文引号ASCII闭合；永远空白便签又写画；新旧墨囊；球落墙措辞；托转交与已送达混同。未把这些都叫科学错误，617/644明确属于具体叙述清楚化而非宣布所有省略或落点在物理上不可能。

原题文45接受、5随正文修复；12改稿问题均逐字不改。两读后感626/627接受：现实读者和故事人物分开，泥饼共同游戏与生活片段相联，青蛙荷影回答实际来自给定材料。自创游戏job0624实际在序649，按玩法范例审，准备、轮投三次、进一分、三投后2/2及同分庆祝均可顺读；不因外桶metadata记叙或未分步骤编号拒，也不以缺逐投全部结果作闭世界算错。另job0643属root后50，本次没读不冒称审过。

615回家唱末句变半路、620书签变铅笔盒、624我收棋子变父母、635朋友带图变添我的图、641收图去球场变留着画等源卡适配差异分别留注，不把通用题文A当所有卡槽原样满足。target年级不等角色年级；609三年级二班是普通虚构，不因读者G2硬排。648刺像坐垫作为童话舒适夸张，不拿真实刺的生物学当故事禁令。644室内练球、645挂最高枝、650旁观跟随等不额外添加医疗/安全/道德门。

## 处理与证据

输入：`data/balanced-writing-v1/body-batch-v11/601-700-paired-review-input-v1/first50.paired-review.input.jsonl`，SHA256 `8f00f0a65c9d324c528a4d8ffa593f2c90f869e222cb44653e7f558a30d16a8f`。

输出目录：`data/balanced-writing-v1/body-batch-v11/601-650-comprehensive-joint-independent-v1/`。

- `reviews.actual50.joint.jsonl` SHA256 `2fd87950325f6752a348722092dbf7db35094975d35bd380a285d3c5787f4ab3`。
- `local-editor12-v1/bodies.actual12.candidate.jsonl` SHA256 `463bcdc1dc6f8488d7536ef5625b5dec0e31b2da9d3434756a5d267285361b32`。完整原/新/卡、原问题不变SHA、父/grade/scope、逐操作前后全文SHA、完整字符diff及unified diff均保留。编辑版本明确由本代理写，独立批准null，不能自批。
- `summary.actual50.json` SHA256 `f23b0c7842c4e5b68fd587ee585d756db2be14408fff64313f0938da9a586a6a`。
- `artifact-index.json` SHA256 `a46a5de84c60f0d8a32dff96bc4006781117a214dd5b904b98edd798b2de144b`。

CPU执行：`python scripts/review_writing_v11_601650.py`、`python scripts/review_writing_v11_601650_notes.py`、`python scripts/edit_writing_v11_601650_candidates.py`、`python scripts/finalize_writing_v11_601650.py`。实际raw/jobs/question源文件SHA和逐行匹配、规范jobSHA、父/raw/derived/question及实际messages、教师EOS且未触cap、50引句偏移、12连续操作重放及字符diff复原、全部原50/改12实际六标签及640名字零通过。补编译检查通过。归档数据中的12数量准确；finalize初次stdout元数据键误沿用edit18名称后已修正为edit12，未改冻结正文或结论。

## 状态

有限50原稿独审及12显式编辑候选完成，root尚需非编辑者全文与题文复核12版本。零新增父、`training_ready=false`、`deployment=false`；正式Go编码/停止、全局去重/独立作品、split/曝光/预算与学生多能力均未据此通过。非专家/盲测/学生成绩，无GPU、模型加载、训练或部署。随后按已排顺序审16个真实rolling场景，再审root后50的28修改。
