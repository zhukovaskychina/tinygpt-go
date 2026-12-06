# 2026-12-03 科学题纯文本输入检查与独立重答小批

日期：2026-12-03，Asia/Shanghai。状态：5445 行输入完整性检查、47 行冻结 teacher jobs、对照审核接口与6项测试完成；本子任务没有GPU/模型推理或学生训练，全部 `training_ready=false`、`deployment=false`。科学语义正确性尚未通过。

## 问题与根因

`data/knowledge-course-v4/train.jsonl` 虽然源 index 与解释中的结论一致，但这不能独立证明科学答案正确。旧 `data/legacy-reviewed-course-v1/knowledge-review-v2/review-jobs.jsonl` 第一条通用 review prompt 包含原 assistant 答案，适合审原对话、不能代替不见金标的重新解题。此次不放大旧 prompt，不修改冻结源或已运行常驻服务。

实际读取 train5445：选择题3085、判断题2360，format均direct，gold_index均单个int；选项数2/3/4/5分别2367/2440/637/1。没有独立多选或自由排序答案字段；涉及排序的题也从给定组合选一个。题式不等于语义没有歧义，多个合理选项应由教师标 uncertain，不能强选凑一致。

## 输入检查与隔离

新增 `scripts/prepare_science_review_pilot.py`。对题面及原选项检查明确指图/指表引用，并检查选项的①②等编号是否在题面定义。发现 **16 行缺编号项前提**，不能让教师猜原图、列表或原本缺失的说明；没有证据证明这些原本全部是图片，所以准确名称为缺输入，而不是把16行均称缺图。

| source train行 | ID | 缺失内容 |
|---:|---|---|
| 901 | csq-9331 | 再生纸用品①至⑤未定义 |
| 934 | csq-8980 | 生态瓶步骤①至④未定义 |
| 1290 | csq-3433 | 传播种子意义①至③未定义 |
| 1761 | csq-8972 | 生态瓶死亡原因①至④未定义 |
| 2023 | csq-6710 | 化石①至④未定义 |
| 2255 | csq-5343 | 人类行为编号未定义 |
| 2408 | csq-11733 | 塔台测试①至④未定义 |
| 2938 | csq-6778 | 天体①至④未定义 |
| 3585 | csq-6265 | 抗风抗震措施①至④未定义 |
| 3679 | csq-3034 | 鲤鱼类别①至⑥未定义 |
| 4146 | csq-2413 | 鸡蛋构成①至④未定义 |
| 4435 | csq-9521 | 活字印刷优点①至④未定义 |
| 4465 | csq-5386 | 环境危害描述①至④未定义 |
| 4793 | csq-2406 | 动物卵叙述①至④未定义 |
| 5113 | csq-3628 | 照明电路步骤①至④未定义 |
| 5377 | csq-6402 | 生物统计项目①至④未定义 |

准确 source 行 SHA、原问题/选项/完整原 row、缺失编号在 `data/science-review-pilot-v1/quarantine.missing-input.jsonl`。正式新纯文本课程应排除这些 source 行；冻结 train 本身未改。现有 detector 没发现新增明确外部图表引用（0）；这不是所有上下文完整性已被证明。

泛图表词命中4行，已逐题检查为一般方法/知识表达，不要求看到某一幅实际图：csq-6416（校园平面图编号记录方法）、csq-6367（调查记录方法）、csq-6422（绘制分布图的方法）、csq-9362（统计图能否反映热水降温过程的一般判断）。它们保留语义待审；例如 csq-9362 源 gold 为No，不缺图并不能证明该答案正确。`lexical-references.jsonl` 保存全部四行，不能仅按“图中/表中”子串误删，也不能用无命中认证科学事实。

## 原年级×学科覆盖和抽样

表格为原数量→剔除缺输入后可送文本语义审稿数量；每格取2，只有一年级地球宇宙源仅1，实际取1，总47。没有跨格复制补齐。

