# v13高年级正文实审与批量审稿校准

日期：2026-12-04。

问题：只扩大卡片或生成数量不能保证新作文可训；全部由协调者重复读所有文本也成为吞吐瓶颈。原计划允许“教师批量生成与审稿＋独立分层全文抽查”，需先核实教师审稿能找什么问题，不能凭JSON合法率放宽质量门。

阶段一：root已实际完整读1001–1050的全部自然Q、当前原始正文、卡片情境、年级、scope与subtype。50篇中23原稿接受、25局部修正候选、2隔离（1004题写同学却自述让位且多处站位/拍照时序混；1030应原创故事却大量真实书名并混称原创短篇）。不是只读摘要。原始输入SHA `508d6cd808eb8a39339761e728e8fff3fc1486e347e3cc1e479ab83887c8118d`；完整原审收据SHA `03cb55e4f08f16cecb7d1693d18ee446eed42c3f741c7b442c81048f757586ca`。25显式编辑候选SHA **`401cb0d3b436af23aa613f898953c0dda3b598d8ec9cd8cf7357665a0b898a43`**，位于`data/balanced-writing-v1/body-batch-v13/1001-1050-root-editor25-v1/pairs.actual25.candidate.jsonl`。

修正集中于动作时序、物件身份/数量、给定字段、角色和引号，保留普通虚构/比喻/合理动作省略；不新增食物、医学、道德、演员年龄等审核门。仅梗概不能断言原故事全文没有对话，改为梗概未展开。阅读范例正文仍是梗概表达，不冒完整课文阅读理解。所有原/新全文、操作坐标、SHA及完整diff保留，操作前向/按准确位置逆向均相等。首试逆向校验因多个“小禾”不能全局唯一替换而失败，尚未写冻结目录；改为按操作位置反解后完整执行通过。原数据未动。

阶段二：固定原50篇，另建教师审稿任务，不把root判断或编辑正文放入提示，仅给实际问题/目标年级/scope/非强制参考情境/原始全文。输出decision、准确原文引用与具体原因；同一个教师模型复审自己的旧生成不称独立模型、专家或盲审。输入`data/balanced-writing-v1/body-batch-v13/teacher-review50-calibration-v1/jobs.review.jsonl` SHA **`8bf4abaa39f618b025a2f7368410243c7e182b273f89e13e9bd6c730d9c94463`**，50任务、T0、每项650新token上限。0022已放入现有v5常驻队列，排在0021之后；没有新模型副本。结果未出，不能声称漏检率合格、自动质量批准或原25人工判定全正确。比较会区分确实问题、误报、漏报与仅标点差异。

阶段三：v13后100(1101–1200)输入全量card/job/Q双hash、封存640实体及六标签零检、whole-job合同全部通过；root实际抽看前4普通情境、全部5文书和2梗概写作任务，不冒全100深度语义独审。jobs SHA `ea1a0ec10f22df88a5e594cf297555a8057145f3d73175af056f77509269aa4f`，G4/5/6=25/30/45；0021于`2026-12-04T05:51:09+08:00`开始，首秒日志reused=True/ready0.0s，固定日志`/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-queue-v5-omp1-control/requests/0021_writing_v13_second100/worker.log`。生成未完成时不报100合格。

状态：部分解决；首50原审已完成、25编辑待非作者批准；后50和新生成100实际正文仍待审；教师审稿校准待结果。本记录不替代独立内容复核或最终全局分组、编码、曝光、课程预算验收。无20M学生迁移、训练、新权重或部署，所有training_ready=false/deployment=false。未改生产运行代码，无需重复无关Go测试；学生steps/batch/epoch/init不适用。

## 0021完成及0022校准实测结论

0021于05:51:09–05:53:39+08完成100 EOS/33208新token，raw SHA `243b3d0af1b42147ed20fcfb201bba985d09ae1f85986e10feec345ab31fbebd`，meta `9840030d46cdb89eff0212df4acf40aa23e9ffb7adc3bf3acf7860ef843a5a38`，archive `e0d7e37e5c5070ca04aca203ad39759d1f03b6e12c0bb59c0aa7090070a68ffe`。按父ID与冻结自然Q实际join，all100 paired SHA `571e15207531ddb4d6999dff5f6181fe8b3c0b7ba9de25ec1e2f605919a7bcbb`。内容尚未独立审查，不报100合格。

0022于05:53:39–05:54:44+08完成50 EOS/6255 token，启动后16秒内确认日志reused=True/ready0.0s。仍是v5同一instance `8d438529d44442548a2a6acf528da1f5-model1`、load_count1；raw SHA `22b8232939adb347f719339006ee6783029ad6c2c4c2302d2c47ce1768280b33`，meta `0312f3e531415d0bb690233b8c17c6ba8630644c7dfd860b607205cd8c510d62`。不是给50稿重新加载模型。

