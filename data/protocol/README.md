# 协议文本编码样本

这些文件由纯 Go `go run ./cmd/protocol-data` 可复现生成，用于字符编码、原文往返与真实模型前向检查，未作为工具调用能力训练数据。

`ascii-all.txt` 包含全部可打印 ASCII 和必要控制字符。JSON 样本覆盖工具名大小写、嵌套内容、转义、Unicode、列表、调用、返回、错误，以及旧版和 2026-07-28 版 MCP 消息形态。

```powershell
.\run.ps1 inspect-protocol -input data/protocol/mcp-tools-call.json
.\run.ps1 generate-protocol -input data/protocol/mcp-tools-call.json -tokens 0
```

前者检查实际检查点往返和前向；后者是保留多行与空格的原文生成入口，零 token 只验证编码。命令不会连接 MCP 服务，也不会执行文件里的工具。详细边界见 `docs/protocol-text.md`，当前实测记录为 `out/protocol-validation.json`。
