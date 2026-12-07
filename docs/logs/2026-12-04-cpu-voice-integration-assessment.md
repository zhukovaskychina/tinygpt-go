# CPU 语音对话集成评估

- 日期：2026-12-04（Asia/Shanghai）
- 问题：在现有 Go 网页聊天中接入本地语音输入与自然音色输出；后端发送音频流，CPU 上运行。
- 根因/约束：当前只有文本聊天协议，没有录音、ASR、TTS 和音频播放队列；语音计算需要额外运行时。未发现必须重写 TinyGPT 模型或训练的理由。实际联合运行延迟尚未测量。
- 处理：只读检查代码、系统和官方文档；提出下述待实施方案。本文件是接入评估，不是已批准的实现规格。
- 状态：方案评估完成；功能未实现；CPU 速度与中文音色尚未实测。

> 最新范围：用户随后明确要求类似 ChatGPT 的持续语音对话。下文“阶段二”是当前建议；阶段一中的手动结束录音、修正文字后发送、HTTP 分句朗读路径仅保留为最初评估，不再作为当前交付交互。

## 当前事实

1. `internal/server/server_http.go:65` 注册 Gin 路由；`:157` 的 `complete` 负责模板、预算、并发、超时和 SSE，`:253` 的 emit 回调同步写网络。
2. `internal/generate/generation_stream.go:32` 的 GenerateStream 在生成过程中输出有效 UTF-8 文本；`internal/generate/decode.go:61` 的 DecodeRun 共用请求 context，处理前缀和生成时检查取消，`:91` 建立请求私有 KV 缓存。
3. `internal/model/inference.go` 当前为无反向图的增量推理路径。仓库里标量训练图的历史性能不能代替当前聊天吞吐。
4. `internal/server/web/app.js:47` 的 postChat 已读取 SSE；`:594` 的 onDelta 增量显示正文。`:559` 的 stopGeneration 只在 activeGeneration 存在时取消，所以新增声音不能只挂在这个条件下。
5. `buildMessages` 仅保留已完成回答；文本生成结束、音频下载结束、音频播放结束须分开记录。
6. 网页同源 `/v1`，存在 Bearer 鉴权支持、请求大小限制与聊天上下文限制。语音接口不能接受任意模型路径，也不能改变聊天模板或静默截断历史。
7. 本机：Intel Core i5-13500H，系统报告 12 核/16 逻辑处理器，内存 34,000,113,664 字节（约 31.7 GiB）。这是硬件信息，不是语音性能证明。
8. Go SDK 位于 `C:/Users/zx187/go/go1.27.2/bin/go.exe`，当前 `go env` 为 windows/amd64、CGO_ENABLED=0、CC=gcc；当前 PATH 未发现 go/gcc/g++/clang。run.ps1 已能从用户目录定位 Go SDK。未全面搜索或安装编译器。
9. 工作区已有多处聊天、Debug、推理和数据修改；本次未更改这些文件。

## 两种接入方式及建议

| 方式 | 优点 | 代价 |
|---|---|---|
| 主程序可选 CGO 构建，进程内加载语音模型 | 进程少，直接函数调用 | 主进程增加原生库依赖；需构建标签与禁用实现保证常规构建；原生推理取消也需核验 |
| 独立 Go 语音进程，主程序用本机 HTTP 调用 | 纯 Go 聊天核心和默认测试保持独立；模型常驻；语音进程异常可隔离 | 增加一个常驻进程及其启动、健康检查、退出管理 |

建议第二种。语音进程使用独立 go.mod，例如 `speech-worker/`，原生依赖不进入根模块默认编译。它由主程序管理，用户仍通过现有网页和一次启动命令使用。底层依然包含 C/C++/ONNX Runtime，不称为纯 Go 标准库推理。第一步需核验 Windows 预编译库和所选 Go API 版本匹配，再准备必要的 CGO 编译环境。

本次不创建该模块、不安装依赖、不下载权重、不启动服务。

## 建议模型与运行配置

