# 用户变更：旧1939篇保留原文，仅核统一格式与编码

日期：2026-12-04，实际本地执行时区+08:00。

问题：逐篇旧作文错字校订/润色/重复内容复核增加耗时。用户经侧聊明确：“这些作文可以保留，你不需要检查错别字，你只需要确保作文格式和你蒸馏的类似，减少工作量。”并授权检查后通知主任务。此要求覆盖此前对这1939条设置的逐篇编辑、内容复核保留前提；不取消新蒸馏质量门、最终统一课程机械/编码/曝光门及模型能力验收，不扩大到全8119篇，不提前开训。

根因：先前旧源逐篇内容编辑流程超过用户现在需要的范围。格式通过和全文质量认证应区分；历史语义hold不能再被当作本1939原文保留障碍。

处理：root立即通知legacy停止旧稿错字/润色/内容复审及0009/168跟进，comprehensive停止接旧稿复审。legacy在文件完整写入边界停止：batch002原20已读、15编辑候选/5隔离落盘，候选SHA `ba1343ad173c17ca2d7d8d313d1411b029ce5a25aa12f6bccfeaf22ea7b6674a`、原审SHA `1b6239657f00844a2877bede90a562e0c9d58b5d53c45427ef523e97a1558622`。未继续该批独审/下一批，不拿它作1939选入条件；所有历史冻结件不改。

## 当前实际新版本

`data/balanced-writing-v1/legacy1939-format-only-retained-v1/essays.actual1939.original-messages.jsonl` SHA256 **`1df5b8b0d5df40112b287ffe9723ae55a0a0e1a385b21f50265244aad27da6e2`**。

逐行提取冻结`plan/legacy.sources.jsonl`的`original_row.messages`，原问题、原正文逐字保留；不是把局部编辑稿改叫原文。保留原父ID/来源行/正文SHA/年级/研究归属及历史审稿索引，metadata不作为模型输入。选入政策标`user-authorized-format-only-originals-v1`，`full_content_quality_certified=false`，历史内容复核不再是保留前提。

来源ledger SHA `1e89ef8be0d310ba7f8204b1b9453915f1282645c82147dab95470595d3538a4`；历史1939索引 SHA `f4f7c95ec4ae56bd8349f9521cc5ddb064436d4b5bb0f6e5969fb969cef9da8c`。写入前后来源不变，规范行身份和original_body/SHA逐条核。

## 全量格式及真实编码检查

- 1939/1939都是自然user→assistant两条非空字符串，正文是字符串而非JSON包装。原消息改动0。
- 原消息六任务标记、CR/LF、替换字符、空内容均0；640保留实体池命中0。
- 精确重复整行问答0、精确重复正文0、同问题多目标冲突0。此为机械检查，不冒近似情节独立性人工认证。
- 共1,123,363实际消息内容字符、1,086,391 assistant正文字；年级G1/2/3/4/5=617/486/430/216/189，未知G0=1，无G6，G4–6合405，不升级年级凑数。
- 实际执行学生训练器`persona_prefix/reject_task_markers/encode_dialog`的原定义（从源码AST提取，未替写算法，也未导入或启动Torch模型），使用当前冻结base字符词表与persona。**1939均无需追加字符**，有效字符4159、特殊BOS/EOS另2；全部ID→文本往返、assistant换行监督与EOS通过，编码长度140–945，超过2048为0。这比侧聊的长度预估进一步实际运行了编码函数，但仍不是未来最终冻结扩词表/迁移模型的全课程验收。
- 词表参考SHA `07bf6fe8ca7f61f8e84f5ba7531eda053a879194fc7ee6cfa2dce1fe8bea31ab`；persona SHA `14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51`；训练器源码SHA `0c897a4ceb4995388ce8919dbc62a1b20851b16dbb7236124098dc96b7a26877`。
- 对照v10后98和v11首97共195条蒸馏实际成品，均同样自然两消息/非空/无标签无CRLF，文件SHA分别`07f1e9efb098747c4e6457b8eb8bd9258a60a2010a1da0c9be8978360ffc7003`、`1a931212af8f4600bfd9eb1a52d05fd514719da12d2611fd3b5683af5b0d2da4`。

复现helper：`python out/balanced-course-training-20261203/retain_legacy1939_format_only.py`。已实际完整执行成功；新目录拒绝覆盖，不为复现改旧输入。manifest包含所有计数/源SHA。只是数据/任务helper及计划文档变化，没有训练/推理生产代码变化，不重复与本变更无关的Go检查。

状态：本1939格式保留已解决，不再等待全篇内容审或改稿。后续按统一课程做机械来源/重复分组、最终编码、比例与有限曝光核算；原文可以进入新课程选择，不自动宣称1939优质范文。legacy已转CPU机械当前写作账本，不再改旧文。6000/3000及其余能力覆盖等未全完成，未20M迁移/开训/部署；全部暂`training_ready=false`、`deployment=false`。学生行数/batch/steps/epoch/init/fast-kernel不适用，因无学生训练。原文不上外部教师；最终学生数据上传须在课程冻结及既定开训阶段。
