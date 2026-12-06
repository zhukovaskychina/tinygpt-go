# 分类有限曝光调度与真实训练器验证

日期：2026-12-05，Asia/Shanghai。
问题：用户在综合修正训练结束后问“那是不是把曝光机制做下区分？”。此前统一1–2遍不能同时代表诗文准确记忆、作文语言学习和算术规则迁移的预算；必须分别统计又保留单模型综合课程，不能单项过训。

根因：源权重、行访问次数、原文/事实/场景实际曝光和内容掌握是不同量。上一轮原128训练作文/诗文条件拟合弱；统一修正后仍未拟合，完整新名推导还会带回训练姓名。证明当前欠拟合和迁移失败同时存在，未证明增加重复独立足够，更未证明只有容量问题。诗文13456行实际306作品，全文1224问答、累计全文每首4–7次，不能用行数虚增作品或用epoch替代作品曝光。

处理：新增scripts/typed_exposure_schedule.py、typed_exposure_adapter.py及两个test文件。显式来源kind/pass/累计上限与冻结prior字节，不在模型输入加标签，不在服务中分类或求解。每个来源对符合累计上限的原索引做有限完整重复，全部来源访问混合打乱、有效batch128、真实尾批。系数S*w/(可用唯一行*额外遍数)，固定模型时更新目标均值严格等于来源加权唯一行均值；增加重复不会把该能力总权重直接乘倍，但会改变Adam轨迹和优化预算。历史core不直接兼容，必须在新复制的修正core私有快照中运行；原冻结快照未改。

首个有界提案是工程选择，不是最优次数保证：古诗额外3遍、行累计≤5；作文/自然对话/知识额外2遍、行累计≤4；数学/推理/CoT与多轮状态/阅读/工具额外1遍，但仅累计仍低于2的行参与。知识包含解释类，不一概叫全文记忆；作文重看也不能以背熟正文为验收。所有正文、source/fact/document ID保留，现有原文/事实曝光账本继续输出。

实际库存587542行/25来源，现有已训练模型989c为weights-only初始化，重新创建Adam，绝非精确resume。计划564813次访问、4413更新、最后77行；六能力权重25/20/15/15/15/10、旧来源总40%、长来源总2%保持。前期已累计2次的规则/上下文行不再访问；这是显式排除“已用完预算的行”，没有排除任何能力类别。详细活跃行、排除行、次数及每源系数见out/elementary-exposure-policy-20261205-v2/reports/schedule.json。

证据：纯调度初始4项通过；独立review发现excluded历史累计最大值低报，先加prior=[5,0]反例观测FAIL，再修正为包含所有行的最大累计，当前5项纯检查通过。根目录旧core无COMPLETE_PASS_MODE，故增加清楚的私有快照适用范围；真实接入在私有快照验证。

远端CPU命令：TINYGPT_TYPED_CORE_DIR=/root/autodl-tmp/elementary-exposure-policy-20261205-v2/scripts，PYTHONPATH同scripts与tools，使用现有教师虚拟环境的python -u -m unittest discover -s <该scripts> -p 'test_typed_exposure*.py' -v。实际6项全部通过、无skip，其中真实TinyGPT/Adam与独立参考梯度/更新比较、微批3、真实尾批、source系数、提交后实际曝光与累计字节和完成时间验证。测试小夹具7次更新不是学生课程训练，也不是模型能力分。本地Torch缺失对应测试跳过不能充作通过，已由远端CPU补齐。完整日志reports/cpu-tests.log。

真实训练encoder plan-only使用同一587542行、真实学生词表/persona、监督mask/EOS和新prior/调度。新目录out/elementary-exposure-policy-20261205-v2，原v1保留为修正前预检记录。manifest.proposal.json明确gates_passed=false、exposure_contract_amendment.approved=false；正式执行入口对记忆/语言超2范围强制拒绝，plan-only不训练。新私有入口scripts/typed_exposure_adapter.py，非根目录旧训练器入口。预检结果与冻结SHA在reports/preflight-verified.json和encoding-plan-v1/frozen.json。

Go首次不带路径执行因PATH缺go失败，保留原始错误；找到现有C:/Users/zx187/go/go1.27.2/bin/go.exe后重新执行build/vet/test，三个实际退出码均0，完整结果reports/go-checks-final.json。无Go源/服务改动。

独立复核收尾：reviewer确认P2已修、私有core与原修正版逐字节一致、远端6项实际通过及真实编码计划一致，未发现剩余实现阻断。主任务再次逐个读取51个冻结文件并核SHA全部相符，记录reports/final-code-review.json。实现检查通过不代表授权开训或学生能力通过。

状态：分类调度与有界预算已实际实现并验证，**新学生训练未启动**。AGENTS“数据生成质量/硬性要求1”的原文“训练只过1–2遍”仍是正式训练约束，需用户明确同意只对上述记忆/语言来源调整上限，规则/上下文仍≤2。不是skill增加的审批，也不是部署批准；正式执行还需创建新不可变批准manifest、保留真实基线和共同六能力/准确记忆/新题/姓名迁移/工具闭环验收。不会修改本次已完成989c结果或承诺多看几遍就一定学会。

后续授权与执行：用户随后明确要求“把AGENTS里一刀切的曝光限制一起改好，按这个方案开训……六项能力一起验收，记忆是否准确、规则能否迁移到新题分开检查”。已修改实际AGENTS并创建独立批准manifest，不回写proposal。06:30:06实际开始学生更新；见docs/logs/2026-12-05-typed-exposure-comprehensive-training.md。以上“未启动/待授权”为预检结束时历史状态，已被这条明确授权取代。

最终状态：已完成4413次真实更新、564813次访问及全部联合验收，25源实际曝光和累计上限全部逐字节通过。候选99d140的六项为70/0/5/46/1/35（聊天/作文/数学/推理/历史工具/完整CoT），聊天和推理较直接初始化77/54分别下降7/8点，**拒收，未部署**。完整记忆和规则迁移分别报告，全部306首全文两问法都0，受控状态7→14/20、新算式完整22→28/100、匹配单次工具47→54/100而多步0，局部进步不抵消共同回归。完整收尾、权重/输入SHA、测试及证据见上述实际训练日志“收尾”部分和`out/elementary-exposure-policy-20261205-v2/reports/final-acceptance.json`。本次合同和调度工程已完成，模型综合能力尚未解决；无额外epoch授权，未自动扩预算。
