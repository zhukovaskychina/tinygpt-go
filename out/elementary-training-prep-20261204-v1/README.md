# 20M实验训练启动包

准备已完成；正式训练尚未开始。开训前先通知用户。

- 定稿清单：`package/manifest.training-v2.json`。
- 冻结输入：`frozen-inputs-v2.json`（100个文件SHA）。
- 参数：`training-config-v2.json`，512更新、派生macro batch1071、microbatch8、lr0.0001、answer aux0.5。
- 模型：20,712,192参数，2048上下文；初始化、数据和配置均已保存在本地及GPU2。
- 数据：545,008训练行，45,778,101有效语义字符；每条1–2次；旧来源目标系数40%，原始旧行约19.08%。
- 基线定稿：`baseline-final-v2/report.json`、`baseline-final-v2/case-ledger.jsonl`。数学0、推理36、聊天45、作文0、工具0、过程7，各100题。能力验收未通过。
- 最终预检：`reports/final-preflight-v2.json`、`reports/local-frozen-preflight.log`，均通过。
- 本包早期v1冻结、第一次基线ledger和失败的教师审阅保留作历史证据；运行时只用v2。教师缺证据未被记作学生0分。

GPU2目录：`/root/autodl-tmp/elementary-training-prep-20261204-v1`。

仅预检，不训练：

```sh
/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python -u /root/autodl-tmp/elementary-training-prep-20261204-v1/scripts/run_frozen_experiment.py
```

开训前通知用户后，才执行已准备的启动入口：

```sh
sh /root/autodl-tmp/elementary-training-prep-20261204-v1/launch-training.sh
```

日志固定为 `reports/student-training-v1.log`；输出为新目录 `student-training-v1/`，不覆盖旧权重，不部署。精确Adam/RNG恢复尚不支持。终止训练须使用受控停止并检查meta完成/停止时间。

训后必须使用同一组病例、相同无任务标签格式及停止口径，复核六能力、工具实际执行闭环、条件答案CE和三态整组。`scripts/evaluate_candidate.py` 提供原始评测入口；新输出的语义评分仍须按同一rubric完成，不得复用基线注解。任一能力下降超过5点为回归。单权重、绝对能力验收和人工确认交付均须另外完成，`deployment=false`。

详细证据见仓库 `docs/logs/2026-12-04-elementary-training-preparation.md`。
