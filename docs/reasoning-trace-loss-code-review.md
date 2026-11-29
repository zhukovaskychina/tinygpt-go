# balanced-v1 训练损失控制代码审查

2026-11-28。**限定规格 PASS，代码质量 PASS；无 actionable finding。** 范围为trace_loss.go/test、chat_cli.go接入、training_state.go格式兼容，以及既有weightedMaskedLoss/批量调用的交界。没有修改生产源码、真实数据或实验产物，也未启动真实语料前向/训练；仅执行已授权的短合成fixture测试。当前coverage冻结C7和运行作业未动。

## 数学与token边界

- 每个assistant目标的五个内容字段分别分得.25/.15/.20/.15/.15；有T轮时各轮分别除T，再按该字段实际token数均分，总语义质量为.90。全部其他监督token共同分.10，总权重为1。
- 最终“无法确定”只有首字“无”进入判断首字份额，其余续字、标点、字段标记、换行及最后EOS归入剩余10%；未知没有按整标签多分最终判断份额。
- 字符串位置使用UTF-8字节索引切片，再实际编码prefix/content求token边界；不直接把字节偏移当token偏移。所需分类首字及换行必须具有直接token，解码/再编码内容无损，字段非空并检查跨度与监督mask。
- 字段扫描只处理监督assistant连续片段，user和角色前缀不参与；伪字段测试覆盖用户文本。newline/EOS不被解析成字段内容，但继续受到rest监督。多轮五项质量按回合均分，rest按全样本剩余token分配，符合计划。
- 非监督位置保持原权重1且mask仍为false；所有监督权重有限且严格正。weightedMaskedLoss按监督权重和归一；训练/监控均对ids、mask、weights同步错位一位，批量再平均样本，没有多乘长度或多除batch。

## 解析、互斥与状态

只解析gold assistant目标字段，没有读取问题事实、计算真假或修正任何答案；推理/服务路径没有接入该profile。唯一有序标记、非空事实/地点、单字比较/否定代码、规范最终三类及句末均检查；空、重复、乱序或不规范目标拒绝。它不验证gold的逻辑真值，这是离线数据审计的职责。

CLI仅接受空profile或balanced-v1。非空profile与非默认final-answer-weight、非零decision-loss-share互斥，默认路径保持既有顺序及行为。

默认仍写格式2，新增omitempty字段在空值时不进入payload。格式1/2的解码路径保留，profile默认为空；格式3强制携带balanced-v1、share0、final weight1。restore逐项比较profile及原数据/persona/seed/batch/workers/LR/损失选项，随后才接入moments；因此旧格式默认moments不能用于新profile，新profile也不能静默回到默认。将v3封套改成v2会因额外profile字段被严格拒绝。

模型checkpoint格式未变；没有改变Adam更新、采样算法、参数顺序或运行时生成。

## 新鲜执行证据

命令：`TINYGPT_COMPARE_TRACE_BINARY=1 go test -count=1 -run '^TestTraceLoss' -v .`，SDK为本机`C:/Users/zx187/go/go1.27.2/bin/go.exe`。退出码0，4项通过，Go报告2.197秒：

- TestTraceLossMassesAndMaskedUser：显式手算份额、长度不同的两轮、用户伪字段、总权重1及严格正权重。
- TestTraceLossRejectsMalformedTargets：非法目标拒绝。
- TestTraceLossCLIAndExactResume：互斥/非法profile、profile四步与二加二的checkpoint及state字节相同、格式3与错配/降版拒绝。
- TestTraceLossC7DecisionTrajectory：执行冻结C7与当前实现的同一小型合成fixture；默认decision .5的四步模型及格式2状态逐字节一致，旧C7二步state在新实现继续二步也等于旧四步。

这些fixture只有3条合成目标、1层4维的小模型；不是真实语料训练，也不是4096长度能力验证。没有重复全套测试；root另行负责full test/vet。格式1兼容结论来自未变的严格字段解码及默认值路径检查，本次执行的跨二进制续训直接覆盖格式2。

本次通过只说明该可选目标的实现和兼容性，不能证明字段监督份额解决了绑定/泛化。接续实验仍须等待当前coverage预算与预声明门槛结果，另用独立新二进制、相同起点/新Adam比较，不能更改正在运行的合同。
