# 语料来源与使用方式（2026-11-27）

## 本地原创与精确生成

- `tiny.txt`：16 条原创中文短句；最初的语言建模教学实验。
- `elementary/train.txt`：2,295 条基础问答；`eval.txt`：237 条同题组隔离的算术评估样本；`starter.txt`：74 条入门题。算术答案由整数运算产生，基础事实为自行编写的短问答。生成器是 `cmd/corpus`，不是网络数据或真人标注数据的冒名替代。
- `essays/original.txt`：16 篇 AI 原创小学风格短文。用于快速训练和观察背诵/重组现象，不能冒称真实学生作文或经过教师评分的优秀范文。
- `persona/`：用户指定角色的合成对话，包含身份、基础知识、承认不会和解释后的追问。不是儿童真实对话或人工偏好标注集，训练时不读取留出集。细节见 `persona/README.md`。
- `commonsense/v1/`：200 条对话格式常识问答（160 训练 / 40 开发，自然、安全、礼貌、地理、健康各 40 条）。项目原创改写，不是任何数据集的整包下载；条目限于课本级别的稳定常识，刻意避开人口、物价等会变动的数字。生成器 `scripts/build_commonsense_qa.py`，核验器 `scripts/verify_commonsense.py`。与 `china-basic-qa-30` 并存、不覆盖后者。

## 北师大小学生正式考试作文

- 官方页面：https://aic-fe.bnu.edu.cn/cgzs/kfsj/xxszskszw/index.html
- 下载地址：https://aic-fe.bnu.edu.cn/fj/xiaoxuesheng/student.xlsx
- 原始文件：`external/bnu/student.xlsx`，保持原样。
- 官方介绍：一至五年级、8,300 余篇、经过脱敏，限教学科研，要求注明来源。
- 实际导入得到 8,324 条题目和正文均非空的记录；去除空白/HTML、按正文去重、筛选正文 40～2,000 字及题目不超过 80 字后，输出 7,315 条训练文本、804 条按正文哈希留出的评估文本。
- `essays/bnu_short.txt`：从上述训练部分选取的 128 篇不超过 180 字的短文，未进行教师评分筛选或逐篇人工校订。
- 导入器：`go run ./cmd/bnu-import`，仅使用 Go 标准库读取 XLSX，不修改原表。
- 输出不包含学生代号、班级、创建时间等元数据。真实作文可能有错字、病句，机械清洗不等于高质量范文。

**来源致谢：本数据集来源于北京师范大学未来教育高精尖中心何克抗教授主持的“基础教育跨越式发展创新试验研究”项目，特致感谢！**

## CMATH：保留为外部数学评测资料

- 官方项目：https://github.com/XiaoMi/cmath
- 文件：`external/cmath/cmath_dev.jsonl`，已下载 600 条一至六年级数学题。
- 数据许可为 **CC BY 4.0**，代码许可是 MIT；不能把二者混写。数据许可原文保存在同目录 `CC-BY-LICENSE`。
- SHA256：`B9C6333A31FD740E7F5B5A71022BD59E00748798A3377364346D280549B25E3B`。
- 该数据本来是评测集，未自动混入训练；这样才能保留外部检查的意义。

## 已调研、未默认混入的扩展来源

- BELLE School Math 0.25M：https://huggingface.co/datasets/BelleGroup/school_math_0.25M 。约 25 万条中文数学题，但数据卡注明由 ChatGPT 生成、未经严格校验，并有研究用途限制；预览中确有错误解答，因此不直接用来给入门模型灌入全部题目。
- GSM8K：https://github.com/openai/grade-school-math 。英文小学应用题，官方说明约 8,500 条、MIT；语言和难度都比本次极简中文实验更复杂。
- CMRC 2018：https://github.com/ymcui/cmrc2018 。中文阅读理解，官方许可为 **CC BY-SA 4.0**（仓库 `LICENCE` 文件为 Attribution-ShareAlike 4.0 International）。
  2026-11-30 已下载 `squad-style-data/` 下的 train / dev / trial 三个 JSON 到 `external/cmrc2018/`：
  train 7,408,757 字节 SHA256 `5497aa2f81908e31…`、dev 3,299,139 字节 `e9ff74231f05c230…`、trial 800,221 字节 `f3fae95b57da8e03…`。
  CMRC 全文用 5,966 个字符，其中 2,218 个（37%）不在统一词表内；按"上下文+问题+答案全部可被 4,159 词表表示"过滤后，
  train 保留 1,523/10,142（15.0%）、dev 保留 454/3,219（14.1%），输出在 `cmrc-filtered/v1/`。
  被排除的部分需要扩词表或字节回退，未进入训练。

