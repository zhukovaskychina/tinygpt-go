# 2026-12-01 ChatGPT 风格本地聊天界面

- 日期：2026-12-01（Asia/Shanghai）。
- 问题：原界面使用整行灰色回答区、方形输入框和连接设置弹窗，用户要求改成 ChatGPT 风格，并移除连接设置界面。
- 根因：原有 HTML/CSS 采用旧版聊天布局；连接设置入口与弹窗由 app.js 直接绑定。
- 处理：更新 `internal/server/web/{index.html,styles.css,app.js}`，使用浅色侧栏、右侧用户气泡、白底回答、圆角输入框、圆形发送按钮；新会话提供欢迎语。移除连接设置，固定同源 `/v1`，顶部状态按钮支持重新连接。更新 `docs/web-serving.md`。
- 证据：`node --test internal/server/web/app.test.mjs` 8/8；Go build、vet、test 全部通过；真实浏览器 619×747 截图确认圆角输入区（28px）、用户气泡（rgb(244,244,244)）及连续真实回答；设置弹窗 DOM 数量为 0，浏览器无 error 日志。服务通过 `out/tinygpt-ui-preview.exe serve -addr 127.0.0.1:8080` 重启，启动日志时间 2026-12-01T15:07:04.719+08:00。
- 模型：仍为 `out/rabbit-ascii-4k.json`，SHA256 `c791edd44615752e347633f0385e7e7ea6ab642a18adc4639eee064c6458f63a`；无训练、无模型改动。
- 状态：已解决。后续 Debug 模式为独立功能，另行记录。代码测试通过不代表模型推理能力通过。
