# TinyGPT Go：Gin 与 OpenAI 风格流式接口开发方案

实施更新（2026-11-27）：本方案已完成实现、真实检查点/SDK/Edge验收及最终审查。当前命令与支持边界见 `web-serving.md`，实际结果与限制见 `web-results.md`。下文保留设计阶段原记录，其中“尚未实现”描述当时状态。

日期：2026-11-27  
项目：`D:\workspaces\GolandProjects\tinygpt-go`  
状态：用户已授权与已确认的对话界面一起实现，服务尚未实现。本次侧聊只更新文档并转交主任务，不修改主任务正在训练和验证的代码。

执行顺序已由用户明确：先完成主任务当前工作，再将 Gin 流式接口、对话界面和本地模型接成可实际聊天的完整流程。基础推理准确率仍按实测报告；HTTP/界面可先服务已有角色模型，不应因推理尚未达到全部目标而无限推迟服务交付。新增规划/MCP 不属于此次必需范围。

## 1. 目标与范围

使用 Go Gin 框架提供 HTTP 接口，让外部程序通过 OpenAI Chat Completions 风格请求调用本地 TinyGPT 检查点。支持一次性 JSON 响应和真正的增量 SSE 输出。

这层服务不需要等待模型的基础推理能力达标，可以先接入已有角色模型，再通过配置注册推理模型。HTTP 协议兼容不会提高模型智能，也不会让已有模型自动学会 system 指令、工具调用或规划。

第一版承诺“文本 Chat Completions 的明确子集”，不宣称实现完整 OpenAI API。不涉及 OpenAI 云端推理，生成结果必须来自本地加载的模型。

主要参考：

