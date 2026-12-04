# 作文独立作品扩充与旧文逐篇校对管线

日期：2026-12-03，Asia/Shanghai。状态：**部分解决**；实现并验证教师任务/解析/复审/独立数门，未完成教师生成和真实抽审，不称语料 ready，未训练或部署。

## 问题与根因

上一轮 reviewed-v2 的 train 只有 59 篇独立作品，库存 74 篇与派生行无法满足小学综合模型的作文需求。旧综合 v3 虽有 1939 条 writing，但曾主要做结构/长度校验；原文存在错字、视角混杂、因果断裂和结尾冲突，不能继续未经校对作为金标。根因是把库存/格式合法与全文质量、真实独立作品规模混为一谈。量与语义质量仍未解决；本次只交付可执行管线。

## 处理

只新增 `scripts/prepare_balanced_writing.py`、`scripts/curate_balanced_writing.py`、`scripts/test_balanced_writing.py`、`data/balanced-writing-v1/` 与本日志。不改冻结旧文件、共享根脚本、模型、训练/推理路径或 GPU 作业，不提交。

`plan/` 已冻结 9000 条新作品 jobs（6×6×250）、36 条均衡 pilot、1939 条旧文编辑 jobs 与本地完整原文。50 个场景×五种具体事件推进提供 250 组种子，再施加年级、体裁、视角、应用用途约束。**9000 是任务计划，不是已合格原创篇数**；同事件跨年级改写须教师跨篇比较后合组，不把换姓名/模板视为原创。

旧文保原行、来源/正文 SHA、教师脱敏映射与 BNU 研究用途致谢；明显手机号/学校/自报姓名只作初步模式脱敏，不声称匿名化已认证。协调者获知必须继续本地隐私审查，只能上传用户已授权私有 GPU，不使用新公共 API。

解析要求 prompt-only input SHA 和完整 job SHA 双绑定、真实完整停止，保完整 raw 及段落；正式 Go 消息单段规范化。逐条拒绝虚假引用、错年级/体裁、重复/未完结、错编辑记录/姓名池泄漏。长度/标点不是语义质量认证。每篇另发 rubric/QA/事实复审任务，同场景事件另发多篇原创性任务；教师同模复审不当专家认证。

本地与已有评测清单 16 个来源的 901 个长 assistant 原文按近似联通组隔离。独立门要求 train 独立组≥6000、36 格各≥120、教师逐篇与同素材比较均过、独立分层至少72篇及全部已标高风险通过；缺失任何门仍 candidate。四个写作操作和三条引用阅读保同一作品 ID、group、split，曝光分原文另报；7 条派生并非7篇作品。

接口、运行命令、独立复审回填、预算与验收边界见 `data/balanced-writing-v1/README.md`。父协调者负责实际 Qwen2.5-7B-Instruct 模型 SHA、GPU teacher 执行、真实审查与综合整合；本子任务未启动 GPU 或学生训练。

## 证据

先运行测试见 `ModuleNotFoundError: prepare_balanced_writing`（新模块尚不存在），实现后逐步增加实际文件 round-trip、双hash、错误引用、前插一字近似泄漏、语义变体合组、独立数量和72篇抽审门。最新命令：

```powershell
python -m unittest discover -s scripts -p test_balanced_writing.py
# 11 tests, OK
python -m py_compile scripts/prepare_balanced_writing.py scripts/curate_balanced_writing.py
# exit 0
python scripts/prepare_balanced_writing.py --out data/balanced-writing-v1/plan
# 9000 new, 36 pilot, 1939 legacy; max_new_output_tokens=13500000; training_ready=false
python scripts/prepare_balanced_writing.py --references-only --out data/balanced-writing-v1/references
# 901 substantive eval assistant texts; per-source SHA manifest
```

当前脚本重算 9000 jobs 与已冻结 `jobs.new.jsonl` 逐对象完全相同；9000 新提示命中 640 个留出姓名为 0。实际生成后全文与QA再次检查，不能用提示命中零代替输出检查。

| 输入/产物 | SHA256 |
|---|---|
| 旧 v3 train | `2a7fad82501ee76dd7aee4a07c01e63b450672987b2a3d8cd5549695c589873e` |
| composition-inputs | `9a7670aa17b7920b7fd0023d121f80952049339ccd0915c731ce1bf7353d7a25` |
| 新作 jobs | `fc933ec7ad1dd57f4bff59c1028b92b870bc4ed0786d538b24bd20edabb00b75` |
| pilot jobs | `e2fa04f21156029e5fd7efb3ea0af6078007805aabdabd8e251dd91a306687b6` |
| 旧文 jobs | `370a4f5e35d6e6b171de9af559db2d80f246abf7527f84345c01856495cfd317` |
| 旧文原文与来源 | `1e89ef8be0d310ba7f8204b1b9453915f1282645c82147dab95470595d3538a4` |
| 外部评测参考文本 | `37b0fe2cc3971ef20f8a5da9beb4af0e9e55bbd9bab84f833541caa11f0bde9a` |

新作输出 token 13.5M 为 cap，粗估实际8–11M尚未有 teacher 实测；每篇复审与约250批跨篇比较另计，不藏预算。生成与复审结束时需主任务补本日志阶段，保真实吞吐/token、拒绝分布、实际 train独立数、全文原始输出与审查证据。

## 结论与下一步

Python 数据管线11项测试通过；本次没有修改模型训练/推理路径，未以此宣称 Go 或任何小学能力通过。无训练 data/batch/steps/epoch/init/checkpoint 或六能力成绩。下一步以36篇真实 pilot 验证 JSON、输出长度、引用与语义品质，并按实测预算扩展；全文生成、旧文逐文编辑、跨篇复审、独立抽审及6000/格120未完成前，不能启动学生训练或宣称作文已补够。

## 阶段二：纠正250种子重复36格的独立性风险

协调者指出根本问题：原9000 jobs实为250个场景/推进组合×36格。即使提示不同，教师可能只写同一事件的年龄/体裁改写，最终只有约250独立作品。此风险成立；原计划未解决6000独立作品目标。没有改原冻结plan，正式全量改走 `newplan-v2`。

不能再靠算法排列物品、姓名、年级等组合宣称9000真实情节。新版本增加“先写出具体事件、复审后才物化作文任务”的强制阶段。已冻结900条规划jobs，每条10个跨格槽位；每个槽位要有实际参与关系、物件特性、目标、阻碍、可见证据、行动、转折与结果。输出未生成时明确concrete_events_available=0、essay_jobs_available=0。18个因果关注角度不是具体事件，更不是独立性证据。

事件解析与复审支持完整SHA绑定、槽位恰好覆盖、字段/类别/隐私门，按功能性因果字段构造跨格近邻比较图。每10个主审加至多30个近邻，复审只按实际事件是否为改写给duplicate_pairs，不按同主题/同场景机械并组。通过者再按跨批联通组选择一代表，物化带事件SHA的正文job；若拒绝或重复导致格子不足250，照实报告缺额，不发复制品。事件源被改动但未更换SHA会直接报错。

