# 2026-12-03 单位训练回放损失配比修正

日期：2026-12-03。

问题：首轮候选在同一100题聊天面板 exact 37→28；作文实际 length_cap 从0→66/100，而启发式 rubric 73.76→73.30。证据分别在 `out/units-contract-20m-20261203/gpu/baseline-six/summary.json`、`out/units-contract-20m-20261203/gpu/candidate-eval/summary.json`，完整逐题输出在各目录 `raw.jsonl`。本记录仅说明目标实现，不代替后续训练日志或六能力验收。

根因：未证实。待检验假设是非均匀抽样配额同时使六能力的损失份额不均，作文4行仅占完整batch的1/60，低于六类均衡时16行的1/4；回放行总数40%不等于六能力均衡。聊天也发生回归，但这不能由作文本身的份额单独解释。

处理：修改 `scripts/train_units_contract.py` 与 `scripts/test_train_units_contract.py`，新增默认关闭的 `--balance-replay-loss`。每行先计算原助手token均值CE，再乘权重，最后除完整batch。batch240时 new1、math1、reasoning0.8、chat0.8、essay4、tools0.8、cot1；加权回放总质量96，六类各16，单位144。只改变损失系数，抽样、样本、初始化、2000更新、seed42、lr1e-4、bf16不变；不加aux、路由、规则求解、梯度裁剪或模型数学改动。此修改不证明实际梯度贡献相等。

首轮来源保留：编辑前独占创建 `out/units-contract-20m-20261203/reference/train_units_contract.initial.py`，SHA256 `77a3d0070686db34f6207fa782c3decf0cf0d742f3c169cdfab84f6eb13e79f1`。首轮GPU来源、数据、初始证明与容差均未改动。

证据：先添加测试，确认缺少 `source_loss_weights`/`cap_index` 导致3项失败；实现后执行 `python -m unittest discover -s scripts -p test_train_units_contract.py -v`，7项通过，2项因本机未安装torch跳过。`python -m py_compile scripts/train_units_contract.py scripts/test_train_units_contract.py` 通过。新数值验证用独立字面系数乘原参考 `loss_sum_rows`，对比实际cap索引路径的loss、梯度及3次Adam更新，原有FP32/bf16绝对及相对容差不变。

GPU核验入口（输出目录必须不存在）：`python -u scripts/train_units_contract.py --verify-only --balance-replay-loss --reference-trainer <冻结的train_binding_course.py> --tools <冻结tools目录> --device cpu --out-dir <新proof目录>`；GPU另用 `--device cuda --amp`。这里只给核验命令，未从本任务连接GPU或开训。

状态：实现与本地轻量测试通过；PyTorch数值核验、修正版训练及同面板完整评测由主代理继续。推理能力与回归修复均未通过本记录验收，deployment=false。

主任务收口补充：加权FP32与GPUbf16三更新数值检查均实际通过，训练及完整矩阵也已完成；修正后chat冻结回归和作文上限问题仍在，方法问题未解决，不再自动试训。实际训练完成时间、权重身份、原始输出和停止判据见2026-12-03-units-contract-balanced-training.md，不把实现测试通过当作能力修复。
