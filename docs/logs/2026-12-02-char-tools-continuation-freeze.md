# 2026-12-02 字符基础课续训与工具回放冻结

## 问题与证据

普通 20M 的 A 训练完成 10,000 步，在同一批 100 个工具对话上，整段轨迹正确数由 run1 的 98 降到 91，越过仓库约定的 5 点回归线。逐题检查发现后续乘法结果、天气城市和温度调用 JSON 出错。名字生成仍需单独训练。A 的正式输入定为 `mixed-2026-12-02-002857-binding-replay-foundation-10k.json`，SHA256 为 `680a14536608ccec7b19dd346351e3ea6964f42509d16e69436a7de05e02eac4`。这些错误的训练成因尚未确定。

## 数据处理

`scripts/freeze_char_tool_supplement.py` 遍历 `data/mixed-7m/v1/train.jsonl` 的全部 30 万个工具训练对话。它用原始任务或 kind、消息数、真实调用序列、条件分支和后续数字参数的位数分层，每个有可用对话的分层最多取 64 个唯一轨迹。去重时保留消息顺序和说话人，去除任务标签、空白，统一 Unicode 和调用 JSON 的键顺序。泛化文件只参与排除。同轨迹排除覆盖七份完整泛化文件（六能力及额外的 transitive）及原回放和增强回放，固定矩阵 600 题全数包含在排除范围。

最终从 29 个可用分层选出 1,634 条，全部消息与给定行号的原训练行一致。8、10、12 条消息的对话分别有 599、128、518 条。单回合普通天气、独立无调用和独立工具错误的可用唯一训练对话已被排除，原回放仍包含这些类别。每步另抽的六条按下表分配。各槽先随机轮换分层，再在每个分层内无放回随机轮换样本。

| 每步新增工具回放槽 | 可选独特轨迹 | 训练内容 |
|---|---:|---|
| 算术后续调用 | 407 | 重用前一次乘积，按门槛决定加法或乘法 |
| 三次算术调用 | 198 | 连续两次传递结果及生成最后答复 |
| 天气后续调用 | 192 | 切换城市及失败后改查 |
| 城市条件选择和跨工具问答 | 192 | 两城温度比较后选城查天气，天气、温度和时间连续调用 |
| 温度读取与比较 | 384 | 温度调用 JSON、前次城市和数值、比较、建议 |
| 其他工具与条件分支 | 261 | 单次加法、乘法、时间和雨天条件建议 |

语料 `data/multihop-six-replay/tool-supplement-v1/supplement.jsonl` 的 SHA256 为 `ca0dbad1b6b6f6d7e82a1b41ddb4e05243a6225cbdc8080c8294b37bc82d2d57`。同目录 `audit.json` 包含分层候选、排除计数和输入哈希。封存名工具仅返回匿名总数。四份字符训练文件已一次复检通过，补充工具文件也通过，匹配保留名字均为 0。增强回放使用独立审计的 `v2-public-info-proof/replay.jsonl`，SHA256 为 `fe7ffdded550c4fce87f3212bb23d9182d4cab5e6ad92cc29c601e2d635b2358`。其 reasoning 有 4,600 条，另外五项各 4,000 条。

## 续训合同

C-v1 冻结了普通 A 训练器和 60/40 的混合方案，归档在 `out/char-foundation-continuation-20261202-v1/`。A 的 7 点工具回归触发此次 C-v2 调整。C-v2 的训练脚本源自 A 归档中 SHA256 为 `a96eca8dc379d795cd9e5d8c3196c471a217fd531f20639ab61894d46c2683c5` 的脚本。普通 GPT、对助手全部输出及停止符的损失、每条对话的权重、微批梯度累积和 Adam 均沿用 A 的实现。