| 年级 | 物质科学 | 生命科学 | 地球与宇宙科学 | 技术与工程 | pilot |
|---|---:|---:|---:|---:|---:|
| 1 | 342→342 | 216→216 | 1→1 | 36→36 | 7 |
| 2 | 160→160 | 121→121 | 93→93 | 21→21 | 8 |
| 3 | 419→419 | 108→106 | 165→165 | 74→74 | 8 |
| 4 | 217→216 | 440→438 | 302→302 | 10→10 | 8 |
| 5 | 284→284 | 448→446 | 369→366 | 413→413 | 8 |
| 6 | 165→165 | 359→357 | 202→201 | 480→477 | 8 |

剔除16后5429，仅表示本 detector 未发现缺输入、允许进一步审语义。原 grade/science_subject 不视作已认证课程分类。例如一年级“地球与宇宙科学”唯一 csq-1293 实际题面是白糖放入水中搅拌的现象，学科归类仍应独立复核；此处按原标签统计，不偷偷改类。

抽样按 question/options 稳定SHA排序，每格有两种题式则优先各取一种，再同格补足；选择不看源答案或解释。完整5445行审计在 source-input-audit.jsonl，所取47完整原source在pilot.sources.jsonl。未打开封存题、未用评测造训练。

## 教师请求与对照接口

冻结文件 `data/science-review-pilot-v1/teacher.jobs.jsonl` 可直接送常驻 single worker；每题 temperature=0、max_new_tokens=512。**实际 prompt 仅** `{"question":"原source_question","options":[{"id":"A","text":"原选项"},...]}`。system只说明独立重答、单选/判断和不确定处理；不含原gold、原source_thought、grade、subject或原assistant答案。原gold/index、行SHA、source路径等仅metadata，沿用worker的system/prompt白名单，不拼给教师。

简单回包：`{"selected_options":["A"],"reason":"简短理由","confidence":0.8,"uncertain":false}`。选项用给定字母ID；确定时仅一个，不确定可为空且 uncertain=true。confidence是教师自报，不是校准概率。

```powershell
python scripts/prepare_science_review_pilot.py prepare
python scripts/prepare_science_review_pilot.py compare --jobs data/science-review-pilot-v1/teacher.jobs.jsonl --raw <实际worker输出.jsonl> --out <新的对照目录>
python -m unittest discover -s scripts -p test_science_review_pilot.py -v
```

compare核worker input/job双SHA、唯一job、实际finish_reason=eos、严格四字段JSON、单选ID/布尔/数值范围。缺失/重复/错SHA/length/坏JSON标unscorable，属于测量问题，不判源科学答案错误。保留完整题面、选项、源gold、真实teacher raw、teacher答案及其与源gold的agreement/disagreement/uncertain关系。即使agreement也始终 `final_semantic_gate=null`、独立全文复核待办，绝不自动修源gold或生成可训练通过结论。root/GPT6需实际全文分层审阅，不能把科研数据来源或单教师一致当独立真理。

## 验证与冻结

6项测试通过，包含5445实际行重做输入审计、47格数/零重复/与隔离零交集、gold/解释/旧assistant任意变更不影响教师可见输入、缺图/缺表/缺编号负例、双SHA/EOS/无效回包隔离、真实文件SHA。无六TASK_LABELS进入实际system/prompt。代码不importtorch或加载模型。

测试完整输出在 `out/balanced-course-training-20261203/science-review-pilot-implementation-v1/tests.log`；同目录 fake-comparison 是明确 `NOT_A_MODEL_EVAL` 的接口测试收据，不能作为真实教师或科学准确率。真实常驻GPU运行由主任务另记。

source train SHA256：`9abf62bc886fde1d2e664d66007e5d22517304f92b1583f30ca5a6a2c9f25e32`；47 jobs SHA：`26e22edc6e3ec7db225964e831d632a040d56df62225acee754f8f2307f338c8`；隔离文件SHA：`fd211479851aef609866eea8042f60728999041f7e58edf9780b8b11e2691335`；脚本SHA：`6d2bbdee6cc6f4c3d75c24a8b24812075b703527d83a393f034bc02be25b504b`。其余SHA在manifest及implementation verification.json。

## 阶段二：真实教师回包与47题独立全文复核

