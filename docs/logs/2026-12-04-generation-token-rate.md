# 对话显示实际 token 生成速率

- 日期：2026-12-04（Asia/Shanghai）。
- 问题：用户要求在对话框显示每秒生成多少 token。原接口只有最终 usage，前端无法从文本分片准确推算 token 数，尤其存在 UTF-8 字节回退和停止前缀缓冲。
- 根因：生成循环已有实际采样计数，但没有向界面提供生成中的计数和生成阶段耗时。
- 处理：GenerationOptions 增加可选同步 OnProgress 观察回调，读取现有 DecodeStatus.Sampled，不改采样或模型计算。主服务新增 metrics={completion_tokens,elapsed_ms,tokens_per_second,final}，约 10Hz 更新和一次最终快照；最终计数来自 GenerationResult，与 usage 包括 EOS/停止 token 的口径一致。文字 SSE 仅在显式 stream_options.include_metrics=true 时增加 metrics 帧；语音通过带 turn_id 的 generation_metrics 事件返回。前端在每条回答和当前语音回答字幕下方显示速率、token 数、耗时，完成显示“平均”，统计随聊天历史保存，老历史不补造数据。
- 状态：已解决，代码测试与真实本机 CPU 模型浏览器通路验证通过。没有训练，没有修改已发布权重，也没有将代码通过当作推理能力提高。

## 速率定义

token/s = 实际采样 token 数 ÷ 生成阶段墙钟秒数。计时从调用生成器之前到生成器返回，包含 prefill/首 token 等待和同步输出开销，不包含 HTTP 请求之前的时间、ASR 和生成完成后的音频合成/播放等待。并行合成争用 CPU 或短句队列回压仍会影响生成墙钟耗时，不能把它当作纯模型内核基准。实时值是截至该次计数的累计平均，并非固定一秒滑动窗口或可见汉字数/秒。停止/失败时保留最后一次观测值，不伪造完整回答用量。

## 文件

- `internal/generate/generation_stream.go`：可选实际采样计数回调，回调失败立即停止。
- `internal/server/server_metrics.go`、`server_http.go`、`server_types.go`：指标定义、计时、节流、显式 SSE 订阅和静态资源路由。
- `server_voice.go`、`server_voice_generate.go`：同轮次指标，生成结束前发送最终快照，播放确认逻辑保持原样。
- `web/generation-metrics.js`、`app.js`、`voice.js`、对应 CSS：校验/格式化、逐轮显示、旧轮过滤和历史恢复。
- `server_metrics_test.go`、`web/app.test.mjs`：速率单位、实际 usage 对齐、仅显式订阅、观察回调不改变原始输出、回调错误停止、分片解析与无文本 delta 的指标帧。

## 验证

```powershell
& C:/Users/zx187/go/go1.27.2/bin/go.exe build ./...
& C:/Users/zx187/go/go1.27.2/bin/go.exe vet ./...
& C:/Users/zx187/go/go1.27.2/bin/go.exe test ./...
& 'C:/Program Files/nodejs/node.exe' --test internal/server/web/*.test.mjs
& C:/Users/zx187/go/go1.27.2/bin/go.exe test ./internal/server -run 'TestTokenProgress|TestGenerationMetrics|TestServerOptInMetrics' -count=1
```

全部通过；前端 29 项。指标测试最初因功能缺失而编译失败，接入实现后通过；新增回调检查确认同一初始化/prefix/采样参数有无观察回调的结果与逐字输出完全一致，回调失败后无文本继续发出。

浏览器命令：`node out/voice-implementation/check-token-rate.mjs`。最终原始输出：`out/token-rate-verification/2026-12-04T05-22-38.709Z/result.json`，文字原始 SSE 为 `text.sse`，桌面文字/语音和手机语音截图同目录。验证生成中显示非最终速率、完成值与实际 usage 一致、刷新后恢复、真实 CPU ASR/TinyGPT/TTS 回路的同轮次速率和字幕一致、播放完成、退出回收麦克风，无浏览器脚本错误。

该次短句文字显示“平均 257.5 token/s · 10 tokens · 0.04 s”，语音回答生成显示“平均 283.6 token/s · 12 tokens · 0.04 s”；仅是该次很短回答的墙钟观测，不是长期吞吐或 p95 承诺。手机截图已查看。

浏览器验证脚本的两次早期问题单独保留：第一次 Edge 调试协议无法通过 response.text 获取 SSE body，改为在测试中读取 fetch 响应克隆；第二次错误地等待有历史会话的模型选择框变为可用，该选择框按既有合同锁定模型，改为等待语音入口可用。均只修测试采集与就绪条件，没有降低功能断言或改产品连接规则。失败目录为同级 05-21-25.808Z 与 05-21-44.289Z。

## 产物与预览

- 二进制 `out/voice-implementation/tinygpt-token-rate.exe`，SHA256 `2D4E39DB61A2BB9D5DAB9FC653ABCEFF17ED50C7FA741018177194839905D79D`。
- 原模型 `out/rabbit-ascii-4k.json`，SHA256 `C791EDD44615752E347633F0385E7E7EA6AB642A18ADC4639EEE064C6458F63A`。
- 原 CPU B 音色配置 `out/voice-runtime/worker-config.json`，SHA256 `7AFBF2713DA452955F3734ECBA8C5FF56A9918D9A502918EC8E0D2D717C48C35`。
- 输入中文 WAV 同前次语音验证，SHA256 `B77F1794FE374A0BA1EE1DC458BFAF9349496CBBFC32780C50BA3C5A7AD8E373`。
- 本地预览 `http://127.0.0.1:18085/`，当前进程记录 `out/voice-implementation/token-rate.pid`。无提交、推送或实验权重部署。
