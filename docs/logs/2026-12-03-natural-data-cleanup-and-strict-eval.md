# natural 训练/回放清理、首轮工具补充与严格闭环评测

## 日期与范围

2026-12-03（Asia/Shanghai）。用户授权清理数据、补齐首轮工具调用、修正闭环评测，明确要求暂不训练。本次没有启动 CPU/GPU 实验训练，没有生成新模型，没有部署、提交或覆盖旧冻结产物。

## 问题与根因

两轮旧试用报告工具闭环 8/20 与 4/20；复核发现：去标签回放将直接数学答案与工具调用放在相同可见输入下；908 次旧 mul 调用与实际 multiply 协议冲突；第二轮首轮 add 新样本为零；旧判分只要求最终回复非空。部分直接算术还出现在 chat 等能力记录中，不能只信 capability 字段定位动作冲突。

## 阶段一：数据清理

最终版本：`data/natural-chat-tools-clean-v2/`，以第一轮 39,614 行训练数据和去标签六能力回放 24,000 行为来源。

处理：

- 回放工具名 mul 统一为 multiply，共 908 次，保留逐行修改来源。
- 4,000 行 math 及 11,839 行其他包含直接算术的对话增加自然语言首轮指令“请直接作答，不调用工具。”。这不是隐藏标签；训练器仍只看到普通对话，未增加运行时路由。已有数学直接作答的后续评测也须使用相同指令。
- 完整可见历史按空白规范化后检查调用/直接作答冲突、调用参数冲突。自由文本合法多答案不因字符串不同就判冲突。
- 逐次核对调用 JSON、参数类型/值、算术执行结果与最终回答。不支持的天气/温度工具隔离；旧自然语言时间样本与实际后端日期时间格式不兼容，隔离而不编造日期。
- 隔离 1,988 行：get_weather 506、get_temperature 427、旧时间格式 1,053、规范化后重复对话 2。隔离文件保留原行，source-ledger 覆盖全部 63,614 个来源行。
- 原有训练/回放共有 2,977 条内容（tools 221、chat 466、essay 2,290），保留并单列统计。这两者同属训练输入，直接删除会稀释作文。新生成的补充样本则与两者去重。

准备时曾生成 `data/natural-chat-tools-clean-v1/`，因跨流去重会大幅减少训练端作文而不采用。该目录从未训练，保持原样、不覆盖；交付入口仅为 v2。

| 项目 | 最终结果 |
|---|---:|
| 训练行 | 48,468 |
| 回放行 | 24,000（六类各 4,000） |
| 两流合计行 | 72,468 |
| 去重完整对话 | 69,491 |
| 动作冲突 | 3 → 0 |
| 调用参数冲突 | 0 |
| 当前支持工具以外的调用 | 0 |
| 与已打开工具开发题首轮输入重叠 | 0 |
| unified-v1 字符表 OOV | 0 |
| 最长序列（含 persona 与协议） | 946 / 1,024 |

唯一完整对话合计 12,905,144 字符 token（含 persona/协议），其中 assistant 监督与 EOS 为 7,068,542。没有把训练/回放共有内容算作额外唯一数据。该规模不满足 AGENTS 中正式训练语料规模门，不能据此直接开训。

训练端 capability 元数据分布 chat 18,024、essay 3,585、tools 26,859，保留原标签；原抽样器所称 3,614 条作文筛选池与 capability=essay 不是同一统计，不能混报。回放六类仍各 4,000 行。

## 阶段二：首轮工具调用样本

训练端新补充 add / multiply / get_time 各 3,000 行，共 9,000 行。算术覆盖 1–4 位操作数、不同问法和符号；时间返回完整 `YYYY-MM-DD HH:MM:SS CST` 并在最终回答完整引用。全部样本逐次程序校验。

回放被隔离后的工具缺额补充 1,842 行，保持工具类总计 4,000；另存补充文件，不冒充原始回放。

| 首轮调用 | 新训练集 | 新回放 |
|---|---:|---:|
| add | 11,328 | 1,322 |
| multiply | 12,526 | 1,322 |
| get_time | 3,000 | 1,322 |

时间补充 3,000 行只有 12 种首轮问法，不是 3,000 个不同意图；区别主要在宿主返回时间。算术补充各有 3,000 个不同首轮文本。补充集属于训练数据，没有创建或打开新的封存留出集；原 20 道试用题继续属于已打开开发集。

## 阶段三：闭环评测修正

文件：`scripts/trial_natural_chat_tools.py`、`scripts/rescore_natural_tools.py`。

严格闭环要求：完整合法调用 JSON、工具名匹配、参数类型及值匹配、实际执行成功、宿主算术结果正确、最终答案完整且忠实使用结果。重复 JSON 键、额外键/参数、布尔操作数、尾随文字、错误操作数、正确数字的子串、再次调用、错误/非空时间回复均不能判通过。

