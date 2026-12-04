# 综合能力失败后修正决策

日期：2026-12-04。
问题：用户要求承担既有方案/清洗责任，解决综合能力失败，避免局部补训。
根因：具体失败机制未完全定位。已证实全量覆盖，未证实全能力拟合；512由每池有限采样设计硬绑定，1–2遍不构成学习充分证据。新增长样本只有512×3且另占24%目标系数，原课程权重发生变化，不能将只改context的说法作为严格控制实验。
处理：只读当前completion/oracle/tools/long报告及远端正在运行的拟合日志；不启动重复探针，不修改活动进程。新建综合修正建议，先完整课程小有效批对照，再有界1/2/4遍轨迹，所有能力同时验收，训练拟合与迁移分开，停止门与分支决策明确。
证据SHA：
{
  "out\\elementary-context8k-20261204-v1\\package\\manifest.training.json": "05b4b17ba2fb6ff85db5a266d9ea0d1d72dea9a8aee16a3ee7cfe1076afb8ae8",
  "out\\elementary-context8k-20261204-v1\\reports\\completion-audit.json": "6bcb794f8a76bfe0b902c2fe29aa647bcb14c3127fd4a94d9342be4691a94fd8",
  "out\\elementary-context8k-20261204-v1\\post-eval-v1\\tools\\meta.json": "7e597dbdd7641f5f78198b5ba9855b8dba62325cf097f0eaccad6091140fdda0",
  "out\\elementary-context8k-20261204-v1\\long-eval-candidate\\summary.json": "d6186a5cef9885a7fcf8f129126434714eb5302d4aa3c6b44d78b26fcd9ed617"
}
方案：docs\superpowers\specs\2026-12-04-comprehensive-recovery-after-512-proposal.md
状态：失败结论成立；根因部分定位，建议已形成，调度代码及新训练未执行。代码/覆盖通过不等于模型通过，无部署。