root实际读完全部50条审稿原始输出。严格JSON/字段口径：41accept、7revise、2协议无效；7个有效revise中4个含非正文原样引用（引用了参考卡或省略号/改引号）。与已打开root原审比较：23A中20教师A/2revise/1无效；25minor中20教师A/4revise/1无效；2hold中1教师A/1revise。这是AI参考判断的分歧表，25minor也含轻标点，**不把20分歧全称实质错误漏检率**。

明确观察到的局限：1025未给班级却补“六年级（3）班”、1029漏先回复、1037聚会人物已聚又没来、1045温热同瓶忽冰凉等未被提示；1005空簸箕接碎屑、1039老师转向另一同学等普通虚构被错误限制为“参考没给所以不能写”。因此本次校准不能支持自动放行，教师输出仅辅助定位，不转质量批准，不批量自认证后150篇。没有再追加相同校准重跑。

比较成品`teacher-review50-calibration-v1/calibration-analysis-v1/comparisons.actual50.jsonl` SHA `9d3305d53e11c98df516d5986a89d26b31d1ede2c596142dd3ed2b2a0e8a655e`。50实际prompt中的原Q/全文与root参考源逐条相等，原参考判断未入教师提示；scheduler生成顺序不同，按`source_pair_sequence`而非collection枚举sequence关联，避免错位评分。复现helper `analyze_writing_review50_calibration.py`已执行。状态：审稿自动放行路线本次不成立；作文实际复核继续，学生未开训。

## 后50原审及编辑22交叉阶段

legacy实际完整读1051–1100所有原Q/body/brief，26A/22minor/1084与1099隔离，原审SHA `39984ffab9ce6f3a3cad912e3a7f1ae284fd5684d4d9aa02b2da67dff7411f2d`。22当前候选（21改正文、1054只改题名）SHA `42f59ab47ef107de238cb7b60d2349b56c16927bcf6f3776159b47092334e3a9`。

root实际完整读全部22当前Q/body/brief及每项old edit spans；1080在首输出截断的正文另完整读回，没有冒截断已全文审。20内容接受，1094/1096仍把只有梗概概括成全文未写对话/后续，改为限梗概。1053/1063/1093各剩ASCII闭引号，作为3篇机械格式差异而非重大语义失败；内容已经root非编辑者读过批准，仅新引号字符差异及批准链需核，不再反复全文审3篇。1054书架→书桌的新题名root非作者批准，原题名仍保留，不升级原卡所有细节通过。

root收据`1051-1100-legacy22-root-independent-v1/reviews.actual22.joint.jsonl` SHA `68ade1b6bb7b32c4e4a8fc4dfc46ba3d9ed30c306749918f95f99c610d7df9f2`；2范围+3机械跟进`1051-1100-root-followup5-v1/pairs.actual5.candidate.jsonl` SHA `ff5fcaa9ea487c809a92f41d3ea205b983bb8dc1ce21e2a80a6ba93aa11cb62e`，helper `review_v13_legacy22_root.py`已实际执行源/raw/Q/hash/正反操作校验。另1022根据非编辑者反馈仅理清“干扰不是宁静”的那字指代，新候选`1001-1050-root-1022-followup1-v1/pairs.actual1.candidate.jsonl` SHA `3a7a1d3db4611feeaf8042a5c2b2b8b54d37fa2b3b86877730cec483f5dab0f1`，待非作者新操作核；原25编辑暂24A/1022措辞minor的原判断不覆盖。

状态：本100原审全部完成，后续6新改动尚待准确批准收据，尚未合并预计96；0新父由编辑产生。源/Q/正文/来源分组/编码/停止/曝光各层不混，仍无学生训练。

阶段：前25非编辑者独审24A/1022措辞待改收据196bad618548e81f7480dcf46b3ac1c8a4b901815d2ae50ee8bd8e11e52ba537及后续6新版本收据79378d5822d1c64b7242f56fced9d9b30f40c569445b4147ae47a0aba20c9fc7已实际回读。新增6中3仅4个闭引号字符机械等价，另外1094/1096/1022新措辞获非作者检查，旧底稿按精确SHA继承原非作者全文收据，不重复全文或自审基底。root执行merge_v13_first100_reviewed96.py，实际96父/96QA，50原始正文/46编辑正文，1054一个Q变化，隔离1004/1030/1084/1099；G4/5/6=24/30/42，原始正文字符50753，实际模型消息六标签/封存640实体0。当前成品SHA b84f4e95b6e2cd95b271eea5664d6b57925a98c651d9ff503a7fef12013657d4，路径data/balanced-writing-v1/body-batch-v13/1001-1100-content-and-query-reviewed96-v1/。这只是本批内容与题文局部完成，不是全库独立情节、拆分、最终编码/曝光或学生能力通过。

元数据勘误：v1合并时root把1054题名简写成“书桌上那个小葫芦”，与已独审Q实际题名“书桌上的装饰小葫芦”不一致。已新建v2，仅改此行title/selected_title_override；96条实际messages/body/approval逐项相同，原冻结v1不覆盖，v2为当前选用。v2 SHA 3433f10c40eec6edff32f0366a1014f124c0599ecea72b812bad8386d962c047。未新增内容审查/作文/模型输入变化。
