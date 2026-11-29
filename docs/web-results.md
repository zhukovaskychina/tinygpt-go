# Web 与本地模型验收记录

日期：2026-11-27。检查点 `out/rabbit-ascii-4k.json`，Go1.27.2，Gin1.12.0，OpenAI Python SDK3.60.0，Windows Microsoft Edge。服务监听 `127.0.0.1:8080`，未接云端模型。

## 实测结果

|检查|结果|
|---|---|
|真实普通/流式回答|均为“我叫乌拉尔的野兔。”|
|usage|输入48、生成10、总58，两种模式一致；终止换行计入生成token|
|真实增量取消|完整生成采样10；在首字“我”的回调中取消，只采样1并返回context.Canceled|
|真实TCP时序|控制步进的生成器先交付首内容，再允许继续；取消释放槽、忙429、慢客户端写期限均通过|
|普通响应写入|审查发现未读JSON会占住槽位；补齐共享写期限，真实TCP回归约150ms释放，连续10轮通过|
|跨回合停止词|最终审查发现stop="。\n"前缀泄露；已修复并复验普通/SSE均返回无句号正文，仍采样10token|
|SDK|模型列表、普通/流式、usage、stop隐藏、length、404/400和自定义流中错误APIError通过|
|Edge真实页面|发送、两轮历史、复制、刷新恢复、重试分支、删除自建测试会话通过|
|停止/切换|3500字符问题预填充阶段取消；日志3544输入、0生成、client_disconnected；下一请求正常完成|
|手机布局|390×844，侧栏抽屉可开关；另检查1440×900桌面布局并恢复视口|
|连接/凭据|错误端口显示真实连接失败；恢复/v1可连；刷新Key字段为空，localStorage不含测试key|
|输入|Shift+Enter保留换行；合成composition事件中Enter未发送，草稿保留|
|产物|六个旧模型和扩展检查点哈希均保持不变|

SDK首内容约22.2ms，流结束约25.8ms（单次本机测量，不是性能基准）。真正未提前完成的证据来自模型回调取消计数和TCP受控步进测试，不能仅根据客户端两个时间戳推断内部计算时序。

实际多轮失败也保留：在自我介绍后问“你的爸爸是谁？”，输出 **“我爸叫zhukovaskovasky。”**，姓名出现重复。页面与API没有纠正或替换这个模型回答。服务成功不代表角色多轮泛化已解决。

## 原始证据与局限

- `out/openai-sdk-smoke.json`：SDK实际请求和统计。脚本 `scripts/smoke-openai.py`。
- `out/openai-sdk-final-smoke.json`：补齐普通响应写期限并重启服务后的SDK复验，仍通过；首内容约13.2ms、结束15.7ms。
- `out/openai-sdk-stopfix-smoke.json`：最终停止边界修复、校验替换后运行的SDK记录；普通/流式跨换行stop与其余子集全部通过。
- `out/openai-sdk-release-smoke.json`：加入精确训练状态恢复后的完整源码重新构建、替换本地服务，再次通过真实SDK；角色检查点未变。该次首内容约39.8ms、结束44.6ms，训练进程同时运行，不作为性能对比。原浏览器桌面/手机验收仍对应同一套未改动的页面；本次重新连接浏览器的调试通道未附着，未冒充再次完成浏览器全流程。
- `out/web-browser-smoke.json`：Edge步骤结果；`out/web-server.stderr.log`：请求ID、时间、token和取消日志，不记录原始对话。
- `.superpowers/sdd/chat/task-3-report.md`：全量Go测试、vet、依赖校验以及重复并发/取消检查。
- `out/final-preserved-model-hashes.json`：六个原模型保留记录。
- 原生Windows中文输入法完整输入会话尚未手动验证；已验证实际页面的合成composition保护与多行键盘交互。
- 本机缺少gcc，CGO关闭，未能运行Go竞态检测器；不能以普通并发测试替代-race声明。
- 该进程一次配置一个聊天模型alias；页面模型列表与选择逻辑支持服务器实际给出的列表，不虚构未加载模型。

## 截图

![真实本地模型桌面聊天](D:/workspaces/GolandProjects/tinygpt-go/out/web-desktop-1440.jpg)

![手机布局](D:/workspaces/GolandProjects/tinygpt-go/out/web-mobile.jpg)

本项目目录不是Git仓库，因此使用项目本地实施记录和逐文件审查包保存工作证据，没有自动初始化仓库或创建提交。

整体审查与唯一最终修复的复审均通过：`.superpowers/sdd/chat/final-review.md`、`final-fix-report.md`、`final-fix-review.md`。实施记录保留在项目内供复核。
