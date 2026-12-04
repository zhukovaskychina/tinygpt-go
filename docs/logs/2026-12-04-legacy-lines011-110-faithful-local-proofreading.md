# 旧1939作文选中第11–110行的忠实本地校对

- 日期：2026-12-04，Asia/Shanghai。
- 问题：用户要求旧作文逐篇校对，不能靠存在、结构合法或教师自审放行；保原人物、事件、数字、结局和来源年级，无法确定的破损与断尾不猜补。
- 根因：实际旧文有错别字、对白边界、混用指代和文外字数尾，另有严重词损、截断以及上传稿仍残留的人名/署名。动物童话的几周/月长树收桃与拟人不能机械改成真实农艺时间。
- 处理：本代理AI作本地忠实编辑，非人类专家，也不独立批准自己改稿。不调用GPU或外部API；所有原文、身份追溯、校对稿与收据为local-only，不得直接上传。新目录不覆盖冻结源。

## 输入与范围

`data/balanced-writing-v1/legacy-plain200-v4/frozen/jobs.upload.jsonl`，200行，SHA256 `95634efadf01a918ac020db453365c1e5d5c38746f1ad0c672cb849a6a940505`。

本任务只取原行11–110，共100旧父；已开过的前10不计其中。正文严格从每job的`原文：\n`后提取。阶段一先核全部100行提取SHA，当时不代表后80全文审；以下阶段二至五现已完成后80实际全文审。

许可依冻结元数据：**BNU teaching/research only; source attribution required**。归属：北京师范大学未来教育高精尖中心“基础教育跨越式发展创新试验研究”项目。不是新法律授权判断；原作者/学校/source仅通过本地`frozen/sources.local-only.jsonl`的行号、行SHA、BNU原row SHA/index追溯，不放外发包或本日志。原年级必须保持，不能按字数调级。

## 阶段一：原行11–30，20篇完整阅读和本地冻结

已实际完整读20篇原文，原稿判定为14篇可提供忠实局部校对候选、6篇暂隔离。隔离原行：12、14、17、20、22、25。

- 12/17/20有多处无法唯一还原的词/对白，不能根据熟悉模板补故事。
- 14疑似真人同学名残留，且一处姓名与“说”的边界不明，不能猜改姓名和谁当哪个角色。
- 22截在“小粉和小”，是真正缺词/动作/结局，不补学游泳成功。
- 25主线可懂，但一处苹果动作词不能唯一确定，待原词澄清；一加四加一没说全部找到，不按名单闭世界改原数字。

14候选只做确定文字与标点/指代修复；一周、一月、春到秋等动物童话时间均保留。27旧题写猴子、正文实为乌鸦，保原正文乌鸦，不据题换角色；后续题目需另审。28保原反派计划和永久不再外出的结局，包括原重复，不美化成勇敢外出；29保原战斗和死亡，适龄/价值必须另审，不因有校对稿自称小学金标通过。11末是完整“小树长大了”子句，仅改句号，不据标题补收桃丰收。

隐私再核：原行14正文含疑似真人同学姓名，23有作者/班级尾注，证据只存本地收据。23仅把文外署名移出候选正文，源身份与完整原文仍本地保留，不算删故事后半。全部候选还须非作者进行隐私复核，**不得直接送GPU**。

有限历史ledger查了原20源独审、5重试独审、4整合独审和BNU30源opened账本，以非空SHA/源ID/BNU原index匹配，此100在这四份未发现交集；不是全库穷尽历史结论。早期临时探针曾因空字段相等产生伪匹配，已丢弃并改成严格非空字符串SHA后重跑，未用于最终身份账本。它们是旧1939已有父、已进入本次开发审阅，不称100新作或盲测。

编辑者已全文复读14新候选；21的自身后方指代/抓牢语义、28的次日叙述时态另存v2，不覆盖v1。21/28用v2，其余12用v1，仍14同父。所有逐字字符级diff、每步操作位置、before/after SHA、原新全文、字数变化、源身份指针齐全。字数变化是标点/语病和文外尾注处理，不用加剧情凑精确字数或重新定年级。

新目录：`data/balanced-writing-v1/legacy-lines011-110-local-editor-v1/`。

