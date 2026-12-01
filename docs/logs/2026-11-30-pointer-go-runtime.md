# 2026-11-30 Pointer 头接入 Go 运行时

## 日期

2026-11-30

## 问题

pointer 诊断显示：冻结 v4 encoder 的隐藏态里有实体位置，联合训练后新实体在训练源句上
81.25% 精确；需要把该读出接入 Go 运行时，而不是只剩 PyTorch 实验。

## 处理

1. **导出**（GPU → 本地 `out/pointer-export/`）：
   - 联合模型 `.tgpt` SHA `558bf1e0c36c596518f81a5dc71ca027b9d145d8fca7340ed0d54b0d7a151f69`
   - BIO head `head.json` SHA `634e43ac9ed72bcf97f1fec9238cd95f4549514903f9dae574b0cc936d9d7534`
   - 导出脚本 `scripts/export_joint_pointer_v4.py`
2. **Go 模型** `internal/model/gpt.go`：新增 `GPT.Hidden(ids)`，返回每 token 的最终
   LayerNorm 隐藏态，不经过词表投影；测试 `gpt_hidden_test.go` 对照 `Forward` 的
   logits = `Linear(LayerNorm(hidden), Head)`。
3. **Go 读出** `internal/pointer/pointer.go`：加载 `w1/b1/w2/b2`，对
   `[h_src, h_q]` 做 128→64→3 前向，ReLU，BIO 解码。
4. **CLI** `go run . extract-entity`（`internal/cli/pointer_cli.go`）：
   `-model`、`-head`、`-cases`、`-task`、`-persona`、`-out`；从 `原文：...\n问题：...`
   取源句，构造 persona+`问：`+问题+`答：`，取隐藏态，指针头预测 span 并复制实体。
5. 修掉一个真实 bug：Go 的源句起点少算了 BOS 的 +1（Python 的 `src_start` 从
   `BOS+prefix+问：` 之后算），导致首轮 0/36；修正后 36/36。

## 证据

命令：

```powershell
go run . extract-entity `
  -model out/pointer-export/model.tgpt `
  -head out/pointer-export/head.json `
  -cases data/l0-admin-entities/v4-multitemplate/plain/dev-new-all.jsonl `
  -task l0-t10 `
  -out out/pointer-go/dev-new.json `
  -persona data/persona/rabbit.json
```

结果：**correct=36/36**，报告 `out/pointer-go/dev-new.json`。这些是 v4 t10 dev-new 的
36 行，源句变体 0（`X是一个{type}。`），9 个新实体。Go 结果与 Python 联合训练的
variant 0 子集一致；Python 跨 4 个位置变体是 117/144 = 81.25%。

Go 验证：

- `go test ./...` 全 PASS（`internal/model`、`internal/pointer`、`internal/cli` 等）。
- `go vet ./...` 无输出。
- `gofmt -l` 无输出。

## 状态

**已接入；有明确边界。** Go 运行时现在能在训练见过的源句形式（`原文：X是一个…。`）
上对新实体做 81%+ 的指针抽取，`extract-entity` 已可复现。以下未覆盖：

- 新源句措辞（probe 的 4/5）仍为 0；运行时遇到没见过的源句形式不能指望它；
- 只做 t10 单实体；t12 双实体/其他任务未接；
- 只导出到 `out/pointer-export/`，未部署、未改生产模型、未提交；
- 没有接 `serve` 的 HTTP 接口，目前是 CLI。

下一步若要面向应用，需要先加源句模板/措辞并重训 head，或明确只支持
`原文：X是一个…。` 这一种输入；随后再接 `serve` 的抽取端点。

## 产物

- `internal/model/gpt.go`（`Hidden`）、`internal/model/gpt_hidden_test.go`
- `internal/pointer/pointer.go`、`internal/pointer/pointer_test.go`
- `internal/cli/pointer_cli.go`、`internal/cli/commands.go`
- `scripts/export_joint_pointer_v4.py`
- `out/pointer-export/`（模型/头/manifest，out 未入库）
- `out/pointer-go/dev-new.json`
