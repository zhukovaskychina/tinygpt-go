# P0 对齐语料（数学/推理/工具）

- 日期：2026-12-06
- 类型：数据重建（未训练、未改权重、未改冻结包）

## 问题

六能力基线 math 0、reasoning 36、chat 45、essay 0、tools 0、process/cot 7（各 100 题），验收未通过。12-05 的 18,526 步后 math 0→8、cot 7→26、reasoning 36→37，tools 仍 0。对齐审计（`docs/logs/2026-12-06-training-eval-alignment-audit.md`）显示训练包与 retention 评测不是同一套任务家族与 wire format，零覆盖家族不会因加步数自动出现。

本次目标：先补 P0 三项（数学、推理、工具），全部按评测模板重建，逐行程序验算，并给出可运行的 pilot 配置；不启动正式训练。

## 根因

沿用对齐审计结论：训练 `math.new` 中文算子 1.48% vs 评测 62%、直答 + `答案：` 0% vs 100%、分数 0；`reasoning.new` 传递比较 100% vs 评测 33%，地点/析取/否定/移动 0% vs 38/28/39/10%，`答案：` 28% vs 100%；`tools.new` 工具名与评测零重叠、裸 JSON + user schema vs `调用：` + `结果：`。详见上述审计记录。

## 处理

1. 新增离线生成器 `scripts/build_p0_alignment_corpus.py`，输出到新目录 `data/p0-aligned-20261206/v1/`（已存在则拒绝覆盖；`deployment=false`）。
2. 行格式采用原 codex 包的 `tinygpt-course-row-v1` 契约：`messages` + `answer_spans`（`{message_index,start,end}`，assistant 内容 Unicode 字符偏移），并补 `schema/category/subject/split/source_origin_class/quality_status/metadata/provenance`。不是自定义格式。
3. 数学：13 个评测家族逐一复制 `scripts/prepare_generalization_sets.py` 的模板（四位加、三位乘两位、三位除、三位小数、分母 21–99 分数、方程、长方形/平行四边形面积、应用题、七位比较、两种改写），每题重算答案，`答案：X。`，无“题纸编号”干扰，题目与评测零重叠。
4. 推理：复用与评测世界不相交的冻结池 `data/babi-zh-stage12/v2-large/curriculum/*.train.direct.jsonl`（place/size）与 `data/reasoning-v4/{train,dev}.jsonl`（position/movement/size，按答案理由分类），再用同模板合成补足；三态均衡（place/position 各 1/3，size 40/40/20），逐行按集合语义/闭包/移动模拟重算，统一 `答案：X。` 或 `推导：…；答案：X。`。
5. 工具：按评测 wire format 重建：user 提问 → assistant `调用：{"name":...,"arguments":{...}}` → user `结果：...` → assistant 自然语言收尾；工具名 `add`/`multiply`/`get_time`/`get_weather`，参数 `a`/`b`/`city`；天气城市、时间值、错误地点与评测不重叠，靠 `结果：` 回合泛化。
6. 训练侧：`tools/torch_train.py` 增加 `--answer-aux-weight`（按 `answer_spans` 逐行等权答案 CE，`(base+w*answer)/(1+w)`，与 `train_comprehensive_course.row_objective` 一致）、`--category-weights`（按池加权采样）以及 `started_at/finished_at` 的 `.meta.json`。默认值不变，旧行为保持。
7. 新增 `scripts/mix_p0_pilot.py`：把 P0 与冻结回放池混成单文件，每个池一个 `category`，权重即固定池均值；`scripts/p0-pilot-launch.sh` 给出 GPU 训练与评测命令。

规模：

| 文件 | 行数 | assistant 字符 | 说明 |
|---|---:|---:|---|
| math.train | 39,988 | 358,630 | 13 家族各 3,076 |
| math.dev | 1,300 | 11,691 | 每家族 100 |
| reasoning.train | 27,231 | 304,519 | place 11,661 / size 7,170 / position 5,070 / movement 3,330 |
| reasoning.dev | 1,000 | 9,527 | 380/330/170/120 |
| tools.train | 16,000 | 972,797 | add 4,800 / multiply 4,800 / weather 3,520 / time 1,600 / error 800 / no-call 480 |
| tools.dev | 600 | 30,757 | 每类 100 |