主任务下载的真实 raw：`out/balanced-course-training-20261203/resident-v1-completed56/resident-v1/science47.raw.jsonl`，SHA `03d570002006fe4c9b8f078a54e52af3695210e46841ee296d39b3bcccb23c2e`。独立 worker meta 记录2026-12-03T22:05:44+08:00开始、22:05:51完成；service PID540456、同一model_instance、model_load_count=1、model_reused=true。47/47生成观察到EOS；这只是实际生成停止，不代表答案正确。

compare输出 `actual-comparison-v1/comparison.receipts.jsonl`：32agreement、7disagreement、4uncertain、4unscorable。四个格式失败是7107/2084/4275/5940的空selected_options却uncertain=false，没有程序补成其理由暗示的标签，也未把测量失败当源科学错误。

随后GPT-6逐条阅读全文题面、全部原选项与教师完整理由，用自己的推理及必要的机构/论文来源检查，不以源gold或教师一致作为裁判。第一遍读题面/选项后已看到gold与教师内容，因此是独立于Qwen的AI复核，**不是盲审、专家认证或人工审稿**。47份原文证据、独立预期答案、问题类型、teacher原raw和独立理由在 `independent-review-v1/reviews.actual47.jsonl`，SHA `9a66c891b7a89ecf0b986489961dfabda5d170e3cfaee905e5990bd0ca05f2b8`。结果为34个原直接答案保留候选、13题隔离，均仍training_ready=false。

