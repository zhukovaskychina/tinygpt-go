# 自我介绍、MCP 与短步骤覆盖准备

- 日期：2026-12-04（Asia/Shanghai）。
- 问题：用户要求“你会做什么/具备哪些能力”的稳定自我介绍，考虑长期记忆，准备MCP读取工具与思维链语料，并询问整体耗时。
- 根因：原自然聊天/记忆课程不是固定自我知识合同；工具库存缺专门注册表说明及跨会话模拟例；旧68533 proof来源未有完整步骤独立认证，不能据行数称备齐。原规则源存在可复用的真实trace/proof，而diamond与比较/余数仅direct，需补步骤。
- 处理：所有新文件在`out/selfintro-mcp-cot-coverage-20261204-v1/`，不改生产代码、已发布权重或主任务冻结源。1200固定profile；MCP6018+注册说明1200+跨会话800=8018；短步骤27000，其中24000选择/派生既有事实、3000新单位/几何/时分/购物。不是36218个新独立事实，非全部教师蒸馏。
- 身份合同：承接既有人设乌拉尔的野兔/小兔；角色背景作为虚构设定。能力范围不保证准确率；跨会话资料要有外部记忆及真实成功返回，不能空口永久记住。固定profile、聊天历史记忆、外部存储三者分清。
- MCP语料依据[官方工具规范](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)，name/description/inputSchema、content/isError、可选默认参数、接入端tools/list分页模拟、工具更名、失败/缺参/纠正/无工具及1–3步；工具结果由本地纯函数真实重算。没有真实MCP SDK/server联调；不声称覆盖任意插件或复杂schema。跨会话400episode的第二会话只读落盘模拟store，不把前一聊天悄悄塞进上下文。
- 新问题及处理：第一版工具构建被精确重复挡住，382个clarify-only重复直接去除，未凑数；初版trace选择发现diamond无proof，随后独立图构建器的query提取误把事实头“判断：”当查询，由既有文本oracle抓住；修正为只解析事实句后的查询。失败构建`prepared/`、`prepared-v2/`、`mcp/`保留且明确不引用；成功只有`coverage-manifest.json`列出的七个文件。
- 验证：`python -B out/selfintro-mcp-cot-coverage-20261204-v1/source/check_coverage.py`，6项通过，覆盖伪工具结果、缺/多参数、旧工具名、旧路径、假记忆成功、错分数比较、错余数、错单位/步骤；工具builder80个wrong-final mutation检测。`source/audit.py`实际重读36218行，所有标签0、角色通过、七源间精确消息重复0、完整proof/算式/工具逐行复验通过；最大保守长度1832。保守长度不是最终联合词表encoder证据。
- 冻结证据：全部文件/源码SHA在`coverage-manifest.json`，完成回读时间2026-12-04T11:15:20+08:00。selfintro SHA6646101e5e8e6cc4cf63c634b77a74f1a06e05d841d855da139d5a9d153ec9ef；核心MCP SHA96853e5576f537abf548b138f2ff8e9c4d0c0fb298f260b9f7d4c7b1286e22be；既有trace选择SHA4657320d7d702f6021b3a2b9f0274270fe7df138f602f9a1d373cde0e1e07b62。其余逐文件清单为准。
- 并行进度：2号机自然对话继续运行；11:10:23本地收集器读到571候选，11:12:25读到634候选。原任务未改源码/输入、未重启。因6000扩量会超过旧4小时收集窗口，仅将本地任务专属收集器从PID71836换成PID125612、等待延为8小时；新日志`collector-v2.stdout.log`，原日志保留。
- 状态：本次三块候选准备及源级机械复验完成；6000自然对话仍生成中。全局旧源去重/源父与held-name分区/最终词表实际编码/正式曝光未完成；没有学生训练或部署。Python检查通过不等于模型能力通过；Go训练推理代码未改，本次未跑Go全库检查。
- 后续范围：按`HANDOFF.md`显式源清单综合打包，math/reasoning保持原池，不把全部步骤数据塞入cot4%；最终用单一约20M权重六能力矩阵验收。