回放混合（`/root/autodl-tmp/p0-pilot-20261206-v1/data/mix.jsonl`）：155,386 行，replay_ratio 0.4。P0 权重 math 0.28 / reasoning 0.19 / tools 0.13；回放 dialogue.old 0.05、dialogue.new 0.04、essay.old 0.05、cot.old 0.08、knowledge.new 0.07、poetry.new 0.05、reading.new 0.03、user_state.new 0.03。排除 `tools.old`/`math.old`/`reasoning.old`（wire format 与 P0/评测冲突）、`math.new`/`reasoning.new`/`tools.new`（被 P0 取代）、`essay.new`（控制总行数）。

## 证据

- 生成器与审计脚本：`scripts/build_p0_alignment_corpus.py`、`scripts/audit_p0_alignment.py`、`scripts/mix_p0_pilot.py`、`scripts/p0-pilot-launch.sh`。
- 语料 manifest：`data/p0-aligned-20261206/v1/manifest.json`（含每个文件 SHA256、家族/标签分布、评测集 SHA256、`deployment=false`）。
- 文件 SHA256：
  - math.train `2a4c49ca651fee4fcdc05af8d9418fc1052d48fd1d63c330ea8b5473d3ba29a2`
  - reasoning.train `e1867ce601c9e48c757420c50988efd81bf282fbdc3e8558ed99162d448cc5bb`
  - tools.train `e616b3b87156dfff033dbce46a55a3f9edcefab99475d532041231edb7627c1c`
  - mix.jsonl `ea45a6e1d868ca3ccc013bad0d16834c872735276978f2e06214a75a77c1b78e`
- 审计结果（`scripts/audit_p0_alignment.py`）：三份 train/dev 的 `invalid_rows=0`、`eval_question_overlap=0`；math/reasoning 无重复题；tools 重复题为时间/天气提示复用（`duplicate_questions=6,386`），但 add/multiply 数值题与评测零重叠。
- GPU 位置：`/root/autodl-tmp/p0-aligned-20261206/v1`（解压后 SHA 与本地一致）；pilot 目录 `/root/autodl-tmp/p0-pilot-20261206-v1`。
- 冒烟：3 号机 RTX 6000D，改动后的 `torch_train.py` 以 `--steps 3 --batch 2 --answer-aux-weight 0.5` 跑通，写出 `data/smoke.json` 与 `.meta.json`，`finished_at=2026-12-06T11:34:38+0800`；验证后已删除临时权重。
- 代码测试：Python `py_compile` 通过；本机 PATH 无 Go 工具链，`go build/vet/test` 未执行（本次未改 Go 代码）。推理能力未验证。

## Pilot 配置（未启动）

- init：`/root/autodl-tmp/elementary-core-optimization-20261205-v1/student-training-v1/mixed-2026-12-05-120249-comprehensive-balanced-course.json`（SHA256 `a7612171bfbc69ed310884fdc96279eb1fd121ce5aac389f1dd307c5b06b16d7`，即 12-05 六能力基线权重）。
- 数据：`data/mix.jsonl`，155,386 行；20,000 步 × batch 32 = 640,000 visits；P0 占 60% → 384,000 visits：math 约 4.5 epoch、reasoning 约 4.5、tools 约 5.2；全混合约 4.1 epoch。replay 40%，等于下限。
- 超参：lr 1e-4、answer aux 0.5、GELU/ALiBi 原配置、`--max-seq 1536`、seed 20261206、log-every 200、save-every 2000。
- 预计：3 号机上次同模型 batch 32 为 0.306 s/step，20k 步约 100–110 分钟（含编码与保存）。
- 命令：`bash scripts/p0-pilot-launch.sh`；训练后 `bash scripts/p0-pilot-launch.sh eval` 跑六能力 retention 100 题。日志 `/root/runs/p0-pilot-20261206-v1.log`。

> 该 P0-only 混合（155,386 行、replay 0.4）已被下方“阶段二”的 P0+P1 混合（197,686 行、replay 0.30）取代；实际启动用阶段二的配置。

## 状态

部分解决。P0 数据已生成、审计、上传，pilot 可一键启动；正式训练与六能力复核尚未执行，推理能力仍未通过。下一步：启动 pilot → 跑六能力矩阵与 P0 dev 分家族准确率 → 若 math/reasoning/tools 的精确率明显上升且 chat/essay/cot 掉不超过 5 点，再按 P1 补 CoT 地点证明、作文提示模板、单轮聊天。

---

# 阶段二：P1 对齐语料（CoT/作文/聊天）

## 问题

