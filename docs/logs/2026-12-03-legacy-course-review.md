# 旧课程逐行校验与自然多轮审稿准备

日期：2026-12-03。

## 问题

用户要求旧数据校对后再做小学综合训练。旧综合v3的174000条math不落入新库存parser，不能因文件存在、messages合法或旧标签为chat就当作已验收金标。旧chat中大量是数学追问，不能计作普通自然对话；原科学题的选项/来源结论一致也不能替代科学正确性审查。

侧聊还提供了2026-12-03 17:20:27的真实rolling三轮失败：balanced候选`mixed-2026-12-03-163352-units-contract-v2-balanced-replay.json`，SHA256 `aa71ff57d0655c3db0d82cf7235f4a6b4c86d3fbc78a2687bc565b645746586b`。冻结torch_gpt、原persona、FP32 greedy、每轮128上限、EOS/换行停止，每轮传此前用户消息及模型自己的回答。三轮原文分别为：

1. 用户“【对话】我叫小明，我的小狗叫豆豆。你能记住吗？”→模型“我爸爸的名字。”；prompt/generated token为67/7。
2. 用户“我的小狗叫什么名字？”→模型“我爸爸叫zhukovasky。”；90/15。
3. 用户“那我叫什么名字？”→模型“我叫乌拉尔的野兔，读小学三年级。”；119/16。

这是侧聊提供的原始实测信息，本子任务未重跑，不把它扩展成全部多轮能力为零的结论。未触及长度上限，失败至少涉及未利用用户事实与人称/固定persona混淆；自然无标签、带真实模型回答的rolling验收仍须主任务运行，不能用gold-history替代。

## 根因与处理

根因已定位到数据统计与验证口径的缺口，尚未定位该候选模型失败的唯一训练根因。本次不训练、不改既有冻结源、不动生产权重、不提交代码。

新增`scripts/prepare_legacy_course_review.py`、`scripts/curate_legacy_course.py`和12项有意义回归测试。旧课程重新按实际内容分类：原58465条chat分成数学追问53093、普通对话2742、固定身份712、专门拒答1903、误标作文15。普通对话有3条危险内容排除，2739条进入教师待审。不能把53093条数学追问归普通聊天；它们本轮明确隔离，没有假装完成其oracle。

旧math从实际题面独立按Fraction/整数重算，而非信任answer/nums等metadata。支持87个旧category的已选行，涵盖基本整数/小数/分数、优先级与括号、比与比例、平均、百分比、单位、周长面积体积、基础一元方程和有界实际应用。所有可自由书写的数学推导暂不因最终数值正确而通过；保留直接答案及1724条可全句精确核验的基本四则说明。系统方程、平方根正负解歧义、不明不等式整数域、数列不唯一、未支持单位问法等逐行隔离。步行速度超过8 km/h或持续超过12 h的明显不合理情境排除；未以算术正确认证现实情境。

大小关系从实际中文事实重建图并闭包判分，拒绝环和不识别句式，保留直接答案；未知位置/信息题没有凑入。工具池独立核对请求操作数、调用JSON、函数名与参数、结果以及最终自然回复，暂只选可完整校验的单次加/乘回路。其他工具与数学追问都明列排除。

## 实际池与审查状态

正式参考是`data/legacy-reviewed-course-v1/base-review-v2`；`base-review`是首阶段快照，v2补齐了基本四则全句和工具oracle。两版教师jobs和候选字节相同，旧pilot可继续对应。没有覆盖任何旧冻结数据。

| 池 | 行 | 正文字符 | 本次证据/当前门 |
|---|---:|---:|---|
| v2旧math | 33231 | 932058 | 实际题面oracle通过，含1724基础行；待主任务最终课程隔离/抽审 |
| v2大小关系 | 1034 | 73107 | 实际事实图闭包通过；非完整旧推理全集 |
| v2基础工具回路 | 1024 | 77422 | 请求/参数/结果/回复全链路校验；非所有工具 |
| 旧普通对话 | 2739 | 与下两项合计2098560 | 待教师逐行语义审稿 |
| 旧阅读 | 3000 | 同上 | 连续原文quote预检+待教师题文/适龄审查 |
| 旧基础知识 | 189 | 同上 | 待教师正确性/适龄审查 |
| 选定science/curated | 2119 | 138490 | science按年级×主题每格最多100，curated84全选，待教师 |
| 字典字段知识 | 11052 | 165402 | 重新运行既有独立逐字段核对，通过；来源字段不等于专家认证 |

