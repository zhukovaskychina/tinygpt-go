# AGENTS.md

给在此仓库工作的自动化代理的说明。以本文件为准，遇到冲突优先遵守项目文档里更具体的合同。

## 项目是什么

纯 Go 实现的 GPT 教学项目：字符级 tokenizer、标量自动微分（`internal/autograd/autograd.go`）+ 融合反传（`internal/autograd/fused.go`）、训练、生成、OpenAI 风格 HTTP 服务与网页聊天。模型计算只用标准库，Gin 只用于 Web。

当前研究主线是**推理能力**（大小比较、信息不足），尚未达标。结论与证据见 `docs/reasoning-diagnosis-summary.md`、`docs/reasoning-33pct-diagnosis-and-optimization.md`、`docs/fit-diagnostic-v1.md`。

## 硬性约定

1. **不改生产模型。** `out/*.json` 里的角色、作文、常识、推理检查点都是已发布的产物，任何实验只能写到新目录。
2. **不部署实验检查点。** 新训练一律标 `deployment=false`。
3. **冻结输入。** 实验前记录数据、初始化、persona、二进制、用例的 SHA256，训练后保留原始逐题输出。
4. **区分三类数据**：训练集拟合 / 已打开的开发或测试 / 真正封存的留出。不要把已打开集叫盲测，也不要把窄课程分数说成原任务已解决。
5. **不用总分掩盖整组。** 三态任务必须同时报"同场景整组全对"、"答案位条件 CE"、"严格格式与停止"。
6. **运行时禁止题型路由和规则求解器。** 求解器只能出现在离线造题与判分脚本里。
7. 常规测试必须保持可运行：`go test ./...` 与 `go vet ./...`。昂贵的历史探针用环境变量显式开启，默认 SKIP。
8. **每次训练、每次问题解决都要留档。** 结束前在 `docs/logs/` 下新建记录，写明日期、问题与解决的问题；不得只在对话、提交信息或临时脚本里交代。格式见下方"训练与问题解决必须留档"。

## 常用入口

```powershell
go run . train-chat ...      # 训练（--help 查看全部参数）
go run . eval-reasoning ...  # 严格自由生成评测
go run . serve -addr 127.0.0.1:8080
```

关键参数语义：

- `-data` 对话 JSONL；`-init` + `-tokenizer-from-init` 从检查点继承权重与词表；`-vocab` 从字符表随机初始化。
- `-batch`：每个 Adam 更新使用的样本数；`-workers`：并行梯度 worker 数，上限 8 且不超过 batch。
- `-steps`：**更新次数，不是 epoch**。换算：`epochs = steps × batch ÷ 训练行数`。

## 训练预算：先换算 epoch

本项目历史上绝大多数推理实验是 `steps=500–2000, batch=8`，在 4032 行数据上只有 **1–4 个 epoch**，低于拟合所需一到两个数量级。`docs/fit-diagnostic-v1.md` 实测：

| 数据 | 拟合所需 | 结果 |
|---|---|---|
| 192 题 | 166.7 epoch | 逐题 97.4%、完整组 14/16、答案位 CE 0.080 |
| 4032 题 | 32 epoch 时仅 61.4%，每 8 epoch 增量从 +5.6 降到 +2.2 | 未拟合 |

**任何"某干预无效"的结论，必须先确认训练已进入拟合区间。** 否则它只说明还没开始学。

## 性能现状与瓶颈

实测（i5-13500H，12 物理核）在 `batch=8` 下：

| 手段 | 结果 |
|---|---|
| workers 4 → 8 | +7% |
| GOGC=800 | 0%（略慢） |
| batch 8 → 16 | 每样本 +4% |
| 64 维 → 128 维 | 每步 0.62s → 3.72s，**6 倍** |
| `gctrace` | GC 仅占 2% CPU |

结论：**调参没有空间**。瓶颈是教学用的 `*Value` 计算图——每个元素一个堆对象，每次乘加两次随机指针解引用。想显著加速只能换实现。扩大维度在这个实现里代价是超线性的。

## 扁平训练内核（已接入，带开关）

`internal/training/fastkernel.go` 是训练专用的扁平 `[]float64` 前向/反向实现，绕开 `*Value` 的指针开销。**数学与 Value 路径等价**，由 `internal/training/fastkernel_test.go` 逐参数对照（ReLU / GELU / ALiBi 三种配置，最大梯度差约 2e-16）。

用法：

