# 本地聊天服务：使用和代码导读

服务使用 Gin 路由，模型、前向计算与训练仍为纯 Go。默认检查点 `out/rabbit-ascii-4k.json` 在启动时加载一次；每个请求有独立 K/V 缓存、随机数状态和停止匹配器。浏览器不运行另一个大模型，也不调用 OpenAI 云端。

## 启动

```powershell
cd D:\workspaces\GolandProjects\tinygpt-go
.\run.ps1 serve -addr 127.0.0.1:8080
```

然后打开 http://127.0.0.1:8080 。关闭启动终端中的服务使用 Ctrl+C。也可先构建再运行：

```powershell
.\run.ps1 help
# 已将 Go 加入 PATH 时：
go build -o out/tinygpt.exe .
.\out\tinygpt.exe serve
```

默认公开模型别名为 `tinygpt-rabbit`，最大上下文4096。`-model`、`-model-id`、`-persona` 在启动时配置一个聊天 profile；客户端不能通过 model 字段加载任意路径。此 profile 使用角色前缀与换行结束一轮；原作文模型继续走原有 `generate` CLI。

`-concurrency` 默认1，忙时返回429；`-request-timeout` 默认2m，`-write-timeout` 默认15s，限制SSE帧和普通完成响应的写入。可用 `TINYGPT_API_KEY` 或 `-api-key` 配置本地 Bearer 凭据；网页连接设置只把它保存在页面内存。默认同源，不开放任意跨域来源。

## 支持的 API 子集

- `GET /healthz`、`GET /readyz`、`GET /v1/models`。
- `POST /v1/chat/completions`，支持普通 JSON 与 `stream:true` 的 SSE。
- messages 只接受非空文本、user/assistant 交替、最后一条user，最多128条。system/tool/多模态暂不支持，明确返回400。
- `temperature` 0～2，0为真正贪心；`seed` 使用请求内随机数。
- `max_completion_tokens` 默认128；旧 `max_tokens` 别名可用，两者不能同时提交。
- `stop` 为一个字符串或最多4个非空字符串；`n` 仅1。
- 流式可带 `stream_options:{"include_usage":true}`。其余未知字段、null和错误类型明确拒绝。

请求体上限1MiB；拒绝非法UTF-8、未配对Unicode转义、重复JSON键和尾随JSON。实际提示（包括BOS、角色资料、历史与分隔符）+生成预算不得超过模型上下文；超限返回400 `context_length_exceeded`，不会静默丢历史。

usage 的 prompt_tokens 包含实际模板/BOS；completion_tokens 计入实际采样token，包括最终被隐藏的EOS、换行和stop文本。它不等于汉字数、SSE帧数或OpenAI云端计费token。

SSE先发assistant角色，再逐步发正文，再发finish_reason（stop或length）；可选usage使用空choices帧，最后发送一次DONE。已开始流式后发生模型错误，约定发送 `data:{"error":...}` 并关闭，不伪造正常结束。支持子集之外不承诺完整OpenAI接口兼容。

## 从哪里读代码

1. `server_cli.go`：加载权重、启动、Ctrl+C关闭。
2. `server_types.go`：请求字段与边界校验。
3. `server_http.go`：消息映射、预算、生成槽、普通/流式共用一次真实生成。
4. `generation_stream.go` → `train.go` 的 `decodeRun` → `inference.go`：一个token一个token前向，随时检查context。
5. `text_stream.go`：暂存半个UTF-8字符及可能的stop前缀，确定安全才同步回调。
6. `server_sse.go`、`server_writer.go`：每次回调写一帧并flush；普通JSON也使用写期限，写失败及时释放请求。
7. `web/app.js`：fetch读取流，等待完整SSE帧，处理DONE/usage/错误和会话取消。

普通响应只是把同一个回调的文本写入字符串，流式把它写到网络。模型没有先生成整篇再拆字显示。取消会在前缀处理和下一步生成前被检查；不会为了展示完整答案继续在后台算。

网页历史只在当前浏览器；停止/失败的残缺回答可以复制，但不会作为完整历史再次发送。重试旧轮次创建一个分支，保留原会话。页面用安全文本节点渲染回答，模型输出HTML不会执行。

## 验证

Go接口测试包括真实TCP流时序、断开/取消释放生成槽、错误顺序、预算、鉴权及真实检查点一致性。前端协议测试：`node --test web/app.test.mjs`。

指定SDK验收仅是客户端，依赖安装在项目out目录，不参与模型推理：

```powershell
python -m pip install --index-url https://pypi.org/simple --target out/sdk-site openai==3.60.0
$env:PYTHONPATH = Join-Path (Get-Location) 'out/sdk-site'
python scripts/smoke-openai.py
```

实际SDK、浏览器与取消结果统一记录在 `web-results.md`；不能用本说明中的接口形态当成尚未执行的检查成绩。模型的未知概念、多轮泛化和推理失败另见 `persona-results.md` 与 `reasoning-results.md`。

固定依赖依据：[Gin v1.12.0发布](https://github.com/gin-gonic/gin/releases/tag/v1.12.0)、[tag中的Go1.25要求](https://github.com/gin-gonic/gin/blob/v1.12.0/go.mod)、[OpenAI Python3.60.0](https://github.com/openai/openai-python/releases/tag/v3.60.0)。本机Go SDK为1.27.2。未把API协议接通或ASCII可表示说成模型已经掌握MCP工具调用。