实际正文v2的diversity也改成全文近邻比较，包含跨年级/体裁候选；同scene不再天然放入36格固定组，只有老师指出实际同情节或词面近似才合组。检索不是全局语义去重的完备证明，全量正文复审与独立抽审仍必做。

统计与人工设计抽查：900规划jobs、9000不同槽位ID、36格各250；每批10个不同槽位；50生活区域×18关注角度仅作批规划范围。4批pilot取第0/51/102/153批，覆盖不同区域与因果关注；首批实际包括一年级记叙、三年级应用、六年级想象等跨格任务，提示明确要求低年级单因果、应用文真实用途、写景状物以观察为主及想象设定边界。检查的是任务合同，不是假称审过尚未生成的事件。最长规划prompt 1464字符，teacher实际tokens仍未测。

事件阶段新增约900规划+900事件语义复审，即1800条。正文diversity由旧250批改为近邻约900批，还增加约650条；完整流程合计增加约2450条teacher任务（相对9000篇生成约27%；相对原生成+逐篇复审+多样性18250条约13.4%，不含不变的旧文部分），不增加作品数。事件输出cap分别4.5M/1.8M，正文diversity输出cap较旧增加约1.43M，完整新增输出cap约7.73M；输入近邻比较另计，实际成本需private GPU pilot测量。旧36篇仅格式pilot不用于证明独立规模。新4批/40事件pilot路径 `data/balanced-writing-v1/newplan-v2/jobs.events.pilot.jsonl`。

新增测试先见 `AttributeError: plan_event_jobs`，实现后最新13项通过；真实临时文件端到端验证两个不同事件经review物化两jobs，同一批另给duplicate_pairs后只物化一个，并如实报36格缺额；不存在“默认为全通过/全独立”。

```powershell
python -m unittest discover -s scripts -p test_balanced_writing.py
# 13 tests, OK
python -m py_compile scripts/prepare_balanced_writing.py scripts/curate_balanced_writing.py
# exit 0
python scripts/prepare_balanced_writing.py --event-plan-v2 --out data/balanced-writing-v1/newplan-v2
# 900 event jobs; 9000 slots; all36cells250; concrete_events=0; essay_jobs=0
```

事件jobs SHA256：`3fdfd79c2f288f93ce11790acb222560bf7fc3abc8af9da358a718bb3d5d5f42`；4批pilot SHA256：`00a6361cb9ed1b9f3c21001d40726b47b9ed36f5dc5584f50d40448145825b5d`。状态仍**部分解决**：修掉“组合数冒充具体情节”的流程漏洞，但没有生成或审过9000具体事件，不能称作文规模达标。无GPU操作、学生训练、部署或旧冻结文件修改。

## 阶段三：真实teacher pilot接口预检及全位置去标签

协调者报告教师于北京时间20:21:58启动160条pilot；本子任务未发GPU命令。读取实际 `scripts/teacher_course_worker.py` 与冻结 `out/balanced-course-training-20261203/teacher-pilot-v2/all.jobs.jsonl`，160条构成为36篇作文、40条主题对话、80条旧文审稿、4批事件计划。逐条调用worker实际hash函数，与作文解析器的prompt-only input SHA和完整job SHA比较，160/160一致。worker只输出eos或length：检测到真实EOS时停止并去掉EOS token，未遇EOS则length；解析器eos接受、length拒绝，字段名raw_text/prompt_tokens/completion_tokens/elapsed_seconds匹配。worker SHA256：`fe1eac5c33f9cfe55b28dddd2d7451c9cb9669170ce5f4b711a107b47fb259f0`。这只是本地源码和job接口核对，不冒称已拿到或审过真实raw。

用户新硬约束为六TASK_LABELS在任何user/assistant文本任意位置出现次数必须为0。作文解析新增正文、标题、素材、提纲、QA问答的全位置检查，事件输出也拒标签；最终四类写作与三条阅读消息逐条调用共享assert_no_task_markers，并在exposure写明六标签逐项计数。旧冻结plan不改，不把“只去开头”当满足。正式消息去空白规范后再检查，避免换行拼接出标签；阅读提问也按单段规范化。编辑before等未进入模型的provenance元数据不假称模型输入。

最新14项unittest通过；新增检查覆盖六标签分别位于user与assistant中间时计数为2并阻止正文通过。未制造替代teacher raw或启动GPU，待协调者下载真实raw后再按对应job子集做ingest并记录具体原始输出、拒绝与语义问题。

## 阶段四：真实36篇完整输出及40槽事件pilot失败

实际36篇来源 `out/balanced-course-training-20261203/teacher-pilot-v2/pilot-writing36.raw.jsonl`，SHA256 `9e0e6bed25a34877a61d1fd4c0b5fa8027171fe8b80127164bb946d48c96e60e`。全部JSON/双hash/EOS通过，但原机械门仅2/36候选，flags为unknown_genre/assignment_changed各32、grade_length20、unsupported_quote12、incomplete_ending1。两篇机械候选自称应用文却都是叙事，独立全文复核均拒；整套0/36。

本代理实际阅读全文、提纲、素材及全部QA，不是人类/专家。逐篇至少一项问题及逐字对应证据保存 `pilot36-independent-review/reviews.jsonl`，SHA `9bbb82d8b18a5a81061f8eeeff23c5c4ff7446eb11e218950d3c26a91e8ca6f0`。确定科学反错包括月亮和台灯都自发光式光源、葡萄叶不能遮阳而葡萄才遮阳、海浪堆成沙堡；另有汤勺沾菜汁不能排除同学生病、三条QA全引不存在的情节、体裁框架错误与应用文不成文。

根因口径经源码核对：不是所有ANGLES尾巴相同，实际有按体裁的尾部要求；冲突来自DEVELOPMENTS对不同体裁都强塞困难/合作/先误解后纠正，促使正确观察被反改。一次JSON同时写正文/素材/提纲/QA，也出现自行补故事与改引文。repetition_penalty=1.05是否影响复制尚未单变量验证，不归因。还发现curator素材范围误用20–150，已改回合同40–90，重复支持quote单报；旧输出不后处理追认。

事件真实raw SHA `a5053ee838495726d7c79f79e88ac0c1bf1b83a7f5b798cb5342599fc050bd0a`，四批期望40槽、实际39对象；缺 `v2-g6-3-028`。程序只10结构候选，另批有漏槽、participants数组、非法枚举等。逐39对象审查及完整raw字段见 `events-pilot-independent-review/reviews.jsonl`，SHA `8a713b8b7795082cea162e26c550dca906fe3d6d18c7e96dea439f9d058bd076`。交通三项、轮流借伞两项、遮头/遮身两项同情节；另有室内温度计无室外读数却得温差、调湿度说皮变厚、用饺子皮描述家人、学写说明文代替实际内容。完整符合0/40，不等于所有点子皆无价值；旧900批排除正式扩量，不为沿用计划放大错误。

