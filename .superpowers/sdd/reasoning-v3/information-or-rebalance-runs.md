# 信息不足 OR 关系组采样再平衡

日期：2026-11-28。只优化已有的单事实开放世界信息判断，不增加推理家族，不做运行时题型路由/规则求解/答案修正。

## 诊断动机

匹配基线 `information-body-batch16-v1` 的公开开发640题为619/640。OR-outside为76/96，20错全答成“无法确定”；OR-inside为31/32。先前单独把OR-outside类别概率提升到50%后，总分624/640、OR-outside 94/96，但OR-inside降到22/32、未知召回从255/256降至243/256，说明总体增益掩盖了邻近场景退步。本实验检验重新分配采样概率能否同时保留关键组表现。

## 冻结设计与数据

没有增加、改写或复制模型可见的问题/标签，只调整C7均匀类别采样下的类别数量：OR-outside肯定/否定类别各3份，OR-inside两个候选类别各2份；类别总数14。预期类别概率OR-outside 6/14=42.86%，OR-inside 4/14=28.57%，其它类别合计4/14=28.57%。训练唯一来源1792题，3136行采样视图；640题开发文件与源文件逐字节相同。留出未读取。

生成器 `scripts/prepare_information_or_rebalance.py` SHA256 `ae6ad604340edd20668aa02586907faea35a7829f571af33594c9bf331a3a023`。在临时目录重建与冻结manifest、训练JSONL逐字节一致。数据manifest SHA256 `5fd160ec94548441e86a51c4f27507d8077378883e342d758283e6e4cccb4432`；训练视图 `8569dadbe5b85b979f7b4327dce5f81f112bcc5d585371841b23df1eb9a27add`，dev `03bd778bbdf8ccc833fc3d3be67da8c317c8c060033ad1d34c7b16e8dccb98c4`。

## 固定训练配置

纯Go二进制 `out/tinygpt-v3-loss.exe` SHA `c7a13719102ad0cfffd3ee281bbe47bb78b23b5c69d0543cc16050d6fd578cd5`。共同初始化 checkpoint `ac996a0e2e791277b6f30bb6f46bc664add1f22db44feb1164d8784be1c3a6d2`；结构3层/64维/4头，4096上下文、649词表，batch16、workers4、seed42、LR0.0001、1000更新、新Adam，final-answer权重1，decision-loss-share0.5。唯一变更因素为采样类别权重；没有以开发集选checkpoint。

运行器 `scripts/train-information-or-rebalance.ps1` SHA256 `3bae093189AAF3C77FC7CAAF80FA2E360544AE9BA5BA03684962D0AF116E96E9`。严格评分器 `scripts/score_information_or_rebalance.py` SHA256 `a31e301ec1aa84acefc92508991c72d8875eb1b4ab2385b16c28a29fe687e72c`，验证训练/开发来源、采样副本血缘、每题输入/标签、模型与配置摘要、full-vocab greedy native输出和独立direct答案解析一致；评分只接收固定公开训练源和dev源。

## 真实训练及生成成绩

训练最终loss0.053388，1000步完成，保存的Adam state为step1000并与模型/数据/参数摘要一致。Checkpoint `out/reasoning-expansion/information-or-rebalance-v1/step001000.json` SHA256 `be335a931753697a2688512cbc3c4d2451cbe643022262ae425533034bdcd0c5`。

训练唯一来源题确定性贪心生成正确1723/1792=96.15%，三类格式及正常停止1792/1792。此训练内分数不代表泛化。

公开开发640题正确626/640=97.81%，格式/正常停止640/640。均匀类别基线619/640；OR-outside单独加权624/640。分组与主要指标：

|指标|本轮再平衡|均匀基线|OR-outside单独加权|
|---|---:|---:|---:|
|总分|626/640|619/640|624/640|
|in-inside|32/32|32/32|32/32|
|in-outside|222/224|224/224|224/224|
|OR-inside|29/32|31/32|22/32|
|OR-outside|91/96|76/96|94/96|
|not-inside|31/32|32/32|31/32|
|not-outside|221/224|224/224|221/224|
|最弱切片|90.63%|79.17%|68.75%|
|是召回|98.44%|92.19%|99.48%|
|否召回|97.40%|97.40%|98.96%|
|未知召回|97.66%|99.61%|94.92%|
|正反问句成对全对|307/320|304/320|307/320|
|完整父组全对|2/8|2/8|1/8|

本轮相对基线总分+7题；OR-outside+15题、OR-inside−2题。相对单独加权总分+2题；OR-inside恢复7题，OR-outside少3题。完整父组仍仅2/8，故总准确率不能说明完整语义稳定。

## 结论与限制

结果支持：**类别曝光比例是这份单事实课程上的一个影响因素**，可把“候选外全答未知”的错误与OR-inside退步之间的明显取舍缓和。但它不是唯一原因证明，也没有解决跨情境整组一致性。

## 原多事实公开集同协议回归

为直接检验单事实开发改善是否迁移，另在已公开的v3多事实816题上跑direct/32-token贪心。该测试早已公开，不能称盲测或新留出。两次使用同一题集SHA `4c7c453248528bcb7af1beee6d67e4bc51d766f75d8fcbfcf0398c8651dde721`、同一Go推理二进制、相同采样视图作为eval metadata、相同解码预算；训练前基线是`information-body-batch16-v1/step001000.json`，再平衡模型为上面的step1000 checkpoint。

|公开多事实v3 direct回归|训练前基线|再平衡后|
|---|---:|---:|
|严格正确|114/816（13.97%）|112/816（13.73%）|
|单字段答案可解析|336/816|328/816|
|正常停止|799/816|799/816|
|68个完整来源场景全对|0|0|

按难度，基线/再平衡：basic 4/108 / 4/108，two 51/300 / 51/300，three 41/300 / 40/300，variation 18/108 / 17/108。两者均严重低于单事实开发得分，且微调后该公开集严格正确少2题、格式有效少8题。此direct分数与更早proof-64协议下的304/816不是同一输出协议，不作直接数值比较。常见无效生成包含重复的“答案：”前缀，因此迁移问题同时呈现于复杂题理解/稳定生成与答案格式；这里不能单凭invalid格式判定底层推理单因果。

原始生成SHA：基线`d38d655302370f232c2308df639e31117f735fa2b468e650284e3beaacfe558a`，再平衡`7ef413af05e682ff09c27963a296d6d26d3a1556360ceca70b786e576dc55990`；独立严格配对比较`out/reasoning-expansion/information-or-rebalance-v1/original-public-v3-direct-comparison.json` SHA `449f7064e4376d266fe9950e1fa62b8958d7bed5cb0839766cc3002a0d8b5e04`。它给出直接证据：单事实内部dev的+7题没有迁移到原多事实任务。密封留出仍未触碰。

本实验题型、协议均不同于最初多事实信息题，单事实开发集进步不可当作原33%能力改善。未部署研究checkpoint。留出未触碰。

机器原始预测、严格评分和训练日志在 `out/reasoning-expansion/information-or-rebalance-v1/`。摘要成绩/哈希见同目录 `summary.json`、`contract.json`、`step001000.*.paired.json`；数据血缘见manifest。尚无跨第二随机种子复现，本结论只适用于这个固定seed/budget公开dev诊断。
