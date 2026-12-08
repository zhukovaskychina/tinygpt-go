# natural 工具训练准备与严格验收交接

> 给 Claude：请先阅读相关代码，按下列任务直接开始实现，不需要另行等待计划确认；操作权限按当前模式处理。做完后运行相关检查和测试，说明结果。可使用 `superpowers:executing-plans` 按任务执行；本轮先完成 Python 开训检查与评测对齐，不启动第三轮训练。

**Goal：** 基于已冻结的 clean-v2 数据，补齐可复现的 Python 开训检查和严格验收入口，避免再次用冲突监督、错误提示或宽松判分评估同一权重。

**Architecture：** 复用现有数据清理器、真实工具执行器及 60/40 回放训练器。新增薄入口管理检查、预算和证据；保持旧数据、旧输出、生产权重不变。

**Tech Stack：** Python、unittest；未来训练与模型生成使用 PyTorch。Go 仅按 AGENTS.md 做仓库兼容性检查。

**Spec：** `AGENTS.md`、`docs/logs/2026-12-03-natural-data-cleanup-and-strict-eval.md`、`data/natural-chat-tools-clean-v2/manifest.json`。历史需求和预算见 `docs/logs/2026-12-03-natural-chat-tools-trial.md`，但旧宽松成绩已由严格重评分取代，历史训练授权不能复用。

## 工作目录与边界

- 实际实施目录：`D:/workspaces/GolandProjects/tinygpt-go`。最新 Python 脚本和数据位于此处。
- 交接编写目录：`C:/Users/zx187/.antumi/worktrees/9be66fdd/tinygpt-go`。两处 HEAD 均为 `59f9d41a39cf37ca3a540d73cdbce5356b309616`，但未跟踪文件和工作区改动不相同，不能仅凭 HEAD 判断内容齐全。
- 开工先看实际目录的 `git status --short` 和 AGENTS.md。现有 Go 推理可视化、Web、`tools/torch_gpt.py` 等有他人未提交改动；不要清理、覆盖、回退或顺便提交。
- 本轮实现范围为新增 Python 检查/验收入口、必要的 Python 回归测试和新日志。优先包装复用；只有复现明确缺陷才改已有脚本，不重构模型、服务或前端。
- 训练与核心能力验证均用 Python。已有 Go 检查已结束，本轮只有文档或新增独立脚本时不重复用 Go 检查证明 Python 正确性。若以后改动训练或推理路径，仍按 AGENTS.md 跑 `go build ./...`、`go vet ./...`、`go test ./...`。
- 不添加运行时题型路由、标签补回、工具名纠错、关键词选工具或规则替模型作答。宿主只执行模型发出的合法工具调用。
- 不部署；不覆盖任何冻结数据、旧评分、旧模型；目标目录已存在时拒绝写入。旧 manifest 的三个 false 保持原样，新实验用独立清单。

## 已完成的事实

| 项目 | clean-v2 状态 |
|---|---|
| 训练输入 | `train.jsonl`，48,468 行 |
| 回放输入 | `replay.jsonl`，24,000 行，math/reasoning/chat/essay/tools/cot 各 4,000 |
| 首轮补充 | add、multiply、get_time 各 3,000；已包含在 train 中，不要再次拼入 |
| 回放补充 | 1,842 行，已包含在 replay 中，不要再次拼入 |
| 已定位动作冲突 | 3 → 0；调用参数冲突 0 |
| 两流完整对话重叠 | 2,977；保留曝光、唯一内容只计一次，不直接删掉作文回放 |
| 唯一完整对话 | 69,491；含 persona/协议 12,905,144 字符 token，其中 assistant 监督与 EOS 7,068,542 |
| 序列与词表 | 最长 946/1,024；unified-v1 字符表 OOV 0 |
| 限制 | 时间补充只有 12 种首轮问法；未全面审核非工具数学/推理真值或聊天/作文质量 |
| 开训状态 | `deployment=false`、`training_authorized=false`、`training_ready=false`；没有新训练和新权重 |

