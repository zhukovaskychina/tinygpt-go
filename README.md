# TinyGPT：纯 Go 训练与生成文本

这是一个可以逐行阅读的 GPT 教学项目：随机初始化权重，预测下一个字符，通过反向传播训练，保存权重，然后逐字生成文本。模型计算和训练只使用 Go 标准库，没有外部机器学习库、预训练权重或模型下载；Web 服务另使用 Gin。

默认配置：单层 Transformer、隐藏维度 16、4 个头、上下文 16、FFN 宽度 64、batch size 1、float64、Adam。线性层省略 bias；LayerNorm 保留可训练的 gamma/beta；FFN 用 ReLU。它保留 GPT 的核心计算机制，并不复刻完整 GPT-2 的配置。

## 网页实际聊天

```powershell
cd D:\workspaces\GolandProjects\tinygpt-go
.\run.ps1 serve -addr 127.0.0.1:8080
```

打开 **http://127.0.0.1:8080**。已用真实本地检查点验证流式回答、多轮历史、停止、复制、重试、刷新恢复和手机抽屉。支持 OpenAI 风格文本 Chat Completions 子集，普通/流式共用真正逐 token 的生成循环，输入+输出预留最多4096。用法、支持字段和代码阅读顺序见 `docs/web-serving.md`；实际成绩与已知限制见 `docs/web-results.md`。原 CLI 和全部旧模型保留。

## 英文、JSON 与 MCP 字符支持

```powershell
.\run.ps1 inspect-protocol -input data/protocol/mcp-tools-call.json
.\run.ps1 generate-protocol -input data/protocol/mcp-tools-call.json -tokens 0
```

扩展角色检查点完整覆盖 ASCII 和有效 UTF-8。协议原文入口保留空格、换行和转义，超出 4K 总预算明确报错。10 个文件已做实际编码往返、SHA256 和模型前向验证。`tokens=0` 不生成内容，不能当成协议理解成绩。迁移和继续训练说明见 `docs/protocol-text.md`；MCP 客户端与工具学习的后续方案见 `docs/mcp-feasibility.md`。目前没有接通 MCP 工具执行。

## 小学生角色对话：由训练学习“不会”

```powershell
cd D:\workspaces\GolandProjects\tinygpt-go
.\run.ps1 chat -question "你是谁？" -greedy
.\run.ps1 chat -question "你的爸爸是谁？" -greedy
.\run.ps1 chat -question "你会微积分吗？" -greedy
.\out\tinygpt.exe chat -greedy
```

默认加载 `out/rabbit-ascii-4k.json`：上海小学三年级的“乌拉尔的野兔”，爸爸叫 `zhukovasky`。2 层、48 维、340,800 参数，最大上下文 4096。这是旧角色模型保留已有权重、扩充字符后保存的新检查点，新增字符权重尚未专门训练。原始 `out/rabbit-chat-4k.json`（308,928 参数）仍保留。交互输入 `/reset` 清空历史，`/exit` 退出。`-greedy` 用确定性最大概率字符；省略时按温度采样。

回答由模型生成，推理不查问答表、不按微积分等关键词返回固定话术。训练只监督助手回答，统一加入角色资料，保留多轮历史。新检查点完整支持可打印 ASCII、换行/制表及 UTF-8 字节回退，输入不会因缺字静默变成 `�`；旧版检查点继续沿用其原有编码规则。字符可表示不代表已经理解英文或 MCP。

当前新问法检查为 16/20 内容命中，未见多轮问法 0/3；仍会串话、重复或乱答。它演示训练怎样改变应答倾向，尚不能可靠判断所有超纲内容。实际样例、失败及训练记录见 `docs/persona-results.md`；前向/反传机制见 `docs/persona-learning.md`。完整复现执行 `.\scripts\_archive\2026-11-29-go-trainer\train-persona.ps1`，各阶段初始化恢复权重并重置 Adam。

## 三类简单推理实验（独立检查点）

```powershell
.\run.ps1 chat -model out/reasoning-4k.json -greedy -question "小甲在厨房。苹果在厨房。小甲拿起苹果。小甲走到教室。苹果现在在哪里？"
.\run.ps1 eval-reasoning -cases data/reasoning/test.jsonl -out out/reasoning-recheck.json
```

已完成纯 Go 训练与独立严格测评，3 层、64 维、493,568 参数，最大上下文 4096。封存检查 **674/1200（56.17%）**：位置基础 96%、两步 98%，大小关系仍接近机会水平，整体能力目标未达标。**格式正确不代表推理正确**，当前推导字段也主要是模板化依据。完整成绩、基线、配对检查与失败原文见 `docs/reasoning-results.md`。