对齐审计显示 P1 三项同样是零覆盖/反向覆盖：CoT 训练地点约束 12.67% vs 评测 100%，三态答案 17.3% vs 100%；作文 `写一篇作文` 0% vs 100%，`为题` 3.79% vs 100%；聊天单轮 0.7% vs 98%，年级/城市各 1 条，`等于X` 0% vs 9%。P0 只补了数学/推理/工具，本次补 P1。

## 根因

训练包用的 `cot.old`/`essay.new`/`dialogue.new` 与 retention 评测不是同一套模板；而 `data/mixed-7m/v1/` 的 train 划分正是评测 `gen` 划分的互补集（按行哈希 5% 切分），作文/聊天的评测模板在该 train 中有完整覆盖。CoT 的评测模板则来自 bAbI-zh 的 proof 视图，需要补 `请写出推导过程。` 后缀。

## 处理

1. 新增 `scripts/build_p1_alignment_corpus.py`，输出到新目录 `data/p1-aligned-20261206/v1/`（拒绝覆盖、`deployment=false`），行格式仍为 `tinygpt-course-row-v1`。
2. CoT：读取 `data/babi-zh-stage12/v2-large/curriculum/information-step{1,2}.train.proof.jsonl`，去掉评测世界、去重，问题末尾加 `请写出推导过程。`；用同模板合成补到 12,000。每行重算标签，并验证 `推导：…；答案：X。` 的支撑事实确实能推出该标签（集合语义），未知答案统一加 `，已有信息不能确定`。
3. 作文：从 `mixed-7m/v1/train.jsonl` 取 `【作文】` 行，去掉任务标签，保留 `请以《…》为题写一篇作文。` 原提示；只保留 rubric 能过的行（40–900 字、≥5 句、≥80 个不同字符）；按 (问题, 答案) 去重。评测与训练按行哈希切分，允许同名标题但禁止整行相同，因此标题可复用、目标作文不泄漏。
4. 聊天：从 `mixed-7m/v1/train.jsonl` 取 `【对话】` 行与多轮行的第一轮，按问题/答案对去重；再合成 persona（姓名/年级/城市/爸爸）、算术（`等于X。`）、未知学科（“还没学过”五种说法）、常识（三角形/直角/红楼梦/积分）单轮问答。配额覆盖评测家族，所有行单轮。
5. 过滤：拒绝含 `【`/`】`、换行、U+FFFD 替换字符的行（mixed 源里有少量乱码）。
6. 混合：`scripts/mix_p0_pilot.py` 增加 `--p1`，把 P0/P1/回放合成一个 `category` 池文件；`scripts/p0-pilot-launch.sh` 权重同步更新。

规模：

| 文件 | 行数 | assistant 字符 |
|---|---:|---:|
| cot.train | 12,000 | 332,978 |
| cot.dev | 420 | 8,926 |
| essay.train | 5,300 | 3,129,371 |
| essay.dev | 296 | 170,700 |
| chat.train | 25,000 | 362,569 |
| chat.dev | 1,000 | 14,529 |

## 证据

- 文件 SHA256：cot.train `a1dcef260314d71af53f160c0002ab478890470bba61612e575333a48cdcf3ed`；essay.train `769fcbc71cc0d6db61f9859dc73fbded2d5a1a24f6a2cf894ee7cafbd885caea`；chat.train `4c5e1cb196e6932205e669cd393534b052567cbfb8590fa8126856c9a07f343a`（见 `manifest.json`）。
- 审计（`scripts/audit_p1_alignment.py`，结果在共享笔记 `p1-audit.json`）：
  - cot 12,000：`invalid_rows=0`、`eval_overlap=0`、`proof_rows=12,000`；标签 是 4,535 / 否 3,738 / 无法确定 3,727。
  - essay 5,300：`invalid_rows=0`、`eval_overlap=0`、`full_prompt=5,300`、`rubric_pass=5,300`，长度中位 603（评测 608）。
  - chat 25,000：`invalid_rows=0`、`eval_overlap=0`、`single_turn=25,000`、`equal_style=3,003`；家族 other 6,421 / math 7,942 / unknown 9,360 / knowledge 717 / persona 560。
