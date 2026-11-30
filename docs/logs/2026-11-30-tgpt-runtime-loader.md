# 2026-11-30 运行时支持 `.tgpt` 加载

## 日期

2026-11-30

## 问题

`chat`、`eval-chat`、`eval-reasoning`、`serve`、`generate`、`train-chat -init` 都调用
`training.LoadCheckpoint` / `LoadCheckpointBytes`，而这两个函数只做 JSON 校验；传 `.tgpt`
会在 `jsonstrict.Validate` 处失败。`.tgpt` 只有 `weights` 子命令通过 `weights.Decode` 读取。

## 根因

`LoadCheckpointBytes` 没有识别 `.tgpt` 的 `TGPT` magic，运行时入口没有接到
`internal/weights.Decode`。

## 处理

- `internal/training/checkpoint.go`：`LoadCheckpointBytes` 开头识别 `weights.Magic`
  （`TGPT`），命中则调用 `weights.Decode`，否则走原 JSON 路径。`LoadCheckpoint` 以及
  `-resume-state` 直接调用 `LoadCheckpointBytes` 的路径一并覆盖。
- `internal/weights/tgpt.go`：`.tgpt` 解码补上与 JSON 加载器一致的版本合同
  （1 默认 / 2 字节回退 / 3 ALiBi / 4 GELU）和有限值检查，避免 `.tgpt` 绕过现有校验。
- 新增测试：
  - `internal/training/checkpoint_test.go` `TestLoadCheckpointAcceptsTGPT`：
    f64 round-trip、config/vocab/参数逐项一致、按路径加载、破坏 CRC 被拒绝。
  - `internal/weights/tgpt_test.go` `TestDecodeRejectsVersionConfigMismatch`、
    `TestDecodeRejectsNonFiniteWeights`。

## 证据

定向测试：

```powershell
go test ./internal/weights ./internal/training `
  -run 'TestLoadCheckpointAcceptsTGPT|TestDecodeRejects|TestRoundTripFloat64IsExact|TestCheckpointRejectsBrokenData' -v
```

结果：全部 PASS。

全量：

```powershell
go test ./...
go vet ./...
```

结果：`go test ./...` 全部 `ok`（含 `internal/cli 12.045s`、`internal/training 2.441s`、
`internal/weights 1.198s`）；`go vet ./...` 无输出。

端到端：

```powershell
go run . eval-reasoning `
  -model weights/tinygpt-base-v2.tgpt `
  -cases data/l0-copy-expand/v1/t02-dev-seen.jsonl `
  -training data/l0-copy-expand/v1/t02-train.jsonl `
  -out out/tgpt-loader-smoke.json `
  -answer-format direct -tokens 16 -persona data/persona/rabbit.json -limit 1
```

报告 `out/tgpt-loader-smoke.json` 的 `model` 为 `weights/tinygpt-base-v2.tgpt`，加载成功。
该 base 模型未训练本任务，`correct=0/1`、`format=0/1`；这只验证加载链路，不是能力结论。

未改任何生产检查点、数据或部署产物。

## 状态

**已解决（代码测试通过）；推理能力未验证**（smoke 用的是未训练 base 模型）。