```powershell
go run . train-chat -fast-kernel -data ... -vocab ... -batch 8 -workers 8 ...
```

限制：

- 只用于训练；推理、教学与探针仍走原路径。
- 要求 `batch >= 2` 和 fused 配置；与非默认的自定义损失（rename-consistency、counterfactual ranking）不兼容，命令会直接报错。
- 工作区按训练集最长序列分配，不是按 context 4096，所以长上下文不会撑爆内存。

实测（i5-13500H，batch 8，同样 100 步、同一随机序列）：

| 配置 | Value 图 | 扁平内核 | 加速 |
|---|---:|---:|---:|
| 64 维 / workers 4 | 87.3s | 15.6s | **5.6×** |
| 64 维 / workers 8 | — | 11.5s | — |
| 128 维 / workers 4 | 392s（3.92s/步） | 47.7s | **8.2×** |

第 100 步的 `answer_loss` 两种实现完全相同（0.757186），说明训练轨迹一致。128 维与 64 维的每步成本比也从 6.9× 降到约 3.1×。

注意：改动 `internal/training/fastkernel.go` 的任何数学后，必须让 `TestFastKernelMatchesValuePath` 保持通过，否则训练结果不可信。

## 评测与探针

- 自由生成：`eval-reasoning -answer-format proof|direct`，贪心、`-tokens 64`、严格解析、按 `group` 统计整组。
- 答案位条件 CE：`fit_diagnostic_probe_test.go`，需 `TINYGPT_FIT_CASES` / `TINYGPT_FIT_CHECKPOINTS` / `TINYGPT_FIT_OUT` 三个环境变量，默认 SKIP。
- 历史检查点探针：`TINYGPT_RUN_HISTORICAL_PROBES=1`，输出写时间戳目录，不覆盖冻结报告。

## 训练与问题解决必须留档

每一次训练、每一次问题定位（bug、性能异常、评测异常、数据问题）结束前，都要在 `docs/logs/` 下新建一份记录，而不是只在对话、提交信息或临时脚本里交代。

- 文件：`docs/logs/YYYY-MM-DD-<slug>.md`，日期用跑训练/定位问题当天（本地日期）。新文件不覆盖已有记录。
- 粒度：一次训练或一个独立问题一份；同一次调查的多个阶段写在同一个文件里，用"阶段"小节区分。

必填内容：

| 字段 | 要求 |
|---|---|
| 日期 | `YYYY-MM-DD` |
| 问题 | 要解决什么，附现象与原始输出或指标 |
| 根因 | 定位到的原因；没定位就写"未定位"，并列出已排除的假设 |
| 处理 | 改了什么：文件、参数、数据、检查点；没有改动也要写明试过什么 |
| 证据 | 可复现的命令、输入与检查点的 SHA256、指标前后对比、原始输出路径 |
| 状态 | 已解决 / 部分解决 / 未解决；未解决要写下一次要验证的假设 |

训练类记录额外必填：`-data` 行数、`-batch`、`-steps`、换算后的 epoch（`steps × batch ÷ 行数`）、初始化来源（`-init` / `-vocab`）、是否 `-fast-kernel`、输出目录，以及"代码测试通过"与"推理能力通过"分开的结论。

未留档的训练或问题定位视为未完成，其结论不得在汇报、路线图或后续实验里被当作依据引用。

## 文档地图

| 文件 | 内容 |
|---|---|
| `docs/project-roadmap.md` | 工作范围与排期索引 |
| `docs/reasoning-diagnosis-summary.md` | 推理失败的现象与不确定性 |
| `docs/reasoning-33pct-diagnosis-and-optimization.md` | 全部单变量对照的原始记录 |
| `docs/fit-diagnostic-v1.md` | 拟合诊断的两阶段结果 |
| `docs/project-roadmap.md` → 变量赋值后比较 | 已记录、未实施的题型 |
| `.superpowers/sdd/reasoning-v3/progress.md` | 阶段性执行流水 |
| `docs/logs/` | 每次训练与问题解决的留档（`YYYY-MM-DD-<slug>.md`） |

## 提交与改动

- 只做任务要求的改动；不要顺便重构、加抽象或改格式。
- 新实验写新目录，不覆盖已有产物；脚本拒绝覆盖时不要绕过。
- 改动训练或推理路径后，至少跑 `go build ./...`、`go vet ./...`、`go test ./...`，并在汇报里区分"代码测试通过"与"推理能力通过"。