这些资料用于来源说明。当前已训练的小模型具体用了哪个文件，以对应的训练命令和 `out/*train.log` 为准；下载资料不等于已经训练或验证其效果。

## 推理扩展原始数据（2026-11-27，暂未混训）

- bAbI v1-2：已下载11745123字节原包，SHA256 `84f5296ab9a1ad0dc9464e08c491d65cd08830fca3acae9ab86f75e0fb81573c`。依据固定版本Meta数据卡的CC BY3.0标记保存许可证和署名；选择性原样提取en-10k qa1/2/3/9/10/18，训练60000题、官方测试6000题分开保留。
- PrOntoQA-OOD：原包5431791字节，SHA256 `0becba04e1e1eb80593709c6a3db2a46badd5587a29587ffaeb68ed5068c9de9`。归档、README和Apache2.0许可来自同一作者提交 `0a6412b6fddf46324a1cb96e066dd7b3d89b87d6`；79个ZIP成员通过CRC校验。
- Go获取器：`go run ./cmd/reasoning-fetch`，支持完整性校验复用、中断恢复、安全归档路径和大小限制。逐文件URL、版本、时间、哈希、许可与统计见 `reasoning-sources/v1/manifest.json` 和 `README.md`。官方test未进入训练。
- 当前96题诊断使用 `reasoning-expansion/v2` 的原创中文合成题，并未声称上述公开包已经中文转换或训练。v1合成题审查发现结构捷径后弃用、未训练；v2有冻结前独立审查及成组拆分记录。
- ProofWriter 的数据许可曾因无法独立确认而没有下载。2026-11-29 已确认：AI2 数据页标注 **CC BY 4.0**，可以下载使用，见下一节。未将其他项目代码许可当作数据许可。

## 外部推理数据集（2026-11-29 下载，均未混入训练）

本轮补齐可用的外部推理数据。全部只作**任务设计与评测协议参考、离线对照**；没有任何一条进入训练、评测或封存集，也没有做中文转换。

- **ProofWriter** —— CC BY 4.0
  - 官方页面：https://allenai.org/data/proofwriter ，实际 307 重定向到
    `https://aristo-data-public.s3.amazonaws.com/proofwriter/proofwriter-dataset-V2020.12.3.zip`
  - 原始包：`external/proofwriter/proofwriter-dataset-V2020.12.3.zip`，214,185,889 字节，
    SHA256 `bbc5694901e8306d0bd659aa1ad53ccfd02c201864f4b320ffa3777827d1fc26`
  - 解压后 3.2 GB。`CWA/` 与 `OWA/` 各含 depth-0/1/2/3/5、depth-3ext、depth-3ext-NatLang、NatLang、birds-electricity 九个变体；共 110 个 JSONL、702,161 行。每条包含 theory、triples、rules、questions、answer 与 proof。
  - **许可依据**：AI2 数据页标注 CC BY 4.0；压缩包内没有 LICENSE 文件，README 也未写许可条款。署名与使用条件以数据页为准，引用时须注明来源与许可。
- **RuleTaker** —— Apache 2.0
  - `https://github.com/allenai/ruletaker` 的 master 归档：`external/ruletaker/ruletaker-master.zip`，33,598 字节，
    SHA256 `e987d01737a6ec98258a23ffa40a83f20e04a87224f2aaf33974dba50ea1225c`
  - 仓库只有生成器代码（`theory_generator.py`、`theory_label_generator.py` 等），不含数据；数据由上面 ProofWriter 包提供。
