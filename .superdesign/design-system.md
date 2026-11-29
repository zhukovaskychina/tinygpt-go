# TinyGPT 对话界面设计约束

这是现有纯 Go 教学模型的新前端，没有已存在的前端可复现。用户明确要求早期 ChatGPT 风格：经典深色侧栏、浅色主区域、分行对话、底部固定输入框。品牌使用 TinyGPT，不使用 OpenAI 标识或声称是官方 ChatGPT。

## 产品与功能

面向模型开发者本人，主要任务是调用本地 Gin 的 /v1/chat/completions，观察真实流式回答。主要区域为会话侧栏、模型栏、对话、输入框和可折叠连接设置。支持本地会话历史、停止生成、复制、重试和移动端侧栏。

## 设计 token

- Sidebar：#202123。
- Sidebar hover：#343541。
- Primary text：#343541。
- Muted text：#6B7280。
- Canvas：#FFFFFF。
- Assistant row：#F7F7F8。
- Border：#E5E7EB。
- Accent：#10A37F。
- 字体：Segoe UI / Microsoft YaHei / system-ui，正文 15px，行高 1.8。页面标题不超过 20px。
- 侧栏 260px，正文居中最大宽度 760px，水平内边距 24px，输入框最大宽度 800px。
- 小圆角 6～10px；只给输入框轻微阴影。不使用渐变、营销大标题、装饰性统计卡或背景图片。

## 交互与真实状态

发送时流式追加到当前回答；按钮切换为停止。缺少连接时应明确提示，不能伪造模型回复。设计稿中的消息标注示例。模型列表来自真实 /v1/models，示意的模型名称不能冒充已加载状态。API Key 不写入历史或 localStorage。

移动端侧栏收起；输入框支持多行、Enter 发送和 Shift+Enter 换行，中文输入法组合期间不能触发发送。焦点可见，减弱动画；内容使用安全文本渲染，不能把模型原始 HTML 作为页面内容执行。

## 页面范围

先做单页，用原生 HTML/CSS/JavaScript，最终由 Gin 同源提供静态资源。设计阶段的 HTML 仅是预览稿，实际产品代码待设计确认后创建。接入目标和验收条件见 docs/chat-ui-design.md。
