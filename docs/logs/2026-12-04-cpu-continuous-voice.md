# CPU 持续语音对话接入

- 日期：2026-12-04（Asia/Shanghai）。
- 问题：在当前 Go 网页聊天中实现点一次开启、持续收音、自动分轮识别、TinyGPT 回答、语音流播报与打断，CPU-only。
- 根因：已有 SSE、KV 缓存和请求取消，但缺少语音会话、原生模型运行时、麦克风采集和音频播放生命周期；原始 INT8 TTS 在本机偏慢。
- 处理：新增可选独立 Go 语音进程（sherpa-onnx CPU VAD/SenseVoice/Kokoro），主服务的同源票据 WebSocket、前端 AudioWorklet 和历史同步；保留原文字 SSE/Debug。最终原生配置与验证结果见下方补记。
- 状态：代码和合成麦克风端到端已通过；真实麦克风/外放回声尚未验证。未训练、未变更任何已发布模型。

## 工作区与改动边界

隔离分支 codex/cpu-voice-dialogue：`D:/codex/worktrees/cpu-voice-dialogue/tinygpt-go`。原目录 `D:/workspaces/GolandProjects/tinygpt-go` 的聊天/Debug/推理等已有修改复制为基线，没有在原目录写产品代码，没有提交或推送。原始文件快照哈希位于 `out/voice-implementation/source-baseline.json`。

隔离目录最初缺少原目录中的未跟踪 Debug 资源和测试数据，另有被冻结测试引用的数据文件与 HEAD 内容不同；均从原目录复制所需夹具，未修改判据或训练数据内容。补齐后根模块完整测试通过。

主要代码：

- `internal/server/server_voice.go`：票据、Origin、单语音会话、VAD 事件、转写、打断、播放确认与权威历史。
- `server_voice_generate.go`：复用同一个 TinyGPT 的 GenerateStream、模板/预算/生成槽，短句合成队列与音频发送节奏。
- `server_voice_worker.go` / 平台进程文件：常驻子进程、loopback token、健康检查、实时上传与 PCM 接收；Windows 隐藏子进程窗口。
- `web/voice.js`、`voice-audio.js`、`audio-worklet.js`、`voice.css`：语音面板、权限/采集/播放/静音、真正重采样、轮次校验与有界播放/采集缓冲。
- `speech-worker/` 独立模块：CPU 原生模型、VAD、限长、旧 ASR 结果丢弃、合成回调和鉴权。
- `scripts/prepare-voice.ps1` 及下载工具：本地便携编译器、固定版本依赖、校验后的模型和 DLL；文件仅落在新建 runtime 目录。

协议：`docs/voice-protocol.md`；实现顺序：`docs/superpowers/plans/2026-12-04-cpu-voice-dialogue.md`。这是句级 ASR/TTS 的持续交互，不是逐字实时识别或端到端音频语义模型。

## 独立审查与修复

原始与复审报告：`out/voice-implementation/main-review.md`。

1. 权限等待时静音/退出：新 track 继承静音；每个异步边界检查会话代数；退出后到达的 track 立即停止。
2. 不可用运行时：申请麦克风之前做带鉴权的可用性检查；运行时死亡时不继续声称 ready。
3. 采集线程积压：AudioWorklet 使用最多 16 个未确认 PCM 包的 credit，主线程阻塞时明确报错并停止，不无限缓存旧录音；静音时停止产包。
4. 原生运算停顿：音频发送时钟在欠载后钳制到当前时间，不把等待时间积累成突发发送额度。
5. 空回答：EOS/纯空白回答不能作为成功播报写进历史。
6. 快速静音/恢复：重新建立监听前健康轮询 listen_busy，3 秒独立截止，PCM 缓冲覆盖该截止及余量。避免重试已经消耗字节的活麦克风 HTTP 请求。

另修复准备脚本的覆盖风险：首次使用和发布锁内均验证输出归属、已记录文件 SHA256；不认识的既有 EXE/配置或已变化的文件在下载之前拒绝。三个哨兵场景保持原始内容。独立复审结论位于 `out/voice-implementation/worker-review.md`。

上述修复有针对性 RED→GREEN 检查，包括延迟权限、MessagePort 堵塞、空回答、假时钟合成停顿、健康端点挂起、2 秒监听切换期间连续音频。

## 已保留的原始验证

- `out/voice-implementation/browser-smoke.json`：Edge 无头浏览器，将官方中文 WAV 经模拟 getUserMedia 送入实际 48kHz AudioContext；真实采集 worklet 重采样、WebSocket、CPU VAD/ASR、当前 TinyGPT、CPU TTS、播放 worklet 和 played/turn_done 均运行。
- 第一轮 ASR 为“派饭时间早上9点至下午5点。”，第二轮为“开饭时间早上9点至下午5点。”，存在首字识别差异，不能据此宣布识别准确率达标。
- 当前兔子检查点回复“我在上海读小学三年级。”，证明调用的是已有模型，但不代表答非所问已解决，也不代表推理能力提高。
- 首轮完整播报完成；快速静音/恢复后第二轮能继续转写；停止、退出后 track 停止、播放清空、文字输入恢复；浏览器错误列表为空。
- `voice-desktop.png` / `voice-mobile.png` 为该次 UI 检查；手机尺寸截图不是物理手机验证。
- `worker-smoke.json`、`worker-asr-*.ndjson`、`worker-tts-*.wav`、`worker-report.md` 为原生进程首次 CPU 探针。该探针使用最初 INT8 配置和较短 VAD 静音阈值，不能当最终 FP32 配置结果。

## 合成速度调查

