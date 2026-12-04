# 新蒸馏语料统一合同 v1

适用于作文、普通聊天、用户记忆、阅读、知识、古诗、数学、推理、工具与思维链。已冻结历史源只读；训练用统一派生视图，不覆盖 raw。正式训练配方、质量准入及数据分区是后续独立步骤。

## 唯一导出入口

```powershell
python scripts/export_course_contract.py --sources <显式来源清单.json> --out <不存在的新目录>
```

清单为`{sources:[{path,sha256,pool?,replay_class?,origin_field?,terminal_answer_marker?,terminal_answer_pools?}]}`。来源已经有capability时可省pool。分类是离线metadata，不能添加到用户问话里。跨文件精确重复记录到duplicates；不合法行写rejected，不能默默称全量通过。

## 行格式与监督

每行schema固定为`tinygpt-course-row-v1`，含id、capability、subject、category、format、messages、source_document_id、fact_id、source_origin_class、split、quality_status、metadata、provenance、training_ready、deployment。

- capability只取`essay/dialogue/user_state/reading/knowledge/poetry/math/reasoning/tools/cot`；format取direct/trace/proof/dialogue/tool。
- messages只含role/content；user与assistant交替、完整结束。persona由统一训练器加入，作者/教师提示和oracle元数据不能进messages。
- 六种历史任务标签在模型可见的任何位置均清除，原文与变换账本保留。内部问/答、换行停止位与EOS由encoder添加，不在内容里手工塞特殊标记。
- 当前Go/Python训练合同不支持消息内部真实CR/LF。原文段落保留；派生训练文本只将换行替换为空格，记Unicode位置变换并可逆恢复，不用新标签替代段落。
- 保留既有answer_spans，并在文本变换后重算位置；对于已经校验的数学/推理/短步骤源，可由显式来源描述绑定末尾“答案：”文本为答案辅助监督。不解题、不因格式转换提升内容质量。
- 工具必须保留独立wire_messages和call_id/name/tool_call_id。schema/user及tool结果使用既有lossless-go-carriers-v1载体，metadata.adapter_map可还原每个wire角色。structured参数和返回值不能因格式处理而改变，工具数据不算普通聊天。
- 源父、事实或退化的可见输入签名明确标注；输入签名不是独立事实证明。old/new/unknown来源分开输出，不能用样本比例冒充回放损失份额。
- 默认split=unassigned，training_ready=false、deployment=false；全局分区和最终准入没有完成前不能直接把它标成正式train。保留原source_split供分组冻结使用。

## 真实训练可用性检查

至少对全部已完成导出行调用当前`train_comprehensive_course.encode_dialog`：验证字符往返、无标签、角色、context、assistant监督、答案位、每轮停止与最终EOS；再运行真实trainer `--plan-only`验证Corpus读取、文件SHA和十池预算。验证专用小尺寸零权重初始化不是正式20M检查点，不执行正式训练或放开gates。新增字符只追加原词表ID，快照词表不是最终全课程词表。

已完成批次：`out/unified-course-contract-20261204-v1/sources.completed.v2.json`与`export-v2/`；原始作文完整基线+补量已绑定6000来源/6333QA。自然6000批完成下载后，watch_natural_export.py自动生成`sources.with-natural.json`、`export-with-natural/`和`training-reader-with-natural/`。

格式/编码通过不证明内容全部正确、模型学会能力或满足40M独立内容门；未知质量保持原标记。正式packer需要分区后派生的train视图，不得为绕过门直接改本合同split或gates。

2026-12-04库存补选后，新增预算满足的候选视图为`out/course-budget-fill-20261204-v1/export-expanded/`，源清单`sources.expanded.json`，523699行/46078705有效内容字符；同目录budget-report.json与training-reader-check/verification.json记录目标架构预算及全量实际训练读取。原视图保持冻结；本视图也未替代全局分区和正式训练准入。