| 文件 | SHA256 |
|---|---|
| first20.reviews.local-only.jsonl | f2dafc52c5c57e13b210bd3ab9f29cf2dd09041ede3158d858c5ce3f8eae5af0 |
| first20.candidates.local-only.jsonl（14） | 5a2fdb873898497b2ce0665433233c9ec855a620f36ce974c56eb919d96f8b9c |
| first20.followup2-v2.candidates.local-only.jsonl（21/28） | 632b8614cae9b0934a83bce06fdb8fc26ea8a0488b74853257e6e7382a9993be |
| first20.isolated.local-only.jsonl（6） | 4763d4aa6869d836716644ca30b591e45441639fa19802b5532c5ce2986c40e9 |

验证：已执行`freeze_first20.py`、`first20_editor_followup2.py`（均拒绝覆盖），另存`first20.verification.local-only.json`确认全部100提取SHA、20逐字quote offset、14候选字符级ops与v2链重放、年级G01不改、六标签/CRLF均0，源文件未变。编辑者复读不是独立审核。

状态：前20篇阶段完成；后80篇继续本地全文审阅，未在本阶段冒称完成。全部`training_ready=false`、`deployment=false`、新增父数0，没向GPU或外部服务发任何本阶段文本。

## root独立审首批14修订

root逐篇全文原/新读完并重放所有offset/中间SHA及2个v2链，13忠实校对候选可用、28结尾连续重复需局部去重。新root-first20-candidates-independent-v1/reviews.actual14.local-only.jsonl SHA2155e78f45ca74a0600eceea1f987b1d28af5417d381fe7731cabffa933cb71b。root28去重复但保永久不外出原结尾，新root-line028-followup1-v3/body-line028.local-only.candidate.jsonl SHAbacb42f5e0d1d11979fce5870f6ecfd47e19f579763c1799f445c91dcc2a0046，待非作者复核。23正文依赖源题所含过河开头，不能当脱离上下文完整作品；27标题猴与正文乌鸦不符须自然重命题；种桃多篇保童话时间，另做同题族审核，不更名/调年级凑独立量。未承诺14正式可训，仍local-only，query/近重/最终编码门未通过，无上传GPU或学生训练。

## root独审第二小批15

root全文原/新读完31–50的15候选，逐步offset/SHA全重放，忠实校对15A。收据root-lines031-050-independent-v1/reviews.actual15.local-only.jsonl SHA1fce836101b2e47b3d063e7f079a05b8abfd2cdc1bebf626e497396adc227230。33我/丽丽视角关系未明，正式内容门defer，不擅恢复为同一人；34源萝卜题/桃文、47字数题须自然重命题；40据后文2+3和分送2/3可唯一恢复五条而非改数字凑闭环。原角色治病/无毛才能游泳等话不迁作真实知识答案，也不因角色说话自动改整个故事。其他幻想及原结局保留，不加医疗/职业资格/家庭行为等新门。全体localonly/readyfalse，仍非15正式作文通过。

## 阶段二至五：后80篇完整原文审与忠实编辑

原行31–50、51–70、71–90、91–110均已实际阅读全文，每篇保完整原文、源grade、旧父/legacy_id、本地原身份指针、整输入SHA、canonical job SHA、body SHA、逐字证据与判据；候选另保完整新文、字符级diff和每一步offset/before/after/中间SHA。`freeze_remaining.py`复用前批的有限历史身份口径，不复用旧语义裁决代替读正文。20篇一冻结，拒绝覆盖，不触碰源、教师或模型。

| 源行 | 校对候选 | 隔离 | 候选SHA256 |
|---|---:|---:|---|
| 31–50 | 15 | 5 | 4a4f82b4e37369a23891db300a135849a2e7866e9424de3734211f6031198966 |
| 51–70 | 16 | 4 | e97e4dab799cb85d56a7a6a92110d4992c08263dfb241eaa118f55198c180e36 |
| 71–90 | 13 | 7 | a3b9837331e0cbf831a6bfdbad8b0de86c64c02b20df3ed188192c8de3b82780 |
| 91–110 | 12 | 8 | 46d8fe1be69e46235c4d89b35185bab00c3a49a3f3742f85541006ff4fc206fd |

