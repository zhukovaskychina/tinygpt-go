# 训练准备：GPU 评测兼容验证的报告目录

- 日期：2026-12-04（Asia/Shanghai）。
- 问题：准备阶段 GPU 校验在写 `reports/evaluator-parity.json` 时出现 `FileNotFoundError`；后续测试未执行。原始记录保留于 `out/elementary-training-prep-20261204-v1/reports/gpu-checks.log`。
- 根因：任务私有 GPU 工作目录尚未创建 `reports/`，校验脚本直接写入子文件。模型计算本身没有在该次异常中报错，但失败运行不能作为全部检查通过的证据。
- 处理：仅修改任务私有的 `out/elementary-training-prep-20261204-v1/source/gpu_verify.py`，写报告前以 `mkdir(parents=True, exist_ok=True)` 创建目录；保留原失败日志，重跑输出到 `reports/gpu-checks-v2.log`。未改公共模型实现、训练核心、发布权重或部署。
- 证据：执行 `python -B -u out/elementary-training-prep-20261204-v1/source/remote_checks.py`，退出码 0。迁移初始化 SHA256 为 `0d2e629ae3574dc5cf91284db1ec61a7eaa20d48407ad77934f0cdcdef15970a`。GPU 的公共前向与评测前向、左填充批次与单条前向的对照详见 `reports/evaluator-parity.json`；源组件测试 3 项、匹配 `test_*course*.py` 的现有测试 18 项均通过，无跳过。GPU 用小型临时测试模型运行过测试更新；正式约20.71M学生未执行训练更新。
- 本地代码验证：`C:/Users/zx187/go/go1.27.2/bin/go.exe build ./...`、`vet ./...`、`test ./...` 均退出 0；Go 测试部分命中缓存。
- 状态：此报告目录问题已解决。此结论仅表示上述代码检查通过，不表示六能力内容评分通过或训练准备全部完成；基线内容评分、完整训练包读取及冻结启动配置仍待收尾。`deployment=false`。