- GPU：`/root/autodl-tmp/p1-aligned-20261206/v1`（SHA 与本地一致）；混合文件 `/root/autodl-tmp/p0-pilot-20261206-v1/data/mix.jsonl`，197,686 行，SHA `b1562df5b5343935e476303436a9ce5a582b297001267b51ae0ac4a8cc6c855c`，旧格式回放 0.30。
- 冒烟：混合后 14 个 category、3 步 batch 4 跑通，`max_seq=1005`、`truncated_rows=0`，`finished_at=2026-12-06T11:55:25+0800`。

## 更新后的 pilot（仍未启动）

- 数据：197,686 行；P0 权重 math 0.21 / reasoning 0.14 / tools 0.09；P1 cot 0.08 / essay 0.07 / chat 0.11；旧格式回放 0.30（dialogue.old .03、dialogue.new .03、essay.old .03、cot.old .05、knowledge.new .08、poetry.new .04、reading.new .02、user_state.new .02）。P0+P1 对齐数据合计 0.70，回放等价（P1 0.26 + 旧池 0.30）0.56。
- 20,000 步 × batch 32 = 640,000 visits：math ≈ 3.4 epoch、reasoning ≈ 3.3、tools ≈ 3.6、cot ≈ 4.3、essay ≈ 8.5、chat ≈ 2.8；全混合约 3.2 epoch。
- init、lr、aux、max-seq 不变；预计 100–120 分钟（作文进入混合后序列更长，冒烟 mean_seq 258）。

## 状态

P1 数据已生成、审计、上传，并已并入 pilot 混合；正式训练与六能力复核仍未执行。下一步仍是启动 pilot 后跑六能力矩阵与 P0/P1 dev 分家族准确率。

---

# 阶段三：Pilot 训练与六能力复核（已跑完）

## 训练记录

| 项 | 值 |
|---|---|
| 日期 | 2026-12-06 |
| 数据 | `/root/autodl-tmp/p0-pilot-20261206-v1/data/mix.jsonl`，197,686 行，SHA256 `b1562df5b5343935e476303436a9ce5a582b297001267b51ae0ac4a8cc6c855c` |
| 初始化 | `mixed-2026-12-05-120249-comprehensive-balanced-course.json`，SHA256 `a7612171bfbc69ed310884fdc96279eb1fd121ce5aac389f1dd307c5b06b16d7`（`-init`，非 `-vocab`） |
| 步数 / batch / lr | 20,000 × 32，lr 1e-4，seed 20261206，aux 0.5；模型上下文 **8192**（init config `context=8192`），本次预处理 `--max-seq 1536` |
| epoch（`steps×batch÷行数`） | math 3.36、reasoning 3.29、tools 3.60、cot 4.27、essay 8.45、chat 2.82；全混合 3.24 |
| 回放 | 旧格式 0.30；排除 `tools.old`/`math.old`/`reasoning.old`（wire format 冲突）与 `math.new`/`reasoning.new`/`tools.new`（被 P0 取代）、`essay.new` |
| 训练内核 | PyTorch（GPU 3 号机 RTX 6000D），未用 Go `-fast-kernel` |
| 序列 | 编码后最长 1512、mean 141.1、`truncated_rows=0/197686`；1512 < 1536 < 8192，本次没有截断任何一行，8K 上下文能力未被改动 |
| 耗时 | 3,196.8s（约 53 分钟），含保存 3,230.9s |
| 末步 loss | 0.6123（`final_loss=0.6585111618041992`） |
| 输出 | `/root/autodl-tmp/p0-pilot-20261206-v1/data/p0-pilot-run1.json`，475 MB，SHA256 `e324967939b34fbebe3c3dbd50a8498a48084ef6c0e27c9c1a3e2cc069cdabd1`；`.meta.json` 写 `started_at=2026-12-06T12:12:57+0800`、`finished_at=2026-12-06T13:06:48+0800`、`deployment=false` |
| 日志 | `/root/runs/p0-pilot-20261206-v1.log`；评测日志 `/root/runs/p0-pilot-eval.log` |

口径说明：模型的上下文长度是 init 检查点里的 `context=8192`，`--max-seq` 只是 `torch_train.py` 预处理时的截断上限，不改变模型的位置编码或上下文能力。本次最长编码行 1512，低于 1536，实际零截断；`scripts/p0-pilot-launch.sh` 已把后续运行的 `--max-seq` 改为 8192，避免以后的长样本被预处理截掉。

## 六能力前后对比（retention 100 题/能力）