直接数学作答使用普通自然语言指令“请直接作答，不调用工具。”区分工具任务。回放已将 mul 规范化为 multiply；天气、温度和不兼容的旧时间样本已隔离。不要在运行时再次添加 mul 别名来掩盖模型错误。

旧输出仅严格重评分，**没有重新生成**：

| 已打开的 20 道工具开发题 | 严格闭环 | add | multiply | get_time |
|---|---:|---:|---:|---:|
| 第一轮 | 5/20 | 5/7 | 0/7 | 0/6 |
| 第二轮 | 1/20 | 1/7 | 0/7 | 0/6 |

最终入口：`out/natural-cleanup-20261203/final-first-strict/summary.json` 与 `final-round2-strict/summary.json`。旧日志中的 8/20、4/20 是宽松口径，不用于当前验收；这些开发题不能称为盲测。

### 输入指纹

| 文件 | SHA256 |
|---|---|
| `manifest.json` | `0a554801a42ba8d4601bfa29a3a5c15472482e9c220d879ef85ecbcfab33df60` |
| `train.jsonl` | `628bf1f4c3e675e3d48deec847f1b77043901fc914e609aeba7b4e94f4ccf624` |
| `replay.jsonl` | `ad71af6864028522743da110b12ff91d8a46b4ba8e10d8c09bc0241b3b1cadf4` |

其余四个输出和八个来源指纹见 manifest。2026-12-03 编写交接时已核对六个输出指纹与行数，全部匹配；这不等于重新执行了全量语义审计。

## 先读这些代码

| 文件 | 已有职责与实施注意点 |
|---|---|
| `scripts/prepare_natural_tools_clean.py` | `clean_row`、`audit_actions`、`build_dataset`；清理、冲突扫描、补充、冻结；不是训练器 |
| `scripts/trial_natural_chat_tools.py` | `parse_tool_call`、`validate_arguments`、`execute_tool`、`assess_tool_record`、`run_tool`；真实调用→宿主结果→同一模型最终回答 |
| `scripts/rescore_natural_tools.py` | `rescore`；只重评分 raw，不导入模型、不生成；拒绝缺题、重题和覆盖 |
| `scripts/train_binding_course.py` | `Corpus`、`UnseenFirstSampler`、`sample_update`；60/40 回放、逐行曝光、微批次、日志及结束时间；优先复用此训练器 |
| `tools/torch_train.py` | `PREFIX`、`encode_row`；persona、问答协议、assistant 内容/换行/EOS mask。独立 main 没有上述双流采样，不能直接替换历史训练器 |
| `tools/torch_gpt.py` | 权重读写、Encoder、GPT、生成；已有他人改动，先只读，不扩大到模型改造 |
| `scripts/eval_six_abilities.py` | 六能力、rolling/gold 模式；去标签不会自动加入新的直接作答指令，tools rolling 也不等于真实执行闭环 |
| `scripts/audit_train_eval_alignment.py`、`scripts/audit_rule_shortcuts.py` | 主要面向结构化推理数据，不能拿自然聊天/工具 JSONL 直接套用后声称已通过通用审计 |
| `scripts/test_prepare_natural_tools_clean.py`、`test_trial_natural_chat_tools.py`、`test_rescore_natural_tools.py` | 已有 24 个 Python 测试，优先保留并扩展有实质风险的覆盖 |

## Review Focus

1. SHA、缺题、重题、输出目录冲突必须失败，不能缩小分母或覆盖旧证据。对应任务一、二。
2. 补充文件已经纳入两条数据流，不能重复拼接；跨流共有内容与实际曝光分开统计。对应任务一。
3. 相同可见输入不能同时要求直接回答和调用；数学评测提示必须对齐新合同。对应任务一、二。
4. 非空最终回复、正确数字子串、错误时间、错误工具名均不能成为闭环通过；保守格式白名单的局限保留。对应任务二。
5. corpus 规模、预算或授权未满足时，检查入口不能导入训练 main 或触发 optimizer step。对应任务一、三。

