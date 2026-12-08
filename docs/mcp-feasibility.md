# TinyGPT 接入 MCP 的可行性与最小方案

日期：2026-11-27。编码层已经实现；真实 MCP 客户端和模型工具使用训练尚未实现。本版 Gin 文本服务与网页不依赖工具调用，按已确认范围先交付。

**2026-12-08 架构更新**：训练主路径已切到 Python/PyTorch（`tools/torch_train.py`）；本文中“训练核心保持纯 Go”保留为当时方案，Go 推理/协议层仍为纯 Go。Go 的 `train`/`train-chat` 仅保留为 legacy 教学/兼容。

可以接入：由 Go 宿主实现协议客户端，TinyGPT 生成“回答或调用某工具”的动作及参数；工具结果再回到模型。官方 Go SDK 同时提供客户端和服务器 API，兼容表中 v1.7.0+ 覆盖 2026-07-28 规范。协议层可作为独立适配模块，模型与训练核心保持纯 Go。[官方 Go SDK](https://github.com/modelcontextprotocol/go-sdk)

## 必须区分的三层

1. **字符表示**：当前 921 token、340,800 参数的小学生角色检查点已无损覆盖 ASCII、JSON 转义和有效 UTF-8，见 `protocol-text.md`。
2. **协议通信**：Go 客户端完成发现、列举、调用、ID 对应、超时和错误处理。这不是模型智能。
3. **工具使用**：模型是否选对工具、复制正确参数、读取真实返回、决定结束，必须用未见任务自由生成检查。现有小模型的推理实验未整体达标，不能从“能表示 JSON”推断这一层已完成。

## 按现行规范实施

核对时 `latest` 指向 **2026-07-28**。该版在每个请求的 `params._meta` 里声明版本和客户端能力，可用 `server/discover` 发现服务器；旧 `initialize` 握手属于 2025-11-25 及以前的兼容路径。不能把旧会话实现直接当成现行协议。[版本与兼容](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning)、[发现](https://modelcontextprotocol.io/specification/2026-07-28/server/discover)

最小实验采用本地 stdio：`server/discover → tools/list → 模型动作 → tools/call → 实际结果 → 模型继续`。stdio 每条 JSON-RPC 消息按一行分帧，日志使用 stderr；示例中的漂亮多行 JSON 是给编码/模型阅读用的，不能直接当作一条 stdio wire frame。[stdio 规范](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio)

先做两个无外部副作用的小工具，如数值相加和字符串拼接。工具定义来自服务器的 name/description/inputSchema；宿主按模型输出的 name 调用并校验参数，不根据用户问题中的关键词替模型选工具。2026 版成功 result 需要 `resultType`，工具执行错误与协议错误分别处理。[Tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)、[消息基础](https://modelcontextprotocol.io/specification/2026-07-28/basic/index)

## 代码与训练落点

- 可选独立 Go MCP 适配模块负责进程、消息、能力、结果映射；不把 SDK 接入塞进反传计算。
- 新的工具对话编码显式包含 assistant 动作、tool 观察、调用 ID 和 assistant 最终回答。现有 user/assistant 成对编码不能直接假装支持 tool 角色。
- 监督模型生成的动作/参数/最终回答；真实工具返回参与上下文，不能当作模型自己生成的目标答案。
- 角色资料继续包含上海三年级和名字，模型可以直接聊天或承认不会。工具返回提供事实，宿主不拼接固定自然语言答案冒充生成。
- 历史裁剪以完整调用/结果/回答为单元，仍在 4K 内；先只提供两个短 schema。

若保留整个核心仅标准库，可以手写一个明确版本的最小 stdio 子集，但需补协议兼容验证；采用官方 SDK 属于纯 Go 的协议依赖，应独立固定版本。当前工程尚未安装该 SDK，也没有把百万参数建议当成已执行迁移。

## 分开验收

协议侧先用确定性本地服务器验证真实工具往返、版本不匹配、超时和错误；模型侧再检查调用/不调用、工具选择、参数精确匹配、返回值引用和失败恢复。用变化的字符串或数值测试结果依赖性，避免固定问答记忆。

无效 JSON、未知工具、缺参均计失败，不按题意自动补参或替换工具来美化成绩。只有真实 MCP 服务器往返通过才叫协议接通；只有留出任务成绩支持，才叫学会了有限工具使用。
