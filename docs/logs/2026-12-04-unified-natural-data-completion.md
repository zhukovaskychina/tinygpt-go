# 自然对话统一合同及训练读取完成

日期：2026-12-04。

问题：后续蒸馏必须同一无标签数据合同并可由训练器读取。处理：自然对话完成下载后按共享导出器重导全源，再用真实encoder及trainer --plan-only全量验证。原始文件未覆盖，未执行学生训练。

证据：

```json
{
  "status": "complete",
  "started_at": "2026-12-04T11:36:37+08:00",
  "finished_at": "2026-12-04T14:25:21+08:00",
  "exported_rows": 137340,
  "counts": {
    "essay.old": 1939,
    "essay.new": 4394,
    "reading.new": 864,
    "user_state.new": 1141,
    "knowledge.new": 1092,
    "tools.new": 8970,
    "math.new": 22672,
    "reasoning.new": 6599,
    "dialogue.new": 7072,
    "poetry.new": 14064,
    "cot.old": 68533
  },
  "manifest": "D:\\codex\\worktrees\\units-contract-20m\\tinygpt-go\\out\\unified-course-contract-20261204-v1\\export-with-natural\\manifest.json",
  "actual_training_encoder_checked": true,
  "actual_trainer_plan_only_exit_code": 0,
  "max_actual_inputs": {
    "essay": 978,
    "dialogue": 1540,
    "user_state": 396,
    "reading": 740,
    "knowledge": 213,
    "poetry": 1049,
    "math": 290,
    "reasoning": 300,
    "tools": 1771,
    "cot": 192
  },
  "formal_training_gate_opened": false,
  "student_training_started": false
}
```

状态：数据格式与读取检查完成；最终内容质量、源父分区、正式联合词表及训练准入不由此通过。
