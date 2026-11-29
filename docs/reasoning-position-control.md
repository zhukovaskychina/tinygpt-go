# 位置表示与初始化对照（2026-11-28）

范围仅大小比较、信息不足；这是假设检验，不是已证明的位置编码缺陷。已有覆盖、决策损失、名称缩短、去否定课程均未学会完整反事实关系。训练不碰留出集，旧服务、C7 二进制与模型不变。

## 实现契约

- 可选 Config.ALiBi，默认 false，默认训练轨迹和检查点字节保持不变。
- true 时不加绝对位置表，在 softmax 前加入每头 `-slope*(i-j)`；四头斜率 1/4、1/16、1/64、1/256，支持作者非二次幂算法。依据作者参考实现：https://github.com/ofirpress/attention_with_linear_biases 。
- 保留原参数分配和随机数顺序；位置表存储但不用，梯度为零。基线493568存储参数，ALiBi231424活跃参数，不能称为活跃容量完全相同。
- checkpoint v1/v2 已分别用于字符/字节回退；ALiBi 一律用独立 v3。v3 必须启用 ALiBi；v1/v2 禁止启用。旧二进制必须拒绝 v3。Adam companion 不变，仍绑定 checkpoint SHA 和训练配置。
- model-init 从模板取配置/词表，默认全新随机权重；显式 copy-weights 才复制全部原权重，再切换位置模式。所有输出独占新建，不能覆盖模型，无 Adam 继承。
- train-chat 每段显式传 ALiBi；标量、融合及 KV 方程一致；规则求解不进入推理。

## 验证和预先声明

先通过手算距离偏置、标量/融合前向反向、有限差分、KV/滚窗/4096上限、版本拒绝、默认旧二进制轨迹、精确续训和 no-clobber 检查，再构建新文件 out/tinygpt-alibi.exe。

先对信息 V5 symbolic step1（768/384）做初始化/位置控制：旧暖启动 learned 已完成3000；新随机 learned 与新随机 ALiBi 用相同seed42、相同分配顺序与非位置权重。其他配置固定3层64维4头/649词/4096/B8W4/LR.001/decision share .5，每500更新测训练和开发，最多3000，沿用旧runner停机和开发选择规则。只在开发集有实质改善后延伸大小比较或课程；不因差结果改判分。未训练前也保留 warm-copy ALiBi 的可选转换能力，但不把它与 fresh learned 混作单因素对照。

最终同时报告严格自由生成、每类召回、同题换事实三态全对、同事实换问题全对、父组全对。训练损失、工程测试通过或单个类别改善均不能替代推理验收。新数据/模型初始化会改变样本难度或优化条件，必须明确。

## 实际启动及工程验证

独立审查 `reasoning-alibi-review.md` 通过；九项专测（含真实旧binary拒绝v3、默认轨迹完全一致、4K/滚窗、精确续训）通过，完整Go测试和vet通过。新binary SHA256 `9cd0dff6b03a32229cc7c1633082051134e22b9e5b3c0c4b25e596b9af0bb14c`。独立版本runner `scripts/train-reasoning-position.ps1` SHA256 `cb9a2d4433e6fc463cbed12881df08ef12ae94166ada1495de73fc77634a7827`；原runner不改。

04:40:48（UTC+8）实际两臂启动，parent learned82748 / ALiBi87964，详见 `out/reasoning-expansion/position-v1/jobs-pwsh.json`。初始化逐项核对所有存储权重一致，`init/verification.json` 存双方哈希。最初使用WindowsPowerShell的进程在Get-FileHash预检失败，未运行任何训练；保留 `jobs.json` 与失败日志，实际使用PowerShell7重新启动，两个失败启动不算额外训练臂。

受保护模型哈希核对仍一致 `out/alibi-preserved-model-hashes.json`（原登记8项，实际7个不同路径，其中reasoning-4k重复登记）；旧角色服务8080仍提供原检查点。此节只记录工程和启动状态，成绩需由实际逐题生成报告另行确认。

## 收尾结果

两组均3000步预算停止，选中fresh learned2500训练512/768、开发187/384；fresh ALiBi2000训练490/768、开发209/384。两选中模型最低类别召回0，同问三态全对0/128，完整父组0/32。工程实现验证通过，推理基础验收未通过。完整状态/逐题/分层报告 `.superpowers/sdd/reasoning-v3/position-v1-runs.md`，曲线已以18个实际检查点更新。

此位置分支不扩大训练或迁移到大小比较。后续用原C7/原初始化独立检验事实监督，见 `reasoning-proof-supervision-control.md`，不把它当作ALiBi已奏效的延伸。
