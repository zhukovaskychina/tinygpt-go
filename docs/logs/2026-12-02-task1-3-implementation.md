# Task 1–3：评测器、复名数校验、测试入口实现

- 日期：2026-12-02（Asia/Shanghai）。
- 问题：按实施计划先修“尺子”：六能力评测器（多轮工具/作文预算）、复名数双分量量纲校验、可执行的定向测试入口。
- 处理：
  - 新增 `scripts/eval_six_abilities.py`：作文 100/1024 配置、按模型 context 计算生成预算、聊天/工具多轮 rolling 评测、作文/聊天固定 rubric、工具调用 JSON 与最终答案分项。
  - 新增 `scripts/test_eval_six_abilities.py`：6 项测试。
  - 修改 `scripts/build_units_prototype.py` 的 mixed 分支：`whole/part/target` 必须同量纲，两个分量都经 `convert` 精确转换；`1米10克→厘米` 被拒绝。
  - 新增 `scripts/test_units_verifier.py`：4 项测试，包括错误第二分量、跨量纲、不整除、已知常量。
  - 新增 `scripts/test_test_harness.py`：2 项 import-safe 检查。
- 证据：
  - `python scripts/test_eval_six_abilities.py -v`：6/6 通过。
  - `python scripts/test_units_verifier.py -v`：4/4 通过。
  - `python scripts/test_test_harness.py -v`：2/2 通过。
  - `python scripts/test_train_binding_course.py BatchContract -v`：1/1 通过。
  - 现有单位 v3 的 train/dev/paraphrase/number-transfer 全部分片在新 mixed 校验下通过（64/10/34/384）。
- 状态：Task 1–3 的代码与定向测试完成；**未对任何 checkpoint 运行新评测器**，未训练，未部署。Task 4 基线审计待 GPU/执行环境。
