# 小女孩风格音色选择与配置切换

- 日期：2026-12-04（Asia/Shanghai）。
- 问题：用户认可原 CPU 合成速度，希望改为小女孩风格，并在两段试听中选择 B。
- 根因：旧配置使用 Kokoro v1.1 speaker 46；原生模型已有其他女性音色，需试听选择和持久化配置，无需训练或更换推理引擎。
- 处理：默认示例与当前受管理配置设为 speaker 23（B，`zf_038`）；保留 CPU、FP32、8 线程与 speed=1。准备脚本增加 `-Speaker`，默认 -1 保留已有配置；显式更新仅变更 speaker，并沿用归属/哈希检查和原子替换，旧/新配置摘要用于处理中断后的恢复。
- 状态：已解决。已重启本地预览，真实 CPU 语音浏览器回路通过。没有训练，也没有修改已发布的 TinyGPT 权重。“小女孩风格”是用户试听选择，官方没有提供说话人年龄标注。

## 试听与证据

试听输入：`你好呀，我是小兔，很高兴认识你。`。从同一 CPU Kokoro 模型生成女性候选，声学 F0 仅用于筛选，不代表年龄或自然度。用户明确选择 B。

- 原始试听目录：`out/voice-girl-audition-20261204-1040/`；`manifest.json` 保留每段时长、耗时与 SHA256。
- A：`speaker-041.wav`，4.173875 秒，SHA256 `e119a73018cf68a92e4330472e16586cc2283e2728fd5cdc4e4a83b5761d5d79`。
- B：`speaker-023.wav`，4.168875 秒，本次合成 1.482 秒，SHA256 `a36fe964bf02b2a1af95d16a075ea04edd95c8f6e56660f9a36a7cc75aeee5ea`。单句试听耗时不能当作端到端延迟或 p95。
- 旧配置副本：`previous-worker-config.json`，SHA256 `28BF2F51C229DF7229DB5A5F397975CD989CF3D1BB44040AA66090705EE3E27E`。
- 新配置：`out/voice-runtime/worker-config.json`，SHA256 `7AFBF2713DA452955F3734ECBA8C5FF56A9918D9A502918EC8E0D2D717C48C35`。
- TinyGPT 仍为 `out/rabbit-ascii-4k.json`，SHA256 `C791EDD44615752E347633F0385E7E7EA6AB642A18ADC4639EEE064C6458F63A`。

复现：

```powershell
./scripts/prepare-voice.ps1 -Go C:/Users/zx187/go/go1.27.2/bin/go.exe -TtsPrecision fp32 -Speaker 23
```

重新运行成功，比较更新前后 JSON（speaker 外的所有字段）一致，输出见试听目录 `switch-config-confirmed.log`。无参保留逻辑见准备脚本发布条件。`-Speaker -2`、103 均被参数校验拒绝；未受管理的配置被下载前拒绝且原内容不变，原始结果：`out/voice-speaker-guards-20261204-104836/guards.json`。

## 试听辅助程序问题

独立辅助程序最初用 `go run` 从临时目录启动，误加载 Windows System32 的旧 ONNX Runtime，出现 API 28 不支持；改为把辅助 EXE 构建在当前 runtime/bin，使用同目录固定版本 DLL 后成功。旧的空输出目录保留，没有覆盖；当前产品进程未受影响。原始失败/成功日志为 `out/voice-implementation/girl-audition.log` 与 `girl-audition-success.log`。

首次配置切换时外层 Tee-Object 使用相对路径，遇到准备脚本 Push-Location 后写日志失败；配置切换本身成功。随后使用绝对日志路径重复执行并核对配置摘要，没有将日志错误当作配置失败或绕开输出归属检查。

官方音色顺序依据：<https://k2-fsa.github.io/sherpa/onnx/tts/all/Chinese-English/kokoro-multi-lang-v1_1.html> 与 <https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh/raw/main/README.md>。