旧普通对话待审池按实际轮数：1轮417、2轮860、3轮951、4轮511，没有5–8轮普通聊天。阅读预算3000是明确选择，其他6832因审稿预算排除，另303因不适合内容/前缀排除；绝不把没审的旧10135篇一并带入。详细逐行ID、源行、原始row hash、语义类别、证据或拒绝原因见v2 `ledger.jsonl`。ledger内source_sha256的null占位由同目录manifest中的唯一source绝对路径及完整文件SHA绑定，不是源文件无hash。

整个选定旧内容共54388条，完整messages唯一且全部在冻结expanded-v1找到，缺失0。`selected-fresh-integrity.json`还对全部35289条oracle行再次实际重算；字典复核独立checker逐条核对11052目标、固定12字、源Git blob与完整hash。没有把原始字典事实质量称作全面现代语言学或年级专家认证；读音只是一个列出的字典读音，非所有读音。

旧作文1939交由独立作文工作流逐文校对；误标chat中的15作文也不归普通对话。唐诗1280行在此处明确排除，主任务应复用专门的320诗篇原文核验与记忆课程，不通过普通聊天审稿门冒充文学审定。

## 新自然对话计划与教师接口

`dialogue-plan/generation.jobs.jsonl`有20000个独立计划格：40个小学生活/学习/礼貌/讲述/澄清/改写主题，25类有实质沟通目标的互动，20种场景限制。10%单轮，其余2–6轮。计划格不同不保证教师产物语义都独立，实际产物还须语义/相似组/上下文依赖审查，不能拿计划数报已可训作品数。每主题24条，共960条pilot已另外冻结。

生成输出为完整`messages`及`dependency_checks`，每项写后续assistant轮号、更早user轮号、来自此前user原句的连续引文及必须保留的含义。程序检查引用确实存在且指向更早轮次；“回答是否真正依赖历史”仍须第二轮教师及独立全文抽审，不能仅凭quote存在认证。生成后只成为PENDING_TEACHER_REVIEW，自动产生逐行二审jobs。不涉及数学/工具/固定拒答或姓名属性替换；低质量、无实质前文依赖、固定persona抢答等应拒绝。医疗/法律专业建议与成人不适内容排除。

公开jobs统一`{id,task,system,prompt,max_new_tokens,temperature,metadata}`；raw统一`{job_id,input_sha256,job_sha256,raw_text,finish_reason,prompt_tokens,completion_tokens,elapsed_seconds}`。`input_sha256`是canonical JSON `{system,prompt}`的UTF-8 SHA256；`job_sha256`是完整job的canonical JSON SHA256。canonical均`ensure_ascii=False, sort_keys=True, separators=(',',':')`。

curator同时核对ID、两个hash、当前候选完整row hash；`length`绝不作为完整输出，缺token/耗时记录、低置信(<0.9)、错误角色、CRLF、>2048完整保守编码、空证据/无真实引文均拒绝。审稿不能改用户题干或阅读原文；阅读修正答案仍须原文连续quote。明确修正保留before/after/reason与原row hash。知识不确定则拒绝，不能凭来源答案一致捏造事实。所有教师通过行仍为`TEACHER_REVIEWED_PENDING_INDEPENDENT_AUDIT`，未实现任何跳过独立分层全文抽审的自动ready通道。

## 证据与复现

```powershell
python scripts/prepare_legacy_course_review.py --out <新目录> --count 20000
python scripts/curate_legacy_course.py prepare --out <新目录>
python scripts/curate_legacy_course.py reuse-character --out <新目录>
python scripts/curate_legacy_course.py ingest --mode generate --jobs <jobs> --raw <raw> --out <新目录>
python scripts/curate_legacy_course.py ingest --mode review --jobs <jobs> --raw <raw> --candidates <候选jsonl> --out <新目录>
python scripts/curate_legacy_course.py verify-selected --out <新报告路径>
python -m unittest discover -s scripts -p test_curate_legacy_course.py -v
python -m py_compile scripts/prepare_legacy_course_review.py scripts/curate_legacy_course.py
```