- **CLUTRR** —— **CC BY-NC 4.0**
  - `https://github.com/kliang5/clutrr` 的 master 归档：`external/clutrr/clutrr-master.zip`，54,225 字节，
    SHA256 `ef781b35abb5f0ff23878f288251b054fbec3de7b79b8351961a16a0b61beba4`
  - **只允许非商业使用**。本项目是研究/教学用途，可以使用，但不得用于商业目的；引用时须署名，不得暗示原作者背书。仓库 `LICENSE` 是 CC BY-NC 4.0；HuggingFace 上 `CLUTRR/v1` 的数据卡把 license 标成 `unknown`，两者冲突时以原仓库 LICENSE 为准，并如实记录这一点。
  - 仓库同样只有生成器（`clutrr` 包，含 `generator.py`），**不含预生成数据**；HuggingFace 的 `CLUTRR/v1` 也只有加载脚本 `v1.py`，数据是运行时从原仓库拉取。要得到实际样本，必须本地运行它的 Python 生成器（依赖 numpy/pandas 等），本轮没有执行，因此**CLUTRR 目前没有可用数据**。
- **BIG-bench `tracking_shuffled_objects`** —— Apache 2.0
  - 目录 `external/bigbench-tracking/`，来自 `google/BIG-bench` 的
    `bigbench/benchmark_tasks/tracking_shuffled_objects`。文件与 SHA256：
    - `README.md` `5d6dd3337dbc8e3fe4748862933247a36c1398f5f3686cac3200fc8b854e7446`
    - `LICENSE` `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`
    - `task.json` `8780ac7a9ae06a2f7742587bb7a859301ebae65a933fa3739ed9d95457a1bd8e`
    - `task_three_objects.json`（465,146 字节）`74b74d3c8827c0387a3f24ee9efa7edd90b2d53af3daacb9961341af66f750a0`
    - `task_five_objects.json`（1,023,400 字节）`6f747716801cb688d6b9a509f309a15c934b7afe611535830a004ceeb0cd6285`
    - `task_seven_objects.json`（1,818,680 字节）`29126218e7354afda8f50ab2a44daaefdd63cc2bc23123c6b260b27dea3590a2`

**重要限制**：以上数据全部是英文，与项目当前的字符级中文 649 词表不匹配。若要作为训练语料，必须先决定"翻译成中文并扩充词表"或"改用字节级/BPE 编码"，这属于另一次实验，不能直接混入现有训练。在此之前它们只能用于设计参考与离线协议校验。

## 作为实体名来源的人民日报 1998 语料（2026-11-30）

- 文件：用户提供 `renmin.txt`，10,648,033 字节，SHA256 `ef95b454656b9580a28753245317b2d8f1088269b44c6015308d25c90647d3b0`。UTF-8，带词性标注（`词/词性`），含 nr 人名、ns 地名、nt 机构名。
- 用途：只作为**实体名字符串来源**，供 `data/reasoning-diagnostics/name-pool-scaling-v1/` 的 `real173` 臂与真实名留出集使用。没有把语料句子、标注或上下文送入训练；只合并相邻 nr/ns/nt 得到二字实体名，并要求全部字符在 649 字检查点词表内、且不含提示词或解析器字符。
- 提取结果：13,012 个不同实体提及，其中二字且在词表内的 197 个（173 个训练池 + 24 个留出），逐条频次见 `real-name-source.jsonl`。
- 许可：该语料的公开许可未能独立确认，商用授权需另行核实。仓库不提交 10 MB 原文件，只保存派生的名字列表；原文件路径与 SHA256 已固定。
- 限制：1998 年新闻语料，人名/地名分布不代表现代口语；仅作为「真实名字 vs 合成名字」的对照。

## 外部 NER 语料（2026-11-30 下载，只抽实体名）

来源仓库：`https://github.com/GuocaiL/nlp_corpus`（用户提供，无仓库级 LICENSE）。只读解析其中的 JSONL `entity_list`，抽取二字人名/地名/机构名；语料原文、句子和上下文均未进入训练，也未提交到本仓库。