后80隔离原行：32、35、37、42、43、51、55、57、58、74、76、81、82、83、85、88、93、96、97、99、102、103、106、107。隔离不是已经证明每篇错误或永远不可用，具体分文字不可唯一还原、真正断尾、身份残留、专业知识未核、适龄/观点待审和角色状态不明。不能把专业未核写成事实已证伪，也不能删后半/添新励志结尾来补数量。短文本不一律截断：52有完整“来救它”结句，87是短幻想且原文可读零ops，95止在孩子完整探祖父母提议，均需依实际片段scope独审，不能冒充完整行程结果。

关键处理边界：40按原2+3及五位收礼人校五条，不重造数字；73原三送漆者与其中两友反应可成立，保两，不据名单机械变三；71备冬愿望后吃骨头未说全年只有此食物，不闭世界求冲突；80末醒梦允许梦中门规则与次日回来的非现实逻辑；90“招聘音乐家”字面五字，原四改五。94保原卖土豆而不猜买土豆，原没说卖尽所有或袋子必同一袋，可能剩货不写作新事实。108作业语境“乱字/撕掉”校词，不捏造老师威胁生命。动物/神话/机器人故事不当现实医疗、就业资格、儿童自救、制造工具或法律课程；人物台词和旁白知识另审。

新增残留隐私：88现实课堂多人全名，106署名年份，107疑似真实村房家庭纠纷，全部只在local-only原文/receipt保留，不送GPU，不以静默换名修身份。66现实同伴名、40童话姓氏老师角色仍待独立隐私门，不自动将故事人名当需删的作者信息。23显式作者班级文外尾仅移出正文，归属仍通过冻结本地source追溯。`git check-ignore`本批新local-only文件未匹配忽略规则；本任务未commit/上传，不能日后以全目录add方式把身份源外发。

### 自复读修订4与未改原文

`remaining80.followup4-v2.candidates.local-only.jsonl` SHA256 `2453d378ef083a34625232147199ae62146dc4b4fd5cbeba7726fc5dff42bc9a`，仅替换原行100、101、104、110的同父版本：100打坐语序；101保孙悟空原“他”；104将编辑误入的“它”改回人类孩子“他”；110明确妈妈所画宾语为小猴子，免“自己”近指妈妈。保原事件、结局、年级，不自批新版。首次110定位字面多写一个“就”，断言在写文件前拦截，纠正字面定位后才冻结，未静默跳操作。其余52后80候选仍用各批v1。87全文原字保留，无必要编辑，零操作不是漏审。

### 抽象知识核查的实际范围和URL更正

没有向外部服务发送任何原文、身份、标题或剧情。仅用抽象动物生物学关键词检索官方/primary，故开头“不调用外部API”的操作边界在此澄清为**不把源语料发外部**；本阶段确实使用了公开资料搜索。

