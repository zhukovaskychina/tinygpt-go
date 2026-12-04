# 2026-12-03 自然问题输入合同与评测标签策略

日期：2026-12-03。

问题：用户明确要求直接自然语言提问；旧六能力评测默认保留能力任务前缀，不能用其成绩证明自然问答已经实现。此阶段只准备课程与验收，不训练、不部署。

根因：训练/评测输入合同混用了自然问题与开头的能力标签。去除标签只改变输入文本，不会使既有权重自动学会新合同。未发现Go服务或网页暗中补能力标签的问题。

处理：新增 `scripts/prompt_contract.py` 与对应测试，提供 `strip_task_labels`、`has_task_label`、`normalize_messages`、`validate_task_tag_free`。仅处理六个已知开头任务标签，允许重复及周围空白；内部提及、未知【重点】等内容保留。所有user轮都处理，assistant正文不改；返回新的消息列表及消息字典，不改源对象。

修改 `scripts/eval_units_contract.py` 与对应测试：`--task-labels strip|keep` 默认strip，keep为显式历史复现；六能力滚动对话每个user轮、单位自由生成与条件答案CE使用相同策略。日志原文及汇总记录策略，输入冻结包含normalizer源码SHA256。采样、模型前向、解码和金标评分未另加题型路由。

历史保留：编辑前独占创建 `out/elementary-comprehensive-20261203/reference/eval_units_contract.before-notags.py`，SHA256 `e5d08112594b6a8931dcbd37b6e1fa58b144e9d1560786bee60b84e511234ead`。未覆盖旧GPU评测、冻结数据或既有来源快照。

证据：新增测试先因模块/CLI/标签策略不存在失败；实现后 `python -m unittest discover -s scripts -p test_prompt_contract.py -v` 4/4通过，`python -m unittest discover -s scripts -p test_eval_units_contract.py -v` 11/11通过；覆盖固定标签/重复/内部提及、全部轮次、源对象不变、默认strip/显式keep、实际六能力提示拼接、单位生成与CE一致。`python -m py_compile scripts/prompt_contract.py scripts/eval_units_contract.py scripts/test_prompt_contract.py scripts/test_eval_units_contract.py` 通过。测试不加载模型或改变权重。

只读来源核对：`internal/data/dialog.go` 的EncodeDialog/ChatPrompt直接拼接persona、问答角色和原始content；`internal/data/build_chat_prefix.go` 同样直接写入content；`internal/server/server_http.go` 将request.messages交给BuildChatPrefix；`internal/server/web/app.js` 的buildMessages直接传turn.question。在这些Go/JS/HTML来源中未发现六个任务标签的自动注入。网页目前固定请求max_completion_tokens128，未来长诗输出预算需要单独处理，此次未改生产路径。

状态：输入/评测合同实现及轻量测试通过。没有GPU调用、训练、模型能力验收或部署；不能宣称旧模型已掌握自然输入或整本诗歌。课程选入与后续训练由本轮主任务继续准备。
