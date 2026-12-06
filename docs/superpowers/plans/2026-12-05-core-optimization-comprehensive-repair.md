# 综合表示与优化修正执行

按既有subagent-driven-development计划继续，不创建新用户聊天。主任务统一GPU和最终同权重验收。

1. 当前4413/b128完整对照收尾：9项实际评测、最终fresh六项、完整诗文、真实拟合/迁移、下载和累计账本；保留其结果身份。
2. 原implementer在各自新v2目录修正已确认源问题；fresh scoped复核，真实编码与冻结SHA。保留v1及其代码快照。
3. `core_optimization_plan.py`锁定33源转移，`test_core_optimization_plan.py`验证六项/old40/teacher份额不变及无效转移拒绝。已RED缺模块→3GREEN，尚非正式课程开训门。
4. `prepare_core_optimization_experiment.py`仅在明确的v2 source-admission通过后生成新snapshot、实际问答来源与SHA、25旧prior+8新零prior、真实内容预算、batch32有限步数/系数、不可变scale；未通过不得绕过。
5. 新控制器冻结代码/实际python二进制/common/所有数据、祖先与评测；完整encoderplan和真实CPU训练接入测试；拒绝已有目录和GPU忙。只启动一个学生训练，python-u固定日志、每250步、每4096完整更新检查点与六项observer，结束与失败时间戳。
6. 相同最终综合验收及新增算法/上下文matched面板，原始输出全部保留、同一模型SHA贯穿；不能只报告新源高分。fresh整体代码复核与Go必需检查，写docs/logs。无发布和实验checkpoint部署。