- ASR：sherpa-onnx 适配的 SenseVoiceSmall INT8，CPU provider；适用于录完一段后识别。不要把此方案称为逐字流式 ASR。
- TTS：sherpa-onnx 适配的 Kokoro 中英文模型；使用官方模型包中的 ONNX、voices、tokens、词典等配套文件。
- Kokoro 同时比较 FP32 与 INT8。量化可能减小体积，但是否加速取决于实际算子与 CPU，不能预设 INT8 一定更快。
- 模型启动时加载并预热，避免每句重新读权重；资源放新建语音目录，和发布的 out/*.json 分开。
- ASR、TTS 分别从 2 线程开始对比 1/2/4 线程；单实例各一个在途任务，有界队列，忙时明确响应。TinyGPT 保留当前默认生成并发 1。
- 语音模块读取的是音频模型权重；聊天、作文、工具、数学、推理、CoT 仍由选定的同一个 TinyGPT 权重负责，不构成多聊天权重路由。

## 第一版数据流

### 文字与语音输出

1. 文字继续使用现有 POST /v1/chat/completions + SSE，一次真实 TinyGPT 生成。
2. 前端在 onDelta 显示文字的同时收集可朗读的短句；句子进入独立异步调度器，不 await TTS，不阻塞文字流。
3. 调度器向新增 POST /v1/audio/speech 提交短句，主服务转发至常驻 Go 语音进程。
4. 语音进程按句得到 Kokoro 回调音频；主服务流式返回二进制 PCM。前端用 fetch 读取 response.body，通过 AudioWorklet 连续播放。
5. 此方式满足后端流式发送音频。首版保留 HTTP 流和现有 Authorization 头，暂不增加 WebSocket 协议。文字片段经浏览器再请求语音的额外往返延迟也计入测量。
6. 流式是按短句合成后持续发送。把完整短句 PCM 拆成网络小块，不会缩短该句本身的合成等待。

建议的 speech 请求字段：input、voice、request_id；语言和输出格式按服务端支持范围校验。响应头明确 PCM 编码（如 s16le）、单声道和模型实际输出采样率；网络 chunk 不保证按采样点对齐，客户端保留余字节并重组。客户端按真实输出采样率重采样到 AudioContext 的采样率，不能用 48kHz 时钟直接播放较低采样率样本。

分句初始策略：优先 `。！？；` 等自然边界，避免在小数点或英文单词中拆开；首句尽量短。无句号长文本设置可配置的最大长度，优先在最近的逗号/空格等边界切分。生成正常结束时 flush 尾句。长度和等待阈值需结合首句延迟与听感调整，不能逐字调用 TTS。

仅预合成约 1–2 个短句，避免无限积压音频。尚未朗读的文字保留在现有回答中，以位置索引推进，不逐 token 创建请求或复制无限任务队列。TTS 失败时保留已有文字并报告朗读失败。

### 语音输入

1. 第一版采用点击开始/结束录音；录音开始前停止旧回答和播放。
2. getUserMedia + AudioWorklet 采集真实采样率音频，转换为 16kHz 单声道 PCM16/WAV；首版可限制 30 秒。不能把 48kHz 数据仅修改头部当成 16kHz。
3. 新增 POST /v1/audio/transcriptions，校验声道、采样率、长度和输入上限，主服务转发本机 ASR；识别结果返回文字。
4. 识别文字先显示在输入区，允许修正，再进入现有 send/generate 和历史构建流程。
5. 不依赖浏览器 SpeechRecognition 或云端识别；录音、识别错误独立显示。

局域网手机访问应提供 HTTPS；localhost 可按浏览器安全上下文规则使用。播放器在用户点击开启语音时初始化/恢复 AudioContext。

## 停止与生命周期

- 会话、回答绑定唯一 request_id；切换会话/模型、重新生成、退出页面或点击停止时，取消所有相关 fetch，清空前端音频和待合成句子，丢弃迟到的旧结果。
- 当前 stopGeneration 在文字已完成后直接返回，因此必须新增独立 stopSpeech；文本已完成而仅停止朗读时，保留文字回答的 completed 状态。
- 开始新录音时执行上述取消；第一版避免录音和外放同时进行，减少把模型自身声音识别成用户输入的问题。
- Go context 取消不能承诺立即中断底层原生单句运算。需测试回调停止、断连与槽释放；过时音频必须立刻停止发送，原生任务结束前不可无界启动新任务。若硬中断无法满足，利用独立 worker 重启恢复。
- 常驻进程只监听回环地址，使用受控本机凭据，主服务校验配置；统一关闭子进程，启动失败或模型缺失时文字聊天仍可使用。

## 建议改动位置（均未实施）

| 位置 | 职责 |
|---|---|
| 新 speech-worker/ 独立模块 | sherpa-onnx CPU ASR/TTS、模型常驻、有界调度、PCM 输出 |
| 新 internal/server/server_audio.go | audio 路由、校验、鉴权、超时、流式转发、断连取消 |
| internal/server/server_cli.go | 可选语音配置、worker 启停与就绪检查 |
| internal/server/server_http.go | 注册 audio 路由和新的静态前端资源 |
| 新 internal/server/web/voice.js | 录音、分句、语音请求调度、独立生命周期 |
| 新 internal/server/web/audio-worklet.js | 采集/播放音频，处理采样率、缓冲、清空 |
| internal/server/web/app.js / index.html / styles.css | 最小接入麦克风、自动朗读、停止和音色选项 |

建议先完成文字回答的 CPU 朗读与停止，再接录音转文字。自动 VAD、边说边识别、持续监听和外放时说话打断留到后续独立阶段。

## 性能核验与验收建议

以下是拟定指标，不是已测成绩：

1. 固定约 30 条中文短中长句（含数字、中英混合），冻结文本、运行时/模型版本、文件 SHA256 与音色。分别比较 FP32/INT8 和 1/2/4 线程。
2. 分开统计模型加载/预热、暖运行 TTS 首音频块时间、合成总时间、音频时长与 RTF；记录每题原始结果、p50/p95、RSS 峰值和试听缺陷。
3. 单独测 ASR 的录音结束到最终文字；单独测 TinyGPT 首字/首短句生成；再测二者与 TTS 联合运行，不能将各自独占 CPU 的成绩相加当联合实测。
4. 实际可听首音 = 录音结束后的 ASR + TinyGPT 首短句 + TTS 首句合成 + 网络/播放缓冲。并发资源争用、长历史的前缀处理均须纳入。
5. 建议门槛：暖机 TTS 的 p95 RTF < 1（争取 < 0.5 留余量），短句 p95 首音频块 <= 1 秒；开始/结束录音到首次可听回答可先以 p95 <= 3 秒为目标，未达则明确瓶颈，不先承诺。
6. 端到端统计音频欠载/断句、取消后旧音频是否继续播放、慢客户端下队列是否有界。建议前端收到停止后 200ms 内清空外放，此指标不等同于原生推理已停止。
7. 常规主模块 go build ./...、go vet ./...、go test ./... 保持可运行；语音 worker 单独构建与测试。协议、采样率、停止和队列使用小型确定性样本；真实模型检查显式开启，不让常规测试下载模型或执行昂贵历史探针。
8. 接入语音不证明 TinyGPT 聊天或推理能力提高；语音链路通过、代码检查通过、模型能力通过须分开报告。

## 证据与复现

本次未训练、未加载检查点评测、未运行 ASR/TTS 或代码测试，因此训练参数、检查点 SHA256 和能力矩阵不适用；没有生成真实性能成绩。

本机检查命令：

```powershell
Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors
Get-CimInstance Win32_ComputerSystem | Format-List TotalPhysicalMemory
& 'C:/Users/zx187/go/go1.27.2/bin/go.exe' env GOOS GOARCH CGO_ENABLED CC
git status --porcelain=v1 --untracked-files=no
rg -n 'runGenerate|emit :=|first_content_ms' internal/server/server_http.go
rg -n 'function stopGeneration|async function generate|onDelta\(' internal/server/web/app.js
Get-FileHash -Algorithm SHA256 -LiteralPath 'go.mod','internal/server/server_http.go','internal/server/web/app.js','internal/generate/generation_stream.go','internal/generate/decode.go','internal/model/inference.go'
```

源码快照 SHA256（允许后续并发任务继续改动；此表仅对应本次调查读取时刻）：

| 文件 | SHA256 |
|---|---|
| go.mod | 3E6372AFE2AAB7AB8BCE0ACEEB282590E79C74142ABE31BDF765A96BD4376337 |
| internal/server/server_http.go | EAFB537563BB733F05BA3BE223CEE98380769D47F3E0DDEC3432DF12219F81BA |
| internal/server/web/app.js | FB172F39B9089E3BC3ABCD19889203F267199B9909E93003D7F89F87F274E2F4 |
| internal/generate/generation_stream.go | 744E796FE3F2DA554E5F137AE768A299F53C846A4DED6D8D5DF326045219398D |
| internal/generate/decode.go | 85F560181E82F157F9B630341E80F0A71B8D067EA583816995A4A95408F22580 |
| internal/model/inference.go | 6FAD9166D02AEF6FFF65E1A7E51F11122DEF7179EBE94252D5E9271DAB35C82C |

官方参考：

- [sherpa-onnx Go API / 平台支持](https://k2-fsa.github.io/sherpa/onnx/go-api/index.html)
- [SenseVoice 模型与 Go 支持](https://k2-fsa.github.io/sherpa/onnx/sense-voice/index.html)
- [Kokoro 中英文模型、音色与量化包](https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/kokoro.html)
- [Go TTS CPU provider、回调与播放示例](https://github.com/k2-fsa/sherpa-onnx/blob/master/go-api-examples/offline-tts-play/main.go)
- [Kokoro 按句处理并调用音频回调的实现](https://github.com/k2-fsa/sherpa-onnx/blob/master/sherpa-onnx/csrc/offline-tts-kokoro-impl.h)
- [AudioWorklet](https://developer.mozilla.org/en-US/docs/Web/API/AudioWorklet)
- [getUserMedia 与安全上下文](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia)

下一次需要验证的假设：在本机使用适配的 Windows CPU 运行时，Kokoro 选定中文音色在和当前 TinyGPT 同时运行时仍可持续快于播放，并满足上述首音频延迟目标；其结果决定是否继续自然语音对话的后续阶段。

## 阶段二：持续语音对话范围修订

日期同上。用户补充：“前端也像 ChatGPT 一样，捕捉语音流，然后听，然后输出合成语音”。据此，将默认交互调整为点一次开启语音模式、自动分轮、自动识别、自动回答和播报。用户不必为每轮结束录音、确认转写或点发送。本节仍是待实施设计建议，未增加任何产品代码。

### 当前建议的数据流

1. 用户点击开启并授权麦克风，初始化 AudioContext；AudioWorklet 连续采集、真实重采样成 16kHz 单声道 PCM16。初始可按 20–40ms 音频帧打包，最终帧大小按 VAD 配置核验。
2. 用一个双向 WebSocket 维持语音会话。浏览器上行原始音频帧，Go 下行状态/转写/回答文字和二进制音频。现有文字聊天 SSE 仍可独立使用；语音路径不必把回答文字发回浏览器后再上传合成。
3. Go 语音进程通过轻量 VAD（如 Silero VAD 的 CPU 实现）检测开口和结束。保存约 200–300ms 音频前滚，避免削掉句首；可从 600–900ms 连续静音作为结束阈值开始调试。这些均为待调参数，不是已经验证的成绩。长时间不结束的讲话设置显式上限，达到时提示用户分段，不把持续讲话机械切成多次 LLM 回答。
4. 一轮结束后 SenseVoiceSmall INT8 识别该语段，返回最终文字；无需用户点发送，自动作为 user 文本传给当前 TinyGPT，保留原 persona、消息交替和上下文检查。
5. TinyGPT 的 GenerateStream 同时把安全 UTF-8 回答发给浏览器和一个有界短句调度器。不要在同步 emit 内调用完整 TTS。短句调度器在独立任务中调用 Kokoro CPU，按序生成/发送音频；前端用 AudioWorklet 缓冲连续播放。
6. 一轮结束后保持麦克风采集，继续下一轮。静音期间只运行轻量检测，不对每个音频帧重复跑 ASR，更不重复调用 TinyGPT。

这是“输入音频连续流 + VAD 分轮 + 整句识别 + 分句播报”。SenseVoice 在此不提供真正逐字增量转写；持续语音交互并不要求逐字 ASR。若以后要求用户边说边显示稳定字幕，再单独评估 Paraformer streaming 等流式识别器，避免每几十毫秒重复识别全量录音。

### 打断和回声

推荐将用户再次开口时打断播报纳入该交互，而不是关闭采集等机器人讲完。浏览器采集请求开启 echoCancellation / noiseSuppression，实际效果按浏览器和设备测量；布尔配置不能保证已经消除扬声器回声。

- 检测可信的新语音活动后，发送 interrupt、立即清空客户端播放队列、递增 turn_id；取消旧 LLM/TTS/网络任务。前端快速停止外放优先于等待原生运算退出。
- 原生 TTS 可能到单句回调边界才退出；已过期音频不得再发送/播放，新的原生任务仍受单实例并发限制。
- 所有状态、文字和音频帧关联 session_id/turn_id 和单调序号，丢弃旧轮迟到结果；同一连接所有下行由一个写任务串行发送。
- 上下行队列均有界；不能无限保存静音、堆积未播放音频或因慢客户端阻塞音频检测。必须区分音频接收、VAD、原生推理、网络写入和播放任务。
- 中断回答沿用现有历史规则：不把残缺回答当完整 assistant 历史；若以后需要保留已播出的部分，必须增加客户端播放确认，不能把“已生成/已发送”冒充“用户已听完”。
- 外放场景单独测试“只播放不说话是否误触发打断”“同时开口能否检测到人声”“环境噪声是否误触发”；耳机测试成绩不能代表外放成绩。

### Go 接入调整

- 在同一个主服务内新增语音会话调度层，复用现有模型、模板、生成预算、生成槽、超时及 GenerateStream；不通过本机 HTTP 再请求一次聊天，也不另造聊天权重或意图路由。
- 常驻 Go 语音进程负责 VAD/ASR/TTS 和原生库隔离，继续采用独立模块；CPU-only、无 Python 服务的方向不变。
- WebSocket 的麦克风上行、TinyGPT/TTS 任务和下行发送分离；取消、断连、退出语音模式和切换会话均释放对应资源。仅断开旧回答任务不能关闭整个麦克风会话。
- 浏览器 WebSocket 无法随意设置 Authorization 请求头。建议先以同源带现有鉴权的 POST 取得一次性短期会话票据，再建立同源 WebSocket；票据使用后失效，校验 Origin。不得把长期 API key 放在 WebSocket URL。
- 语音模式只维护一套权威消息历史；转写成功/回答完成等事件让网页历史同步，不能浏览器和后端各自追加同一轮导致重复或上下文不一致。
- 文字回答生成完但音频还在播放时，界面继续显示回答中；采集是否开启与当前回答进度分别管理，避免用一个互斥状态隐藏同时聆听和播报。

### 界面行为与新验收范围

语音面板包含动态活动指示、聆听/识别/思考/回答状态、用户与模型转写、麦克风静音、停止当前回答、退出语音模式。关闭后停止所有麦克风 track，按钮状态与真实采集状态一致。没有权限、无设备或音频播放未解锁时显示实际错误。

端到端延迟从“用户实际停止说话”计算，因此需要包含 VAD 结束等待。补充记录 speech_start/end、ASR 开始/结束、LLM 首字/首短句、TTS 首块、浏览器首音和播放欠载。上一阶段的 3 秒端到端指标仍只是假设目标，加入 VAD 后必须重新测量。CPU 同时运行 VAD、TinyGPT 和 Kokoro 时的结果才用于验收。

增加完整自动多轮与可打断测试；CPU-only、正常文字聊天、取消和默认 Go 构建可用仍是要求。持续双向传输不等于已经完成回声控制或实时音频语义模型，听感与交互指标需要分别验收。

补充依据：[SenseVoice + VAD 实时麦克风使用方式](https://k2-fsa.github.io/sherpa/onnx/sense-voice/index.html)、[浏览器 echoCancellation](https://developer.mozilla.org/en-US/docs/Web/API/MediaTrackConstraints/echoCancellation)。本阶段仍未下载模型或测速。
