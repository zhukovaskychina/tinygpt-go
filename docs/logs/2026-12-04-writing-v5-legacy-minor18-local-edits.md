# v5 legacy_review 分区18篇minor：17局部修稿、1缺信息隔离

日期：2026-12-04，北京时间。状态：实际候选已完成，等待root/comp独立全文审正文及自然问法；本编辑者没有自批。

## 问题与来源

前轮独审v5分区100正文结论为63accept/18minor_edit/19reject，18minor尚未校对。本次完整重读18条原判定、实际正文、源卡brief，保原grade/genre/scope/父，仅作可确定的局部修正；不重写19reject，不编造缺失时段，不新增父。

冻结输入目录：`data/balanced-writing-v1/body-batch-v5/remaining200-independent-review-inputs/`。

- legacy_review.input.actual100.jsonl SHA256：`6f97e08d16adf0a3ee67b5b3abb7fc464a6b60e48942cbf00a0b70a4b94cc43c`。
- legacy_review.reviews.actual.jsonl SHA256：`66fecca7245e091927fe3d5a3cc672062dc9e8fa8e295c00df125d95a536d01a`。

本批为既有v5合成正文的校对候选，不是新增BNU原始作文库存，也不是17个新场景。63/18/19原统计未改变，编辑后的独立通过数仍为0。

## 实际修正

新目录 `data/balanced-writing-v1/body-batch-v5/legacy-minor18-editor-v1/`，生成完成00:53:49+08:00。

| 原父 | 局部处理 |
|---|---|
| body-v5-2-005 | 自己走近却脚步消失的站位含糊，改为有人从身旁走过、脚步渐远；原卡本就给旁人走过。 |
| body-v5-5-001 | 归还跳绳便条，仅补原卡“同学，5月7日”。 |
| body-v5-5-006 | 找到并借到书的感谢卡，仅补“同学，5月12日”。 |
| body-v5-5-009 | 交换书签通知，仅补“手工小组，5月15日”。 |
| body-v5-5-014 | 活动后清理通知，仅补“班长，5月20日”。 |
| body-v5-5-017 | 图书角暂停通知，仅补“图书角小组，5月23日”。 |
| body-v5-1-022 | “今天是轮到”改“今天轮到”，保分工及借扫帚情节。 |
| body-v5-2-021 | 芦苇“仿佛在跳动的舞蹈”改“仿佛在跳舞”，保独立片段scope。 |
| body-v5-5-019 | 旧物分享邀请，仅补“展示小组，5月25日”。 |
| body-v5-5-025 | 展品倡议，仅补“展示小组，6月1日”。 |
| body-v5-3-025 | 删除看透明书套等同拍照留念的赘喻，不另加保护功能；保片段。 |
| body-v5-1-033 | “不是搓圆了就是刻坏了”改为“不是搓不圆，就是刻坏了”，保搓球为目标；保片段。 |
| body-v5-2-032 | 到校去运动场前“走出校门”改“走进校门”。 |
| body-v5-5-028 | 观察心得安排，仅补“班委，6月4日”。 |
| body-v5-3-030 | 删除两层相邻重复总结，后文保留看字、看蚂蚁、不同距离效果等原观察，不编写光学新事实。 |
| body-v5-0-036 | 将逐字引语改为她确认的大意，明确间接转述；复读另发现小华感谢我“帮我纠正”的方向含糊，改为感谢认真核对谈话记录，不颠倒我记错、她帮核实。 |
| body-v5-0-051 | 删除漏入正文的“没有用劳动来做一个宏大的总结”元指令，保报告松椅而未假称修好的情节。 |

8处落款日期全部从原卡逐字给定，不采用当前日期。实际训练body仍为单行、无CRLF；此处补署名/日期内容不等于正式信函分行格式认证。

所有17修改后全文与34自然问法再次实际读取，编辑者检查不计独立质量通过。每父泛题/简短grounded两问法绑定相同bodySHA；低年级短写话及三篇独立片段均用“一段”请求，不冒称完整长作文。问法是作者候选，独审可以继续指出措辞或内容缺陷。

## 不能忠实轻修的1父

`body-v5-5-030`，《展品分时段搬回》，grade4、完整实用文书。正文要求“按照小组分配的时间表”到场，但源卡和正文均无实际分时段表、附件位置或已通知时段证据。只补展示小组/6月6日不能补全执行信息；自行给时刻或发布位置将捏造事实，删除分时段则改变原题核心。因此整父deferred，不发半修候选、不新写问法凑数。保原全文、原review和隔离原因。

## 收据、SHA与检查

| 新文件 | SHA256 |
|---|---|
| bodies.actual17.candidate.jsonl | 7711f74514fcd73b8d67b1cc93fc4b7f7981c64702040b0a2bc0a7003f8a7e82 |
| edit-receipts.actual17.jsonl | 62d18e9800b9c512d322158fbd743cf77f588fd86d1a9b347b0e85eecbe3aa30 |
| deferred.actual1.jsonl | bf11404ae46c1eea5e5d245afed7899670d85a9cbb9847157696955b5695b4f3 |
| query-variants.actual34.candidate.jsonl | 5ab1693f4d34af2da6fd1382ef9722a7a4408e71b925bab0b56a7c5cddbce6b8 |

每收据保原/新全文、source文件/row/bodySHA、原判定、原卡、逐处before/after/坐标/原因、完整字符diff及unified diff。脚本先验证原100文件与审稿SHA，再逐行检查原bodySHA、source row canonicalSHA和grade；逐步replay全部操作，另外用完整字符diff重建新文，两种均相等。最终原文件及所有新产物SHA仍匹配。

`author-final-checks.json`记录：18父含隔离唯一数18、新父0、17编辑body无CRLF且长度≤2048、34query绑定bodySHA、六种任务标签在body/query任意位置零命中、grade/genre/scope保持。候选scope分布为低年级短写话1、完整文书8、完整叙事5、独立描写片段3；没有改变年级补配额。

执行 `python data/balanced-writing-v1/body-batch-v5/legacy-minor18-editor-v1/build_local_edit_candidates.py` 完成实际数据；对应脚本拒绝覆盖输出。没有改运行代码，因此没有重跑与本次纯校对无关的Go测试。GPU/teacher调用0，生产/实验权重未改。

下一步交root/comp独立读17全文和每父两问法，独立通过后才可进入新冻结课程；所有候选 body_review_pass=false、query_review_pass=false、training_ready=false、deployment=false。修稿的gold是编辑后版本，不得宣称原教师原输出已经通过，也不得增加独立父或唯一情节计数。