确定源gold错误：csq-4463把真实细线螺帽摆在同处“任何60秒”摆次相同判A。真实摆会因阻尼衰减停摆，小摆角短时间近似等时不能支持这个全称；严格原句应B，未改冻结gold。[悉尼大学阻尼振动讲义](https://www.physics.usyd.edu.au/~helenj/Waves/waves03.pdf)说明摩擦引起振幅衰减。

确定教师选项错误4题：8086把家蚕卵选球形、5697把普通围巾当少量热源、4463上述全称、5974把2千瓦×1小时的电能答120。独立证据分别包括[家蚕卵性状原始论文](https://www.jstage.jst.go.jp/article/jibs/78/3/78_3_3_113/_pdf)、[Utah政府衣物隔热说明](https://beready.utah.gov/family-preparedness/12-areas-of-preparedness/shelter-clothing-fire/)、阻尼反例与[EIA千瓦时定义](https://www.eia.gov/energyexplained/electricity/measuring-electricity.php)。2×1=2kWh=2度，不等于0.2kWh，更不能等同120分钟。

教师理由错误8题独立单列，不被选项命中掩盖。例如10348选B正确，却声称鲸鱼、蝙蝠卵生；实际卵生哺乳动物例子是鸭嘴兽、针鼹，鲸和蝙蝠胎生。[Queensland鸭嘴兽资料](https://www.qld.gov.au/environment/plants-animals/animals/discovering-wildlife/platypus)、[Smithsonian鲸资料](https://ocean.si.edu/ocean-life/marine-mammals/whales)、[Florida FWC蝙蝠资料](https://myfwc.com/conservation/you-conserve/wildlife/bats/faqs/)分别提供独立支持。1558选No但理由说必须接触施力；8613选No却解释原陈述正确；8917用“多条”和“几条”当互斥概念。这些也证明32agreement不是32份可靠解释。

13个隔离ID（完整理由与逐题证据见receipts）：7814罗盘/指南针选项重叠；7732容易装订缺比较基准；3446缺词、增长缓慢的阶段起点未问清；2833未限定具体冠状病毒与严重程度；8613自然固有成分和实际污染样品成分含义混合；8917具体课堂游戏角色/器材规则未给；5449再生塑料食品接触条件省略；4463源gold错误；5940未限定水龙头/门把手/扳手实际结构；6676无穷尽/全球唯一的过强命题；6456固定/支持术语界限；6777历史“世界第一个”优先权与唯一性；9437句子缺词、未明确镜片表面。

隔离不等于把这些题全部翻成反标签。例如[FDA再生塑料食品包装说明](https://www.fda.gov/food/packaging-food-contact-substances-fcs/recycled-plastics-food-packaging)支持有条件可用，不能直接认证原题一个无条件No，也不把混杂废塑料自动当食品级。历史题银河系包含太阳系这一关系明确，但另一个首创头衔应限定对象和记录；[Library of Congress相关资料](https://www.loc.gov/collections/finding-our-place-in-the-cosmos-with-carl-sagan/articles-and-essays/modeling-the-cosmos/galileo-and-the-telescope/)讨论Harriot/Galileo，教师凭空归功于另一具体人名不构成证据。

外部材料仅用于复核，不改源、不上传教师、未用来补猜缺输入。机构资料与论文引用及适用范围保留 `independent-review-v1/external-references.json`。34个保留项中有明确小学常规语境边界，不声称普遍全称或全部教材版本都已认证。47个按格小样本不能代表全5445的科学正确率，原16个缺输入和新13个隔离仍需正式选取门排除/修复后另审；当前没有自动生成训练通过结论。

## 阶段三：摆题近似语境交叉复核，v2取代v1确定错误结论

主任务找到[教育科学出版社《科学活动与测评五年级上册》参考答案](https://oss.esph.com.cn/TrainingVideoLibrary/2021/004/科学活动与测评五年级上册答案.pdf)第6页，明确用同一摆相同时间次数相同表述小学等时性测量。这与本项目小学生目标直接相关。此前仅用真实摆无限时间衰减反例把csq-4463判成确定源gold错误，结论过强；更恰当的是原题省略短时间、小角度等近似教学条件，严格物理全称与教材近似有范围差异。

新增 `independent-review-v2/reviews.actual47.jsonl`（不覆盖v1历史）：4463改为 `approximation_context_missing`、independent_expected_option=null，继续隔离待补近似条件，**不再计入源gold确定错误或教师答案确定错误**。没有自动改题或追加新训练。当前确定源gold错误0、教师选项错误3（8086/5697/5974）、理由确定错误7；34直接答案候选与13隔离总数不变。其余歧义、缺课堂活动来源、未解不强行反标签。v1原文只保留调查历史，当前结论以v2为准。

v2 reviews SHA256：`e01049d1c77f69dbaddd36932a6e60bf02694110beb91a0fc847c50fe6135f67`。这一修正也说明复核必须结合小学课程近似语境，不能机械用高阶极限反例否定所有简化科学表述；明确事实错误仍按证据区分。

## 阶段四：剩余5382题不见gold重新解题输入

同一任务新增 `prepare-eligible` 接口，生成独立新目录 `data/science-independent-reanswer-full-v1`。实际5382行/5382原document/fact groups=5445−16缺输入−47已打开先导。逐行核对47排除源SHA，全部保留原题/原选项，system与pilot相同，温度0、512cap；原grade/subject/gold/document/fact-group/行SHA只元数据。source_thought根本不进入jobs。教师理由绝不自动变成学生监督；源答案与教师一致也不是独立真理。

23格有剩余source，`preview.question-options-only.jsonl` 每格取一题供root复核（grade1地球宇宙唯一题已在47内）。完整输入的teacher.jobs SHA `4134a820feb1bb7fd57d3b54da5f614d92832f1afd487ca286dfdd17577ee47b`；原样xz供传输，756600 bytes，xz SHA `25c70772926f2970eb5bd60621da357f19cd8c3fc9ad2aeeaa9d43f6099aec49`。未改5445或47冻结源。主任务自行审合同后已将其提交常驻#0013；本子任务没有GPU调用。

root预览另标出csq-11131缺食盐加入何处/冰水实验背景、csq-8060没有设计图能否做过山车混合物理能力与教学规范。先保存 `semantic-risk-hold.pre-reanswer.jsonl`，不改冻结jobs、不强翻gold，真实返回后另列隔离并全文复核。这也再次说明输入词法检查没命中不等于语义条件完整。

脚本新增范围及现有pilot共8项tests通过，完整检查5382可见prompt仅question/options、每个选项仅id/text、system相同、排除集合零交集、源rowSHA和原document对应，无六TASK_LABELS；伪造pilot映射拒绝。证据 `out/balanced-course-training-20261203/science-review-full-implementation-v1/`，NOT_A_MODEL_EVAL，没有importtorch或load模型。当前脚本SHA `2f5a5d0d9ce7c2e1a113e0eed1276072826a942e759353a2615a799ee373576e`；旧pilot manifest保留生成当时6d2bbd...历史SHA，不回写旧文件。数据仍semantic_acceptance=false/training_ready=false。