每次更新 120 条。66 条是按 45/25/5/5/8/6/2/4 选中的成对新课，分别为 echo、copy、identity、index、binding、partner、hops1、hops2。48 条从六能力按每项 8 条回放，另加 6 条工具轨迹。每步回放共 54/120，工具共 14/120。两套抽样随机数分别以 `42` 和 `42/supplement` 初始化。固定学习率 0.0001，总步数 10,000，250 步打印，1,000 步存档。计划新课总曝光 660,000 条，六能力回放各 80,000 条，补充工具 60,000 条。总工具曝光 140,000 条。新课各文件的实际行数、累计抽样量与相应 epoch，以及每个工具分层的实际行数和 epoch，由已完成更新计数写入中间及最终 sidecar。新优化器从 A 的已核验权重开始，`deployment=false`。

## 使用

唯一增量包 `out/char-tools-continuation-20261202-v2/char-identity-tools-continuation-v2.tar.xz` 为 2,882,620 字节，SHA256 为 `2392a7835f74c741a458ed3b89030446aac8280ee74d096ab5c5773930974b85`。包中提供普通 20M 可回载格式的训练器、启动及监控器、四份字符训练文件、补充工具对话、审计与锁定清单。已在机器上的 A 数据及评测包按锁定清单作只读引用。

```bash
A=/root/autodl-tmp/multihop-clean-20261201
PY=/root/miniconda3/bin/python
# PKG 指本包的新解压目录。NEW 指尚未存在的运行目录。INFO_REPLAY 指已审核的增强回放文件。
P="$PKG/run_char_identity_tools_continuation.py"
opts=(--a "$A" --char "$A/course/char-diagnostic-v1" --legacy "$A/legacy-size-info"
      --init "$A/out/binding-foundation-v1/candidate.json"
      --expected-sha 680a14536608ccec7b19dd346351e3ea6964f42509d16e69436a7de05e02eac4
      --replay "$INFO_REPLAY" --out "$NEW")
"$PY" -u "$P" preflight "${opts[@]}"
nohup "$PY" -u "$P" launch "${opts[@]}" > "$NEW.controller.log" 2>&1 &
"$PY" -u "$P" watch --out "$NEW"
```

`$NEW/training.log` 记录训练进度，`$NEW/train/` 保留权重及 sidecar。训练完成后，运行器用终态同一份模型依次评估开放字符 dev 和 echo 拟合控制、原训练语料四项拟合、伙伴检索、两套 graph 和两套 base/rename 对照、六能力矩阵、旧 size/info。六能力分别与初始化 A、原 run1 的同一套完整轨迹比较。旧 size/info 在同一程序内对照 A 和候选。完整逐题输出保存在 `$NEW/eval/`。评测中途失败可用同一组参数运行 `evaluate`，它重新验证每个已完成阶段的输出哈希，并将重跑结果独立保留。

## 验证与状态

从压缩包回读校验全部成员。随后在本机按 GPU 目录结构装配冻结引用，以实际 A10k 权重、其正式 sidecar、实际 24,600 条增强回放和真实补充语料运行完整 CLI `preflight`，退出码 0。验证了 31 个 A 文件、9 个字符诊断文件、8 个 legacy 文件、9 个包内输入和程序文件，以及初始化、persona 和回放。证据为 `out/char-tools-continuation-20261202-v2/local-preflight-evidence.json`。CPU 测试命令如下。

```powershell
python -m unittest discover -s scripts -p test_char_identity_continuation.py -v
python -m unittest discover -s scripts -p test_char_identity_tools.py -v
```

七项测试全部通过。其中两次独立重放 10,000 步抽样得到相同轨迹，并逐步核对 66/48/6、原六类各 8、六个补充工具槽各 1。两步临时 CPU 教具模型实际执行梯度更新，中间与终态权重可回载，曝光与日志正确。仓库的 `go build ./...`、`go vet ./...` 和 `go test ./...` 均以 Go 1.27.2 通过。此记录覆盖数据与代码和本机预检。正式 20M 续训、矩阵回归能否修复及复制能力提升，须见后续运行的原始输出。