生成最终语料：`go run ./cmd/reasoning-data`；重走实验：`.\scripts\_archive\2026-11-29-go-trainer\train-reasoning.ps1`。规则仅在离线造题/判分中使用，聊天没有题型路由或规则求解。推理模型未与角色模型混训，默认 `chat` 继续使用小学生角色模型。

## 后续推理诊断：结果未达标

按已确认的扩展方案，又完成大小/信息各96条的小样本训练、两种输出格式和两个抽样种子的六组对照。开发集选定后，原始封存成绩分别为 **175/528（33.14%）**、**270/816（33.09%）**，均未表现出可靠泛化，暂不进入其他题型或角色混训。训练题接近或达到全对，不能据此认定学会推理；详细分数、真实深度、失败原文和复现命令见 [推理扩展报告](docs/reasoning-expansion-results.md)。旧推理、角色、作文模型和Web服务均保留，新检查点单独存放于 `out/reasoning-expansion/v2/`。

本轮补齐了可精确恢复Adam/抽样进度的 `train-chat -save-state/-resume-state`，严格成组拆分与配对评测，以及带版本/许可/SHA256的bAbI、PrOntoQA获取工具。后续已完成部分bAbI中文语义转换和独立训练对照；不同课程的分数不能替代原33%题集的成绩，原始问题仍未可靠解决。当前只继续大小与信息不足两项，诊断、实际测评和边界见 [原因与优化进展](docs/reasoning-diagnosis-summary.md)。规则只在离线造题、审计和判分使用；模型、训练、聊天推理保持纯Go，后续离线数据转换和审计也使用Python。旧状态记录与原包归档见 [训练状态](docs/training-state.md)、[原包归档](data/reasoning-sources/v1/README.md)。

## 现在直接试小学作文（4K 配置）

```powershell
cd D:\workspaces\GolandProjects\tinygpt-go
.\run.ps1 generate -model out/essays-demo-4k.json -prompt "题目：春天来了。正文：" -tokens 180 -temperature 0.5
```

作文演示模型是 2 层、32 维、4 头、最大上下文 **4096**，共 **184,320 个参数**，从随机参数训练。用于这次快速训练的是 `data/essays/original.txt` 中 16 篇 AI 原创短文。另已下载北师大的真实小学作文，并整理为 **7,315 条训练文本、804 条留出文本、128 篇短文子集**；这些真实作文没有冒充已经全量训练，质量也未经逐篇人工校订。

1500 次更新的平均训练损失为 `6.192753 → 0.033061`。已实测完整生成“春天来了”“我的妈妈”，但基本复现了训练文；未训练标题“美丽的校园”出现跑题。完整样例与失败记录见 `docs/experiment-results.md`，不把背诵当成通用写作能力。

重新训练短作文：

```powershell
.\run.ps1 train -data data/essays/original.txt -context 4096 -fused -dim 32 -heads 4 -layers 2 -steps 1500 -lr 0.003 -log-every 300 -out out/essays-demo-4k.json
```

`data/SOURCES.md` 记录所有语料来源、清洗和用途；`docs/context4k.md` 解释真实 4096 输入的前向/反向检查，以及它与“已经学会理解 4K 历史”的区别。当前短文生成容易复述或拼接训练样本，适合观察训练机制，不是通用作文能力的证明。

## 基础知识问答（4K 配置）

已训练的 `out/elementary-4k.json` 使用 74 条入门题、6,000 次更新，平均训练损失 `4.836165 → 0.302913`。实测三题：

```powershell
.\run.ps1 generate -model out/elementary-4k.json -prompt "问：1+1等于几？答：" -temperature 0.1
.\run.ps1 generate -model out/elementary-4k.json -prompt "问：三角形内角之和是多少？答：" -temperature 0.1
.\run.ps1 generate -model out/elementary-4k.json -prompt "问：红楼梦的作者是谁？答：" -temperature 0.1
```

分别输出 `2。`、`180度。`、`曹雪芹。`。这些题在入门训练集中，因此证明的是学习和记忆这些样本，未证明未见题目的计算能力。更多的 2,295 条问答训练语料和 237 条算术留出题已经准备在 `data/elementary/`。

后面的默认小句实验保留 16 上下文和纯标量计算图，方便从最少的计算开始读代码；实际 4K 实验须使用上述显式 `-context 4096 -fused` 配置。

## 最快开始（Windows）

在 GoLand 打开本目录，或在 PowerShell 执行：

```powershell
cd D:\workspaces\GolandProjects\tinygpt-go

# 从随机参数训练，并打印训练前后的损失与生成样本。
.\run.ps1 train -steps 800 -log-every 100

# 加载已保存的 out/model.json 生成；输出包含输入前缀。
.\run.ps1 generate -prompt "我" -seed 42
.\run.ps1 generate -prompt "每天" -seed 7
.\run.ps1 generate -prompt "我们" -seed 11
```

