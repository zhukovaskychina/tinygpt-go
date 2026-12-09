<h1 align="center">TinyGPT</h1>

<p align="center"><strong>Golang 推理，Python 训练。</strong></p>

<p align="center">
训练在 Python/PyTorch，推理与服务在 Go；两边只交换同一个 checkpoint JSON。<br/>
一个可以逐行读懂、也能端到端跑通的小型 GPT 项目。
</p>

<p align="center">
  <img alt="Go 1.25" src="https://img.shields.io/badge/Go-1.25-00ADD8?logo=go&logoColor=white">
  <img alt="Python + PyTorch" src="https://img.shields.io/badge/Python-PyTorch-3776AB?logo=python&logoColor=white">
  <img alt="checkpoint JSON" src="https://img.shields.io/badge/checkpoint-JSON-4A5568">
  <img alt="status research" src="https://img.shields.io/badge/status-research-orange">
</p>

<p align="center">
  <a href="#快速开始">快速开始</a> ·
  <a href="#发布模型">发布模型</a> ·
  <a href="#架构">架构</a> ·
  <a href="#python-训练">Python 训练</a> ·
  <a href="#go-推理">Go 推理</a> ·
  <a href="#能力现状">能力现状</a> ·
  <a href="#训练踩坑系列">训练踩坑系列</a> ·
  <a href="#文档地图">文档地图</a>
</p>

---

TinyGPT 是一个字符级的小型 GPT 教学项目：从随机初始化开始，训练、保存 checkpoint、加载、生成，再把模型放进 CLI 和 HTTP 服务。它保留 GPT 的核心计算机制，但不复刻 GPT-2 的配置，也不是大规模训练框架。

## 发布模型

