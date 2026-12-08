# 48 族图训练的历史保持门与新公开测量

日期 2026-12-02。原逐访训练器的曝光证明绑定 360 个训练场，把这份证明用于新训练源会混淆两种训练身份。48 族课程产生 288 个可区分的训练结构，另有原公开和重新筛选名字的同构视图，各 54 场。新适配器接收本次新训练注册，以及实际步号、权重和抽题轨迹验证函数，同时保留原有固定评价。

`scripts/diverse_dag_stage_evaluation.py::evaluate(args,step,model,model_sha,gate)` 接受冻结原门上下文 `args.old_gate_context=(a,h,gl,reg,kl)` 和新训练的 `args.dag_gate_exposure(step,model,model_sha)`。它在 `gate/legacy-17/` 下原样运行全部原生旧门。五份小图历史评价文件逐件验证固定 SHA，显式标作旧课迁移。历史“首访拟合”身份仅对以前那次独立训练有效，旧 360 场的统计也单列。新 288 场的首次访问是否在当前步被实际优化，由新面板按各次访问索引区分。

三个新原生面板分别位于 `dag-first-visit-fit/`、`dag-original-open/`、`dag-screened-open/`。它们的分数由 `scripts/diverse_dag_gate_panels.py` 从真实贪心输出计算，包含分组、逐行、条件损失、格式及停止。合并器保留原 17 项所有保持门和已写入的硬失败决定，新图和两份开放视图按事前登记汇报。每个检查点的 `dag-stage-report.json` 绑定全部 20 个评分文件收据，以及新训练的曝光证明。

CPU 测试命令为 `python scripts/test_diverse_dag_stage_evaluation.py`。测试两个门位的 17+3 套收据，读取既有硬失败不改变结果，损坏新面板原始文件或者更改训练曝光步号均被拒绝。另从真实 S1024 的 17 份完整原始面板复核每个签名，对五个历史小图逐题和逐组重算。对比的是相同输入与停止条件。

合并器 SHA256 为 `096e3b717627086e294b4b2a439c0fdbc2eb550583abd5f39ac7c9bc9816706e`。三个新面板评分器 SHA256 为 `2dcd90445ea7c2954b2f3cafc960f53e53b011fe94872dd668e0763e36cef850`，实际历史复核 `out/diverse-dag-public-stage-gate-20261202-v1/real-historical-17.json` 的 SHA256 为 `fe3584ec6900dbd3b7e947a85c1780b08bb00c3c0ea4b8141aa432d2735aa243`。状态为接口和 CPU 验证通过，48 族新训练的能力结果待独立实测。
