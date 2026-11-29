# Tiny GPT Go Implementation Plan

> **For agentic workers:** Implementation completed inline; applicable review skill requested an independent read-only review. No external publishing changes.

**Goal:** 创建能训练和生成文本、便于阅读梯度传播的纯 Go GPT Demo。

**Architecture:** 标量计算图记录局部导数；因果 Transformer 使用这些基本运算构建；命令行负责训练、JSON checkpoint 和生成。

**Tech Stack:** Go 1.22+，仅标准库，CPU float64。

**Spec:** `docs/superpowers/specs/2026-11-27-tinygpt-go-design.md`

## Global Constraints

- 只写入新项目；不修改其他项目、全局 Go 配置或 PATH。
- 单层 / 16 维 / 4 头 / 16 上下文为教学默认值。
- 不提交、推送或下载预训练模型；按用户后续授权获取教学语料并保留来源。

## Review Focus

- 共享节点与共享 Embedding 的梯度必须累加。
- 中文字符、未知字符、空语料和超长前缀必须有明确行为。
- 未来 token 不能影响前缀的 logits。
- checkpoint 配置、词表和权重须匹配并验证有限数值。
- 真实训练需降低损失；生成必须走模型 logits。

## Task 1: 自动微分和分词

**Files:** `autograd.go`, `autograd_test.go`, `tokenizer.go`, `tokenizer_test.go`。

- [x] 先建立手算梯度、共享分支、稳定交叉熵和 Unicode 往返测试，观察缺失实现的失败。
- [x] 实现 Value、Tape、基本运算、LayerNorm、稳定 Softmax/交叉熵和字符词表。
- [x] 执行对应测试。

## Task 2: GPT 和训练

**Files:** `gpt.go`, `gpt_test.go`, `train.go`。

- [x] 先建立完整模型有限差分、因果性和固定样本过拟合测试。
- [x] 实现随机初始化、前向、Adam、训练批次和生成。
- [x] 执行对应测试，核对参数更新。

## Task 3: CLI、checkpoint 和文档

**Files:** `main.go`, `checkpoint.go`, `checkpoint_test.go`, `data/tiny.txt`, `README.md`, `docs/backprop.md`。

- [x] 检查 checkpoint 往返与非法输入，再实现存取和 CLI。
- [x] 运行 gofmt、go test、go vet、go build，以及真实训练和 checkpoint 加载生成。
- [x] 记录损失、生成示例、局限和工具链使用方法。

## 后续授权的扩展（已完成）

- [x] 4096 上限、融合计算、单层/双层全梯度对照及实际 4K checkpoint 检查。
- [x] 可核对的小学问答语料、外部 CMATH 评测资料、问答模型训练。
- [x] AI 原创短作文、北师大真实作文导入、1500/8000 步作文模型和失败样例记录。
- [x] 独立复核；修复 checkpoint 参数计数溢出及 PowerShell -out 参数转发，完成回归检查。