当前发布（2026-12-09）：[`v2026.12.09`](https://github.com/zhukovaskychina/tinygpt-go/releases/tag/v2026.12.09) 附带 `math-proof-stageP` 权重。

发布包 `tinygpt-2026-12-09-math-proof-stageP-win64.zip` 内含：

| 文件 | 说明 |
|---|---|
| `tinygpt.exe` | Windows x64 单二进制推理服务 |
| `models/math-proof-stageP.tgpt` | 模型权重（156 MB） |
| `data/persona/rabbit.json` | 默认角色 |
| `start.bat` | 一键启动（8080 端口） |

### 模型规格（math-proof-stageP）

| 项 | 值 |
|---|---|
| 参数量 | 39,010,560（约 39M） |
| 结构 | `dim=384`，18 层，12 头，词表 5190，上下文 8192 |
| 位置/激活 | 学习式位置编码，GELU（checkpoint version 4） |
| 权重格式 | `.tgpt`（TGPT v1，dtype=f32，带 CRC32 校验） |
| 训练 | PyTorch GPU；从 stageM 初始化，`stageP.train.jsonl`，600 步 × batch 128，lr 2e-5，final loss 0.308 |
| 状态 | `deployment=false`——研究用发布，不是生产部署 |

### 特点

1. **数学计算可用**：冒烟测试「1+2等于几？」→「1加2等于3。」；训练评测内 `3323+5082` → `8405`。
2. **单权重覆盖六能力**：聊天、作文、工具、数学、推理、思维链由同一份权重承担，不做题型路由。
3. **六能力回归门全部通过**（相对 v11 基线的回归判定，不是绝对能力达标）：

   | 能力 | v11 基线 | Stage P | 变化 |
   |---|---:|---:|---:|
   | math | 63 | 64 | +1 |
   | reasoning | 87 | 85 | −2 |
   | chat | 49 | 49 | 0 |
   | chat_mt | 51.45 | 51.3 | −0.15 |
   | essay | 81.44 | 91.69（截断 42） | +10.25 |
   | tools | 70 | 67（final 68） | −3 |
   | cot | 50 | 52 | +2 |

   闸门 `failed: []`。

4. **纯 Go CPU 推理**：行主序权重访问 + 大矩阵多核并行 + 固定 persona 前缀 KV cache；i5-13500H 上短对话约 **5.1 token/s**（13 token / 2.55s），无需 GPU、Python 或云端 API。

### 使用边界

- `chat` 49 属演示级，会答非所问、重复或串话；`essay` 分数含「截断 42」口径，不能当通用写作能力。
- 8192 是位置表容量，不等于有效上下文；HTTP 请求 token 上限仍是 4096。
- 研究/教学项目，不承诺通用语言理解，不是生产级推理框架。

### 运行

```powershell
tinygpt.exe serve -addr 127.0.0.1:8080 -model models\math-proof-stageP.tgpt -persona data\persona\rabbit.json
```

或直接双击 `start.bat`，浏览器打开 **http://127.0.0.1:8080**。服务还提供 `POST /v1/debug/trace` 与 `POST /v1/debug/trace/stream`（SSE），可查看每次前向的每层 QKV、注意力、FFN 激活与词表 logits。

项目现在的分工是明确的：

- **Python/PyTorch 负责主训练路径**：数据、损失、优化器、GPU 实验都在 `tools/torch_train.py`。
- **Go 负责推理与服务**：加载 checkpoint，做前向、解码、流式生成、评测和 HTTP 服务；运行时不需要 Python。
- **Go 的 legacy 训练器保留**：用于教学、历史实验和兼容旧命令，不再作为新训练的主路径。

## 快速开始

### 1. 跑 Go 推理

Windows PowerShell：

```powershell
cd D:\workspaces\GolandProjects\tinygpt-go
.\run.ps1 serve -addr 127.0.0.1:8080
```

打开 **http://127.0.0.1:8080**。也可以直接用 `go run .`：

```powershell
go run . serve -addr 127.0.0.1:8080
go run . chat -question "你是谁？" -greedy
```

`serve` 加载 `out/rabbit-ascii-4k.json` 作为默认聊天检查点；`chat`、`generate`、`eval-reasoning` 都只依赖 Go 和本地 checkpoint。模型计算使用标准库，Gin 只负责 Web 路由。

### 2. 跑 Python 训练

依赖 Python 3 与 PyTorch；GPU 训练建议使用 CUDA 版。先确认环境里有 torch，再运行：

```powershell
python -u tools/torch_train.py --help
```

一个可改路径的示例：

```powershell
python -u tools/torch_train.py `
  --init out/rabbit-ascii-4k.json `
  --data data/persona/train-v2.jsonl `
  --out out/chat-next.json `
  --steps 1200 --batch 8 --lr 2e-5 `
  --max-seq 4096 --device cuda `
  --log-every 100 --save-every 500
```

参数按显存和数据长度调整；GPU 任务务必用 `python -u`，并把日志落到固定文件，避免 stdout 缓冲后看不到进度。训练产物仍是 Go 可直接加载的 checkpoint JSON，不导出 pickle 或 TorchScript。

## 架构

<p align="center">
  <img src="docs/assets/architecture.svg" alt="TinyGPT 架构：Python 训练，Go 推理" width="100%">
</p>

Python/PyTorch 负责训练并导出 checkpoint JSON；Go 加载同一个 checkpoint，负责前向、解码、评测和 HTTP 服务。Go legacy trainer 仅保留教学与兼容，不参与主流程。

| 层 | 主实现 | 入口 | 说明 |
|---|---|---|---|
| 训练 | Python + PyTorch | `tools/torch_train.py` | GPU 训练、数据/损失/优化实验；导出 checkpoint JSON |
| 模型定义 | Python + Go | `tools/torch_gpt.py`、`internal/model/gpt.go` | 参数扁平顺序、注意力、位置编码与 Go 对齐 |
| 推理 | Go 标准库 | `serve` / `chat` / `generate` | 前向、K/V cache、流式、HTTP；运行时不依赖 Python |
| 评测 | Go | `eval-reasoning` / `eval-chat` | 严格解析、整组统计、原始输出 |
| 交换格式 | JSON | `config` / `vocabulary` / `weights` / `version` | 版本 1 默认 / 2 字节回退 / 3 ALiBi / 4 GELU |
| Go 训练 | Go（legacy） | 不在主流程中使用 | 教学与历史实验；代码保留，但新训练只走 Python |

为什么这样分：训练需要自动微分、GPU 和快速迭代，PyTorch 更合适；推理需要单二进制部署、稳定启动和不带 Python 运行时，Go 更合适。两边不共享进程，只共享 checkpoint 合同。合同一旦写错，GPU 训练得越快，错得越快；所以移植与对齐必须单独验证。

## Python 训练

### 数据与损失口径

`tools/torch_train.py` 对齐 `internal/data/dialog.go` 与 Go 聊天编码：

- 输入 = `BOS` + persona 前缀 + `问：…\n答：…\n` + `EOS`；
- 只对 assistant 内容（含结尾换行）与 `EOS` 计算损失；
- 支持答案位等权损失 `--answer-aux-weight`、token/样本归一化、ALiBi、梯度检查点等开关；
- 课程数据遵守 `tinygpt-course-row-v1`，工具消息、调用 ID、参数和结果必须可无损还原。

数据合同与生成规则见 [`docs/course-data-contract.md`](docs/course-data-contract.md)。训练前先读数据规模、类别分布、名字池隔离和训练/评测对齐；不要只用“loss 在降”判断学会。

### checkpoint 合同

Python 训练和 Go 推理交换的是同一个 JSON：

- `config`：层数、维度、头数、上下文、GELU/ALiBi；
- `vocabulary`：字符到 id 的映射；
- `weights`：固定顺序的扁平数组；
- `version`：1 默认 / 2 字节回退 / 3 ALiBi / 4 GELU。

Go 与 PyTorch 的参数顺序、线性层转置、每头注意力缩放、4 头 reshape 都必须一致。移植细节和逐字验证见 [`docs/logs/2026-11-30-gpu-torch-port.md`](docs/logs/2026-11-30-gpu-torch-port.md) 与博客第 9 篇。

### GPU 训练必须可跟踪

硬要求：`python -u`、固定日志文件、`--log-every` 不超过 500 步、`--save-every` 必须设置、启动后 30 秒内确认首行日志、结束时写 `finished_at` 和 `.meta.json`。没有完成时间戳的训练视为未完成，不能在后继实验里引用。完整约定见 [`AGENTS.md`](AGENTS.md) 的「GPU 侧必须输出可跟踪的进度」。

### Go legacy trainer

Go 的 legacy 训练代码仍保留，用于教学、历史实验和兼容旧命令；README 不再把它列为训练入口。新的大规模训练、GPU 训练和课程实验只走 Python/PyTorch。

## Go 推理

Go 端负责把 checkpoint 变成可用的推理服务：

- `serve`：网页聊天、流式 SSE、多轮历史、OpenAI 风格 Chat Completions 子集，输入+输出预留最多 4096；
- `chat`：单轮或交互式聊天，支持贪心与温度采样；
- `generate`：给定前缀继续生成，支持停止符和 K/V cache；
- `eval-reasoning`：严格自由生成评测，按 `group` 统计整组，输出原始逐题结果；
- `inspect-protocol` / `generate-protocol`：协议文本编码检查，**不是 MCP 客户端**。

```powershell
go run . eval-reasoning -cases data/reasoning/dev.jsonl -out out/reasoning-recheck.json
go run . inspect-protocol -input data/protocol/mcp-tools-call.json
```

服务默认加载 `out/rabbit-ascii-4k.json`，每个请求有独立 K/V 缓存、随机数状态和停止匹配器；浏览器不运行另一个大模型，也不调用云端 API。用法见 [`docs/web-serving.md`](docs/web-serving.md)，实测与限制见 [`docs/web-results.md`](docs/web-results.md)。

## 能力现状

这是一份研究/教学项目，不是能力达标声明。当前状态按真实评测写：

| 方向 | 现状 |
|---|---|
| 角色聊天 | 演示级；新问法 16/20 内容命中，未见多轮问法 0/3，仍会串话、重复或乱答 |
| 推理（大小/信息） | 原始 33% 题集约 33.1%，未可靠解决；训练行接近全对不能当成学会规则 |
| 作文 | 演示级；容易复述训练文，未训练标题会跑题，不把背诵当通用写作 |
| 长上下文 | 8K 是位置表容量；训练覆盖约 800 字，干净 needle 曲线尚未建立 |
| MCP / 工具调用 | 不支持；能读 MCP 返回 99.0%，但选工具 0/600、重试 0/200 |
| 单一权重六能力 | `math-proof-stageP` 六能力回归门通过（相对基线不降超 5 点），但绝对值仍属演示级：chat 49、tools 67；详见[发布模型](#发布模型) |

研究主线与失败证据见 [`docs/reasoning-diagnosis-summary.md`](docs/reasoning-diagnosis-summary.md)、[`docs/long-context-plan.md`](docs/long-context-plan.md)、[`docs/mcp-feasibility-summary.md`](docs/mcp-feasibility-summary.md)。下面的博客系列把每一次误诊、负结果和边界写成了可复现的记录。

## 项目结构

```text
main.go                     CLI 入口
internal/model/             Go 前向、checkpoint 加载、ALiBi
internal/generate/          解码、流式、K/V cache
internal/server/            Gin HTTP 与 OpenAI 风格接口
internal/eval/              推理/聊天评测
internal/cli/               Go 命令（推理 + legacy 训练）
internal/autograd/          Go 标量自动微分（legacy 教学路径）
internal/training/          Go 训练内核（legacy 教学路径）
tools/torch_gpt.py          PyTorch 模型、checkpoint 读写
tools/torch_train.py        Python 主训练入口
scripts/blog_charts/        博客图表生成脚本
docs/blog/training-pitfalls/ 训练踩坑系列 11 篇
```

## 训练踩坑系列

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

## 深入阅读

**Go 推理路线**：`internal/tokenizer` → `internal/model/gpt.go` → `internal/generate/decode.go` → `internal/server/server_cli.go`。

**Python 训练路线**：`tools/torch_gpt.py`（模型与 checkpoint）→ `tools/torch_train.py`（损失、优化器、训练循环）→ 导出的 JSON → Go 加载。

**legacy Go 训练路线**：`internal/autograd/autograd.go` → `internal/autograd/fused.go` → `internal/training/fastkernel.go` → `internal/cli`。这条路线适合理解标量计算图和反传，不代表当前主训练路径。

带公式的前向/反向讲解见 [`docs/backprop.md`](docs/backprop.md)。

## 验证

```powershell
go test ./...
go vet ./...
go build -o out/tinygpt.exe .
python -m py_compile tools/torch_gpt.py tools/torch_train.py
```

Go 与 PyTorch 的一致性不是“看起来都在降 loss”：同一份权重下贪心输出应逐字相同，端到端 GPU 训练后的权重回到 Go 仍能复现同一水平。已知错误也逐字复现，才算同一套数学；细节见博客第 9 篇。

## 文档地图

| 文档 | 内容 |
|---|---|
| [`docs/blog/training-pitfalls/README.md`](docs/blog/training-pitfalls/README.md) | 11 篇训练踩坑系列的完整索引与图表来源 |
| [`docs/course-data-contract.md`](docs/course-data-contract.md) | 课程数据合同与生成规则 |
| [`docs/web-serving.md`](docs/web-serving.md) | Go HTTP 服务、流式与多轮历史 |
| [`docs/reasoning-diagnosis-summary.md`](docs/reasoning-diagnosis-summary.md) | 推理失败的现象、证据与边界 |
| [`docs/mcp-feasibility-summary.md`](docs/mcp-feasibility-summary.md) | MCP 为什么标记为不支持 |
| [`AGENTS.md`](AGENTS.md) | 项目硬性约定、训练预算、六能力与交付规则 |
| [`docs/logs/`](docs/logs/) | 每次训练与问题解决的原始留档 |

## 边界

- 这是研究/教学项目，不是生产级推理框架；没有预训练权重，也不承诺通用语言理解。
- Go 仍保留训练代码，但它是 legacy/教学路径；新训练以 Python/PyTorch 为准。
- `out/*.json` 是已发布产物，不在实验中被覆盖；新训练写入新目录，并标 `deployment=false`。
- 能力结论以留出评测和六能力矩阵为准，不以训练 loss、格式合法率或单个总分代替。
