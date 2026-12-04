# 固定每池b的有限曝光补充核算

日期：2026-12-04。

问题：root提出比动态b_i(t)更小的B候选：显式S≤min n_i，b_i=ceil(n_i/S)，V_i=S b_i，保持固定十池w_i、每行1–2遍。用户选择pending，只授权只读证明、差异和最小源级回放统计，不实施B/resume，不预选正式S。

根因与结论：V_i=n_i+((-n_i) mod S)，在正整数S≤n_i下0≤V_i−n_i≤S−1<n_i，因此n_i≤V_i<2n_i，无边界反例。500500个n≤1000/S≤n整数对全部通过，8个非法类型/范围拒绝。S≤n是拟定充分限制，不是一般数学必要条件，n2/S3/V3虽可1–2遍仍按本候选拒绝。重要文字校准：二遍不能普称少量，n1001/S1000时V2000、999行二遍，近1.998遍；每池应披露实际extra/epochs。未选择任何真实S。

处理：新out/balanced-course-training-20261203/finite-fixed-pool-b-design-supplement-v1保存CPU check_fixed_pool_b.py、report.json、design-supplement.md与SHA索引；没有改生产源码/旧计划/模型/人设。与动态方案相比固定每visit w_i/b_i，队列固定切片可复用，但用显式部分二遍替代原v=n全一遍；累计row系数仍由曝光次数决定，不能声称全部行累计等权。

数值与统计：同10池toy292行/S4，b=[2,2,3,4,5,5,17,26,6,8]、总312访问/20二遍行、每步78；所有行1–2次，每更新池系数精确w_i。aux0/.5、微批/排序/极端padding的纯标量解析梯度误差1.221e−15，中心差分4.410e−11，不是GPT/模型训练。toy前三池source标replay时raw行回放7/78≈8.97%，weighted系数回放42%；源级分类必须绑定path/SHA/原行，不能从能力池名猜。现package_source可复用，Corpus最小保source索引/replay bool；实际R_t=Σ_i,s (w_i/b_i)*r_i,s(t)*is_replay(s)，累计除已提交step，同时报raw比例、源/doc/fact曝光与权重。现≥40%分母/时间范围仍需root冻结，不擅加每step≥40要求。

最小设计：新policy planner只推S/n/b/V，保旧A；调度q换b、row乘常量w_i/b_i、loss统计改实际weighted贡献，row aux/stop/EOS/math不改。保当前一次clip/Adam/完整提交、save-every中间权重及曝光快照、last完整checkpoint、unsafe半更新不导出、含时区停止/完成时间。当前没有精确Adam恢复，本候选明确resume_supported=false并拒绝精确resume请求；--init中间权重是新实验而非同轨迹恢复。不自建新恢复框架。

证据：`python -B out/balanced-course-training-20261203/finite-fixed-pool-b-design-supplement-v1/check_fixed_pool_b.py`。report SHA98c3fedc0c747ecc67a0ef67869e0f48a0333a381483d91f3d36c4fb70e65299；design SHA5a2b3a929a634ffefd17c1ee17a5b7f87257b409f78624b28d48393230970268；artifact-index SHAa4f5b9fa9cf5645b80cfe51efdf90ca390ca25cb818f7e8a8f4255b5538798c6。独立readback整数数目/访问hist/系数及全部生产source SHA未变。前次13现有合同tests与历史24真实CPU数值源SHA仍匹配，本次不重复或冒称已验证真实B训练器。

状态：补充算术可行性和最小改动设计已完成；B未实现/未获选择、formal recipe/S未定。gates_passed/训练ready仍false、deployment=false。无GPU、模型加载、学生迁移/训练/部署；算术通过不等综合能力通过。