## 任务一：实现只检查的 Python 开训入口

**新增：** `scripts/preflight_natural_tools.py`、`scripts/test_preflight_natural_tools.py`。复用已有审计函数，不复制一套清理逻辑。

**接口：** CLI 接收 `--data-dir`、`--init`、`--persona`、`--suite`、`--out`；可选预算 `--steps`、`--batch`。输出新的 `preflight.json`，记录逐项检查、输入 SHA256、行数/唯一内容、阻断原因和最终 `training_ready`。预算缺失允许完成静态检查，但必须记录阻断，不能填入虚构授权。

- [ ] 先写测试并确认失败：散列不匹配、输出已存在、缺回放能力、补充重复拼入、预算缺失或不合法时无法判为 ready；检查过程不启动训练。
- [ ] 实现全部输出指纹核对、两流行数与六类配额、完整对话/规范化可见历史冲突、OOV、含 persona 的最长序列和有效监督 mask 检查。使用实际初始化词表复核，不能只依赖 unified-v1 OOV=0。
- [ ] 唯一内容 token 和监督 token 分开记录，排除两流重复计数；按实际 checkpoint 参数量检查 AGENTS.md 的 2–3 倍唯一 token 规模门。现有清理记录已注明不足，不可通过多 epoch、改标志或将 72,468 行都称为唯一数据绕过。
- [ ] 对推理子集做适用的结构对齐/捷径检查；无法适配的检查列为未完成并说明原因，不能吞掉解析失败后判通过。不要为了通过开训门擅自扩充大语料。
- [ ] 运行新增单测和既有 24 个测试。用新输出目录检查 clean-v2，保留完整报告；数据完整性通过与开训门未通过可同时成立。CLI 有阻断时返回非零并保留报告。

## 任务二：实现自然提示下的统一严格评测入口

**新增：** `scripts/eval_natural_tools_candidate.py`、`scripts/test_eval_natural_tools_candidate.py`。优先调用现有试用器/六能力模块，避免修改冻结评测数据。

**接口：** CLI 接收 `--model`、`--baseline`、`--suite`、`--data-dir`（六能力源）、`--persona`、`--tools`、`--device`、`--out`。为基线与候选使用同一冻结的评测视图、解码规则和预算；输出逐题 raw、summary、来源指纹与能力前后矩阵。

- [ ] 先写可用 mock 生成器运行的测试：直接作答指令进入模型实际 prompt；基线/候选收到同一视图；漏题/重题报错；旧 raw 的离线重评分不会触发模型生成。
- [ ] 自然试用保持 10 chat / 3 essay / 20 tools / 5 no-tool 的已打开开发集，复用严格闭环 `SCORING_VERSION=strict-tool-loop-v2`。分项报合法调用、工具名、参数、执行、最终忠实性、闭环，以及聊天/作文/禁止调用题的误调用分母。
- [ ] 直接数学任务采用清理后可见指令；转换成新评测视图并保留原始题号和转换说明，不改旧集合。不得依据期望答案或评分标签在运行时替模型选分支。
- [ ] 六能力每类至少 100 题，同一权重覆盖全部类别；若旧评测样本的直接算术混在其他类别，按新的可见输入合同逐项检查，不能只看 capability。已打开评测与训练重叠要显式标识，不能当新题成绩。
- [ ] 严格工具闭环复用真实后端，时间返回留在 raw 中。另保留历史 tools rolling 供可比分析，明确区分固定宿主轨迹与真实执行；不允许用 rolling 代替闭环。
- [ ] 扩展 get_time 验证覆盖未见问法、跨日、两位字段与合法时区变化；如加入反事实宿主结果测试，单列为离线结果忠实性探针，不冒充实时取时成功。
- [ ] 保留并运行现有错误数字子串、错误时间、重复键、布尔参数、尾随文字、错误工具名回归测试；新增入口测试证明未放宽判分。
- [ ] chat/essay 自动 rubric、exact、截断与内容复核分开记录。原目标工具闭环 ≥18/20，但单项通过不代表整体可交付；三态推理另报整组全对、答案位条件 CE、严格格式与停止。缺任一必需指标时如实标未完成。