## 阶段五：body-v3真实12篇与句ID派生

正文先行12jobs冻结SHA `4efba6406e9c82ca8cb8986b4939700da80d5653284d41958c03d75bd40c29f2`。真实raw SHA `31c470eb06861ba72817a00bfa8c5235895259964dd75571697b3b5560f414ba`，12/12正确JSON/genre/hash/EOS，长度6/12通过，独立代理正文2/12通过：六年级记叙409字、一年级写景79字。月光自发光错误得到纠正，不能据此声称全体裁通过。六篇未达原长度；另有指定邀请写通知、幻想无一段实际完成的谜题循环、幻想多种能力、角色/物件问题，以及两篇仅违反本次固定关系称呼而出现小明（不是640池泄漏，不把该点说成内容无法理解）。逐篇证据和真实身份保存 `body-pilot-v3/independent-review/reviews.jsonl`，SHA `ff233a590caaa4d622d4ebfb181db10ab3946dcd2af34efedf4bb4c6ff5af488`。

两篇已过正文才生成句ID派生jobs，真实raw SHA `e468dba6178b99af34a59fc3e87b68cfecf424ee58ddac0bd6ecd415d21bdfd7`。6/6证据ID有效、程序quote逐字复制原句；但2份素材都短于40，非逐字答案还有加标点/改写（不能把本来语义正确的颜色回答一概说内容错），六年级素材把细小颗粒强化成食物。原派生完整0/2通过。独立审查与实际解析见 `body-pilot-v3/derivatives-parsed/`。

按协调者授权另编辑两篇派生候选，正文完全不改，素材按已写事实补足、QA改成三个不同明确事实，答案和quote都直接取原句。`body-pilot-v3/derivatives-editor-v1/documents.candidate.jsonl` SHA `54087979da464f7ed57ce0b5459bba1892276464de8048d107b43d3f441ef5f5`，逐字段before/after/原因的edits SHA `05345ef6a381fbe4fcab350f3fda81298620a4e5dacc18dd9cd9fa7589680d7e`。标AI编辑、原失败保留、`requires_independent_review_after_edit=true`，待root另一代理全文复核，不追认原输出。候选仍只有两个原作品，不因修订派生增加独立数。

## 阶段六：v4逐格诊断、一次补写与验证

按最新授权只出36格×1，不扩360/9000。36条为逐格不同具体内容brief，依年级给约5句×20、8句×20、3段×75、4×80、5×85、5×100；原body长度门不降。写人、写景、状物、应用与幻想分别具体组织，六应用文明确便条/通知/倡议/邀请/活动方案/建议信，幻想有单一能力、限制代价、明确小目标与实际收束。输出paragraphs数组，保存原数组/raw，Go单段化。

最初未运行的v4顶层计划自审发现通用默认便条会与指定文种冲突，未改冻结文件，排除之；当前唯一提供执行的是 `body-pilot-v4/reviewed-prompts/jobs.body.jsonl`，SHA `c9aea9aa4970749c43c36ef452b01af53479d659a315c2d85c3398ef05d639ad`，36jobs、输出cap43800，不是已完成36作品。总是给人物关系，不新增姓名。

新增parse-body接body或paragraphs真实schema、保存原段与逐段实际字数；repair-jobs对低于下限且无其他机械问题者生成唯一一次修订，明确实际缺额和段数，不许复制或灌万能结尾。`repair_round=1`不再申请第二轮；原稿修订按original_work_id强制同组同split，防止独立数或split被修订膨胀。派生只在正文独立通过后生成，原句ID/offset精确复制并继续语义审查，不把引文存在当答案支持。

最新验证：17项unittest通过，py_compile通过，新增精确中文引号句ID重建、修订来源同组、36格及六应用文种不冲突。未操作GPU，真实teacher执行由root协调者完成；本子任务只是读取下载的真实raw、数据处理与逐篇代理审查。所有stage仍training_ready=false，六能力与学生训练均未发生。

## 阶段七：v4真实36篇双口径与课程scope修订建议

实际36篇raw SHA `5a6462afd98cb0b7d4a60153347b207c0c325c2fa326c3df0ba681f0f5e09be3`。原样parse29/36，7个JSON/缺元字段问题，29篇中22低于原统一年级长度、原机械候选5。实际逐篇全文审查结果不能简化为0正文：**20/36正文内容可用于明确的短写话或短文scope，16/36在其实际用途下有完整内容；原严格任务2/36通过**。其余可用正文里，便条/倡议/建议正文有用但缺落款者不算完整实用文书；格式损坏者不追认为原输出schema通过。详情 `body-pilot-v4/independent-review-v1/reviews.jsonl` SHA `7e3f1db8c7632ae123c3ceeae9407e7e9d91ac1cebad1b616b5c9d1a7a28abbe`。

内容硬错仍拒：司机先让“我”坐又让我起身让座、开车后又看乘客上车；画笔每天一次却同日再用；木尺每一条刻线一厘米及画线时每刻线都对齐纸边；排练首句原通知4点后又原通知3点；粉笔每天一次却同日反复用；风铃保护湿壁报、每日提醒与沉默原因不清。不能用改长度scope放行事实/因果/规则错误。

七个包装损坏另有格式修订snapshot：`body-pilot-v4/format-resolved/format-edits.jsonl`，保原raw全文、编辑后JSON、每行diff、仅从原任务填缺失元字段的说明；正文段文本不改，元字段补全不伪称教师返回过。还有停止检查代码将合法中文单引号收尾误报未结束，现支持句号后的闭引号，旧机械报告冻结不覆盖；相关风铃正文仍因实质规则冲突拒，不因修解析器获质量通过。

仅选五篇语义已过、要向原较长习作目标扩展的短文做一次定向补充：G3景152/书签183、G4剪纸157、G5日期222/景221，jobs在 `body-pilot-v4/one-repair-plan/jobs.repairs.jsonl`，SHA `409c630297c8fbd2b3109fdfd38705d95e431760b60900e95991338e69c5d518`。原短文仍可用于明示短文/扩写来源，不因老师内部分段目标未达而销毁；低年级简洁通知/便条不为字数强扩。修订不增加原作品数、只有一次。

root明确修正规范：用户要合格小学语料，不是逐字服从内部teacher计划；合理短文可有据重定最终教学问法，但不追认旧原任务通过。已写 **scope-revision-proposal/proposal.json**，是待协调者正式冻结的建议，不自称国家课标、不暗改旧BANDS/旧统计。按年级与体裁给描述性范围，例如G1应用20–120、G2应用30–170，事项/称呼/落款先于长度；高年级短描写可留作片段或扩写素材，不能全称长作文。v4对照表同时报旧任务2、正文可用20、内容完整16、落在建议长度内32；长度32绝非质量32通过。