12项测试通过，覆盖题面与metadata冲突、真实错误答案、分数/小数/优先级、最简形式、假推导与歧义平方根拒绝、完整基础说明、干扰单位、关系闭包/环、工具错误结果、数学追问重分类、双hash/length/改原文拒绝、生成历史引文与轮数、真实临时文件ingest发现源漂移并保持not-ready。没有改训练或推理路径，此子任务未额外跑Go测试；集成后Go常规检查由主任务统一执行。

| 输入/输出 | SHA256 |
|---|---|
| 原v3 train | `2a7fad82501ee76dd7aee4a07c01e63b450672987b2a3d8cd5549695c589873e` |
| 原expanded train | `dfde0fd3282abc6337efeb2e0df67e5ed84055f5431596c53c315e52ef3e48fe` |
| v2 oracle-ready | `360a52061b4443ca9f21f2670ae14efa3e324e84633b8d6a32fd52ef7d630c5d` |
| 5928旧源审稿jobs | `d8566b7632e293eadda55a8bec24491461f1706f8b1f34d3dedf8da3156acadb` |
| 2119知识审稿jobs | `5615dfe40cec17503c34dd2fdfc2a8a7b8828d790aa3d13c05a8e63c0978a516` |
| 20000自然对话生成jobs | `d32004cf3c92b80c16619bd7217a77449a690edf381aa3ee31ec935c06ad91ac` |
| 960自然对话pilot jobs | `889176e3a16d413b66d6fa5ca19033af475ac9bca684053536f0c95acac5cd28` |
| 选定旧源fresh复核 | `bcf69e04a7f2c5c89f47fc2dce733edc72a6dc7901ce9db77268bbc0dc07dd18` |

## 状态

部分解决：已交付逐行校验、排除ledger、source/hash与旧池覆盖、可直接运行的教师生成/语义审稿jobs和fail-closed入库接口。教师执行由协调者在授权私有GPU负责；本子任务截至记录时未接到真实teacher raw，8047条旧源和20000计划均不能报“已审/已生成可训”。

后续门：真实teacher回包入库、跨场景/模板相似去重、每类别独立分层全文抽审、旧支持数学的最终评测事实隔离或明确seen-fact memory范围、全课程冻结与有效loss/1–2遍曝光，以及自然rolling和六能力验收。oracle正确不等于全局盲数学隔离，更不等于模型能力通过。全部当前manifest为training_ready=false，deployment=false；batch/steps/epoch/init/fast-kernel不适用，没有任何新checkpoint。

## 阶段二：全部科学知识审稿准备

协调者追加要求：知识池不能靠生僻字/声韵任务填配额。新增`knowledge-review-v2`保留science5445＋curated84全部5529条，完整messages去重后仍5529，无源行删除。旧2119个job ID交集2119、完整job hash漂移0，新增3410个job；base旧知识189另计。候选保留原题、选项、源金标与audit-only原思路；messages和teacher prompt不监督source_thought_audit_only。未审仍not-ready。

全5529 jobs SHA `81f27e281852963c5557fd032451d9a56cbe9a778b85d41e8c649d99daffcfa7`；新增3410 jobs SHA `d8711bc48940850725ee384da66315c23060f03c3766500ea5703b7a3a06270a`。`prior-job-reuse.jsonl`仅提供同hash重用键，不意味着新发现的语义门可以免过；旧通用prompt经实际pilot发现不足，不能直接按旧prompt放大全5529，待下阶段校准后另建新版本。

## 阶段三：真实教师pilot失败与v4修复

实际来源为`out/balanced-course-training-20261203/teacher-pilot-v2`的`dialogue.*`、`legacy.*`及两个ingest账本。逐条读完40个生成raw及29个分类冲突的原消息和教师理由，没有用虚构回包作为通过证据。

原40生成全部失败，错误恰为JSON键无双引号12、奇数/空消息14、计划轮数不符6、角色顺序8；eos结束不是因为全部碰length。根因包括原system给了JS样式未引号schema、没有把“一轮=一user+一assistant”明确编码、教师把整段创作误成只回复最后一句，且凭空假设上次经历、引计划元信息作历史证据。原始坏JSON没有自动修复，assistant/user没有偷偷翻转或补缺。

新`teacher-pilot-v3`改成合法JSON `turns:[{user:string,assistant:string}]`，逐job给恰好N个完整成对骨架，显式无损展平为2N条user/assistant消息，保留原turn pairs、raw和转换记录。history/user轮号都从1起；引文只能来自更早的真实user正文，不能来自assistant、计划元数据或不存在的往事。单轮不制造前史。原始20k计划未批量执行。

