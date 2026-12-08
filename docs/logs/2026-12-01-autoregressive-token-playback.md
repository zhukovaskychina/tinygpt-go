# 2026-12-01 每个输出 token 的完整网络回放

- 日期：2026-12-01（Asia/Shanghai）。
- 问题：用户要求不只展示第一个输出token，而是带出所有输出token，并逐个可视化生成过程。
- 根因：原debug只采集原始前缀的下一token，未提供自回归步索引和多token播放生命周期。
- 处理：`server_debug.go` 的trace接受step 0–127。使用与聊天相同的DecodeRun完整生成（贪心、预算128或上下文余量、UTF-8和停止规则），返回generation（包括停止token）、正文、finish_reason与output_index。选择第N个输出后，前缀包含之前N−1个输出，再用同一Decoder采集真实张量；字节中间前缀不可解码时明确提示查看token ID。前端增加完整正文、可点选输出token条及连续播放开关；每步网络动画完成后进入下一输出。最终选择帧同样停留duration/speed，所有等待均可暂停/取消。缩放和token窗口状态跨输出步保留。
- 证据命令：`C:/Users/zx187/go/go1.27.2/bin/go.exe build ./...`、`go vet ./...`、`go test ./...` 全部通过；`node --test internal/server/web/app.test.mjs internal/server/web/forward-animation.test.mjs internal/server/web/neural-network.test.mjs` 15/15通过。新Go测试覆盖128token截断、step2实际前缀、EOS、越界；Node测试覆盖自然交接、末帧停留、暂停取消交接和旧回调隔离。独立复核通过。
- 原始输出：`out/neural-token-replay-20261201-155959/`：`input-{0,2,9}.json`、`trace-{0,2,9}.json`、`chat.json`、`model.json`、`hashes.json`。
- 真实结果：输入“你是谁？”，完整输出“我叫乌拉尔的野兔。”，与正常Chat Completions预算128逐字一致。10个输出token含最终换行；step0前缀48token/输出“我”，step2前缀50token/输出“乌”，step9前缀57token/换行停止。浏览器确认点击第3项“乌”、自动进入第4项“拉”、单独查看第10项停止，退出后playing=false，无error。最终末帧停留修复由调度器测试验证。
- SHA256：模型 `c791edd44615752e347633f0385e7e7ea6ab642a18adc4639eee064c6458f63a`；persona `14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51`；最终二进制 `3e6221bc77c2ed2787384fe5f52feafa23897acb6da172835f07a54d7bc3bd9b`；step0输入 `b13715e4f37fd176c3f6f615585cf580245483ba764acd55448d0175818b9da2`。
- 启动：`out/tinygpt-visual-debug.exe serve -addr 127.0.0.1:8080` 与 `...:8081`；启动时间分别 `2026-12-01T15:59:13.364+08:00` / `2026-12-01T15:59:13.349+08:00`。8081保留，因为用户当前正在使用该地址。
- 状态：已解决。无训练、未修改任何已发布检查点；代码测试通过，未开展模型能力评测，不宣称推理能力通过。