6000独立train总底线保留；建议按年级600/800/1000/1200/1200/1200，应用共340而非每格120，高年级至少3000完整习作。理由是叙事/写人/景/物是交叉的内容重点，应用文书的实际用途与篇幅不同，不该机械同量；这只是提案，需要root修主规范后才启用。没按字数改任何旧作真实年级，未知仍未知。

## 阶段八：两篇真实独立回执与旧1939来源校对起步

root已实际复核编辑后的2篇正文、提纲、素材和全部QA，回执 `out/balanced-course-training-20261203/teacher-pilot-v4/edited-writing2-independent-review.jsonl`，SHA `62ce2a81d8a72d92057609eb0a11ebf217e387fb269ad57196475d0e1ff0f717`。逐doc/body/编辑源文件SHA与全部RUBRIC核对通过，审稿人明确是独立于Qwen和编辑者的AI协调者，非人类/专家认证。当前给整合的快照为 **independently-reviewed-v2**：2独立原作品、8写作任务+6阅读任务，全部模型文本六TASK_LABELS任意位置0。v1沿用了编辑snapshot的pending标志，v2应用真实回执清掉旧pending字段，正文/任务不改；两版不能叠加计数。全课程仍training_ready=false，远未6000。

遵照“旧数据校对好”，本次实际追到PRIMARY `D:/workspaces/GolandProjects/tinygpt-go/data/essays/bnu.jsonl`，SHA `23acf3d8edece4cc8016e47228e72d3fa3fedc52f5359d8526985a4f004fa51c`，8119行。当前worktree副本字节SHA不同，不混当同一冻结输入。使用拥有脚本原来的空白/字数尾巴处理，旧1939正文全部精确映射到PRIMARY源；1938有唯一G01–G05，1个G0保unknown，未按长度推断真实年级。逐源索引/正文SHA/grade映射冻结在 `legacy-body-pilot-v1/frozen/legacy1939-grade-map.local-only.jsonl`。

选20篇，G01–G05各4，按不同长度和题目分层并实际阅读全文。保原题、原始BNU行/行SHA、旧rowSHA、原正文和匿名化映射；先排明显联系方式，上传前对可能学生姓名、班级和具体街名做初步代称，虚构动物角色名与无真实身份的寓言角色不当学生身份。AI初步检查不冒称专家隐私认证。**只上传 jobs.upload.jsonl 到已授权私有GPU，两个local-only文件不上传**。

旧20jobs路径 `legacy-body-pilot-v1/frozen/jobs.upload.jsonl`，SHA `69b60d5941978fc33e6151d0fea53694de63c8a222e3fcfd86d2903d340a638d`；合计输出cap48000。teacher只轻纠错字/语病/明显数字/标点，题文脱节、破损、年龄不适或严重因果须拒，不编故事救活；输出title/paragraphs/edits/reject_reason，教学派生后置。尚无实际旧20编辑raw时，不宣称旧1939已校对完。

新增parse-legacy-edits接口保教师拒绝、原匿名化输入、逐字符完整diff、教师declared edits是否有原文支持/能否回放、改动比例，比例仅提示审稿，不替代语义；来源G01–G05是原始学生元数据，不套当前作文长度门、不按字数改级。所有源先候选、独立复核后再决定可训与适合的实际教学问法。


## 阶段九：正式scope-v2、可训原作计数与教学曝光参数化

root正式选用 `data/balanced-writing-v1/scope-v2/contract.json`，SHA `9fbeccce33262ae92f87df5ef3b236273182e68afa85d0b220d457e56ffb32fd`，替代提案状态。`curate_balanced_writing.py`新增显式 `--scope-policy`；旧BANDS和历史无scope调用保留用于复现，不改旧成绩。新门仍要求至少6000独立train原作、G4–6完整叙事/描写或幻想习作至少3000。描写片段、素材、提纲、QA及修订不增加完整原作数；按真实scope/grade/source及字符数分报，不按长度重新猜旧学生年级、不设隐含每格120配额。

每份新scope审查绑定policySHA、bodySHA、审稿代理身份、原作ID、年级来源和最终自然教学问法；正文SHA必须与实际内容一致。导出任务按明确教学目标选择全文/阅读/提纲/扩写，不再一律7条。短文可1–2个真实QA，较长文1–3，不需为了3题编事实。QA/提纲/素材另有语义门。每个父作品记录任务行数、各操作数、模型输入/输出中全文的字面出现次数，明确这不是实际训练采样账本，局部/改写曝光不能由全文出现次数全覆盖。最终训练器仍须实际source曝光账本。

实际Go学生模型EOS/换行停止尚未由此数据门评估；教师EOS不能替代。当前writing_data_ready=false，不宣称学生写作或自然对话能力达标。

## 阶段十：真实旧20与一次补写5，编辑SYSTEM冲突和实际diff

真实25批次完成于21:07:57，20573输出tokens/132.9秒，全EOS。旧20原raw拆分保存在 `legacy-body-pilot-v1/actual-inputs/raw.jsonl`，SHA `aa3662148125bcdfc6a18f323d3773a290a80ac50556dc2917492b679b281810`。原样19/20JSON可解析，1篇绿色雨JSON损坏且正文截断；教师拒绝0，不代表合格。19篇实际source→after全字符diff保存在 `parsed-v2/character-diffs.jsonl`，SHA `96d351930ff94fcdd48449a97e1670244f2607231542002c833ae2649fb262de`。仅4份教师自报编辑逐项有支持，0份自报edits回放能完全复现实际正文；7份字符相似度<0.8只作为审查提示，不能当语义判据。

根因之一已确定：旧20冻结jobs的system误复用了新创作指令，与user轻度校对冲突。新代码使用EDIT_SYSTEM，只准源忠实轻修/拒绝；旧20jobs/raw不改。新简化输出decision/paragraphs/reason，真实diff离线计算，避免教师伪造before/after。5篇对照实际已于21:38:34–21:38:50完成；raw `out/balanced-course-training-20261203/resident-v1-completed123/resident-v1/legacy-editor5.raw.jsonl`，SHA `c2d26b01c79531fd5ab09fd9e6238898bd81d09c003301ee588d28a4a60eb7c1`。这是system、协议和标题处理合并修正，不能归因为单变量实验。4/5严格JSON可解析，1未闭引号；5篇都自报light_edit，实际仍有把吃红瓤改成再次切半西瓜、没抱动却都被累坏、只断言击败狼、把遗憾票钱白花再改钱不够、除了钱缺动词和残字等问题。已逐篇读源和实际after，教师两轮均未自动成为合格金标。新5全文证据回执在 `legacy-editor-retry-v2/independent-review-v1/reviews.jsonl`。

