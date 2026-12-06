# 写作正文独占100条：独立全文审查

日期：2026-12-03。

问题：275篇教师新写正文中另200篇尚未独立审，协调者分配其中100篇给本子任务。教师生成或教师自审不能当内容通过；同时不能用统一字数否定低年级写话、高年级片段，或为补配额擅改来源grade/genre。

冻结输入：`data/balanced-writing-v1/body-batch-v5/remaining200-independent-review-inputs/legacy_review.input.actual100.jsonl`，SHA256 `6f97e08d16adf0a3ee67b5b3abb7fc464a6b60e48942cbf00a0b70a4b94cc43c`。共100篇，正文合计25287字符。实际逐篇阅读全文、标题、来源grade/genre、content_brief和scope要求，未用Qwen自审结论替代。已读`scope-v2/contract.json`和`curate_balanced_writing.py`的DRAFT_RUBRIC/receipt规则，11项布尔判据逐条填写。

处理：新增`scripts/review_writing_legacy_partition100.py`，它仅将人工编写的AI审稿判决绑定到源SHA、逐字正文证据、原grade和请求genre，逐条校验receipt合同，不从字符串自动推断合格。没有修改任何源正文、没有补写未知事实或静默修文。

独占输出：`data/balanced-writing-v1/body-batch-v5/remaining200-independent-review-inputs/legacy_review.reviews.actual.jsonl`，SHA256 `66fecca7245e091927fe3d5a3cc672062dc9e8fa8e295c00df125d95a536d01a`；同名`.manifest.json`记录100条覆盖、分年级、scope及脚本hash。

结果：63 accept、18 minor_edit、19 reject。63通过中低年级短写话27、完整实用文书4、完整叙事/描写习作26、独立描写片段6；全100的片段receipt有10（其中4尚需小修或拒绝）。片段保留原grade，不冒充完整高年级长文。写人/记叙、状物/叙事有交叉，按实际教学重心判断；来源人物允许创作中变为“我”，不把卡片逐字服从当质量标准。源genre字段不改，实际体裁不符的78单列actual_genre=记叙并拒绝作为应用文过关，不用改类填配额。

明确拦截的实质问题包括：手套一只不见却马上比较两只；印章垫与印章的沾印/盖印动作混淆；忘盖种植杯盖直接被写成土壤散落原因；排练稿在椅子上/下面核心位置冲突；单杠坐姿做引体向上；具体貌似可核的《城市规划》章条被作为未提供的面积查证来源；取消且新时未定的活动要求确认能否参加并加入另一比赛和电话占位；工具忘拿走却造成格子为空；真实过失隐瞒却总结为被误解；人已离开教室又无返回重坐室内；两人试读后来变两组各两人；指令元文字进入纸飞机正文；录音按钮“每按必录”又“每按播放”的操作规则冲突。各条保留逐字quote、rubric不通过项和原因。

口琴一篇写“大的孔”低音、“小的孔”高音，不能作为真实乐器知识通过。查了厂商[HOHNER的簧片维护说明](https://hohner.de/fileadmin/documents/service/harmonica/clean-maintain/EN/C05-Reed_Offsetting.pdf)，其说明簧片振动发声；据此及正文将外部孔径当音高规则的错误机制，予以拒绝，不替作者虚构型号、孔数或音阶。其他文学比喻（宝物、伴舞、温馨感觉等）不当科学断言误杀；虚构人物明确愿望/鼓励也不与已执行外部动作混算。

minor_edit主要是便条/通知/倡议缺来源已给的署名日期，一处入口方向词、一处漏否定字、重复总结、原话/转述术语、元指令化自评等；不是自行批准修后正文。引用时间表却缺附件指向也列待补真实附件，不替作者捏造时段。63 accept同样仅本AI独立审稿结论，仍`training_ready=false`，待协调者汇总和实际编辑复核/冻结，不称专家或人工认证。

验证：源文件审后SHA与冻结输入相同；100 document_id无遗漏，每条body_sha由真实正文重算相符；所有非空问题quote真实位于正文/标题；全部100 receipt经`body_receipt_flags`验证无协议缺陷。分区未碰另一100与原75。没有GPU/教师进程，没有学生训练或生产训练/推理代码改动。根因是生成正文仍有实体/数量/空间/因果/实用目的漂移，不能靠教师同模型accept兜底。

状态：本100篇独立审稿完成；18小修和19拒绝未擅自改为ready。下一项按协调者已授权转入stepwise200真实滚动对话全文审稿，源和输出与本写作分区分开。