`run.ps1` 会先找 PATH 中的 Go，再找用户目录里的 `go/go1.*` SDK；不会修改系统 PATH。本机验证使用的 SDK 是 `C:\Users\zx187\go\go1.27.2`，也可在 GoLand 中将它设为 GOROOT。包含 Gin 的版本要求 Go 1.25 或以上。

如果 `go` 已在 PATH 中，也可以直接运行：

```text
go run . train -data data/tiny.txt -steps 800
go run . generate -model out/model.json -prompt 我 -tokens 40 -temperature 0.7
go test -v ./...
go vet ./...
go build -o out/tinygpt.exe .
```

## 已验证的训练结果

随项目提供 `data/tiny.txt`：16 条简单中文短句，例如“我喜欢学习。”“我们一起写代码。”“每天进步一点。”。

默认模型只有 **4,448 个参数**，词表是 30 个普通字符加 BOS/EOS，共 32 个 token。

固定种子 42、800 次更新、学习率 0.01：

```text
initial_mean_loss=3.432289
final_mean_loss=0.409847
```

保存的模型实测生成：

```text
前缀“我”    seed=42 → 我们一起写代码。
前缀“每天”  seed=7  → 每天进步一点。
前缀“我们”  seed=11 → 我们一起学习。
前缀“今天”  seed=42 → 今天你学习数学。
```

`out/train.log` 保存训练记录；`out/model.json` 保存已训练权重。不同环境的耗时会变化；固定参数和种子可用于复现实验，浮点运算的跨平台末位误差可能影响采样。

这些是小语料上的训练集拟合结果，目的是观察机制，**不能证明通用语言理解或未见文本的泛化能力**。模型学会输出短句，主要说明“数据 → 前向 → 损失 → 反传 → 更新 → 生成”的链路已经打通。

## 推荐阅读顺序

1. `tokenizer.go`：字符如何转换为 ID；同一字符使用同一编号。
2. `internal/autograd/autograd.go`：`Value`、`Tape.Mul`、`Tape.Backward`，直接对应链式法则。
3. `gpt.go`：从 Embedding 到 logits 的完整前向过程，重点看 `scores` 的长度。
4. `main.go`：训练样本错位、训练循环、训练前后损失。
5. `internal/optim/adam.go` 与 `internal/generate/decode.go`：Adam 实际修改哪个数字；生成如何使用最后一个位置的 logits。
6. `docs/backprop.md`：带公式的前向/反向讲解及调试断点建议。

看懂标量路径后再读 `internal/autograd/fused.go`：它按同样的链式法则一次反传一组数字，避免为 4K 注意力的每个乘加分配一个图节点；没有调用外部数学库。

## 技术博客：训练踩坑系列（11 篇）

11 篇从真实训练日志出发的复盘，记录这个项目在拟合、数据规模、答案位损失、评测口径、能力遗忘、性能、Go/PyTorch 移植、长上下文和 MCP 上的失败与定位。适合有 Transformer 基础、想了解小模型训练“为什么会错”的读者；它是解释性复盘，不是能力达标声明。

| # | 文章 | 主题与关键证据 |
|---|---|---|
| 01 | [卡在 33%：一次「模型学不会」的完整误诊](docs/blog/training-pitfalls/01-stuck-at-33-percent.md) | 33% 不是随机猜，而是单类塌缩；大小 176/528、信息 272/816，混淆矩阵先排除误诊 |
| 02 | [所有干预都无效？先算清楚 epoch](docs/blog/training-pitfalls/02-all-interventions-ineffective.md) | 192 题需 166.7 epoch；4032 题 32 epoch 仅 61.4%；`steps` 是更新次数，不是 epoch |
| 03 | [能背下 192 题，不等于学会规则](docs/blog/training-pitfalls/03-memorization-is-not-a-rule.md) | 15k 行 ×128 epoch 新题 33%；600k 行 ×1 epoch 新题 92%；训练行升、官方面板不动 |
| 04 | [长度归一化怎样把「无法确定」吃掉了](docs/blog/training-pitfalls/04-length-normalization-eats-unknown.md) | unknown CE 1.320、argmax 0/100；答案位等权后总分 50.6%→78.0%、unknown 0%→54.7% |
| 05 | [15k 行训 128 遍，不如 600k 行训 1 遍](docs/blog/training-pitfalls/05-scale-beats-repetition.md) | 15k×128 vs 600k×1：新题 33% vs 92%；唯一内容预算应达参数量 2–3 倍 |
| 06 | [格式全对、总分不错，为什么不能算学会](docs/blog/training-pitfalls/06-format-total-score-not-learning.md) | 大小 528/528、信息 815/816 字段合法，内容仍 176/528、272/816；整组全对 0/32、0/44、0/68 |
| 07 | [同一权重里的能力战争](docs/blog/training-pitfalls/07-capability-forgetting.md) | size-step2 97→60；copy 诊断 90.5% 只证明可学，正式混训/纯复制均把六能力打崩；600 次更新安全却学不会 copy |
| 08 | [性能天花板不在调参：从标量计算图到扁平内核](docs/blog/training-pitfalls/08-performance-flat-kernel.md) | 64→128 维 0.57→3.92 秒/步（6.9×）；扁平内核 5.6×/8.2×；第 100 步 answer_loss 0.757186 |
| 09 | [Go 与 PyTorch 对不上？四个转写坑与逐字验证](docs/blog/training-pitfalls/09-go-pytorch-parity.md) | 权重转置、注意力缩放、4 头 reshape、版本门；已知错误也逐字复现；200 步→138/384 |
| 10 | [8K 上下文只是容量，不是有效上下文](docs/blog/training-pitfalls/10-long-context.md) | 8192 容量 / 约 800 覆盖；受控四桶阅读 3/64、记忆 1/64、工具 0/8；Stage L 被污染，干净 needle 待实测 |
| 11 | [协议读得懂，工具名写不出：一次 MCP 负结果复盘](docs/blog/training-pitfalls/11-mcp-negative-result.md) | 读返回 99.0%、读错误 94.9%；选工具 0/600、重试 0/200、json/kv/template 各 0/50；copy 诊断 90.5%（六能力未评），测过六能力的配置回退 16–85 |