29个分类冲突并不都是教师错误：15个将没有给定阅读短文的常识/故事/聊天统称reading；9个旧chat实际是数学/知识（含3+0、直角/三角内角、平均速度、作者）；2个旧knowledge实际是造句/生成；3个生活规范knowledge/dialogue存在口径交叠，仍隔离而不强行accept。新schema明确类别定义，数学定义也归math，reading必须真正给了待阅读的原短文。新旧分类见v4 `source-failure-audit.json`逐行ID及原理由。分类修复本身不认证内容正确。

协调者独立读25条teacher接受候选后发现实质漏审，本子任务再按精确ID逐条读了5个原文（索引会随列表差异偏移，因此用ID）：

- `course-2dca543...`无执行却称已生成私人链接，只有`[链接]`占位。
- `course-4c1f1d2...`密集肾萎缩、尿毒症和临床病理，不适小学。
- `course-261318...`原文“学名：，”“为为”及缺字段；可摘答案不等于源文完整。
- `course-0c3877...`外语名空缺、“即是、、的词源”、尾句未完，不许教师补写原文后通过。
- `course-bb858...`对“广义相对论是研究变化的数学方法”错误前提只附和，也不能当正确内容。

最终新冻结小批为`data/legacy-reviewed-course-v1/teacher-pilot-v4`，40生成＋80审稿，v3未覆盖。v4对上述同类问题加入具体负例与两个必填布尔门`source_integrity`/`execution_truth`，没有工具执行证据不得声称已生成链接、已发送、已预约、已购买。未知事实、成人/专业材料、不适龄、源损坏都应reject；分类冲突不强制改成预期类别。独立窄红旗会再次隔离实际这些高风险模式，即使教师再次accept也不直接ready；它不是对其余内容的自动语义认证。

curator已支持新turn-pairs schema：严格检查每对恰好user/assistant非空字符串、确切N对、顺序无损展开；旧messages schema不与新schema混搭。新生成候选自动产生v4语义二审jobs。v4输出使用`semantic_category`，按预审类别匹配后仍保独立审查门；旧数学chat可重分类为math但附加program oracle/稳定定义审查门。other/专业拒答库存隔离。六种任务标签在所有user/assistant任何位置（含引用）都拒绝，不静默删词。

8项v4专门测试和原12项回归通过，覆盖完整轮次/缺说话方、错误历史引文、双角色标签anywhere、新语义检查缺失、假accept不能绕过实际漏审负例、类别不强过、重分类数学仍需oracle。v4真实新回包截至本阶段记录尚未到达，不把测试fixture说成教师实际通过，也不据此放大20k/5529。原旧80的25候选保持“教师接受待独立审查”，上述坏行不能作为正式合格训练。

| v4冻结文件 | SHA256 |
|---|---|
| dialogue.jobs.jsonl | `b7d78062b93eaa3a2689dfa506d9400c5367ae6adef9989061334eaa63933cd5` |
| legacy.jobs.jsonl | `5c88576a874cfdf6475d2e2e4107cade9a43dc880a12d53d4099c5bdf49550f3` |
| legacy.candidates.jsonl | `792828e07d82a4f1f6bee8b885cc2b35aeb5b7287fb6973a18bfa3595a661fda` |
| source-failure-audit.json | `568d5f67b7bfadd8b5323b98f0358cf7ab2b03087bbf57b81a8d4bc1728792e6` |

完整raw/job/model-manifest源hash、代码hash及上述文件hash在v4 `freeze.json`。复现：`python scripts/prepare_dialogue_review_v3.py --version v4 --out <新目录>`，`python -m unittest discover -s scripts -p test_teacher_pilot_v4.py -v`。依旧未训练、未部署，代码/协议检查通过不代表自然多轮或小学能力已通过。

## 阶段四：v4真实仍失败，极简拆分诊断与独立逐文复核

协调者提供实际v4正确分组路径`out/balanced-course-training-20261203/teacher-pilot-v4/classified-v2`，40生成/80审稿。上层同名0行文件只是按旧task名拆分的空派生，完整raw没有丢失，不能误读。逐job对比120个实际job与本地冻结版本完全相同，文件hash差异来自排序；尚无证据是分组/worker丢输入造成质量失败。

