# 语料来源与使用方式（2026-11-27）

## 本地原创与精确生成

- `tiny.txt`：16 条原创中文短句；最初的语言建模教学实验。
- `elementary/train.txt`：2,295 条基础问答；`eval.txt`：237 条同题组隔离的算术评估样本；`starter.txt`：74 条入门题。算术答案由整数运算产生，基础事实为自行编写的短问答。生成器是 `cmd/corpus`，不是网络数据或真人标注数据的冒名替代。
- `essays/original.txt`：16 篇 AI 原创小学风格短文。用于快速训练和观察背诵/重组现象，不能冒称真实学生作文或经过教师评分的优秀范文。
- `persona/`：用户指定角色的合成对话，包含身份、基础知识、承认不会和解释后的追问。不是儿童真实对话或人工偏好标注集，训练时不读取留出集。细节见 `persona/README.md`。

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
