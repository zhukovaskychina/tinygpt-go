# 本地聊天服务：使用和代码导读

## 可选 CPU 持续语音对话

语音模式使用独立 Go 原生语音进程（CPU-only 的 VAD、SenseVoice、Kokoro）。主项目默认构建不需要 CGO；普通文字聊天和 Debug 可独立使用。Windows amd64 首次准备便携编译器、固定版本运行库和模型后，可用一条 serve 命令启动主服务与其管理的语音进程：

```powershell
$voiceGo = "$env:USERPROFILE/go/go1.27.2/bin/go.exe"
.\scripts\prepare-voice.ps1 -Go $voiceGo -TtsPrecision fp32
.\run.ps1 serve -addr 127.0.0.1:8080 -voice-worker out/voice-runtime/bin/tinygpt-speech-worker.exe -voice-config out/voice-runtime/worker-config.json
```

点网页右上角“语音对话”并授权麦克风后，持续采集并自动分轮、识别和回答，声音按短句合成后流式返回。用户开口可打断，另有麦克风静音、停止回答和退出。收音使用 AudioWorklet 真正重采样为 16kHz，播放按模型实际采样率处理。语音接口通过短期单次票据与同源 WebSocket 连接；文字 SSE 协议保留。

语音面板内显示句级 ASR 字幕与逐步生成的回答，自动跟随最新内容；向上翻看时保持阅读位置，可点“回到最新”。声波随实际播放 PCM 音量变化，停止或打断后归零。侧栏与语音面板使用同一个小女孩形象。

当前默认音色为试听 B（Kokoro v1.1 `speaker=23`，`zf_038`），语速仍为 1、CPU FP32/8 线程。已有受管理运行目录可执行 `./scripts/prepare-voice.ps1 -Go $voiceGo -TtsPrecision fp32 -Speaker 23` 更新音色，重启服务后生效；不传 `-Speaker` 会保留已有配置。未受管理或哈希已变化的配置会被拒绝覆盖。这里的“小女孩风格”是试听选择，不代表模型官方标注了说话人年龄。

完整协议见 `docs/voice-protocol.md`，实测及限制见 `docs/logs/2026-12-04-cpu-continuous-voice.md`。这是 VAD 分轮后的句级识别，不承诺逐字增量字幕。真实麦克风/外放回声需在设备上验证；浏览器麦克风要求 localhost 或合适的安全上下文。模型与依赖准备会下载较大文件并核对固定 SHA256，不涉及训练。

服务使用 Gin 路由，模型与前向计算为纯 Go；训练主路径为 Python/PyTorch，Go 的 `train`/`train-chat` 仅保留为 legacy 教学/兼容。默认检查点 `out/rabbit-ascii-4k.json` 在启动时加载一次；每个请求有独立 K/V 缓存、随机数状态和停止匹配器。浏览器不运行另一个大模型，也不调用 OpenAI 云端。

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

`-concurrency` 默认1，忙时返回429；`-request-timeout` 默认2m，`-write-timeout` 默认15s，限制SSE帧和普通完成响应的写入。API 客户端可用 `TINYGPT_API_KEY` 或 `-api-key` 配置本地 Bearer 凭据。网页直接使用同源 `/v1`，不再提供连接设置弹窗或 API Key 输入；默认本地预览无需配置凭据。顶部和侧栏不显示连接状态，连接失败时输入区提示确认本地服务已启动并刷新页面重试，不开放任意跨域来源。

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

### Transformer Debug 模式

顶部 **Debug** 可切换到模型检查器；返回聊天或再次点击 Debug 即可退出。配置来自当前加载模型，支持选择层、注意力头和层内张量，查看 token ID、实际完整输入、最后输入位置的真实向量、该位置对过去 token 的注意力权重及下一 token 的词表候选。调试不会写模型参数，也不是模型的思维链解释。

- `GET /v1/debug/model?model=tinygpt-rabbit` 返回层数、隐藏维度、头数、每头维度、FFN 宽度、参数量和位置编码方式。
- `POST /v1/debug/trace` 接受 `model`、`messages` 与可选 `step`（0–127，默认0），消息格式同聊天；初始输入最多256token（包含BOS、角色前缀和历史），超出明确返回400，不截断。可取消勾选历史以检查单个问题。
- trace 调用同一 Decoder，只采集最后一个输入位置，注意力形状为 `[heads,T]`，不是完整 `[heads,T,T]`；单步向量也不是整段序列的矩阵。
- 下一 token 通过实际聊天解码器选择，贪心、输出预算 128（上下文余量不足时取余量），包含 UTF-8 和停止 token 约束。候选概率为未过滤的完整词表 softmax（温度 1），不等于过滤后的分布。
- 同一请求完整生成该预算内的输出，返回 `generation`（含最终停止token）、`generated_text`、`finish_reason`、`output_index`。所选第N个输出的trace输入包含此前N−1个已生成token；超出实际输出长度的step返回400。达到预算明确标为length/截断。字节token单独用十六进制标签显示，完整正文保留正确UTF-8；选中间字节时若前缀尚不可解码，完整输入文本区域明确提示以token ID为准。
- 两个接口复用 API 鉴权；trace 与聊天共用并发槽和超时，响应写入使用同一写期限。关闭或切换会话/模型会取消调试请求。输入仅用于本次请求，不写入浏览器聊天历史。