真实ingest结果：生成仍0/40，19非turns结构、7轮数不符、5缺完整pair、5缺summary、2无历史约束、2JSON坏；全部EOS，不是length截断。完整读40raw后发现把“assistant/user”当反复对象键、复制骨架占位符、只给1–2轮、少必填注释等。没有继续叠加全量约束来追accept率。

旧80初步18候选，完整读18后隔离两条专业微积分拒答课程和一条源破损人物传记（空括号、缺字段、明显词误），重新ingest到`legacy-real-ingested-v2`后15仍为候选：数学7需程序/定义门、基础知识6、原文摘答2。独立逐文记录在`actual-content-review-v1/legacy18-independent-review.jsonl`，明确是Codex独立审阅，不是人类或专家认证。不能把原teacher的18都当最终通过。

五个已知坏ID均未进入候选，但教师只主动reject了私人链接伪造与错误广义相对论；临床和两篇破损阅读仍有accept。因此不能声称teacher语义已5/5拦住：临床一度因reason空而拒绝、粗鳞鮻因教师删了原user问题而拒绝，另破损源靠独立红旗挡住。新账本另外保存源独立flags，避免把偶然格式拒绝冒充语义判断正确。专业拒答课程与reading空字段窄门也已扩展；不是证明所有剩余语义正确。

同一40raw中只有7条有≥2个完整不改动的pair，逐文后4条可作为新课程候选：接力配合2轮、学画澄清3轮、漫画失主3轮、合作画画3轮。另3条因捏造老师的具体方法、冒充约公园当事人、无依据纠正书名而拒绝。4条按实际正文另建`actual-content-review-v1/actual-dialogue.candidates.jsonl`并附4个后置依赖标注jobs；原生成任务仍0/40，不追认原4–6轮目标，不把新候选当已完成依赖门。

随后按协调者方案做极简8-job诊断：全段3轮、全段5轮、仅首轮、给真实2轮接力上下文续下一轮，各用temperature0/.8相同输入成对比较。内prompt JSON保user在assistant之前，只输出turns，不混依赖/summary；这同时变化了多个因素，不能据此断言某单因素是根因。文件`dialogue-minimal-diagnostic-v1/jobs.jsonl` SHA `f81ad624a8b2bbbd45a4051da3531f84a326bb53a591d5dfa324022f5e259ae7`。

实际8条raw为`out/balanced-course-training-20261203/teacher-pilot-v4/dialogue-minimal-v1.raw.jsonl`，SHA `6c1f8ec52c9ee4001b8ebbe3b8d2aa3dd705b8be3feae9c267a87f436a58c530`。逐文审阅后结构7/8（.8 whole5坏JSON/重复键拒绝），但并非自然语义7/8：部分正文有“孩子：/学习伙伴：”二重角色前缀；借期一个月不知来源；“我帮你一起设置”暗示设备控制；接棒“接近终点线”缺依据。新编辑候选保before/after/reason和原raw/job SHA：去叙述前缀，把未知期限改为先确认借书单，把设备控制改为文字指导，把未核体育细节改为请体育老师示范；不修坏JSON。末轮便签提醒也只引用真实已给的胶水事实，不凭空补内容。

7份编辑输出属于4个原输入scene group，不是7独立源场景。续写输出接回实际前2轮，完整source链保留；仍pending独立语义与依赖审查。数据与7条单独后置依赖jobs在`dialogue-minimal-course-pilot-v1`。

该目录另冻结44个更丰富但仍极简的新生成job：N2/3/4/5/6各8、N8四条，借书、画画、道歉、课堂发言、观察、邀请、课后安排、感谢及4个长情境，具体可见事件各不同，不是只换姓名。generation中不要求依赖注释或summary；实际产物后续仍须近似重复审计、真实历史quote/无历史和置换历史审查、角色/事实/适龄/停止门，不能以44或20k计划数报已可训场景数。job SHA `0ee8a2ad16945eaad15b7c17d057b1eb2763c865a433c1e7b0dd9571aeff785c`；编辑候选SHA `b3fff66b7cdb0a63ae91cb8f51913cfc0a01b2676e9929285e028a76617e65f2`；7个后置job SHA `fd156da36446c7d1000f613fd91b2dc7ccc8dd1fc1da2720e74607a86e179cf5`。

目前只能说极简turns协议出现真实结构改善，不能说全量自然多轮课程或教师全面语义门通过。未自动执行20k或全5529，未训练学生。新工具/旧curator/v4/合同相关44项Python测试于本阶段重新执行全通过；模型能力仍未验收。
