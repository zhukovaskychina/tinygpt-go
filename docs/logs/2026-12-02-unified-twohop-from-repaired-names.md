# 从修复聊天工具后的同一名字权重开始两跳训练

日期为 2026-12-02。S1024 的六项成绩按数学、推理、聊天、作文、工具、思维链依次为 6、60、76、98、94、25，各 100 段，已过全部已登记保持门。原开放生名单事实角色八问全对 103/120，混长生名 85/192。独立两跳改线的熟名、生名十二问各 0/120。阶段任务是在保留这份检查点已得能力的同时，学习用证据判断两跳关系。

父来源为 `/root/autodl-tmp/anchored-role-repair-S-20261202-v1/train/candidate.json`，SHA256 为 `8c609dfabb02f8ca5c90a06fbcc3bf86b990a0c5e518b6a1828bd39adcdaad5b`。父运行实际完成于 02:56:54+08:00，终态报告 SHA256 为 `4a65a9cda6fa9ed3af798be071dcc29bb876e0bb35e695c50635f221f9fe3de2`。普通 K-v2 冻结引擎另带 S 亲本验证，文件锁 SHA256 为 `3593eff8e6e7cf8abf4e7f0daa3ae5baea942ea4b571f92c7749dda938cbac33`；归档为 `out/twohop-paired-K-with-S-engine-20261202-v1/paired-K-with-S-engine-v1.tar.xz`，SHA256 为 `2e6161e74009e8889ce758017cf088bad4c54895227b9a7e9c51304197b0f682`。脚本须核实际权重、顺序曝光、每个已发生的 S 门与 I 父来源，并用全部老名字下限、旧六项及真正的当前父权重评判。

训练源总计 1,091,418 行，其中两跳 2,048 场、24,576 行。每次 120 行，24 行图问答、42 行名字及旧课、48 行六项均匀回放加 6 行定向工具回放；六项合计 45%，无排除旧能力。新 Adam，lr 0.00005，seed 42，原生 assistant 的行平均交叉熵加 0.25 的图首答案位监督。未使用 Go fast-kernel，也未启用对数几率对照损失。计划 6,000 次更新，相当于全源 0.660 个名义 epoch、两跳图 5.859 个 epoch。每 64 步记录进度，每 256 步和 256／1,000／3,000／6,000 步全门保存权重，实际每源曝光由训练记录给出。模型全词表自由输出，每份研究候选 `deployment=false`。

实际外部控制器已从核验通过的父文件启动，目录为 `/root/autodl-tmp/unified-paired-K-from-qualified-S-20261202-v1`。GPU 的 `training.log` 记录开门、梯度步与落盘，`evaluations/step-*/` 保存同权重原生六项、名字、多跳整场、条件 CE、格式、停止和逐题输出。复现入口为 `python -u run_k_paired_gate.py train --parent-kind S --parent <权重> --parent-run <S终态run.json> --parent-sha <上述父SHA> --out <新目录> --lock-sha <上述引擎锁>`。这份变更验证旧权重与数据来源；模型通过整体推理验收须另以实测证明。