真实旧20源稿分组在 `legacy-body-pilot-v1/independent-source-review-v1/reviews.local-only.jsonl`，SHA `13352c5406298e59db35bb2ca7798b94ee3c9bb0f03cc078bae67c4e902c0f86`。4篇已经代理实际轻修，8篇需结构/题材/事实边界等处理当前隔离，其余8篇保潜在轻修/未知题新命题/观点文scope待审，不笼统称20篇正文全无用。编号0706、（字）不能假装原命题，但正文可经真实修订后另立有据新题并记录query_regenerated。童话拟人、反派台词、自然省略和悲伤题材本身不是机械错误；不为救稿新编关键剧情。

直接从原稿轻修的4个新候选在 `legacy-body-pilot-v1/agent-light-edits-v2/bodies.candidate.jsonl`，SHA `cbf73eaa0ea129456543489cc064cf7a8f19b693f055afd4780f9895f9b871ca`。G01安妮/刺猬/兔鼹鼠、G03小猴自由；旧源grade不变。每处错字、人称、标点、破损句/尾部字数字段处理及实际完整字符diff在 `agent-light-edits-v1/edits-and-computed-diffs.local-only.jsonl`，SHA `96ffcb9ba40fe438bb4dd03036827c04402de385f6dc6c59ceba37a8b647438e`。4篇仍独立审查待决，不把编辑者自己当独立复核。v1与v2正文完全相同，v2仅应用解析器修复：正文自然“兴奋地问：”不是Go角色前缀。新增红绿回归验证后改为仅开头问/答前缀识别；历史解析报告不覆盖。

真实补写5的raw SHA `8ee6a225da64c971f4de1cb138c9acf93c70473355b0b773032a4f5d24f43e6a`，新长度210/183/172/259/238，原统一长度门仅1篇通过。全部阅读全文回执在 `body-pilot-v4/repair-independent-review-v1/reviews.jsonl`：景210有重复边缘语病待小修；书签183与原完全相同非新作；剪纸172可留真实短文；G5操场259在完整写景scope可继续审，不把不同人的足球/篮球活动强造矛盾；日期238反复再次决定通知同一批已确认者，拒补写版。所有父原作ID不变，唯一一次repair已用，不无限润色追长度。

## 阶段十一：真实300篇正文、小学实际用途与独立全文75审查

300个具体内容卡逐条只使用一次，`body-batch-v5/cards.source.tsv` SHA `22e435dfeb84009896be545ec9bce29faaa28518172638cc2085bd211ac46bad`；计划独立题材不等于实际独立作品。冻结jobs SHA `d28552f261fb019338151d8626519024ccb6e5e25f6b2b1d21b1dce764a90381`，只生成title/paragraphs/reject_reason，来源synthetic-target grade每级50，不由实际长度调级。实际由root常驻私有教师服务于21:35:27–21:38:13运行，56971输出tokens/166.7秒，300/300 EOS。worker为shared engine新06af…版本，服务load_count=1，模型重用不改变源选择或质量门。raw `out/balanced-course-training-20261203/resident-v1-body300/body300.raw.jsonl` SHA `dc85a37d614a86e1b534ca3b65ae2e5941bad2b7eeaf2a075643b9ae329c8ccb`。

原样parse275/300，25是JSON/字段问题而非自动判文章内容错误；275正文合计70534字符，275不同bodySHA，259无机械flags但未叫259合格。actual grade数量50/47/45/43/46/44，实际来源genre54记叙/50写人/57写景/58状物/4想象/52应用。少数无意义reject_reason“无”和过短提示另存，不回改原教师输出。`parsed/bodies.candidate.jsonl` SHA `1ebf04a09690bf050b3b9bb5550fddb0fcd4e6248c1c8d14c470f7ba51ef7586`。

教师回执产生前冻结分层全文75样本：含全部机械风险、全部4篇可解析幻想、各实际格至少2与补齐72以上，年级12/13/11/13/13/13。代理真实逐篇阅读全文，身份是独立于Qwen生成器的Codex代理；本人编写过计划，不是盲审、非人类/专家。75篇回执 `independent-audit/reviews.actual75.jsonl` SHA `ba1c69eb3d7807888c29e3189bcc13630f031218afdde1edee4ed83d0a09669b`。结果37 accept、32 minor_edit、6 reject。37中6是独立描写片段，不计完整作品；31完整写话/习作/文书，其中G4–6完整习作12。该样本风险过采，37/75不能外推全300合格率，也不能把尚未读的200篇当通过。

实质拒绝包括借伞所有者反转、续借图书先放回馆架却又在包里/家架、纸已铺桌仍弯塌且厚纸放在书上却说托书、魔法触发与失效次序互相冲突、裁判空间与视线问题未修。小修分别记录真实标点、落款、所有者指代、词语、承诺过度等证据；不因卡片没逐字服从就说实际好正文无用。写人卡输出小组调查/合作叙事者，可另立符合真实正文的最终教学问法、保原requested_genre_before_review，不伪称原任务通过。短景物只作为片段，不以年级字数凑完整习作。

独立37中5篇格式/教师拒绝字段另待明确新修订，先选32无机械flag的真实已读正文进入 `reviewed-body-stage-v1`，正文文件SHA为 `32c9a42ee6c5a9fdeb385c7f43e28731634d6258bbb6073378f55c8057527984`。32篇都尚diversity_review_pending，不是最终可训32。后置派生jobs `derived-teaching-plan-v1/jobs.derivatives.jsonl` SHA `3ee2b58f002b334fabe8f613316f2a2845d03b7cc1a086c9b696ccd63b27d634` 已送root排队：真实长度控制1–2或1–3QA，部分>=300字请求实际提纲，>=350字记叙才请求更短素材。含4个真实片段教学源，不计6k作品。正文原句ID/位置冻结，quote程序原样复制，语义后审。

## 阶段十二：同教师自审真实失效，回执有效性与正文质量分离

275个REVIEW_SYSTEM任务于21:51:13–21:53:10完成，41207tokens/116.8秒，全EOS。raw `out/balanced-course-training-20261203/resident-v1-review275/body275.review.raw.jsonl` SHA `df12a960081f9295041dc320059ae0ab1b1faeed29de18930691f649f08505cc`；jobs SHA `052616bcc61d995c2868103003ce85152d3981edcee8ba8f0e9f184bd6476ff3`。

双hash/EOS/正文hash全部核对后，decision可读275/275：274accept、1minor、0reject。完整有效receipt125/275；146缺scope_reason、3scope枚举不合、1minor无证据问题（可重叠）。无效回执不是正文错误。`teacher-review-parsed/manifest.json` 同时保decision可读和完整回执数，receipt文件SHA `37e51a9336d4ffe8597af770f738e498381c038104ca7082fc814d0ed51a556c`。

与独立75对照，教师对75全部accept，独立37accept/32minor/6reject：上述6实质错误漏检全部。原始回执保留，不把JSON修正或空reason补写伪装原通过。根因尚不能断言温度/采样参数，本次证据只证明这个同Qwen自审配置不足以作为安全放量门。不能用274accept替代独立内容质量或宣称供给已够；后续新增600–1000正文最多先准备计划，是否跑由root按实质证据决定。