**怎么读**：想先看结论，按 01 → 05 → 07 → 10 → 11；按训练流程，从 01 顺序读到 11；只关心工程看 08–09，只关心评测看 01 / 04 / 06 / 07，只关心能力边界看 05 / 07 / 10 / 11。

完整索引、每篇的边界说明、图表来源和复现命令见 [训练踩坑系列 README](docs/blog/training-pitfalls/README.md)；图表数据在 `docs/blog/training-pitfalls/data/`，生成脚本在 `scripts/blog_charts/`。

## 训练样本如何构造

每行是一条样本，内部按 Unicode 码点切分。中文、英文字符和 emoji 都支持；不是 BPE，也不是完整的 Unicode 字素簇分词器。

```text
原文：我爱学习。
序列：[BOS, 我, 爱, 学, 习, 。, EOS]

输入：[BOS, 我, 爱, 学, 习, 。]
标签：[我,   爱, 学, 习, 。, EOS]
```

模型在每个位置预测后面的一个 token。因果注意力只遍历 `j <= pos`，不会提前读到答案。

一条样本超过上下文时，训练随机截取连续的 `Context+1` 个 token，再错位成输入和标签。训练前后的 `mean_loss` 使用每条样本的第一个窗口，再对每句平均损失求平均，保证前后比较相同内容。单条 step loss 会随抽到的句子变化。

## 试着改变实验

```powershell
# 对比训练 20 次和 800 次后生成的结果。
.\run.ps1 train -steps 20 -out out/short.json
.\run.ps1 generate -model out/short.json -prompt "我"
.\run.ps1 generate -model out/model.json -prompt "我"

# 增大模型；heads 必须整除 dim。计算和内存开销会增加。
.\run.ps1 train -dim 32 -heads 4 -layers 2 -steps 800 -out out/larger.json
```

可以修改 `data/tiny.txt` 或新建 UTF-8 文件，每行一句；再用 `-data` 指定。空行跳过，首尾空白去除，句内空格保留。默认每条句子以 EOS 结束，因此一次生成通常在一条句子后停止。

基础 v1 的严格 `generate` 只接受已收录字符；扩展 v2 检查点使用 UTF-8 字节回退。融合模型生成使用每次请求独立的 K/V 缓存，CLI 滚动窗口时重建绝对位置；HTTP 与原文协议入口则明确拒绝超出总预算的输入。checkpoint 未保存 Adam 动量；`train` 从随机参数开始，`train-chat -init` 可恢复权重，但重置优化器状态。

## 验证什么

- 手算梯度与共享分支累加；稳定的 Softmax 交叉熵。
- 对小模型的**全部参数**逐个做有限差分，与反向传播梯度比较。
- 修改未来 token，前缀 logits 保持不变。
- 一条固定中文序列训练后损失明显下降。
- 保存/加载后 logits 和固定种子生成结果一致。
- v1 未知字符拒绝、v2 无损字节回退；非法 UTF-8、非法配置、非有限温度及损坏 checkpoint 被拒绝。

默认标量路径为每个乘加建立 `Value` 节点，便于理解。融合路径保留输出梯度，在算子内部直接完成乘加和矩阵反传；两条路径已比较单层/双层模型的全部参数梯度。即使有融合路径，这仍是 CPU 教学项目，不是大规模训练框架。