| 上游路径 | 本地文件 | 字节 | SHA256 |
|---|---|---|---|
| `open_ner_data/MSRA/msra.txt` | `msra.txt` | 11,917,184 | `965a921c3243f2a99ce94cb47880acc9084d0010f974b54bc5c287767a9e84f2` |
| `open_ner_data/cluener_public/train.txt` | `cluener_train_full.txt` | 3,693,564 | `2ddf21ad29271ae2cc840ec8f83b5d329dd44e72b12f508c1009adde7fc3787a` |
| `open_ner_data/boson/boson.txt` | `boson.txt` | 3,860,478 | `083996823c776e5280714562a20ff76f054bf563b5f48f7c5f8abe1541c5d594` |
| `open_ner_data/ResumeNER/train.txt` | `train.txt` | 1,778,072 | `8a5029ae4d476afa319e0541f27d59c4d357477e22149a42cdb4ef2f88738c38` |
| `open_ner_data/weibo/weibo_ner_train.txt` | `weibo_ner_train.txt` | 317,844 | `bfa532d85db1c8c79de4f4dd234c5d535af2f4372a90603a9a31612c5ca5ef51` |
| `open_ner_data/people_daily/people_daily_ner.txt` | `people_daily_ner.txt` | 11,709,985 | `6d239843ff28d0012cd53c7a6c6fd7dbdcaf1e2e407ea2e1da4cc88009b1dd6d` |

- 过滤条件：实体类型属于人名/地名/机构类；长度恰为 2 个汉字；全部字符在 649 字检查点词表内；不含提示词与严格解析器字符。
- 结果：合并后 486 个可用于训练的真实名（另 24 个留出），明细在 `data/reasoning-diagnostics/name-pool-capacity-v1/manifest.json` 的 `real_corpora` 与名字池中。
- **许可**：该仓库没有 LICENSE 文件，上游各数据集（MSRA、CLUENER、Boson、Resume、Weibo、人民日报）的许可也没有在仓库中统一声明。按“许可未确认”处理：仅用于本地研究/教学，不再分发；商用前必须逐一核实上游许可。

## 唐诗宋词元曲（2026-12-01，简体，只抽 900 篇）

- 仓库：`https://github.com/chinese-poetry/chinese-poetry`，commit `b8594f81a89752241442f2ce267d6f66f96704ee`，仓库 MIT；古典文本本身为公版。
- 使用目录：`全唐诗/poet.tang.*.json`、`宋词/ci.song.*.json`、`元曲/yuanqu.json`。仓库约 227MB，本轮用稀疏检出只取这三个目录（约 167MB）。
- 繁简转换：OpenCC `TSPhrases.txt`（Apache-2.0，SHA256 `1b1e60a3d50492bc088bcd4372152570b5f0ccbe2ded0b66c90b6b8eeb5f849f`）与 `TSCharacters.txt`（SHA256 `9ff46a7d30e5765375eb13d33f2b03a34d298913caf2b120380679f33ae1642d`）。
- 选集：每源 300 篇（唐 300 / 宋词 300 / 元曲 300），2–8 行、8–120 字、全部字符为汉字或中文标点；按篇 80/10/10 切分，篇目零重叠。
- 产出：`data/poetry/v1/`，词表 `vocabulary-poetry.txt` 共 8,158 字（原 4,158 + 新增 4,000）。文件 SHA256 见 `manifest.json` 与 `docs/logs/2026-12-01-poetry-corpus.md`。
- 限制：字符级转换可能有个别短语级错误；仓库不提交原始语料，只保存派生出的 900 篇简体文本。

## 规则探针的百万名字池（2026-12-01）

- 真实名来源一：已有 NER 抽取（MSRA/CLUENER/Boson/Resume/Weibo/人民日报），见上文；在 4,161 词表内、2–4 字的人/地/机构名。
- 真实名来源二：THUOCL（清华开放中文词库，`https://github.com/thunlp/THUOCL`，**MIT**），使用 `data/THUOCL_diming.txt`（地名，44,804 条）与 `THUOCL_lishimingren.txt`（历史名人，13,658 条），过滤为 2–4 字、全部字符在 4,161 词表内、不含模板字符。
- 合并去重后真实名 46,660 个；再用词表内汉字随机生成 2–4 字合成名，补足到训练池 1,000,000、留出池 20,000（零重叠）。
- 产物：`data/reasoning-diagnostics/rule-megapool-probe-v1/`，训练 60,000 行、留出 2,000、留出反事实 2,000；全部 64,000 行经独立闭包检查，0 错。
- 限制：合成名多为随机汉字组合，不代表自然语言名字分布；它们只用于"模型无法按名字查表"的压力测试。