实现：`internal/model/inference_trace.go`、`internal/server/server_debug.go`、`internal/server/web/debug.js`；采集开关与普通 `Decoder.Next` 共用计算代码，数值对照见 `TestDecoderTraceMatchesForward`。

点击“运行一次前向”后，会根据本次真实 trace 自动播放完整流程动画：输入、token、embedding、每层归一化/QKV/各注意力头/投影/残差/FFN、最终归一化、LM Head、softmax、下一 token。可播放/暂停、单步、重播、拖动进度、调整速度与关闭自动跟随。头在实际计算中并行，回放依次聚焦每个头。动画是计算完成后的阶段回放，不声称实时逐算子执行；图中向量跟随最后输入位置，数值预览显示前48项，完整数据仍在下方检查器。`prefers-reduced-motion` 下默认暂停并关闭脉冲/流动效果，可单步查看。阶段及计时器测试：`node --test internal/server/web/forward-animation.test.mjs`。

二维网络图将输入 token、embedding、各层输出展开为点阵与曲线；`sequence` 包含所有输入位置的真实 embedding、逐Block输出和最终归一化向量。图上每个向量只显示前8个通道，灰色FFN边仅表示结构连接，不编码模型权重。最多显示8个单独token位置（始终保留最后Query），其余位置归为一组：点阵显示均值，注意力曲线显示该组真实权重之和。蓝线为最后Query对各组的注意力，紫线是经LN₁后的Q分支，橙色虚线是残差。可拖动token窗口、缩放、适应宽度和滚动画布；打开Debug只加载结构，不自动运行，只有“运行一次前向”发起计算并触发回放。实现与聚合测试：`neural-network.js` / `neural-network.test.mjs`。

完整输出区为每个生成token提供按钮，选中后加载该步的网络图、候选分布与动画。默认连续播放各输出token，可取消连续播放只观察某一步。每一步的最终输出帧也保留一个阶段时长，之后才加载下一个token；暂停、关闭、切换会话和重新运行均取消交接等待。后续步骤按相同原始输入重新运行确定性贪心解码，避免客户端拼接字节时改变采样约束。

1. `server_cli.go`：加载权重、启动、Ctrl+C关闭。
2. `server_types.go`：请求字段与边界校验。
3. `server_http.go`：消息映射、预算、生成槽、普通/流式共用一次真实生成。
4. `generation_stream.go` → `train.go` 的 `decodeRun` → `inference.go`：一个token一个token前向，随时检查context。
5. `text_stream.go`：暂存半个UTF-8字符及可能的stop前缀，确定安全才同步回调。
6. `server_sse.go`、`server_writer.go`：每次回调写一帧并flush；普通JSON也使用写期限，写失败及时释放请求。
7. `web/app.js`：fetch读取流，等待完整SSE帧，处理DONE/usage/错误和会话取消。

普通响应只是把同一个回调的文本写入字符串，流式把它写到网络。模型没有先生成整篇再拆字显示。取消会在前缀处理和下一步生成前被检查；不会为了展示完整答案继续在后台算。

网页历史只在当前浏览器；停止/失败的残缺回答可以复制，但不会作为完整历史再次发送。重试旧轮次创建一个分支，保留原会话。页面用安全文本节点渲染回答，模型输出HTML不会执行。

每条新回答下方显示生成速率（token/s）、实际采样 token 数和生成耗时，生成中更新，完成后保留平均值并随历史保存；语音字幕区也显示同一指标。速率口径为“实际采样 token 数 ÷ 模型生成阶段墙钟时间”，包含 prefill/首 token 等待与同步输出开销，不包含请求发起前的时间、ASR 和生成结束后的合成/播放等待；语音合成竞争 CPU 或队列回压可能影响该墙钟时间。它不是纯内核基准或可见汉字数/秒，结束时的 token 数包含 EOS/停止 token，与 usage.completion_tokens 一致。

网页通过显式扩展 `stream_options:{"include_usage":true,"include_metrics":true}` 订阅速率。只有 include_metrics=true 的 SSE 额外收到 choices=[]、metrics={completion_tokens,elapsed_ms,tokens_per_second,final} 帧；实时帧最多约 10Hz，生成结束另发最终帧。不订阅时保留原有 SSE/usage 形态。老历史没有原始计数和耗时，因此不补造速率。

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
