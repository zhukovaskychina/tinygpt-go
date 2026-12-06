# 单位统一合同：19.5M 训练记录

## 日期与问题

2026-12-03，Asia/Shanghai。用户授权“先统一合同，把数据修正，先20M参数训练，速度快点”。本次为修正数据后的一次有界热启动训练，不是旧817行课程的延长，不是容量对照；数据、显式提示与batch均变化，不能作单因素归因。

旧数据合同和生成长度问题见2026-12-03-units-contract-data-repair.md；单位迁移失败的唯一机制根因仍未定位。候选不能仅凭loss或窄课程分数判为可交付。

## 冻结输入与预算

模型run1：D384/L9/H12，词表4161、字符词表4159、context1024、GELU，参数19,528,704。

| 项目 | 内容 |
|---|---|
| 初始化 | /root/runs/elementary-20m-runs/run1.json，SHA256 d3f19ca27bf0cb08d27ec8844d7ee2e194a439cbc25dc1e5577af0f7ef6b422e |
| 新单位数据 | data/units-contract-v2/train.jsonl，288000唯一行，SHA256 fd658137783a3b5cef09c1606ce056bf0d48fea85e2acb0a44fa59cdc2e83ef4 |
| 回放 | data/units-contract-replay-v1/train.jsonl，188076唯一对话，SHA256 0c721cd4f668b4f7e358b2c561eee0ea3f18fec812ff38fd1c5e00ab3e83a7c9 |
| 总唯一内容token | 40215137；单位23882436、回放16332701；不含重复persona/问答标签/BOS/EOS/重复曝光 |
| 更新与batch | 2000更新，effective batch240，总抽样480000行 |
| 每更新配额 | 单位144；math16、reasoning20、chat20、essay4、tools20、cot16 |
| 回放比例与排除 | 40%，六能力均保留，无被排除能力；排除不合格原行计数见回放manifest |
| epoch | 新单位288000/288000=1；五类回放各1；作文8000/4076=1.9627085；总体480000/476076=1.008242（各源口径优先） |
| 优化器 | 新Adam状态，lr1e-4，betas0.9/0.999，eps1e-8，无weight decay、无梯度裁剪，seed42 |
| 损失 | 每条assistant受监督token均值，再对完整240行均值；此轮未加答案位aux，按最终答案条件CE单独诊断 |
| 内核 | GPU PyTorch、bf16 autocast、fused Adam；不是Go -fast-kernel（不适用） |
| 执行 | 预编码/监督位置缓存；长度microbatch，token16000、attention20000000；不删除长行、不变更抽样 |
| 中间保存 | 每500步Go兼容JSON；逐行最大曝光2次，完整有序抽样摘要及曝光统计写meta |
| 训练开始 | 2026-12-03T16:09:28+08:00（含编码/预检）；首条日志在启动后30秒内确认 |
| 状态 | 已完成2000更新；候选未验收，因回归进入一次独立回放损失均衡修正 |

远端目录：/root/autodl-tmp/units-contract-20m-20261203。
训练日志：/root/runs/units-contract-20m-20261203-train.log。
作业日志：/root/runs/units-contract-20m-20261203-job.log；状态job-state.json；命令training-command.json。

本地工作区：D:/codex/worktrees/units-contract-20m/tinygpt-go；产物out/units-contract-20m-20261203。
开训前实际比对21项冻结数据/脚本/persona/用例散列并验证run1散列；Python二进制SHA、运行时版本、输入实际SHA见runtime-freeze.json。无部署、无提交、无推送。

## 代码验证与训练速度

新相关Python共28检查，27通过、1因本地无torch跳过；GPU补跑FP32/bf16三次更新等价检查，证明与具体容差见verify-fp32/verification.json和verify-bf16/verification.json。FP32最大参数差2.98e-8；bf16最大参数差2.48e-4，不宣称逐bit等价。Go build/vet/test全部通过；夹具恢复说明及完整数据审计见配套数据修正记录。

前1500步计算阶段常见样本吞吐约1400–1500行/秒，约0.17秒/更新；含三次JSON保存的elapsed更长。不同batch/长度/配比的历史课程不能当成等工作量性能对照，因此不宣称某个纯内核提速倍数。

## 训练前能力基线

相同冻结每能力前100题，带原任务标签，persona相同，tools/chat滚动使用模型自身回复；保留完整原文和实际停止。基线六能力：

