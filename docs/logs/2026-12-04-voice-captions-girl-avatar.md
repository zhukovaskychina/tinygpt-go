# 语音字幕、播放动画与小女孩形象

- 日期：2026-12-04（Asia/Shanghai）。
- 问题：原语音面板只有呼吸圆球和状态；ASR/回答只能在背后聊天区看到，无法在语音面板滚动阅读。用户要求播放动画、字幕对话和小女孩 LOGO。
- 根因：前端未将现有 transcript/answer_delta 事件显示在语音面板，也没有读取播放 worklet 的实际 PCM 音量；原圆球动画只随状态改变速度。
- 处理：`index.html` 新增原创 SVG 小女孩符号，供侧栏、助手标识与语音面板共用；`voice.js` 将现有句级 ASR 和逐步生成的回答同步到可滚动字幕区，保留向上阅读位置并提供“回到最新”，不增加第二套持久化历史；`audio-worklet.js` 以实际渲染 PCM 计算 RMS，最多 20Hz 通知前端声波，静音后只发送一次零值，打断/停止立即清空；`voice.css` 增加桌面、手机及矮屏布局。
- 状态：代码检查与真实 CPU 模型的合成麦克风浏览器验证通过。未训练，没有声称模型推理能力提高。物理麦克风与外放回声仍未验证。

## 实现边界

字幕中的用户文字是 VAD 分轮后返回的最终识别结果，不是逐字增量 ASR；回答随 answer_delta 更新。字幕用文本节点显示。滚动区有键盘焦点与角色标签，退出/静音/停止按钮保留。声波随实际播放音量起伏，既不是频谱图，也不表示文本生成速度；减少动态效果的系统偏好下禁用 CSS 过渡。

## 代码检查

```powershell
& C:/Users/zx187/go/go1.27.2/bin/go.exe build ./...
& C:/Users/zx187/go/go1.27.2/bin/go.exe vet ./...
& C:/Users/zx187/go/go1.27.2/bin/go.exe test ./...
& 'C:/Program Files/nodejs/node.exe' --test internal/server/web/*.test.mjs
```

以上全部通过，前端 28 项。新增 worklet 测试先因没有 level 消息失败，接入实际 PCM RMS 后通过，检查固定振幅、静音归零、空闲无持续消息和打断清除旧窗口；原播放完成确认与采集积压测试仍通过。

## 浏览器验证

命令：`node out/voice-implementation/browser-voice-ui.mjs`。Edge 无头浏览器把官方中文 WAV 经 48kHz 模拟 getUserMedia、真实采集 worklet、真实 CPU VAD/ASR、当前 TinyGPT、CPU TTS 与播放 worklet 跑三轮，验证字幕内容、实际声波、手动翻阅不跳动、回到最新、自动打断无旧音频、退出回收麦克风；手机竖屏/横屏截图另存。

第一轮证据：`out/voice-ui-verification/2026-12-04T02-48-03.558Z/result.json`。截图检查发现横屏按钮溢出面板，随后增加 max-height:450px 的紧凑布局，并加强浏览器断言，要求控件在面板和视口内。首次启动后立即导航曾遇到连接拒绝，原因是 CPU 模型预热期间尚未监听；确认 `/v1/voice/status` 可用后再跑，未放宽功能断言。

最终预览二进制：`out/voice-implementation/tinygpt-voice-ui-final.exe`，SHA256 `0968CBFCA1C87ED40F89F592D676898803388B2D42BFEFECF5CF4004A3D68C02`；模型和配置摘要见同日 `2026-12-04-girl-voice-selection.md`。中文 WAV SHA256 `B77F1794FE374A0BA1EE1DC458BFAF9349496CBBFC32780C50BA3C5A7AD8E373`。

本地预览：`http://127.0.0.1:18085/`，进程记录 `out/voice-implementation/voice-ui-final.pid`。服务仅加载已有权重，不部署实验模型。最终复查结果见后续补记。

## 最终复查

最终原始结果：`out/voice-ui-verification/2026-12-04T02-50-56.474Z/result.json`，`pass=true`、浏览器错误列表为空，麦克风退出后已停止。首轮 ASR 为“开饭时间早上9点至下午5点。”，回答为“我还不会这个，不能乱猜答案。”，两者均与协议事件逐字一致；这只验证通路和字幕一致性，不代表回答正确或推理能力通过。

首轮检测到 71 次实际播放音量通知，播完归零；向上翻阅前后 scrollTop 均为 0，新一轮字幕没有抢走阅读位置；“回到最新”后重新跟随。自动打断后没有收到旧轮 PCM。390×844 与 844×390 下，面板和操作按钮均位于视口内；截图 `desktop-speaking.png`、`mobile.png`、`mobile-landscape.png` 已人工查看，横屏溢出已修复。最终 `/v1/voice/status` 仍为 enabled=true。Go build/vet/test 与 28 项前端测试均通过。