| 能力 | 冻结基线（12-04） | pilot init（12-05） | 候选（本次） | 对比基线 | 对比 init |
|---|---:|---:|---:|---:|---:|
| math 精确 | 0 | 8 | **56** | +56 | +48 |
| reasoning 精确 | 36 | 37 | **85** | +49 | +48 |
| chat 精确 | 45 | 14 | **36** | **−9** | +22 |
| chat rubric | — | 62.8 | 74.05 | — | +11.25 |
| essay 精确 / rubric | 0 / — | 0 / 69.4（截断 62） | 0 / 72.05（截断 74） | 0 | 0 / +2.65 |
| tools full_correct | 0 | 0 | **69**（196 轮） | +69 | +69 |
| cot 精确 | 7 | 26 | **38** | +31 | +12 |

候选输出：`/root/autodl-tmp/p0-pilot-20261206-v1/data/p0-pilot-eval.json`（summary JSON 后接逐题 raw 行），仓库副本 `data/p0-aligned-20261206/v1/eval/p0-pilot-eval.json`，SHA256 `b4fa513fe496225432f6250f583b34acff7c429b65643a4427140c1ba4e75736`。chat 的 36 是评测器按最终 assistant 轮判定的精确数；raw 行是 JSON 列表，不能按整行字符串解析。

## 分家族结果（100 题抽样）

- **math 56/100**：比较 7/7、应用题（读数页数）7/7、方程 14/15、四位加 12/15、三位除 6/8、小数加 4/8、分数 4/8、应用题（单价）2/8、三位乘两位 **0/8**、面积 **0/16**。错误多为差几十/几百的进位错误（如 252×39 答 9948、长方形 8440×3866 答 32088340），不是格式错误。
- **reasoning 85/100**：place 33/38、size 27/33、position 14/17、movement 9/10、where 2/2。三态与 `答案：` 格式已稳定。
- **cot 38/100**，`len_ratio=0.878`（预算 160）；失败主要是证明链与答案不匹配或标签错，非格式。
- **chat 36/100**，rubric 74.05：算术 9/9、常识 12/28、城市 6/9、未知学科 5/26、爸爸 2/12、年级 1/7、姓名 1/7。失败绝大多数是同一语义的不同措辞被精确匹配判错，例如 gold `我读三年级。` vs `我读小学三年级。`、gold `zhukovasky是我爸爸的名字。` vs `我爸爸叫zhukovasky。`、姓名 gold 带城市年级而预测只答姓名。内容多数正确，但按精确匹配口径就是失分。
- **essay 0/100**，rubric 72.05，**截断 74/100**（1024 token 预算）；生成没有及时收尾，出现重复填充。
- **tools 69/100**，full_correct 与 final_correct 一致，196 轮里调用格式与收尾都基本成立。

## 判定

- 相对 pilot init（12-05）六项全部上升，说明对齐语料起作用：零覆盖家族补上后，math/reasoning/tools 从个位数/零跳到 56/85/69。
- 但按 AGENTS.md 的交付口径，基线是冻结的 12-04 六能力矩阵：**chat 45→36（−9），超过 5 点，属于回归**。因此该权重**不是交付候选**，单权重验收未通过。
- math 内部仍两极：比较/方程/读数已会，三位乘两位与面积 0，分数/单价弱。56 的总分不能当作数学已解决；按硬性约定 5 报分家族。
- essay 的 74% 截断是新问题，不是分数波动。

## 下一步假设（未验证）

1. chat 回归：P1 chat 的 persona 答案用了自定义句式（`我读小学三年级。`），与评测模板的规范句式不一致。下一版应只从 `mixed-7m/v1` train 划分（评测 gen 的互补集）提取与评测同模板的 persona 回答，并提高 chat 权重/回放。
2. math 乘法/面积：3.4 epoch 对三位乘两位与四位数乘积可能仍在拟合区间之前；先加 math 权重或步数把这两族推到非零，再谈分数/单价。
3. essay 截断：需要检查 EOS 学习与训练作文长度分布，74% 截断说明模型没学会在 600 字附近停止。
4. cot 38：证明链与标签一致性仍需按三态分组看 CE，单看 exact 不足以定位。

## 状态

部分解决。P0/P1 对齐语料 + 单次 pilot 把 math/reasoning/tools/cot 显著推高，但 chat 相对冻结基线回归 9 点，essay 截断 74%，数学两个家族仍为 0；交付验收未通过。代码层面本轮只改 Python 训练/生成脚本，未改 Go；本机无 Go 工具链，`go build/vet/test` 未执行，推理能力结论以上表实测为准。
