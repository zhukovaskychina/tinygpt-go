# 相关事实监督96题控制

**不用于训练，已由v2-grounded替代。** 准备阶段发现源V5未知标签的proof没有写出所问人物事实，而是“已有信息不能确定”通用句，不适合本轮事实绑定实验。此版本无模型训练或预测。保留全部文件、原manifest及匹配其script_sha256的 `prepare_proof_supervision.py.snapshot`。v2只重标proof的assistant目标，选择ID/输入/答案不变。

构造时未训练。原V5完整父组的原字节子集，每fold96题/8父组/每类32。direct与proof是相同问题的两种监督视图，不是新增问题；保留原输入、答案、血缘和fold，既有源留出子集不算新盲测。

来源V5 bAbI中文派生数据，CC BY 3.0及原来源档案沿用，未新增下载。固定649词表，未迁移检查点。模型推理从普通问题自行生成完整输出，不提供gold事实。

预声明和判分：docs/reasoning-proof-supervision-control.md。构造后实际训练状态以实验报告为准，manifest保持冻结。
