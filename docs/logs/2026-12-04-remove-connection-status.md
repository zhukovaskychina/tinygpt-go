# 移除页面连接状态信息

- 日期：2026-12-04（Asia/Shanghai）。
- 问题：用户通过浏览器标注要求移除顶部“已连接/重新连接本地服务”按钮和侧栏“已连接模型/可用模型”信息块。
- 根因：两处是 index.html 中独立的连接状态展示，app.js 的连接渲染及重连监听直接引用其 DOM；只删除 HTML 会导致初始化错误。
- 处理：删除两个 HTML 区块、对应 DOM 更新和按钮监听，以及专用 CSS；保留原模型请求、模型选择和可用性判断。离线提示改为“请确认本地服务已启动，然后刷新页面重试”，同步更新 docs/web-serving.md，避免指向已删除的按钮。没有修改权重或语音运行配置。
- 证据：主程序重新构建成功；`go test ./internal/server` 通过；`node --test internal/server/web/*.test.mjs` 28 项通过。浏览器脚本 `out/voice-implementation/check-clean-header.mjs` 验证四个旧 DOM 均不存在、模型加载成功、语音按钮可用、Debug 入口存在、文字聊天收到回复；模拟模型接口 503 后提示刷新重试，无浏览器脚本错误。
- 原始输出：`out/clean-header-verification/2026-12-04T05-14-27.594Z/result.json`，桌面/手机截图同目录。桌面截图已查看，两处标注信息已消失。
- 本地预览：`http://127.0.0.1:18085/`，新进程记录 `out/voice-implementation/clean-header.pid`。语音状态接口仍返回 enabled=true。
- 状态：已解决。代码与界面行为验证通过；本次未训练，不涉及推理能力验收。