工具名与参数复制仍分别计分，因此 mul 这一错误工具名即便参数复制正确也不能闭环，但其参数指标不被混淆。非工具题出现不完整调用尝试也计误调用。最终答案采用保守的完整格式白名单，正确但不在约定形式中的自由表达可能被判失败；原始文本仍保留供人工复核。

只复评分旧 raw.jsonl，不加载模型、不重新生成：

| 版本 | 原宽松闭环 | 严格闭环 | add / multiply / get_time |
|---|---:|---:|---|
| 第一轮 | 8/20 | 5/20 | 5/7、0/7、0/6 |
| 第二轮 | 4/20 | 1/20 | 1/7、0/7、0/6 |

最终新证据：`out/natural-cleanup-20261203/final-first-strict/`、`final-round2-strict/`。早期准备评分目录 `first-strict/`、`round2-strict/` 在参数分项统计修正前生成，不作为最终分项统计入口；闭环数相同。旧原始证据文件完全不变。

## 可复现命令

以下数据准备命令仅写指定新目录，目标已存在会拒绝覆盖；没有训练命令：

```powershell
python scripts/prepare_natural_tools_clean.py --out data/natural-chat-tools-clean-v2
python scripts/rescore_natural_tools.py --raw out/trial-untag100-20261203/natural-param/raw.jsonl --out out/natural-cleanup-20261203/final-first-strict
python scripts/rescore_natural_tools.py --raw out/natural-trial-round2-20261203/raw.jsonl --out out/natural-cleanup-20261203/final-round2-strict
python -m unittest discover -s scripts -p 'test_*natural*tools*.py' -v
```

复现到别的新目录不会改动源数据。数据准备阶段还会复查输入散列，若执行过程中输入变化则拒绝写出。

## 冻结与 SHA256

manifest 记录 8 个输入/脚本/词表/persona 的 SHA256，6 个输出文件的 SHA256 和行数。现场再次独立核对全部匹配；原第一轮/第二轮训练数据、回放、试用原输出均保持不变。

| 文件 | SHA256 |
|---|---|
| v2/manifest.json | `0a554801a42ba8d4601bfa29a3a5c15472482e9c220d879ef85ecbcfab33df60` |
| v2/train.jsonl | `628bf1f4c3e675e3d48deec847f1b77043901fc914e609aeba7b4e94f4ccf624` |
| v2/replay.jsonl | `ad71af6864028522743da110b12ff91d8a46b4ba8e10d8c09bc0241b3b1cadf4` |
| v2/supplement-first-turn.jsonl | `509f78d0c09cea27f17212fa8714396b8297b4117e82af7545be6f6369c4a7d3` |
| v2/supplement-replay.jsonl | `80ea6af73530009c93b06dcdea7db795afd787be405a1adfd7c6b758e6cab1f8` |
| v2/quarantine.jsonl | `21c5bc638a2b0e19b42f4e5383e1471b61c96bb8e30591c4b1b0deed8bd0a1e1` |
| v2/source-ledger.jsonl | `d7e0e59c9ef57d7a2f3c9d307fca973b4cc82990427f2eda9141f99fe28280fc` |

来源与原始输出 SHA256 均在 manifest 或最终重评分 summary 中；候选模型仍为此前第一轮/第二轮检查点，没有新权重、初始化或新的训练预算。

## 验证

- Python 相关测试 24/24 通过。旧评测先由回归测试复现误判，再修复并通过；补充测试覆盖别名规范化、直接算术不同可见输入、完整轨迹、六类回放、来源不变、不可覆盖、重复内容曝光保留、历史评分分母完整性。
- 独立全量扫描结果：`out/natural-cleanup-20261203/independent-audit.json`；唯一内容及位数统计：同目录 `content-accounting.json`。
- 独立只读复核另行重算全部 43,337 次工具调用的用户算式、连续运算、分支对应工具名/参数与时间可解析性，未解析 0、发现问题 0；来源/输出散列全部匹配。没有发现待修复实质缺陷。
- Go 常规兼容性检查（不是本次 Python 逻辑有效性的依据）：当前 PATH 无 Go，定位 `C:/Users/zx187/go/go1.27.2/bin/go.exe` 后，`go build ./...`、`go vet ./...`、`go test ./...` 均退出 0。未修改 Go 路径代码或生产权重。

## 状态与局限

已解决本次已定位的数据动作冲突、工具命名/时间格式不一致、首轮样本缺口与宽松闭环判分。**代码与数据检查通过；模型推理能力没有新增通过证据。** 未全面审核非工具数学/推理真值及聊天/作文内容质量；格式白名单有保守性局限。

v2 manifest 明确 `deployment=false`、`training_authorized=false`、`training_ready=false`。本次没有训练行消费、batch、steps 或 epoch，没有 CPU/GPU 训练日志或新检查点。开训前仍需独立确认预算、唯一语料规模、训练/评测对齐、捷径审计与六能力回放/验收安排；本次不自动执行这些训练步骤。
