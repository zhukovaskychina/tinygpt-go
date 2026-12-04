# 单位合同：六能力回放损失均衡对照

## 日期与问题

2026-12-03，Asia/Shanghai。首轮单位训练后chat冻结exact37→28，作文实际length_cap0→66/100，未验收。按用户训练授权及AGENTS回归处理要求，只改回放能力损失份额，做一次有界对照。

已确认作文配额4/240使其行均值损失份额仅原六类均衡16/240的1/4；这是确定的监督份额差异，不是唯一根因的证明。原模型作文已经严重重复，不能把基线称为合格内容能力。

## 冻结合同与单一改动

规格：docs/superpowers/specs/2026-12-03-units-contract-replay-repair.md；训练器数学测试详见2026-12-03-units-balanced-replay-objective.md。初始未加权训练器已冻结在out/units-contract-20m-20261203/reference/train_units_contract.initial.py，SHA77a3d0070686db34f6207fa782c3decf0cf0d742f3c169cdfab84f6eb13e79f1，与首轮运行元数据一致。

| 项目 | 配置 |
|---|---|
| 模型 | 同run1，19,528,704参数，D384/L9/H12，GELU，context1024；非从首候选续训 |
| 初始化SHA256 | d3f19ca27bf0cb08d27ec8844d7ee2e194a439cbc25dc1e5577af0f7ef6b422e |
| 单位数据 | 同v2，288000行，SHAfd658137783a3b5cef09c1606ce056bf0d48fea85e2acb0a44fa59cdc2e83ef4 |
| 回放 | 同v1，188076唯一对话，SHA0c721cd4f668b4f7e358b2c561eee0ea3f18fec812ff38fd1c5e00ab3e83a7c9；六类均保留，无排除能力 |
| 唯一内容token | 40215137，单位23882436+回放16332701；不含重复persona/标签/BOS/EOS/曝光 |
| batch/steps | 240/2000，480000次样本曝光；单位288000=1epoch，五类回放各1epoch，作文8000/4076=1.9627085epoch |
| 每更新行数 | 单位144，math16/reasoning20/chat20/essay4/tools20/cot16；逐行最多2次 |
| 唯一因素 | 行损失权重：单位1/math1/reasoning.8/chat.8/essay4/tools.8/cot1 |
| 归一化 | sum(row_token_mean_CE * row_weight)/完整batch240；新任务权重144、六回放各16，总回放96=40% |
| 其余训练 | 新Adam，lr1e-4、seed42、bf16、fusedAdam、无clip/weight decay，token16000/attention20000000，未加答案aux |
| Go fast-kernel | 不适用，GPU PyTorch训练；Go推理格式保持 |
| 更新执行器SHA | a81656d005345d3788e53d1b3ef2caed13467458bfc854d0b9b175573ba71aae |
| 开始 | 2026-12-03T16:26:16+08:00；启动30秒内确认started日志 |
| 日志 | /root/runs/units-contract-20m-balanced-20261203-train.log；同前缀-job.log |
| 输出 | /root/autodl-tmp/units-contract-20m-balanced-20261203；本地out/units-contract-20m-20261203/gpu-balanced |

新GPU目录保留首轮冻结文件不动。开训前核对24项预期输入SHA、初始checkpoint与Python二进制SHA，并检查加权FP32/bf16证明的执行器SHA相符；runtime-freeze.json、training-command.json可复核。

## 代码验证

加权损失配额/手算/掩码与梯度检查先红后绿。相关Python31项检查，本地29通过、2因无torch跳过，远端实际补跑FP32和GPUbf16的三次Adam更新证明，两者通过预登记容差；FP32最大参数差1.49e-8，bf16最大参数差3.48e-4，不宣称逐bit等价。Go build/vet/test全部通过。

默认不开新权重选项，保持首轮路径；对照将核对所有源的有序抽样和曝光SHA，不能只比总行数。新loss有不同权重，不能与首轮总loss数值直接比较。

## 完成、抽样与候选

2000更新完成，finished_at=2026-12-03T16:33:52+08:00；最终JSON保存/命名于16:34:25结束。含编码和所有保存的训练约8分09秒；评测完成16:36:52。meta最后一步loss=0.2427590340，日志末25步均值0.205243；加权目标与首轮总loss不可直接比较。

七源new/math/reasoning/chat/essay/tools/cot的selected_rows、unique_rows_seen、max_exposure、exposure_sha256及ordered_selection_sha256逐项与首轮一致，sampling-comparison.json全部true。独立review还用两版采样器重放完整2000步，逐步行索引与实际记录匹配。单位每行一次，五类回放一次，作文8000次抽样覆盖4076行、最多2次。没有靠曝光变化解释结果。

候选：mixed-2026-12-03-163352-units-contract-v2-balanced-replay.json。
SHA256：aa71ff57d0655c3db0d82cf7235f4a6b4c86d3fbc78a2687bc565b645746586b。
原meta同名，deployment=false；本地candidate目录保留这一份实验权重，未选择为交付版。首轮与中间权重留远端作诊断，不用于拼接补能力。压缩传回本地后已重算完整JSON SHA与meta一致。

## 单位同面板结果