32/43的有蹼→浮水/不会淹死是明确教学式解释，与拟人游泳故事不同。阿拉斯加官方教学PDF的搜索摘要区分蹼推进与身体/羽毛空气的浮力；该PDF实际open/find失败，论文全文遇reCAPTCHA，不能称全文专家读过。冻结v1说明误漏URL路径段，另存`fact-check-scope-errata.local-only.json`更正实际检索URL，保原record不覆盖。83的孔雀完全不能飞前提与[Smithsonian官方Common peafowl页面](https://nationalzoo.si.edu/animals/common-peafowl)实际全文所列短程飞行不符；此一核查不代表白孔雀求偶、全部鹦鹉或所有捕食者都已验证，不擅改成新科普。医学、法律、历史、未明因果仍未知/隔离，没有“全事实专家通过”。

## root第28行去重补充复核

实际全文读root v3原文、上版、新版并重放原→v1→v2→root v3三段链。正文只去同义/逐字重复，仍保永久不再外出结尾，局部去重接受。**复核者legacy_review是此前底稿编辑，不是整篇全独立审稿者**；root已独审先前正文，本收据只对root新增去重操作及全篇衔接作交叉复核。

`line028-root-followup-review.local-only.jsonl` SHA256 `82966924a5468b3e620cc0d5eb6cf73cad2d6c78728745dab5b98734cef072c8`。发现root源的`operations_from_prior`正确，但`full_unified_diff_from_prior`仍继承v1→v2时态diff，并未表达本次v2→v3去重。本收据保正确diff及原字段问题，不改root冻结；root另建metadata-only v4，正文不变。

## 全100验证、状态与未完成门

执行：

```powershell
python data/balanced-writing-v1/legacy-lines011-110-local-editor-v1/author_lines031_050.py
python data/balanced-writing-v1/legacy-lines011-110-local-editor-v1/freeze_remaining.py data/balanced-writing-v1/legacy-lines011-110-local-editor-v1/lines031-050.author-spec.local-only.json
# 051–070、071–090、091–110同样各独立新batch；随后：
python data/balanced-writing-v1/legacy-lines011-110-local-editor-v1/editor_followup4_remaining_v2.py
python data/balanced-writing-v1/legacy-lines011-110-local-editor-v1/verify_all100.py
```

验证输出：100逐源SHA、canonical job/原body SHA、本地source row SHA、全部证据quote offset、所有70候选实际编辑链和6个自身followup链、root28三段链全部吻合；grade=G01 38/G02 38/G03 24，未调整。候选正文六任务标签0、CR0，最长779字符，段落换行原始保留，没有做最终Go单段编码或上下文准入。纯JSON/源哈希检查不替代语义独审。

`all100.source-candidate-index.local-only.jsonl` 100行SHA256 `d8b9a9abb26c88f885b1ab3be555cacf8423f2786a23b9ec080f585e2004ff90`，补每个原JSONL行原字SHA及canonical job SHA，明确每父当前编辑版本/隔离。`all100.verification-summary.local-only.json`记录完整指标与各文件。当前70是编辑候选含87原文保留，30隔离；**不是70正式可训作文，不是100新作，也不是旧1939已全审完**。有限四账本本100未见身份/hash交集，但不是全仓无历史暴露承诺；本批全部已打开开发样本。

完成时间：`2026-12-04T03:22:44.177781+08:00`（全100验证输出）。本任务100篇忠实审/候选阶段已完成；仍待非作者逐篇内容/隐私/自然query/scope、同题近重和最终编码准入，所有`training_ready=false/deployment=false`。本次没有模型/生产/教师环境改动、GPU或学生训练，故不以Go测试证明数据语义或能力通过。下一授权原行111–200/首10为新分区继续，不将本100结论扩成全1939。

## root后41份候选的独立校对复核
root完成51–70段16份原文/改文全文阅读，以及71–110段25份完整新文和全部前后编辑文本阅读。全部offset操作逐项重放并核对每步SHA，25份的原文可由该操作链精确还原；未以摘要取代新文全文。16份收据root-lines051-070-independent-v1/reviews.actual16.local-only.jsonl SHA bd6bdc6aa95f13fe39a9fea50f5ae04ec0366de4bf37e25f420b0cea440c8d22；25份root-lines071-110-independent-v1/reviews.actual25.local-only.jsonl SHA334bedd835cafec57ecd37ad989579e15364179e365afe98ac0384a40444c872。均接受为忠实本地校对候选，不等于课程内容/自然题文/隐私/独立作品/最终编码验收。100/101/104/110使用remaining80.followup4-v2精确版本，其文件SHA2453d378ef083a34625232147199ae62146dc4b4fd5cbeba7726fc5dff42bc9a。

加上已读前29，这100份源文的70个校对候选已全部有root实际阅读复核（28的后续去重保真复核见编辑者回执并披露其原稿作者身份）。30份原隔离不由此自动通过。蚂蚁搬骨、滑板狮鼠、探祖父母、猴出园等题族仍需全局分组，不能当70种独立结构。第72黑卡色留疑；94卖完一袋与仍拎一袋未确定同袋，不擅改买；95只到探亲提议按片段；98末我们与小明视角须在最终自然题适配处理。拟人、梦境、普通动作省略、夸张台词、原有不讨喜结局均未强改成另一篇故事。所有产物保持local_only、not_for_gpu_or_external_upload、training_ready=false。

28的最新v4仅修元数据diff作用区间：root-line028-followup1-v4/body-line028.local-only.candidate.jsonl SHA375d520c154be5d29fcdccefff2b9c69a176cc6bc1596285c286d3ad39ba4f3b；正文未变，继承原准确body SHA复核，不冒称多一次全文内容阅读。旧1939全量尚未校完，当前不能宣称全量旧文合格。