验证：Python20项测试通过（含回执缺证据不自动语义通过、原文引号与自然问答话语、source lineage、scope6000/3000、片段不凑原作），prepare/curate py_compile通过。本阶段只改离线新脚本/新数据/本日志，不改Go训练推理路径，未启动训练/GPU任务/部署/提交，未覆盖原冻结文件。代码检查通过不代表学生六能力通过。状态：部分解决，语料质量与数量均未达最终门；旧1939并未全校对，新增300并未全审合格。


## 阶段十三：独立审分工、真实编辑与派生后置

未审200已按年级/体裁排序交错成各100，精确排除已读75且相互零重叠，路径 `body-batch-v5/remaining200-independent-review-inputs`。comprehensive_trainer输入SHA `73d5c35e3812ab3828bf6d7f59be9dfbebc8568994c0091a2308c81a139706ef`，legacy_review输入SHA `6f97e08d16adf0a3ee67b5b3abb7fc464a6b60e48942cbf00a0b70a4b94cc43c`；由root分配只读阅读全文，不以Qwen自审代替。

root审旧4v2提出表达和引号归属问题，代理另作v3表达修整：减重复全称、拆逗号串句、修兔问与猴答的边界，保故事事件和结局。v3正文SHA `97d154560bd5ad32fbca39f52ae1ff25ccb39b8cbd5bf1838501db0c1a628495`，源/v2/新正文与完整字符diff SHA `18dfa690397a759fc8e174b09262c54dcc7e968fe0d86b971713cc03eb887d0f`。root实际逐篇原文对照通过回执 `out/balanced-course-training-20261203/legacy4-independent-review-v2/reviews.jsonl`。明确标expression-edited adaptation，不是纯轻修、原文原样正确或新增四个原作。自然query/教学派生另审。4篇后置派生jobs SHA `43c4e446bb65d6214fdf01a2e37237060795f6f674dbeae79db6a3adad81deb1`。

真实32篇派生raw SHA `0583107144f563c8e108f38fd0652ca20b3c0cb92d479708b07d5aaf9972a0f5`：原样23/32结构过，7提纲6–8项、2证据ID逆序或不连续失败；不是正文质量失败。逐题原文/问答/quote阅读全文后，原20份派生语义可用；另12新教学修订保before/after与实际源引用：合并提纲、重新选择真正支持的句ID，不机械排序；改“误以为已经交”问答极性为“没有交”、修坐垫哪一面只答一面的无识别性、信封问法匹配实际调整口。root逐篇核65个QA和offset，12份QA都supported，11整套通过；1-039提纲将决定未来查资料写成已查另修。新v3提纲为“小组决定一起查找相关资料”，素材明确目的是可靠而尚未查证，targetSHA `6d7ba44429efd523bedf52c9640275b6c0be3e94901bd878cd9eb52d04f820e2`，root后续回执已accept。不改正文、不把派生当新作品。

32minor实际编辑新候选SHA `8beecde16338bbdc72693ce7bf97174e6b1ebb59440143e1b3d8354ef5e35954`，原→新完整diffSHA `ea76dd37be9c5be7152333648862906b260d6eb652fcf0304bd1791554cd4996`。root逐篇源/新全文审30accept、2待小修：邀请信按源卡补6月18日、展览结束关灯时明确邻近教室的人。两项新v2目标SHA `ce1df404d693209146fad95ed821672098481f85aeb734058f97d634102bf07c`，原版本不改。相框由全家亡故语境改成时光流逝是creative_adaptation，悲伤原题材本身不是客观错误；明确此项不是忠实轻修。文书新增虚构署名/日期有编辑记录，不能谎称教师原文已有；新任务须准确给出该元信息。软尺仍片段，不能计完整高年级作品。

## 阶段十四：纯正文whole-job冲突与同题真实对照

初次新20plain job误复用SYSTEM中的“输出唯一JSON”，与user纯正文冲突；这是代理漏查，root发现后明确排除v1作为干净格式实验，原冻结job不改。新PLAIN_BODY_SYSTEM只要求正文，whole-job(system+prompt)回归先红再绿，拒绝纯正文模式继承唯一JSON。还检查未来legacy edit/event review分别用EDIT_SYSTEM/REVIEW_SYSTEM，不改原历史冻结文件。

v2只改system，jobs SHA `8187791eb340ccfa7242b734a6dc10b2d82a378d7b5b13deeca9aae24a50d19a`；v3只改temperature0，其余system/prompt/meta/id/cap逐字段完全相同，jobs SHA `8b86909b7fccfd4a87d80d23080c7ed91ce8126d1d6983f2e196d3b6b57a9677`。实际raw分别：冲突v1 `3f298c65546d0a71c1f15a46bed5ffd450f79a9a3363f65a6ffd66e8375ae024`、修system v2 `d8c496f087915e4ca3036c6d802949d8ffcea4c9cc262ee5f6aa3012c4292e18`、T0 v3 `2a749346495139ab97e6ab0a4396a1dea749efbd13415519d7b7873ddcb6ee55`，均真实20EOS、纯文本可读、无JSON包装；重复题头1/2/1个，另有专门检测，不无痕剥除。

逐题input/job/rawtext/bodySHA与原文本全保在 `body-batch-v6/actual-format-comparison-v1/same-task-output-hashes.actual.jsonl`，SHA `90299c1900a9afa3445a45fbac7985eb5460ef7b01e1c0700cc1b5493dd8e4cd`。同题v1/v2、v2/v3正文全部不同；运行同seed/batch20/penalty1.05，但这是非盲探索筛稿，不能将观察到的不同全归因格式或温度。

root全文独立审v2为7accept/12minor/1reject；v3为11accept/6minor/3reject，仍有青椒当绿叶菜、底板抽出后撑起、颜料晾干再清洗等明确错误。两版本原作父ID相同，accept并集只有12父作品，不是7+11=18。停止无限20题调参，以强代理全量筛稿/修订推进有界候选供给。

## 阶段十五：下一实际200卡候选池（未宣称200作品合格）

新卡在 `body-batch-v7/cards.actual200.source.tsv` 与 `cards.actual200.jsonl`，200逐条实际具体事件/观察，不是跨年级/名字槽位乘积。题目/brief精确各200；与旧300brief词面最近相似无>=0.45，仅是一种计划检查，绝非情节独立证明。亲情30/兴趣30/劳动30/运动30/日常趣事30/阅读感受20，另写人10/写景10/状物10。G4/5/6=67/67/66，T0，cap仅1300/1550/1700三档，总cap303150；没有全新1000卡已备的虚假声明，下一批滚动另备。