## 任务三：给出冻结预算与可执行训练配方，本轮不执行

**新增：** `docs/logs/YYYY-MM-DD-natural-tools-python-preflight.md`；如需机器可读配置，写入任务一的新输出目录 `training-recipe.json`。

- [ ] 确认初始化路径、内容 SHA256、参数量、词表和 persona。第一轮/第二轮候选都未通过，不因较新就选择第二轮；先比较同口径基线并记录选择理由。
- [ ] 使用现有 `train_binding_course.py` 参数生成配方：`--init`、`--new`、`--replay`、`--persona`、`--tools`、`--out-dir`、`--steps`、`--batch`、`--sampler unseen-first`、`--max-seq 1024`、`--log-every`、`--save-every`。不发明该脚本不存在的 `--data`、`--replay-fraction` 或 `--dry-run` 开关；只检查由新入口负责。
- [ ] 历史参考配置为 batch=60、steps=1500、lr=1e-4、seed=42、bf16、每步新36/回放24、六类各4；仅作为比较配方，不代表新预算获批。按现有 v2 计算：新曝光54,000/48,468≈1.114 epoch；回放36,000/24,000=1.5 epoch。不能用90,000除以训练行数冒充新数据 epoch。
- [ ] 同时输出逐类和逐行曝光方案、重复内容实际曝光、未见率与截断要求。不同采样器必须按真实消费统计，不用总平均掩盖某类过采样。
- [ ] 分别记录 `implementation_verified`、`training_ready`、`training_authorized`、`capability_passed`；本轮不将任何一项随其他项自动置真。没有新的明确训练授权、开训门通过和有限预算，不运行 trainer，包括所谓短跑训练。
- [ ] 将未来运行要求写全：`python -u`、固定进度日志、log-every≤500、中间快照、30秒内确认首行、成功/失败/停止时间与 meta、NaN/超时/数据错误停止条件，以及不自动续训。远端路径须先检查，不假定旧检查点/进程仍在。
- [ ] 训练后同一权重六能力相对基线下降超过5个百分点视为回归；诊断回放与预算，不拼接另一权重、不自动无限重训。未来产物写新目录、标 `deployment=false`，完成命名、SHA256、meta 和原始输出交付。

## 检查与交付

在实际实施目录运行；本轮编写交接时第一条命令已通过 24/24，下面新增入口的测试命令由 Claude 完成实现后执行：

```powershell
python -B -m unittest discover -s scripts -p 'test_*natural*tools*.py' -v
python -B -m unittest discover -s scripts -p 'test_eval_six_abilities.py' -v
```

所有新增测试文件名已包含 natural 和 tools，会被第一条命令发现。再运行新增 CLI 的 `--help`、临时 fixture 测试和对真实 clean-v2 的只读预检；预检按实际阻断返回非零不能被写成测试失败或被忽略。

最终回复应包含：改动文件、测试命令及通过/失败数量、预检报告路径与阻断原因、是否发生训练/模型生成、是否存在新权重、六能力与严格闭环是否有新增结果。若本轮只完成检查入口，明确写“实现检查通过；未启动训练；模型能力未新增验证”。不要复述旧宽松成绩，不把数据扫描通过说成模型通过。

编写交接时未运行模型、未连接 GPU、未启动训练；只重新执行了既有24个 Python 测试，核对六个输出指纹/行数，并阅读最终严格评分和相关代码。
