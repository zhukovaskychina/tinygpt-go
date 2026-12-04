# 科学全量回包200题独立全文复核

日期：2026-12-03。

问题：5382次教师重新作答完成不等于源题全部正确；3513与源gold一致也不能自动批准。需要同时抽一致、分歧、不确定、坏格式，分别核原直接答案、教师选项/理由、回执和题面条件。

抽样：独占data/science-independent-reanswer-full-v1/science-full-independent-sample-v1。seed20261203，以来源job_id排序后按grade×subject非空格轮流抽，每个relation内固定随机顺序。精确agreement120/disagreement30/uncertain30/unscorable20共200。指定11131已自然入样；8060明确替换同格agreement的7871。23个有源grade×subject格均覆盖（grade1地球与宇宙的唯一源已在47先导中排除）。此为分层且定向风险抽样，不是纯随机，不推总体错误率。source/job/comparison/raw均SHA绑定，manifest保留选入前准备状态，summary记最终审阅完成。

过程：先全文阅读200题面与全部原选项，写独立答案/理由，再见当前gold和教师原文并逐条读完。两个定向题此前已打开，整体不称盲审、人类或专家认证。二次审查把云型、温度读数时点、砂岩细密、显微/放大尺度、猫引入后的未来五题从初步假设改为隔离，revision逐条留证；不以源/教师一致替代判断。使用小学常见近似解释风、相对速度、小角度摆和日常材料，同时对缺地域、具体流程、装置/观察尺度等单列，不用高阶反例强翻教材全部近似。

结果：全文审200；167直接答案候选，8须显式文字/范围编辑，25隔离。173题直接源选项得到支持（包含8需编辑者）；2题源gold与独立答案冲突：csq-340水浮指南针吹塑纸不负责指向，源B争议应C；csq-3507简单电路不必含开关，源No应Yes。两条更正候选仍training_ready=false，需root交叉复核。另3题题干事实/选项集合有确定问题，不能简单翻成另一个字母：csq-8445把1879实用白炽灯写作世界第一电灯；csq-5319“不属于固废危害”与D“以上都是”的选择结构不自洽且固废可产生空气污染；csq-4237将佛光当直接折射实例。隔离包括11131缺冷凝实验背景、8060课堂先设计规范与物理制作能力混淆、7033银杏叶脉分枝类型与放射外观、1423/1424正午太阳地域、7633秋雪地域、9341煤到CO2排放系数、11924足够大缺谓项、11922所有行星缺太阳系范围等。完整33条需编辑/隔离清单在quarantine.source-rows.jsonl，不静默改题。

教师对照：在可给独立直接答案且回执有效/明确作答的136题里，114正确、22选项错误；另外64不计该比较分母（教师不确定、坏回执或原题隔离），不能据此推整体准确率。逐条教师理由35条有确定事实/自相矛盾问题，另5无据、11需语义复核，其余149未识别错误也不认证为训练解释。明显例：纸带等长却选No、地球仪蓝色理由承认水域却选No、砂土渗水保肥理由承认题句却选No、光合作用释氧又选CO2、冰固态却选液态。坏格式20独立记测量失败，不能自动算源错误/学生0；有些坏回执理由本身还错，另列证据。教师reason绝不进入学生候选目标。

产物：reviews.actual200.jsonl保完整题面、原选项、source行/事实/grade及SHA、教师raw全文、独立答案/理由/隔离、教师选项与理由分别判读。SHA4285896f0cab99f430b1dca1e3e84752e1ca1732edfe19d36d2ce14218d61f08。direct-answer.candidates.jsonl仅167条自然中文直接选项（判断为正确/错误），不含解释；保parent/fact/grade，SHA1bdc89709394ed0783ccc80711492a4efae68dc2617e3dfc7d32e02d9f1f17e4。reviewed200.row-index.jsonl逐200列原行号和rowSHA。候选非正式训练清单，全部training_ready=false/deployment=false；编辑未实施，不自认独立复审。先行26条预审目录单独留痕，本正式200口径不叠加它凑更多已审，其他5182不获本次批准。

证据：源train SHA9abf62bc886fde1d2e664d66007e5d22517304f92b1583f30ca5a6a2c9f25e32；jobs4134a820feb1bb7fd57d3b54da5f614d92832f1afd487ca286dfdd17577ee47b；实际raw1a27ac6723764bb685b77c2b0a57c108b5319f2f1bd5da1f431a2b29cec2b72e；comparison ad2c62913b7929be6e3f021626a9207f6a5f0089e8008bba7a0e2c8a94f6290c。实际教师元数据22:34:30至22:44:37+08:00、5382EOS、PID540456/model_load_count1，属于父任务真实教师运行，不是本次学生评测。verification.json逐200重新绑定source row与job、receipt input/job双SHA、实际EOS，并逐167调用真实prompt_contract.assert_no_task_markers检查全部user/assistant实际文本无六标记（解题/推导等实际常量），确认未把坏回执判作源错。

Primary来源：水浮磁针与承托结构[中国科学技术馆](https://www.cdstm.cn/museum/zphc/hxzg2017x/art/2017/art_9e505971b0c148c1b3f076151083ab1f.html)（吹塑纸固定细节为本审阅对课堂常见结构的推断，root可再核具体版本）；无需开关的简单电路[ACS小学活动](https://www.acs.org/content/dam/acsorg/education/resources/k-8/science-activities/motionenergy/electricity/batteries-and-bulbs-science-for-kids.pdf)；爱迪生并非首盏电灯[NPS原FAQ](https://home.nps.gov/edis/faqs.htm)；佛光衍射/漫反射[中科院西光所](https://www.opt.ac.cn/kpyd/kpwz/202001/t20200103_5482286.html)；云型/降雨[MetOffice小学资料](https://weather.metoffice.gov.uk/learn-about/met-office-for-schools/other-content/other-resources/what-are-clouds)；银杏二叉脉[国家自然博物馆](https://wap.nnhm.org.cn/gzxx/gzbb/11/wap_4028f10f602565070160256b81821d0c.shtml)。其余精确链接逐题保存在review-evidence.annotations.json，未将网页引文当唯一真理。

状态：本200题全文复核和收据核验完成，候选167待root交叉复核及正式清单审定；不能称原科学5445或5382全正确，不能将47先导34可用或3513agreement当认证。未改原科学源、未改教师代码/进程、无GPU/模型加载、无学生训练/部署。一次compare试图写已存在actual-comparison-v1被脚本拒覆盖后立即转为只读；未绕过或另起重复comparison。

## 阶段2：水浮指南针装配条件保守复核（当前有效v2）

v1曾按常见穿针装配把csq-340列为源B确定错误、改C。进一步核对primary资料只直接说明灯芯草承托磁针，不能证明原题吹塑纸采用穿针/粘贴而非简单放置。C确不由吹塑纸磁性定向，但B是否固定依装配而变；原题无步骤，不能把本审阅推断当确定事实。故新adjudication-v2保留200原题及其余199判断，撤回该confirmed error并隔离，不覆盖v1。当前有效结果：166直接候选、8显式编辑、26隔离；源gold确定冲突仅csq-3507，另3题题干/选项问题仍保留。教师可比135题113正确/22错误，其余65不计分母。所有候选仍待root交叉复核，不训练。当前SHA见adjudication-v2/summary.json；本阶段优先于上文v1数量。