每面板288行；所有输出以换行停止，128上限无截断。最终正确不等于完整推导正确，显式算式标记不覆盖所有潜在错误。

| 已打开面板 | strict | 最终值+单位 | 双模式整组 /144 | 答案位CE | 显式算式错 |
|---|---:|---:|---:|---:|---:|
| 训练来源抽样 | 242（84.03%） | 242（84.03%） | 118 | .04761 | 22 |
| 新数字 | 222（77.08%） | 222（77.08%） | 103 | .13421 | 29 |
| 无向单位×数值新组合 | 246（85.42%） | 247（85.76%） | 118 | .05178 | 21 |
| 新问法 | 217（75.35%） | 228（79.17%） | 103 | .09657 | 34 |

这是2–999整数单步换算的受控开发诊断，非混合单位/多步组合验收；wording复用已见基础事实，仅问法留出。训练分数是288条抽样，未达95%门；不把它称为全量训练拟合。原384数字正式面板未被新288面板替换，封存numeric没有运行。首轮对应最终247/228/252/229，当前对照未观察到单位收益，不外推所有均衡策略无效。

## 六能力与内容/停止核验

| 冻结指标 | run1 | 首轮 | 损失均衡 |
|---|---:|---:|---:|
| math exact /100 | 5 | 5 | 5 |
| reasoning exact /100 | 67 | 73 | 68 |
| chat exact /100 | 37 | 28 | **27** |
| essay rubric代理 | 73.76 | 73.30 | 74.34 |
| tools rolling全轨迹 /100 | 24 | 24 | 24 |
| cot exact /100 | 42 | 40 | 39 |

chat冻结门依然回归10点，不放宽为语义门。独立重读全部100条：19条基线exact丢失、9条新exact；相对首轮仅7条内容变化。57条事实/人设/基本数学题保持所问核心事实，14条exact丢失保留核心事实，但5条不确定/拒答行为无法认证严格等价。#8不再512上限重复，而以69字符短段落正常停止，但仍偏离玩具作文；#93计算式拒答有所改善，#71/#86意图错配仍在。不能据此说内容全面保留，详见gpu-balanced/chat-content-review.json。

作文实际停止：基线EOS89/换行11/上限0；首轮EOS4/换行30/上限66；本轮EOS3/换行30/上限67。恢复作文行损失权重没有观察到停止改善；两边原文均存在严重重复，原基线也不合格，rubric稍升不等于质量恢复。legacy truncated=0不可替代真实stops。该对照不支持把低作文份额定为唯一根因。

## 证据与结论

本地out/units-contract-20m-20261203/gpu-balanced：candidate-eval/{summary.json,raw.jsonl}、comparison.json、analysis-final.json、sampling-comparison.json、runtime-freeze.json、training-command.json、training.log、verify-{fp32,bf16}/verification.json。包含完整1152单位输出和600六能力对话（多轮全部assistant回合），无截断原文。root/candidate有正式名权重、同名meta和原xz压缩包。

代码、数据及数值执行检查通过；**模型能力验收失败，不能交付或部署**。chat冻结回归未消除、作文停止/内容风险、math/tools绝对门不足，单位来源抽样未到95%。按预登记有界修正到此停止，不开第三轮，不增加epoch或容量，不打开封存，也不以另一个权重补能力。

下一待验证假设仍是长生成停止/内容监督与数值生成阶段的独立问题；本轮未确定唯一机制或容量上限。原生产模型及配置未改变。

## 本地收口核验

已将146147116字节xz下载并无损展开为420794197字节JSON，实际重算SHA=aa71ff57d0655c3db0d82cf7235f4a6b4c86d3fbc78a2687bc565b645746586b，和远端run/meta相符。meta同时保留，未改变部署状态。

用本工作区原Go公共chat CLI一次加载候选，两个预先冻结的direct/trace用例之间/reset，贪心128字符上限：Go与PyTorch逐字相同2/2，且这两题均匹配gold。证据go-parity.json，Go退出0，二进制SHA6d62760a00a56c599ab35d6c1f5c4913706a95f48f90476d8996d8d59b68f59a。总117.88秒包含JSON校验/加载及两次生成，仅是兼容性烟测，不能据此宣称能力或生产延迟通过。

收口发现旧essay helper在不传字符limit时把legacy truncated固定成0，虽已有真实stops但会误导只读该字段者。在保留原评测器c655c4793d4eb488c5c9bc5b465c3274450879eb28d7f2db8d60bea724f8a003为reference/eval_units_contract.initial.py之后，修正当前脚本使用观测停止统计：分别记生成事件数、触及上限的对话行数，essay truncated据实际事件填充。先红后绿，并对既有300篇完整原文重统计，确认0/66/67。未重写冻结summary/raw、未重跑模型、未改变分数或门限。新评测器SHA=e5d08112594b6a8931dcbd37b6e1fa58b144e9d1560786bee60b84e511234ead。

最新Python检查32项，30通过、2本地torch跳过；实际FP32/bf16数值证明另存且通过。Go build/vet/test此前已通过，之后仅改停止报告，不改Go或训练/推理数学。最终acceptance.json明确rejected、deployment=false；没有第三轮或其他GPU更新任务。