同一中文短句、同一 CPU、模型加载后预热再测。FP32/INT8 的线程数比较由顺序原生测试获得，原始报告位于 worker 报告和运行目录，最终数字见补记。

- 初始 INT8/4 暖机首 PCM 约 3.19 秒，RTF 约 1.15–1.26，合成慢于播放，不能称为顺滑实时语音。
- FP32/8 暖机首 PCM 约 0.997–1.064 秒，RTF 约 0.376–0.401；比 INT8 更适合本机。不是“量化必然更快”。
- 这些是少量固定句子的本机结果，未达到大样本 p95 验收；与 TinyGPT 同时运行的端到端结果单独保留。首 PCM 也不是用户停嘴到可听回答的全部时延。

## 复现命令

在隔离目录执行（PowerShell）：

```powershell
$voiceGo = "$env:USERPROFILE/go/go1.27.2/bin/go.exe"
.\scripts\prepare-voice.ps1 -Go $voiceGo -TtsPrecision fp32
.\run.ps1 serve -addr 127.0.0.1:8080 -voice-worker out/voice-runtime/bin/tinygpt-speech-worker.exe -voice-config out/voice-runtime/worker-config.json
```

浏览器打开 localhost 页面，点“语音对话”，授权麦克风。语音进程失败仍保留文字服务；实际麦克风和播放权限必须由浏览器用户授予。

常规检查（不需要原生依赖）：

```powershell
& $voiceGo build ./...
& $voiceGo vet ./...
& $voiceGo test ./...
node --test --test-timeout=4000 internal/server/web/*.test.mjs
```

显式原生端到端探针（需要已准备好的本机模型）：

```powershell
$env:TINYGPT_VOICE_E2E = '1'
& $voiceGo test ./internal/server -run '^TestVoiceNativeCPURoundTrip$' -count=1 -v -timeout=120s
Remove-Item Env:TINYGPT_VOICE_E2E
```

该探针写新的 `out/voice-verification/<时间戳>/`（逐事件 JSON 与 reply.wav），默认 SKIP，不改变常规测试成本。

## 结论边界与下一步

代码检查通过、语音通路通过与模型能力通过分开报告：本次没有训练，没有进行六能力矩阵评测，不能声称推理/泛化/聊天能力通过。

需要真人验证：外放回声是否误触发、边听边说的打断准确性、不同麦克风/噪声和长停顿下的 VAD 阈值、中文自然度。前端开启 echoCancellation 仅是请求，不是回声消除已达标的证明。当前主要使用场景为本机 localhost；跨设备麦克风需要另行配置浏览器认可的安全来源和服务端 TLS/Origin。

## 最终复验与产物（10:00 后补记）

默认选用 FP32/8，VAD 末端静音 650ms，进程在 ready 之前预热。实际 EXE SHA256：`5EA493EC8B213F14FA71195F68C67AB77BEEFA2695C8EDA90E2AC286A13B4227`；默认配置 SHA256：`28BF2F51C229DF7229DB5A5F397975CD989CF3D1BB44040AA66090705EE3E27E`。完整运行时/模型/依赖哈希见 `out/voice-implementation/worker-runtime-sha256.json`。

- 最终原生进程单测：含预热启动 6.669s，两个官方录音转写均为“开饭时间早上9点至下午5点。”；两条合成首包 1.311s / 0.941s，分别输出 2.657s / 4.011s 音频。原始证据 `out/voice-implementation/worker-final/`。
- 根模块最终 `go build ./...`、`go vet ./...`、`go test ./...` 均退出 0，日志 `final-go-tests.log`；27 项 Node 测试全部通过，日志 `final-node-tests.log`。
- 根模块实际原生链路 `TestVoiceNativeCPURoundTrip` 通过（14.05s 含启动）。转写正确，当前 TinyGPT 产生回答，收到 171,318 字节 24kHz PCM，播放确认后正常完成一轮。原始事件与音频位于 `out/voice-verification/20261204-095957.270972/`，测试输出 `final-native-e2e.log`。这是传输层模拟播放确认，实际浏览器播放由下一项验证。
- 最终 Edge 浏览器三轮验证，录音经真实 AudioWorklet 48kHz→16kHz 后进入实际模型。第一轮完整合成并播放；第二轮在声音返回后再次输入录音，VAD 自动中断第二轮、开始第三轮；第三轮再测试停止和退出。新轮开始后未收到第二轮 PCM，控制台错误为空，track 停止、文字输入恢复。JSON 与桌面/移动视口截图位于 `out/voice-implementation/browser-final/`。三次转写中第二次出现“派饭”的首字差异，其余为“开饭”，所以仍不作准确率通过声明。
- 最终浏览器第一轮：输入录音 5.592s，transcript 约 6660ms、首 PCM 约 8183ms（相对页面性能时钟）；录音自带尾静音，不能把文件结束口径当成精确停嘴口径。
- 语音独立模块再次 `go test ./... -count=1`、`go vet ./...` 退出 0；四项协议测试通过。CGO 原生构建与测试由准备流程另行通过，记录见 worker 报告。
- 确认原目录所有初始快照文件 SHA256 与开始时一致；聊天模型 `out/rabbit-ascii-4k.json` SHA256 为 `C791EDD44615752E347633F0385E7E7EA6AB642A18ADC4639EEE064C6458F63A`，没有训练或替换。

验证辅助 Go 程序都使用 build-ignore，避免多个 main 污染根模块常规构建；显式 `go run <文件>` 仍可复跑。

本地预览：`http://127.0.0.1:18085`，该进程只用于本次本机验证，没有部署到远程服务。进程标识保存在 `out/voice-implementation/final-server.pid`，日志为 `final-server.stderr.log`。
