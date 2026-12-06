# 十池有限曝光调度独立设计复核

日期：2026-12-04。

问题：当前固定quota不能既让作文3725行只看1–2遍，又让数学/推理各600000行全库存只看1–2遍。用户要求先做可复核设计，不编辑生产脚本/旧计划，不运行学生GPU、迁移、选正式S或自动改变方案。

根因：现train_comprehensive_course.py用固定样本数/batch同时实现池目标系数。独立流式重读3源全字节、行数、actualmessages字符与SHA，分别3725/1829785、600000/31611811、600000/39656753，完全匹配root current-finite-quota-feasibility-audit-v1。steps公共区间max下界37500 > min上界186，无解；不是容量或多训练能解决。

处理：按code-verification只读检查trainer、packer、语义预算定义及已有真实numeric测试。新out/balanced-course-training-20261203/finite-quota-alternative-design-review-v1保存audit_toy.py、report.json、design-review.md、source-sha256.json、13项现有contract测试日志、artifact索引。没有实现B，没有修改脚本或模型。

建议：A继续作为现行合同内可行路径，先另冻有限代表性数学/推理子集，实际n/来源/曝光/完整语义行预算如实报告。不能把60万源直接交旧packer再用低steps，它按全行会拒绝。B将样本量与目标系数分开，L_t=Σ_i w_i mean(row_loss_i)，b_i(t)=floor((t+1)v_i/S)−floor(tv_i/S)，数学上可保每步池系数与全库存有限覆盖，但属于明确新合同，需另批再实施。每步各池正数要求S≤min_i v_i；v=2/S=3首步为0是直接反例。正式S、visits与是否用B未选定。

重要细节：变b时同池每visit系数w_i/b_i也变化，恰看一遍不等每行累计系数完全一致。toy作文5行/4步，系数可0.2或0.1，池累计仍0.8；实际行、doc、fact曝光与累计权重都要报，不静默新增完全等权硬门。当前replay_ratio只是metadata记录，B不能用大量规则行数比例替代真实旧能力来源的加权回放；既有回放分母须在新版本明确，不偷偷改口径。

改动面与最小设计：保持row内masked mean、显式答案aux凸混、每轮newline/最终EOS监督与stop独立监测不变；row外尺度改w_i/b_i，跨微批长度排序同带尺度，整个更新只一次clip/Adam/曝光提交。旧objective_sum/(loss×batch)日志公式需独立改为实际加权贡献。当前checkpoint只存模型权重/曝光，没有Adam状态与resume入口；新设计若要精确恢复，需一致原子sidecar包含optimizer/RNG/globalstep/队列cursor与hash/ledger及冻结输入SHA。现有完整更新停止测试不能当resume已通过。packer旧budget_plan与计划schema也须独立版本化，旧A测试身份保留。完整去重语义行max(40M,2P)门及质量/人设/模型架构/六能力验收不放宽，不新增内容质量门。

独立CPU证据：toy十池[5,7,11,13,17,19,67,101,23,29]共292行，S=4仅玩具，非实际recipe。全一遍每步总行[68,73,73,78]、每池目标系数精确等于20/12/10/12/12/6/12/8/4/4%。全行各1次；另一显式部分二遍全行1–2次。标量logistic CE独立解析梯度与token系数展开实现，在aux=0/.5、microbatch1/3/9/全量、排序/反序、padding+11及stop仅监测下，一遍误差9.992e−16、中心差分4.971e−11，错误全局行平均梯度差0.16765；部分二遍误差1.665e−15、中心差分5.486e−11。toy只验证整数cursor重建，未实现或声称Adam/参数恢复。没有模型/autograd/optimizer实例，也不是学生成绩。

已有测试证据：current trainer/packer/budget/tests/model六SHA逐项匹配2026-12-03 23:41:57远程真实CPU24项数值快照，旧测试含独立aux logsumexp手算、真实tinyGPT参数梯度/full-microbatch-padding、完整更新停止和参数量验证。本次不重称新跑24项或已覆盖B；本地无torch。新跑原ContractTests+PackageTests13项通过，临时文件只在新out/test-tmp。日志嵌套1skip是原测试故意模拟缺torch验证fail-closed，不是B数值通过。toy脚本第一次因UTF8编码别名拼写在新临时审查代码失败，修成utf-8-sig后完整一次成功，生产代码与数据不变。

可复现命令：`python -B out/balanced-course-training-20261203/finite-quota-alternative-design-review-v1/audit_toy.py`。脚本拒绝覆盖已存在report；复跑应另一个新审查目录，不绕冻结保护。已有产物report SHA456ff1a6ec8882da41cb97ebc9c790ef3bcc3d664f25d2dbb0fc3b3c0b40f720；design-review SHA9e930330b4731b721e30c2f327fd8cbb660696a3324b565b55496fd3604fac39；artifact-index SHA621b8101c6a506c953bd28ab7f0509910cf61f4b07aee9999d64554c9fa9a55b。fresh测试日志SHA2046516ba34d8cab887c8e686d4726083c1632c8663944f55bf5692e735bc0d7。完成后再次核对全部生产源码SHA未变与报告计数/ledger，readback通过。

状态：固定quota冲突已独立确认；B的标量数学可行性通过，真实训练器B尚未实现/授权/数值通过。建议与最小验证设计已可审查，当前gates继续false；不自选正式S，不动6000/3000语料队列、不改人设/架构、不训练/迁移/部署。无需因只读设计重跑Go构建；代码/算术核验不等推理或综合能力通过。