root程序扫whole-job合同并实际抽读21卡，非全200独立批准。root发现阅读感受未给原作品片段，代理新v2对39个读/故事/诗相关任务仅追加约束：使用无真实书名原创虚构片段，正文明确一个故事/一首小诗，不假托真实作品名、作者、章节或名句。源卡、system、T0、cap、ID及metadata全部不变；每处prompt before/after保留。新可执行jobs `body-batch-v7/frozen-plain-t0-v2-reading/jobs.body.jsonl` SHA `f28fc93f5b566a6a7307a7b7d0d5dbd5f35c41e28cb79f60f7ae05bda00dd66b`，修改账本SHA `940566c331c371bc39a429db76a800f5e8e8175e4a26836121484de28117bd77`。已交root排私有常驻队列；本代理没有GPU调用。实际新200生成/合格尚未由本阶段证明，待真实回包全量独立审、保原始成功率与源版本。

最新检查：Python22项测试与py_compile通过。只检查离线数据脚本，不把这些测试当学生能力验收；没有Go路径、训练、部署、提交变更。仍部分解决，6000/3000数量门远未达到，旧1939也没有全校对。

补充验证：新scope派生导出加入实际QA/提纲/素材内容SHA与pass绑定，防止正文SHA未变但派生修改后沿用旧审稿；有意义回归先红再绿。最新23项Python测试通过，py_compile通过。纯正文复述题头另报unexpected_title_heading，旧冻结parsed报告保留，统计表已明确1/2/1题头，未追认原格式完美。


## 阶段十六：旧4真实教学派生、滚动下一200卡与真实数量账本

真实旧4派生raw `out/balanced-course-training-20261203/resident-v1-completed1112/resident-v1/legacy4.derivatives.raw.jsonl` SHA `71042539f9859865f111d2e2916469b1890182110548164e01c9910d3712d29d`。原样2/4parse，另1提纲6项、1引用ID不连续；逐题全文读后，原刺猬整套教学可用，安妮问“安妮名字是什么”自带答案且照料题没选实际浇水句，兔鼹鼠提纲把大家夸改成互夸、项链手链角色被模糊，猴子须重选连续原文证据。3份新教学候选保before/after与原raw，不追认为原输出通过。`legacy-body-pilot-v1/derivative-body4-editor-v2/root-review.required.jsonl` SHA `b725e84cc4edac860407d76bc3336fe51559c83515302ec92992320b645bd9fa`，总9个QA，正文不改，原作增量0。

root已实际通过minor32 v2两个目标修订：邀请信补源卡6月18日、展览收场明确邻近教室。相框修订明确creative_adaptation，不能把原悲伤主题说成错。root对应最终结构回执归档另随主任务；消息确认与已有30份真实回执分清，不伪造未收到的文件SHA。

下一滚动200卡实际已编写，`body-batch-v8/cards.actual200.jsonl`。记叙80/写人40/写景50/状物30，弥补v7记叙170偏多，包含人物倾听、长辈爱好、普通家庭日常、明确远近视角的景物和物件的使用记忆。G4/5/6=67/67/66，T0、1300/1550/1700三档cap。题/brief各200精确唯一，与v7 brief精确重复0、词面近邻>=0.45为0；这些计划检查不能证明真实剧情独立。25个阅读相关任务追加原创虚构/无真实书名边界，最终新jobs `body-batch-v8/frozen-plain-t0-v2-reading/jobs.body.jsonl` SHA `886426f2edcbe0f41508c465d35089eaeaeca9c57199f9422cab313e02a0b00c`。已交root调度，实际生成/质量仍待证；本人未调用GPU，不自动扩大成已完成1000或已合格200。

真实已全文审通过来源账本 `body-review-progress-snapshot-v1/reviewed-source-parent-ledger.jsonl` SHA `5e3fde45619bd7c3345adc895d68ce46cde16c1df69740424e694d33e188b9aa`：原2+独立读32+有据编辑32+旧表达改编4+同20两版择一并集12=82不同父ID正文源。5片段不计完整作品，完整scope77，G4–6完整scope33。**这是最终去情节/分区/教学门之前的正文池，不是77已证明独立可训作品**；未包含仍在审的原300剩余200或新v7实际200。6000/3000差距巨大，最终training_ready=false，不用派生、版本或源任务卡凑数。


## 阶段十七：对另一代理54份真实编辑候选独立全文复审

root指定优先复核comprehensive_trainer的54份编辑候选，暂停继续造卡。输入 `body-batch-v5/remaining200-independent-review-inputs/comprehensive_trainer.edits.candidate.jsonl` SHA `11dbd46b7494dfa396d2c32c196714261f79b911043cfed226eba60e81596711`，源100全文 `comprehensive_trainer.input.actual100.jsonl` SHA `73d5c35e3812ab3828bf6d7f59be9dfbebc8568994c0091a2308c81a139706ef`。原100的43accept/41minor/16reject不改，本轮仅审编辑后的实际全文。

本代理实际读完54份原文15383字符及54份改后14799字符，逐份对照角色、数字/事实、因果、题文、成文目的与结束。54/54 source-body、改后body、源row canonical SHA和原grade/parent均匹配；实际逐字符diff重新计算，不凭编辑者的changes自报认证。后续程序也核对54份changes均能从实际源完整回放到实际改文，但这仅是编辑可追溯性，语义判断来自全文；所有缺陷引文逐字可在改后正文或标题找到。六TASK_LABELS在54份改后标题/正文任意位置0。

独占新回执 `essay_scale.edited54.reviews.jsonl`，SHA `aacadfe3d85972f43c6f7897b8694ae59c4508d88848e97b167dde190b62363f`。每行有11rubric、真实body/source/policySHA、保留年级、实际genre/scope、逐字问题证据、审稿身份和完整阅读标志。审稿人独立于本次comprehensive_trainer编辑者和Qwen教师，但参与过原内容计划，非盲/人类/专家认证。没有擅自再改这54后自己批准。

编辑后41accept、13minor_edit、0reject；accept含3独立描写片段，因此完整scope38，G4–6完整scope14。只是编辑后正文质量门，不等于新增41作品、更不等于最终独立train达门；同原parent计数、最终教学问法/QA/分区/剧情去重仍后置。部分应用正文实际适于口头说明、口头通知或流程方案，明确最终问法要据此匹配，不伪称书面信件格式完整。便条、道歉信、明确自称这封信的建议、倡议书等5份仍缺正式落款/写作日；示例网络访问日不能冒充发布日期。

其余minor包括：档案袋事实改对后这样一来与磨损的承接含混；沙漏同一落下堆丘流完重复一段；植物最初相同光照的客观判断与后来的遮挡观察未区分判断层级；笔筒取而代之缺所代对象；失误在我而标题与主要被夸伙伴未对齐；木梳摩擦对象措辞不准；天气记录多次同义结尾；家中墙挂袋上课前取物地点和对象不清。问题按其真实轻重列minor，未把全篇当无用。保留对文学拟人、明示猜想和可发生虚构的宽容，不把小明可为女孩、云像动物、模型尾巴想象、木纹像年轮等判为现实用户记忆/生物事实错误。两份任务或作者归属重设明标creative_adaptation，不称忠实未改。

