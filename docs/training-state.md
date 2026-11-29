# 权重恢复和真正续训

`checkpoint.json` 保存模型权重、结构和词表。推理只需要这些内容。Adam 训练还依赖每个参数的两个历史量：`m`（梯度的滑动平均）、`v`（梯度平方的滑动平均），以及更新次数 `step`。只恢复权重后重新创建 Adam，下一次更新就与原来连续训练不同。

现在 `train-chat` 有两种明确行为：

- 只传 `-init`：以已有权重开始新的实验，Adam 与抽样重新开始。
- 加 `-resume-state`：恢复权重对应的 Adam 和抽样进度，继续同一个实验。

例子使用当前三层64维模型；输入数据、seed、LR、batch和workers应与之前记录一致：

```powershell
.\run.ps1 train-chat -data data/reasoning-expansion/v2/size-train.direct.jsonl -init out/reasoning-4k.json -tokenizer-from-init -dim 64 -layers 3 -batch 8 -workers 4 -lr 0.001 -seed 42 -steps 500 -save-state -out out/example-step500.json

.\run.ps1 train-chat -data data/reasoning-expansion/v2/size-train.direct.jsonl -init out/example-step500.json -tokenizer-from-init -resume-state out/example-step500.json.adam.json -dim 64 -layers 3 -batch 8 -workers 4 -lr 0.001 -seed 42 -steps 500 -save-state -out out/example-step1000.json
```

第二条增加500次更新，总更新次数达到1000。`-save-state` 保存每个快照及最终模型的 `.adam.json` 配套文件，原有推理检查点格式不变。聊天服务不会加载优化器，也不会在回答时更新这些权重。

抽样进度同样重要：本项目每条训练样本先随机选类别，再随机选该类别中的一行。恢复时按原来的数据顺序和界限重放已完成的抽样，所以下一批样本也一致。这个重放的启动成本随已完成更新数与batch增长；当前教学规模可接受。

恢复前检查配套权重的SHA256、原始语料和角色资料字节、seed、batch、workers、学习率、答案权重及结构/精确词表。状态中的动量数量、有限值、二阶动量非负、计数与版本也会核对。文件改了却继续套用旧动量，会明确报错，不会静默变成新实验。更换课程语料需要另行设计；不能把换数据的 `-init` 宣称为精确续训。

实际回归已验证：连续4步与2步＋保存恢复＋2步的权重和Adam文件逐字节相同，再继续第5步仍相同，下一批样本也相同。覆盖了批量、多个梯度工作线程和v2字节回退词表。该证据来自本机；未据此保证不同Go版本或硬件的浮点结果逐字节一致。

模型与状态是两个文件，不能成为一个文件系统事务。实现先暂存并用发布锁防止两位写入者交错；若进程在两次rename之间被杀掉，哈希不一致会拒绝恢复。保留每对文件一起移动；发现残留锁时先确认原发布进程已退出，再处理自己的实验文件。

读代码可从 `train.go` 的 `Adam.Step`、`training_state.go` 的状态校验与抽样重放，以及 `chat_cli.go` 的恢复分支开始。状态恢复只改变如何继续优化，不替模型计算任何答案。

## 可选的类别决策损失（2026-11-28）

`-decision-loss-share 0` 是默认值，保留原来的监督token平均目标。实验参数例如 `0.5` 时：`L = 0.5 × 首个类别token的交叉熵 + 0.5 × 其余监督token的平均交叉熵`。多轮中各轮首决策平均分配前一部分。是、否、无法确定的决策系数相同，不再受标签长短影响；格式、换行和EOS仍受监督。它只改变训练梯度，不在生成时选择标签或补写答案，尚需独立实验判断能否改善准确率。

启用时只接受答案字段为“是/否/无法确定”的规范助手目标；拒绝填充空白、首字走字节回退或非类别对话。不能与非默认的 `-final-answer-weight` 叠用。角色、作文、BELLE等普通生成训练保持默认0。

新保存的Adam伴随格式为版本2，必含 `decision_loss_share`。旧版本1仍可读取，按share0解释；改变该目标会拒绝精确续训，必须明确开启新的实验。模型checkpoint及词表格式没有因此改变；旧程序无法读取新伴随格式时应明确拒绝，不要手改版本或删掉校验字段。