- [OpenAI 创建 Chat Completion](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)
- [OpenAI Chat Completions 流式事件](https://developers.openai.com/api/reference/resources/chat/subresources/completions/streaming-events)
- [OpenAI 流式响应指南](https://developers.openai.com/api/docs/guides/streaming-responses)
- [Gin 官方 SSE 示例](https://github.com/gin-gonic/examples/blob/master/server-sent-event/main.go)

本方案选择 Chat Completions 方便现有客户端通过自定义 base URL 接入。Responses API 的事件结构不同，后续如有需要单独实现，不能混用两套流协议。

## 2. 当前代码检查结论

- `go.mod`：模块名为 `tinygpt`，Go 声明版本为 1.22.0，目前没有 Gin 依赖。
- 根目录核心代码为 `package main`；不能直接在新目录里导入该 main 包作为普通库。
- `main.go`：已有 train、generate、chat、train-chat、eval-chat、eval-reasoning 等子命令。
- `checkpoint.go`：`LoadCheckpoint` 已能加载模型和对应 tokenizer。
- `train.go`：`decodeIDsStatus` 内部逐 token 生成，并返回停止状态，但目前没有对外增量回调或请求 context。
- `inference.go`：有按请求创建的 `decoderState` 和 K/V 缓存，可复用；权重应作为只读快照。
- `dialog.go`：`replyStatus` 目前返回整段字符串，`chatPrompt` 在历史超限时会裁剪旧对话，默认换行作为回答结束。
- `tokenizer.go`：除字符词表外已出现 `ByteFallback` 和严格 UTF-8 解码路径。服务必须依据检查点的实际 tokenizer 处理，不能假设一个 token 永远等于一个汉字。

这些是源码层面的检查结论，不代表 HTTP 服务已经存在或经过验证。实施时应再次读取最新代码，以主任务的新增实现为准。

## 3. 工程组织：先加 serve 子命令

有两种合理方案：

1. 在现有 main 包增加 `serve` 子命令，可直接调用模型、tokenizer 和缓存。变更较小，适合当前教学项目。
2. 抽取可导入的模型包，再增加独立 `cmd/server`。长期结构更清楚，但会触及较多训练代码和测试。

第一版选方案 1，避免为接 HTTP 大范围重构模型。Gin 仅用于 HTTP 路由和响应；训练、前向推理和优化器继续使用现有纯 Go 实现。

启动时加载配置中的模型和 tokenizer，保持常驻，不能每个请求重新读几 MB 检查点，也不能用启动 CLI 子进程代替进程内生成。

```text
OpenAI 风格客户端 / curl / 浏览器 fetch
                       ↓
                Gin HTTP Handler
                       ↓
        请求校验、模型选择、消息格式适配
                       ↓
       模型生成服务：context + 增量回调
                       ↓
       本地 GPT + 每个请求独立的 K/V 缓存
                       ↓
          JSON 返回 / SSE 增量发送
```

Gin 的版本要在实施时固定到一个明确发布版本，并检查它与本机 Go SDK 的要求。不要直接安装 master 或不检查要求就执行 `go get ...@latest`。例如核验时的 [Gin master go.mod](https://raw.githubusercontent.com/gin-gonic/gin/master/go.mod) 已声明比本项目更高的 Go 版本；master 也不等于应该采用的稳定发布版。

## 4. 第一版 HTTP 端点

| 端点 | 用途 |
| --- | --- |
| `GET /healthz` | 进程存活 |
| `GET /readyz` | 必需模型已成功加载、服务可接收请求 |
| `GET /v1/models` | 返回当前实际加载并开放的模型 ID |
| `POST /v1/chat/completions` | 文本对话，支持 stream true/false |

模型使用固定别名映射到本地文件，例如 `tinygpt-rabbit`、`tinygpt-reasoning`。路径来自服务配置，不允许客户端把任意文件路径作为 model 加载。

只注册实际存在、成功加载且 tokenizer 匹配的检查点。缺少必须模型时启动失败；不能返回看似成功的空模型。

第一版默认监听 `127.0.0.1:8080`。是否配置本地 Bearer Key 由服务配置决定；它属于本地服务，不使用 OpenAI 的真实 API Key。浏览器跨域场景再按实际前端地址配置 CORS，不默认开放所有来源。

## 5. 请求兼容范围

建议第一版字段：

| 字段 | 处理方式 |
| --- | --- |
| `model` | 必填，必须是已加载别名 |
| `messages` | 非空数组，第一版以文本字符串为 content |
| `stream` | 默认 false |
| `max_completion_tokens` | 生成 token 上限，默认建议 128 |
| `max_tokens` | 作为兼容别名；与上项同时出现时返回 400，避免歧义 |
| `temperature` | 0～2；0 明确映射为贪心解码，不能传入旧有只接受正数的路径 |
| `seed` | 可选，使用每个请求自己的随机数发生器 |
| `stop` | 可选字符串或最多 4 个非空字符串 |
| `n` | 只支持省略或 1 |
| `stream_options.include_usage` | 仅 stream=true 时使用 |

OpenAI 文档中 `max_tokens` 已弃用，`max_completion_tokens` 为更新的上限字段；本服务保留前者只是方便兼容已有调用方，不表示两者同时可用。

对于 tools、tool_choice、图片/音频 content、response_format、logprobs、多候选、持久化会话、Responses API 等首版不支持的功能，应返回可理解的 400，而不是接受后忽略并假装实现。未知请求字段也应明确拒绝或写入逐字段兼容表。

限制请求体大小，例如 1 MiB，并校验 UTF-8、消息数、数值范围、重复 JSON 键和完整输入。大文本不能只截前半段后继续处理。

### 5.1 消息如何接到已训练的模型

首版稳定支持 `user/assistant` 交替、最后一条为 user 的完整对话，映射到模型已训练过的“问：/答：”格式。角色身份配置与 CLI 使用同一来源，不能额外写死身份答案。

`system` 不得接收后丢弃。第一版若尚未实现与训练一致的系统消息编码，直接返回 `unsupported_message_role`。未来增加 system 时，要定义它与已有 persona 的拼接格式、优先顺序、词表覆盖及训练样本，再做指令遵从测试。完整 OpenAI 消息语义不在本次首版兼容承诺内。

同样，已有短回答模型遇换行停止，HTTP 服务不会自动获得长作文和任意多行回答能力。后续可为作文检查点注册单独的生成 profile，使用相应训练提示和停止边界；不能对所有模型机械应用同一段角色前缀和换行停止。

### 5.2 4K 上下文

按实际模型 tokenizer 计算：BOS、角色前缀、历史消息、分隔符和输出预留都占空间。

HTTP 入口默认要求 `prompt_tokens + max_completion_tokens <= model.Context`，超出返回 400 `context_length_exceeded`。首版不继承 CLI 静默删除旧历史的行为；服务调用方需要知道实际哪些消息参与了回答。

未知字符沿用选中检查点的编码能力：有字节回退则正常编码；既有 unknown 处理必须明确说明。不能在请求到达后随机扩展词表或权重。API 接受某个字符，不代表模型已经理解该字符的语义。

## 6. 请求与普通响应示例

以下为目标协议示例，不是已经运行的服务或实测模型输出。

```json
{
  "model": "tinygpt-rabbit",
  "messages": [{"role":"user","content":"你是谁？"}],
  "max_completion_tokens": 64,
  "temperature": 0,
  "stream": false
}
```

普通响应：

```json
{
  "id": "chatcmpl-local-example",
  "object": "chat.completion",
  "created": 1795760000,
  "model": "tinygpt-rabbit",
  "choices": [{
    "index": 0,
    "message": {"role":"assistant","content":"我叫乌拉尔的野兔。"},
    "finish_reason": "stop"
  }],
  "usage": {"prompt_tokens":80,"completion_tokens":12,"total_tokens":92}
}
```

示例 usage 数字仅展示结构。实际值必须来自本地 tokenizer 和真实生成计数，不能照抄示例，也不能使用 OpenAI 某个模型的 tokenizer 估计。

## 7. SSE 事件和结束顺序

`stream=true` 时设置 `Content-Type: text/event-stream; charset=utf-8`、`Cache-Control: no-cache`。如经过支持该设置的代理，可用 `X-Accel-Buffering: no` 提示关闭缓冲，部署时仍要验证代理配置。

每条数据按 `data: <JSON>\n\n` 编码并 flush。Chat Completions chunk 使用 `delta`，普通响应使用 `message`；不要使用 Responses API 的 `response.output_text.delta` 事件格式混充 Chat Completions。

首帧：

```text
data: {"id":"chatcmpl-local-example","object":"chat.completion.chunk","created":1795760000,"model":"tinygpt-rabbit","choices":[{"index":0,"delta":{"role":"assistant","content":""},"finish_reason":null}]}

```

文本帧示例：

```text
data: {"id":"chatcmpl-local-example","object":"chat.completion.chunk","created":1795760000,"model":"tinygpt-rabbit","choices":[{"index":0,"delta":{"content":"我叫"},"finish_reason":null}]}

data: {"id":"chatcmpl-local-example","object":"chat.completion.chunk","created":1795760000,"model":"tinygpt-rabbit","choices":[{"index":0,"delta":{"content":"乌拉尔的野兔。"},"finish_reason":null}]}

```

终止帧：

```text
data: {"id":"chatcmpl-local-example","object":"chat.completion.chunk","created":1795760000,"model":"tinygpt-rabbit","choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}

data: [DONE]

```

同一响应所有 chunk 的 id、created、model 保持一致。结束序列只发送一次。

如果设置 `stream_options.include_usage=true`，其他 chunk 带 `usage:null`；终止帧之后、`[DONE]` 之前另发一帧 `choices:[]` 与实际 usage。断开连接时可能没有最终 usage，客户端不能依赖一定收到它。

模型正常 EOS、模型 profile 的回合结束符或命中调用者 stop 字符串，映射 `finish_reason=stop`；生成额度用尽映射 `length`。服务故障、上下文取消和网络写失败不能伪装成正常 stop。

## 8. 真实流式生成接口

不能先调用当前 `Reply` 拿到完整回答，再按字符切片发送。这只能模拟打字，不能降低第一个可用内容的等待时间，也无法及时取消模型计算。

建议在现有解码循环增加 context 和同步回调，CLI 完整生成与 HTTP 生成共用同一个核心。接口草案：

```go
type EmitText func(delta string) error

type GenerationResult struct {
    FinishReason     string
    PromptTokens     int
    CompletionTokens int
}

// 草案：options 和 prefix 由模型适配层准备，不直接接收 gin.Context。
func GenerateStream(
    ctx context.Context,
    model *GPT,
    tok *Tokenizer,
    prefix []int,
    options GenerationOptions,
    emit EmitText,
) (GenerationResult, error)
```

核心流程：逐 token 处理前缀 → 得到 logits → 采样/argmax → 更新统计 → 增量解码成合法文本 → stop 匹配 → 调用 emit → 继续。

普通模式使用同一 emit 将内容写入字符串缓冲区，结束后一次性响应。流式模式将 emit 映射为 SSE 写入并 flush。相同 seed、温度和请求下，两种模式拼接结果应完全一致；不能在普通模式最后 TrimSpace、流式模式却发送未经处理的内容。

每个请求拥有自己的 decoderState、随机数发生器、UTF-8 缓冲和停止匹配器。禁止跨请求共享可变 K/V 缓存。推理时模型权重只读，训练另开模型实例或进程，不能让优化器同时修改服务正在读取的权重。

## 9. 中文、字节 token 和 stop 的边界

一个 token 不一定能立刻变成完整字符。字节回退检查点生成一个汉字时可能需要多个 token，SSE 的每个 content 必须是合法 UTF-8。

需要增量文本解码器：暂存未完成字节；凑齐完整字符再发送；遇到非法 token 序列返回明确生成错误。不得靠 `string` 的替换行为输出一串乱码，也不能每次只把单个 token 交给完整字符串解码器。

额度耗尽时仍有不完整 UTF-8 尾部，不得静默丢弃或补造字符；按明确的生成错误结束。实施时优先复用主任务已增加的 UTF-8 约束，并对边界作独立验证。

stop 字符串可能跨多个 token 或 content 块。应保留可能构成 stop 前缀的尾部，匹配确定后排除 stop 本身；不能把 stop 前半段先发出去再试图撤回。BOS/EOS 以及 profile 的停止标记也不显示给用户。

usage 依据真实 token 计数，而不是 SSE 帧数、汉字数或重新编码可见输出。项目应统一约定 prompt 包含实际输入的 BOS/模板；completion 计入实际采样 token，包括被终止规则隐藏的 EOS 或停止符，并在文档说明这一计数口径。它不是 OpenAI 云端服务的计费数据。

## 10. 请求取消、背压和并发

从 `c.Request.Context()` 传入生成核心，在前缀处理和每次采样前检查取消。前缀很长时也要逐 token 检查，不能只在第一个新 token 后才响应断开。

SSE 使用同步写入回调：写失败立即返回，生成循环停止，释放缓存和并发槽。慢客户端使生成自然放慢，不使用无界 channel 让模型继续生成并堆积内存。

首版建议全局生成并发上限为 1，可配置。槽位通过可响应 context 的机制获取，不能使用无限等待的 mutex 排队；忙时在开始 SSE 前返回 429 `server_busy`。先以稳定、可解释的单请求行为验收，再测多请求隔离并提高并发。

设置请求总时限，并为流写入设置适当的写超时。普通覆盖整个响应的短 WriteTimeout 或会缓冲完整响应的超时中间件可能破坏长流，实施时应采用支持流式写入的机制，并验证 Gin writer 和底层 ResponseController 的行为。

停止服务时不再接收新生成，取消或限时等待在途请求，再退出。不能把用户关闭页面后仍继续运行的生成任务算作取消成功。

## 11. 错误格式与流中错误

提交流之前先完成 JSON 校验、模型查找、消息编码、token 预算、并发槽获取以及前缀准备。尽可能把可预见错误留在 HTTP 状态仍可选择的阶段。

普通错误结构示例：

```json
{
  "error": {
    "message": "Unknown model: missing-model",
    "type": "invalid_request_error",
    "param": "model",
    "code": "model_not_found"
  }
}
```

建议映射：请求无效 400、配置了鉴权却未通过 401、模型不存在 404、忙 429、模型运行故障 500、尚未就绪 503。客户端主动断开不再尝试发送 HTTP 错误。

HTTP 200 和 SSE 数据已经发出后，不能再用 Gin JSON 方法写入另一个状态码。服务自定义流中故障约定为一条 `data: {"error":...}` 后关闭连接，不发送正常终止 chunk 或 `[DONE]`。必须在兼容性说明中标明这是本服务的错误约定，并验证选定 SDK 能将它识别为错误；不能声称所有 OpenAI 客户端均有相同行为。

日志记录请求 ID、模型 ID、首内容延迟、生成 token 数、耗时、停止原因和错误码。原始对话内容不必默认全部记录。

## 12. Gin Handler 的职责

Handler 负责 HTTP，不负责题型求解或生成业务答案：

1. 解析和校验请求。
2. 取得模型 profile，生成实际 token 前缀。
3. 准备请求 context 和生成槽。
4. stream=false 收集真实生成文本后返回 JSON。
5. stream=true 写角色帧、增量文本帧、结束帧、可选 usage 与 DONE。
6. 处理断开、写失败和错误映射。

SSE 可以使用 Gin writer 配合标准库编码与 Flush。官方 SSE 示例可参考，但不要把它的广播服务、固定定时文本或额外 event 名照搬到 OpenAI Chat Completions 数据流。

不需要 WebSocket 才能提供这种服务。浏览器端用 `fetch` 发 POST 并读取响应体流；不能直接把这个 POST 接口传给只发 GET 的原生 EventSource。

## 13. 建议代码落点与实现顺序

建议保持根目录 main 包：

- `server_cli.go`：serve 子命令、模型配置、启动与关闭。
- `server_types.go`：请求、普通响应、chunk 和 error 类型。
- `server_http.go`：Gin 路由、校验和错误映射。
- `server_sse.go`：data 帧编码、flush 和结束序列。
- `generation_stream.go`：增量回调、context、停止状态和计数。
- `text_stream.go`：UTF-8 和跨块 stop 缓冲。
- 适量接口测试：协议顺序、真实增量、断开取消和多请求隔离。

执行顺序：

1. 固定 Gin 发布版本，核对 SDK 要求；新增 serve 子命令和模型常驻加载。
2. 抽取可复用生成核心，在固定种子下验证与原生成一致。
3. 加入取消、增量解码、stop 与明确 usage。
4. 实现非流式接口，再接 SSE，二者共用相同生成路径。
5. 增加真正网络连接的流式验收和 SDK 兼容验收。
6. 在 README 写入实测有效的命令和已支持字段，不把草案命令当成已实现。

不应在主任务正在编辑相同生成文件时直接覆盖其更改；此方案应由实施者结合最新代码整合。

## 14. 调用示例：实现后的验收方式

以下命令为预期用法，当前 serve 尚未实现，不能据此认为服务正在运行。

启动目标形态：

```powershell
.\run.ps1 serve -addr 127.0.0.1:8080 -model out/rabbit-chat-4k.json -model-id tinygpt-rabbit
```

`curl.exe` 调试应启用 `-N` 关闭客户端输出缓冲；在 Windows 下将请求 JSON 保存为 UTF-8 文件，再使用 `--data-binary @request.json`，避免终端编码和多层引号影响中文。

OpenAI Python 客户端的预期调用方式：

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://127.0.0.1:8080/v1",
    api_key="local-demo",  # 若服务配置鉴权，改成匹配的本地 key
)

stream = client.chat.completions.create(
    model="tinygpt-rabbit",
    messages=[{"role": "user", "content": "你是谁？"}],
    temperature=0,
    max_completion_tokens=64,
    stream=True,
)
for chunk in stream:
    if chunk.choices:
        print(chunk.choices[0].delta.content or "", end="", flush=True)
```

该 Python 示例仅为客户端，不参与模型推理。最终应记录实际验证过的 SDK 版本；其他工具能自定义 base URL 并不等于已保证兼容其所有参数。

## 15. 验收条件

- 必须用真实检查点完成 HTTP 调用，返回由本地模型生成的内容。
- 非流式符合约定 JSON，流式具有正确 role/content/finish/usage/DONE 顺序。
- 客户端收到首个内容块时，模型尚未完成全部生成。使用可控制步进的测试生成器验证时序，再用真实检查点做端到端确认，不能靠一段等待后拆字打印通过。
- 固定参数下，非流式内容与流式拼接一致；stop 不外泄，length 和 stop 有区别。
- 中文、emoji、字节回退以及跨 token 的 stop 有边界测试；不输出非法 UTF-8。
- HTTP 请求断开和客户端停止读取后，生成会终止，并释放并发槽和请求内缓存。
- 请求过长、未知模型、未支持字段和服务繁忙得到明确错误；取消或流中失败不发送假正常结束。
- 两个请求的上下文、随机数和 K/V 缓存不串用；运行时没有优化器修改正在服务的模型权重。
- 使用真实 TCP HTTP 连接检查首块与后续块的到达，而不只用内存 ResponseRecorder 断言字符串。
- 用至少一个指定版本的 OpenAI SDK 验证上述支持子集；保留 CLI 与原模型生成行为的适当回归验证。

## 16. 与后续规划及 MCP 的关系

首版 `/v1/chat/completions` 只生成文本，不在服务端自动执行工具。

未来若支持 OpenAI function tools，需要增加请求工具定义、assistant tool_calls、tool 消息、tool_call_id，以及流中的 tool_calls 增量和对应 finish_reason。不能把模型内部的 `{type:call,...}` 直接当成用户文本发送后，就声称兼容工具调用协议。

通常由调用方执行工具后提交 tool 消息；如果项目要自己运行完整规划循环，可提供单独的 agent 入口和明确的事件协议，避免把自动执行副作用藏进普通聊天接口。MCP 仍作为该执行器的后端适配，与 HTTP SSE 层分开。

因此可以先交付“Gin + 本地模型 + 文本流式接口”，再按需要增加工具协议与 agent 服务，不把所有功能一次耦合起来。

## 17. 配套对话界面

经典 ChatGPT 风格的 TinyGPT 页面设计和接口消费约定见 [对话界面设计与接入说明](chat-ui-design.md)。用户已确认该设计并要求与本服务一起实现。页面最终由 Gin 同源提供静态资源，用 fetch 读取本接口的 SSE；服务和页面真实接入尚未实现。