状态：此54复核已完成并交root，原输入和54候选完全未改。没有GPU/训练/部署/提交操作，未改生产或Go路径；因此本次验证是数据追溯与全文审查，不是学生模型能力通过。


## 阶段十八：13项局部修订与旧200忠实纯正文校对输入

已按上一阶段13minor逐字证据作新局部编辑，最终候选在 `body-batch-v5/remaining200-independent-review-inputs/essay_scale-minor13-editor-v3/bodies.candidate.jsonl`，SHA `25da1b536bf25b8c8a9b14576084d41d5e9d2bfbf203ef67aece2f8e94c02066`；原teacher/comp编辑/新正文、保留parent/grade、实际完整diff与自然query在同目录 `full-source-and-diffs.jsonl`，SHA `283db27161a5c57bec44758a96b7d4bac077a902aa67aa0a11999824810a7a34`。署名日期按原卡；无指定署名两份明确新增虚构小文并写入query。6/16倡议把原文昨天访问6/16修今天访问6/16，避免与原卡发表日冲突。档案袋承接、沙漏/天气记录重复、植物初步判断、笔筒指代、伙伴标题、挂袋取物对象分别局部修，不另编剧情。尚root独立审，原54/100判不改，独立原作增量0。

旧1939首200新源纯正文任务在 `legacy-plain200-v4/frozen/jobs.upload.jsonl`，SHA `95634efadf01a918ac020db453365c1e5d5c38746f1ad0c672cb849a6a940505`；前10全文本地预览SHA `30a8caf9bbd6d064a3ac801c54fdc75f010c4116503e713aa48e4f2ece65a365`，完整source本地SHA `2ef31b502c182b784d7d01353082167809ea0132500dda4c80eba41d13cbd0ad`。G01–G05每来源码40，按长度三分层与内容SHA确定性选，排除原20pilot，保原人物、事件、结局，不换名凑新作。200不同bodySHA仅是源唯一字节，不是剧情独立认证。输入BNU PRIMARY SHA仍23acf3d8…，未知源年级保留为待审而非按长度猜；5个编号/字数题名不当训练题，缺题不自动拒正文，后续新拟query明确注明。

PLAIN_EDIT_SYSTEM与user均只校对、不创作、不要求JSON，不能忠实修时允许拒绝校对或需要重写前缀；原文/实际输出diff离线计算，不信教师自报。T0，cap900/1800/2700共11/87/102，总cap441900，最长源868字。上传文件不含BNU raw source字段、作者/学校元数据；有联系方式、自报身份、学校班级疑似串先留本地待审，未改源人物名来绕过。640名字与六TASK_LABELS在上传job全位置0，200 whole-job和源SHA核验。只jobs可到已授权私有GPU，所有raw/sourceURL及preview留本地，模式筛查非专家隐私认证。

本代理已阅读全文前10预检，包含严重破句、结尾截断、树防龙卷风等不可纯改字救活的源；不以来源年级码证明实际适龄，也不预判教师一定能拒绝。v3初稿把560字误作有意义题名，v4新冻结修复，旧版保诊断不覆盖。whole-job-audit-v1明确旧manifest独立hash字段不等于语义独立作品；后续代码改成distinct body hashes及语义独立待审。

新增纯文本校对/拒绝解码与真实diff保留，26项Python测试通过、py_compile通过。未生成任何假teacher raw，未调用GPU/训练/部署/提交；root协调固定Qwen3质量对照，200任务只是待跑校对候选，不是200合格正文。

## 阶段十九：79份他方编辑稿与自然query独立全文复核

日期2026-12-03，23:58:28+08:00冻结。问题是原v7的minor正文经legacy_review编辑后是否真正修好，不能凭替换声明、机械格式或教师自审通过。essay_scale独立于Qwen教师及本轮编辑者逐篇并读79份原正文32599字符、当前正文32569字符、完整规范化diff、原卡/原题/新题与真实grade；随后逐条审79条新自然query。审稿者为AI，曾编制源任务卡，不称人类、专家或盲审。

输入编辑候选SHA `5e859f0019b80b0ce353f4925c904cef48f011f982de34d7ae18422d4c0a3897`，完整编辑记录SHA `7e2921446418f0e97b3a8e63945ff7b80db2afb09c0202886e5c5cfd1dba0b5a`，自然query映射SHA `2496a0d597b8dbbfb7c0f8fb514e6ad31073d632ffdbbbad12bebc1c9da60e20`，原v7实际200正文源SHA `59939e44b60066158391323f6ed42deae7c758e3e9287765f29dfbeda00b4aad`。原冻结输入及旧原判未改。

结果正文75 accept、4 minor、0 reject；79自然query均与实际成品匹配，query通过不抵消正文问题。4处待局部修：0002把消息提示音挂在手机屏幕；0082风吹散叶堆却只说从上往下扫便变好，方向和解决风的具体行动含混；0132客厅跟学校的广播声源含混；0161散文选却反复称小诗。逐字证据、bodySHA和11项rubric均写入receipt。没有自行改这4文后以同一身份批准。

新输出 `data/balanced-writing-v1/body-batch-v7/minor79-independent-essay-scale-v1/reviews.jsonl` SHA `4c307681adb94f5fa20134259efe00bda88b562f3537bf452d8a23cf227458c9`；query独审SHA `90fcfb8261a6979fa577bfa4f07b66894132b92d73ee8e6e5afa5108c9b278fd`；完整性审计SHA `4715ca6225b81ab36392fad4c75b8337335f47fbb8c11f858b549fdc473cbef1`；summary SHA `f53efb3489ff5293683b39579e92222611012e41a135200d525908ac3f721d73`。实际重算79份source row、编辑与query绑定SHA，按真实offset逐步重放131项编辑操作，并独立重算raw/规范化正文/标题diff；79引文偏移正确，最终query/title/body的640名字和六任务标签全位置0。首轮审计helper根路径及raw段内换行比较写错，已修helper后全量实跑成功，没有改源文件绕过验证。

75篇当前都为完整叙事/描写scope，G4/5/6分别27/22/26；split为train65、opened-dev4、construction-isolated6。正文字符30914（含标点），汉字27286，71篇>=300字符、4篇<300；保留实际完整性判断，不宣称75全是长作文。不同父ID75仅代表本批源身份，不是跨库情节独立认证；最终分区/全库去重与课程曝光尚待，正式可训作品计数仍0，QA/提纲/素材本轮未审，不增加原作数量。

豆子稿0135区分旧熟豆与新生豆观察组；补查[University of Minnesota Extension大豆生育阶段资料](https://extension.umn.edu/agriculture/crop-production/soybean/soybean-growth-stages)，土播出苗平均天数不能直接推成湿纸巾具体观察的禁止时间，也未将本故事个体观察当普遍发芽时间金标。保留文学比喻、明确童话与合理省略，不机械当现实用户记忆错误。状态：本批独审完成；4篇待其他代理修订后复审。未训练、未GPU、未部署、未提交。