| 能力 | run1 |
|---|---:|
| math exact | 5/100 |
| reasoning exact | 67/100 |
| chat exact / rubric代理 | 37/100；75.00 |
| essay rubric代理 | 73.76 |
| tools rolling全轨迹 | 24/100 |
| cot exact | 42/100 |

新单位合同train-sample、dev.numeric、dev.combo、dev.wording各288题的基线最终值+单位均0/288，答案字段CE分别8.1219、8.2466、8.2058、7.7272。新的“目标量”语法/显式模式对run1有明显提示分布变化，不能把该0分当成它在所有旧单位格式都为0。

基线原文：baseline-six/raw.jsonl、baseline-units/raw.jsonl；两份summary有输入SHA与完成时间。候选必须用完全相同冻结面板，封存numeric不运行。此轮新288面板不能替代原384数字迁移正式门。

## 训练与评测结果

优化更新完成时间finished_at=2026-12-03T16:17:01+08:00，最终JSON保存/命名于16:17:32结束，候选评测完成于16:20:09。含编码和最终序列化的训练作业约8分05秒；2000步elapsed418.5秒含三次中间保存。日志最后0.093523为末25步均值，不冒充meta里的最后一步loss。

权重mixed-2026-12-03-161701-units-contract-v2-replay.json，SHA256=e995c791e03959cfa91a4e8d2cce7942b355ded123f541a7426ca2e928128719。同名.meta.json、train/run.json含身份/曝光/评测；deployment=false，未选为交付版，保留远端独立目录。

| 已打开面板 | strict /288 | 最终值+单位 /288 | 非恒等最终 /264 | 双模式整组 /144 | 答案位CE |
|---|---:|---:|---:|---:|---:|
| 训练来源抽样 | 246 | 247（85.76%） | 223 | 119 | .04484 |
| 新数字 | 228 | 228（79.17%） | 205 | 106 | .11831 |
| 无向新组合 | 251 | 252（87.50%） | 228 | 122 | .04651 |
| 新问法 | 221 | 229（79.51%） | 205 | 106 | .08981 |

四面板各288条均以换行停止，128上限无截断。显式不成立算式标记20/28/21/32条。训练来源只是288条抽样，不宣称全量288000行达到此拟合率，更未达到95%门；封存numeric未运行。新合同下比run1的0/288提高，支持受控数域下迁移信号，不能与旧384/240面板的41%直接相减或宣称原任务通过。

| 六能力冻结指标 | run1 | 候选 | 差值 |
|---|---:|---:|---:|
| math exact | 5 | 5 | 0 |
| reasoning exact | 67 | 73 | +6 |
| chat exact | 37 | 28 | **-9** |
| essay rubric代理 | 73.76 | 73.30 | -.46 |
| tools rolling全轨迹 | 24 | 24 | 0 |
| cot exact | 42 | 40 | -2 |

chat触发超过5点冻结回归门。独立复核全部100条：19条基线exact丢失、10条新exact；14条丢失保留所问核心事实，5条拒答变化不能认证为严格语义等价。#71/#86/#93对解释/含义请求出现“不会算”的意图错配；#8新增512字符重复并触及上限，基线该题也有内容失败。不能以“多为同义”宣布无内容回归；逐题判定见本地gpu/chat-content-review.json。

作文实际停止：基线EOS89/换行11，候选length_cap66/换行30/EOS4。两边均有严重重复，基线不是内容合格模型；候选更难终止仍是确定风险。旧rubric长度/标点/字种代理掩盖此变化。summary的legacy truncated=0不能替代实际stops（此次不改冻结评分器，按原始停止重数）。

## 回归处理与状态

代码测试通过；单位新题有改善信号；单权重交付验收失败。math/tools绝对门仍不达标，chat冻结门失败，作文停止/重复风险，训练来源拟合不足95%。

已确认一个配方问题：六类行数不均时仍按行均值，作文损失仅4/240，为原六类均衡16/240的1/4；不证明它是唯一根因。按AGENTS要求另做一次回放能力损失均衡对照，见2026-12-03-units-contract-replay-repair.md：相同run1/数据/抽样/batch/更新数，不从失败候选续训，不加epoch，不打开封存。后继训练独立留档，不覆盖本轮输出或事后放宽门。
