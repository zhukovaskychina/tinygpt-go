# Task 1 · TinyGPT 聊天前端

状态：前端实现完成，协议单测通过。真实 Gin 与检查点的桌面和移动端联调交由主任务完成。

## 交付

- `web/index.html` 提供设计确认版的 260px 深色侧栏、模型栏、分行聊天区和底部输入框，以及窄屏抽屉、连接设置和删除确认。
- `web/styles.css` 使用已确认的颜色、760px 正文和 800px 输入区规格。页面资源全部本地加载。
- `web/app.js` 调用真实模型列表和流式完成接口，提供发送、多轮、停止、复制、重试及历史管理。每个已有会话固定模型，改用其他模型时新建会话。重试旧轮次创建分支，保留原对话和原回答。当前轮重试保留此前生成记录；下一轮提示只使用该轮最新的非空完成回答。正常终止但未生成文本的轮次仍在界面显示，不构造后端会拒绝的空 assistant 消息。
- `web/app.test.mjs` 验证流真的在结束前交付正文、逐字节拆包和跨包 UTF-8、多行 SSE、LF/CRLF/CR、注释、usage 空 choices、异常和提前断流、重试上下文以及请求字段。

## 验证

- `node --check web/app.js` 退出 0。
- `node --test web/app.test.mjs` 8/8 通过，退出 0。添加实现前相同测试因目标模块尚不存在而失败。
- 测试使用真实 ReadableStream 和 Response，未运行真实模型请求。独立浏览器验收留给主任务在 Gin 路由可用后执行。

## 对接约定

- Gin 提供 `/`、`/styles.css` 和 `/app.js`。默认调用同源 `GET /v1/models` 与 `POST /v1/chat/completions`。请求发送 `stream=true`、`temperature=0`、`max_completion_tokens=128` 和 `stream_options.include_usage=true`。
- 前端接受 `text/event-stream`，支持 `stop` / `length` 结束原因。需要收到结束原因与完整 `[DONE]` 帧才完成；usage 可缺省。服务错误和中途断流显示在助手消息下。
- 自定义跨源 API 地址需要目标服务允许页面来源。API 地址和可选 Key 只在当前页面内存保留；localStorage 保存聊天、选择和状态。
- 尚待浏览器联调验证停止是否使 Go 侧释放生成槽、真实 K/V 与多轮请求、输入法、长对话滚动、剪贴板、抽屉及刷新恢复。
