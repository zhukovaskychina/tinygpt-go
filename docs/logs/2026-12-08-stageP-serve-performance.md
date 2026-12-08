# 2026-12-08 Stage P 本地服务与推理提速

## 问题

用 `serve` 加载 Stage P（`out/math-proof-stageP-20261207/math-proof-stageP.tgpt`）时：

1. 服务直接拒绝加载：`chat checkpoint context exceeds 4096 tokens`（Stage P 的 config context 是 8192）。
2. 网页显示平均 **0.3 token/s**，11 个输出 token 用了 **41.15s**。
3. 生成期间后续请求收到 `server_busy`（默认 `-concurrency 1`）。

## 根因

1. `internal/server/server_types.go` 把**请求 token 上限** `serverMaxContext=4096` 同时用作**可加载模型 context 上限**，导致 8192 的 Stage P 无法启动。
2. `internal/model/inference.go` 的 `inferLinear` 按列访问 `*Value` 权重、单线程执行；每个输出元素都要跨行指针跳转，缓存不友好。
3. `internal/generate/decode.go` 对固定 persona 前缀（约 55 token）每个请求都从零逐 token prefill；短回答里这部分占大部分时间。
4. `-concurrency 1` 时一条长生成会阻塞所有后续请求。

## 处理

- `internal/server/server_types.go`：新增 `serverModelMaxContext = 8192`；`serverMaxContext` 仍是 4096，请求上限不变。
- `internal/server/server_cli.go`：按新上限加载模型；启动时用 `data.BuildChatPersonaPrefix` + `model.NewDecoder` 预计算固定 persona 的 KV cache。
- `internal/model/inference.go`：
  - `inferLinear` 改为行主序访问；大矩阵（FC/Proj/Head）按输出维度多核并行，小矩阵保持串行以避免 goroutine 开销。
  - `Decoder` 记录 token 历史，新增 `Clone()`，用于每个请求复制共享前缀的 KV cache。
- `internal/generate/decode.go` / `generation_stream.go`：新增可选 `PrefixCache`/`PrefixLen`；只有缓存的 token 序列与当前 prefix 完全一致时才克隆并从该长度继续。
- `internal/server/server_http.go`：prefix 与 persona 前缀匹配时挂载缓存；服务以 `-concurrency 2` 启动。
- 新增回归测试：
  - `internal/model/inference_clone_test.go`：克隆后继续解码与原件逐值一致。
  - `internal/generate/prefix_cache_test.go`：带 prefix cache 与完整 prefill 的生成结果一致。

## 证据

同一请求：`请用一句话介绍你自己。`，`max_completion_tokens=24`，`temperature=0`，prompt 55 token。

| 配置 | 耗时 | 输出 token | 速率 |
|---|---:|---:|---:|
| 优化前（用户网页） | 41.15s | 11 | 0.27 token/s |
| 仅行主序 + 多核 | 7.78s | 13 | 1.67 token/s |
| 再加 persona prefix KV cache | **2.55s** | **13** | **5.10 token/s** |

输出逐字相同（`你知道我不会自己惩罚吗？`），说明提速没有改变贪心结果。

验证：

- `go build ./...`、`go vet ./...` 通过。
- `go test ./internal/model ./internal/generate ./internal/data ./internal/server` 通过。
- 模型 SHA256：`e5495ce23ab77f4b534458ed174a894998eaf37d675cf8694a452b419de4f78b`。
- 服务：`127.0.0.1:8081`，`-concurrency 2`，日志 `out/stageP-serve-8081.log`。8080 被其他进程占用，未改动。

## 阶段 2：对话级 prefix cache + 扁平权重（2026-12-08 16:15）

### 继续定位到的问题

1. 每个请求只复用固定 persona 前缀（约 55 token），会话历史（第二轮 78 token、第三轮 104 token）仍逐 token prefill；1024 上下文下这部分成本最高。
2. `inferLinear` 虽已行主序并行，但权重仍是 `[][]*autograd.Value`：每个权重一次指针追逐 + 一次分散 cache line；39M 参数模型每 token 约 0.22s，其中绝大部分是访存而不是计算。

### 处理

- `internal/generate/generation_stream.go` / `decode.go`：新增 `OnPrefill` 回调，完整 prompt prefill 结束后交出一份 `Decoder` 快照。
- `internal/server/server_http.go`：`conversationCache` 保存上一次请求 prompt 的 KV；下一次请求的 token 序列以它为前缀时，从该长度继续 prefill。`personaCache` 保留为回退。新增 `prefillCallback`（`*model.Decoder` 在 handler 内被局部变量 `model` 遮蔽过，故提到包级）。
- `internal/model/inference.go`：把 Q/K/V/Out/FC/Proj/Head 在首次解码时一次性复制为行主序 `[]float64`（`flatMatrix`），累加顺序不变，因此输出逐位相同；`GPT` 增加 `inferOnce/inferW`，并提供 `ResetInferenceWeights()` 供改权重后主动失效。
- 三个既有测试在“解码 → 直接改权重 → 再解码”处补 `ResetInferenceWeights()`：`internal/cli/protocol_io_test.go`、`internal/eval/reasoning_test.go`、`internal/server/server_debug_test.go`。

### 证据

同一组请求，`temperature=0`，`max_completion_tokens=24`，模型与 SHA256 不变（`e5495ce2…4f78b`），优化前后输出逐字相同。

| 场景 | 阶段 1（persona cache） | 阶段 2（对话 cache + 扁平权重） |
|---|---:|---:|
| 首轮，55 prompt / 13 completion | 3.0–3.7s | **1.57–1.77s** |
| 第二轮，78 prompt / 16 completion | 5.44s | **3.08s** |
| 第三轮，104 prompt / 5 completion | 6.92s | **1.00s** |

服务端日志（`out/stageP-serve-8081.log`）稳态：`prompt_tokens=55 completion_tokens=13 duration_ms=821/889`，`first_content_ms=451/539`，约 **15 token/s** 稳态、首字约 0.5s；网页端传输和渲染另计。

与最初 41.15s / 11 token 相比，首轮约 **23×**，多轮约 **7×**。

验证：`go build ./...`、`go vet ./...`、`go test ./...`（全量）通过；输出逐字未变。

## 状态

**已解决（速度）**：首轮约 23×（41.15s → 1.6s），多轮会话约 7×。模型能力未变；`deployment=false`；本轮没有训练或修改权重。

剩余瓶颈：prompt 仍是逐 token 过模型（无批量 prefill），长历史会话成本随新增 token 线性增长；权重仍是 float64。若要再上一档需要批量 prefill 或 GPU 推理，本轮未做。
