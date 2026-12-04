# 全能力数据统一合同与真实训练读取校验

- 日期：2026-12-04（Asia/Shanghai）。
- 问题：用户要求作文与后续全部蒸馏语料格式统一，明确不能只处理作文，必须确保训练脚本可用。
- 根因：教师raw格式含作者提示、段落LF；当前Go/Python训练只接受完整交替且单行的user/assistant消息。此前各批capability、来源字段、工具wire适配及答案span不统一；旧cot虽可读但没有显式答案辅助位。JSON可解析并不足以证明训练读取可用。
- 处理：新增`scripts/course_row_contract.py`与`export_course_contract.py`；统一`tinygpt-course-row-v1`，十池分类只放metadata，模型只读messages。换行转空格并记可逆Unicode位置变换；六标签全位置移除；源文件只读、逐文件与逐行SHA留存；工具按既有lossless carrier重建并核对call_id/name/tool_call_id和结构化参数不变。已有答案span重算；已校验来源通过显式配置绑定末尾答案，不在转换器中求解或提高质量评级。
- 范围：固定自介、原五能力6320候选、新MCP/记忆/短proof36218候选、诗词与旧cot库存，以及完整作文6000父/6333QA。旧cot来源从既有盘点登记的D:/workspaces路径解析并核SHA，不臆造当前worktree缺失文件。旧源质量标记保留，未宣称老68533完整步骤正确。
- 作文配对：下载2号机18个完成raw批次；冻结jobs/自然student questions分别核SHA，按job_id join并核job/input SHA，禁止按输出顺序配对。4214父/4547QA基线+1786新父，得到6000父/6333QA，legacy1939标format-only。
- 统一候选：`out/unified-course-contract-20261204-v1/export-v2/`，131468行；essay6333、dialogue1200、user_state1141、reading864、knowledge1092、poetry14064、math22672、reasoning6599、tools8970、cot68533。73593行有可逆格式变换，精确重复0，拒绝0。source config为`sources.completed.v2.json`；split统一unassigned，training_ready=false、deployment=false，未开正式训练门。
- 实际编码：第一版全量131468行通过真实`train_comprehensive_course.encode_dialog`与真实trainer `--plan-only`，进程exit0；原词表4159字符ID保持不变，快照追加至4753，实际最大输入1771（工具），context2048；BOS/EOS、轮次stop、assistant mask、字符往返、metadata未编码和已有answer_spans逐行通过。第一版旧cot aux=0，因此补显式答案位绑定生成v2；v2再次全量通过相同实际编码与trainer预检，exit0，cot全部68533行辅助答案位有效。最终报告`training-reader-check-v2/verification.json`，export manifest SHA `a175d51a8aa7304b072b7b6444bc8a41ccb6f00d2334487a9d081c4ff5cc2f01`。
- CPU训练实证：2号机独立CPU-only快照，CUDA_VISIBLE_DEVICES为空，未动正在运行的9B GPU教师。第一次测试包缺pack_balanced_course依赖，报告errors=1，保留v1日志；补齐依赖后新目录v2跑25项、skipped=0、failures=0、errors=0，含真实小GPT前反向、padding/微批梯度、答案aux、固定池权重、完整更新边界/Adam快照与来源回放；不是20M学生训练或模型能力通过。CPU报告在本地`cpu-training-check/report-v2.json`，时间11:35:14+08。
- 快照SHA：CPU v2 payload `d7a25792fd39ce10b3c4b38450e32dd1d2069ef7695339e1d382d11b2e516d8f`，远端sha256sum通过；adapter SHA `b0dce5e2e121b77a098916975da3a79e5db084eed0f0f90e071088cce24d17fc`；exporter SHA `405e46dfff82ceb2d3a0271c624b0c9ce0b33672e11ef3f7b06a27c6c0af0681`。每源/输出SHA见export-v2/manifest.json。
- 后续批自动处理：6000段自然对话仍在生成，不热改冻结GPU任务。本地PID132024的watch_natural_export.py等待下载完成，随后生成sources.with-natural.json、export-with-natural/，并运行同一真实训练读取验证。状态natural-unification-status.json，日志watch-natural.*.log；失败明确记录，不假报完成。
- 长期约定：新增`docs/course-data-contract.md`并写入AGENTS.md，所有新蒸馏批都必须同合同、保raw、全量真实encoder和trainer预检；不能只验JSON或只处理作文。
- 状态：源级格式导出、v2答案位修正版全量实际训练读取、25 CPU测试均通过；自然对话后续批pending且已安排同样自动导出/全量真实读取。最终全库分区、held-name过滤、正式联合词表、语义预算和训练配方未冻结，未训练/部署学生。未改Go或模型数学，本次不以Go全库测试或六能力通过作声称。
