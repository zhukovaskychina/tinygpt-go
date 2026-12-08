# 姓名字符在单个注意力头输出中的可读性

日期为 2026-12-02，上海时间。此次使用既有 B 权重进行 CPU 测量，并为后续实验提供独立训练入口。

## 问题

B 用正确实体位置监督第 7 层第 0 头，位置从零开始计数。该头在普通完整前缀中对准抄名题首字 100%、后续字 97.8%，角色题相应为 90.0%、90.2%。模型在相同训练源上仍只生成 4/600 个完整正确姓名。此次检验，即便把它指向正确来源字符，单独读出这个头时模型能给正确字符多高的概率。

## B 权重实测

普通 B 权重 SHA256 为 `2b8ce0bde79ba4bf74b7f4b56e5c1dffadf8f469cfabe9201e9d28c91f7ec7ed`。完整读取冻结的 100 个训练文件场景、600 行、1,656 个回答字符。字符均使用此前真实回答作为前缀，在 4,161 个词表项中排名。

| 输入到输出层的向量 | 字符 top 1 | 金标排名前十 | 金标中位排名 | 平均全词表 CE |
|---|---:|---:|---:|---:|
| 正确来源字符的 V，经选中头的 O 列 | 0 / 1,656 | 20 / 1,656 | 1,577 | 12.958 |
| 正常注意力加权后的该头向量，经相同 O 列 | 0 / 1,656 | 17 / 1,656 | 1,599 | 12.847 |
| 普通 GPT 最终残差流 | 96 / 1,656 | 194 / 1,656 | 459.5 | 7.227 |

三种读出均使用 B 自身最终 LayerNorm 的权重、偏置和词表投影。正确来源向量单独读出的首字 CE 为抄名 11.274、角色 11.758，后续字分别为 13.626、13.714。普通 GPT 的 1,656 项 CE 已与既有 GPU 拟合探针逐项核对，最大绝对差 0.00002861。

因此，就这个头而言，定位正确的位置还没有产生能被原最终词表投影直接读为正确字符的信号。孤立头读出省略了残差、其他头和后续块；这些测量不能判定该头是否以其他表示参与正常预测，也不能证明它是唯一故障点。

## 训练侧处理

新增 `scripts/train_name_value.py` 与 `scripts/name_value_identity.py`。每个已验证实体字符使用原始模型算出的 V 投影，从所选头的连续特征段取值，乘对应的 `block.out.weight[:, start:end]`，经模型的最终 LayerNorm 和词表头计算全词表交叉熵。普通 GPT 的 V、O 和输出投影没有线性偏置，最终 norm 的 gamma 和 beta 实际参与。实现可保留词表头的原生偏置；为防止错误地将共享 O 偏置摊给单个头，如果其他模型具有这种偏置，入口会报错。

金标是完整实体提及中同一字序的字符，并与用户证据和正常 teacher-forced ID 逐项校验。一个字符有多个完整提及时，对各提及的交叉熵均匀平均，再对一个名字的字符平均。所有适用训练行的辅助项求和，由既有训练器除以完整优化批次行数；回放、未知标签和无结构样本只贡献已开启的标准语言项。监督不通过改变 QK 概率来选择某个正确提及。`--value-identity-weight` 与 `--attention-align-weight` 分别控制 V/O 和 QK 项，`--lm-weight 0` 可做纯辅助消融，默认保留标准 CE。日志分别保存未加权的三项、有效行数、字符数以及完整提及的字符总数。

正常训练的 V 可以来自 bf16 前向，辅助 O、最终归一化、输出投影和归约至少使用 float32。复用普通 GPT 的现有参数，仅训练和离线诊断期间注册钩子。标准生成、推理器、输出 checkpoint 结构保持原有合同。

## 证据与复现

```text
python -m unittest discover -s scripts -p test_name_value_identity.py -v
python -u scripts/probe_name_value.py --model B.json --selection out/mixed-training-fit-frozen-v1 --persona data/persona/rabbit.json --out <new-probe> --device cpu --cpu-threads 4
python -u scripts/train_name_value.py <原课程训练参数> --value-identity-weight W --attention-align-weight Q --attention-align-layer -2 --attention-align-head 0 --lm-weight 1
```

新增三项 CPU 合成测试覆盖显式全宽单头 O 对照、双完整提及/不同名长的手算损失、非恒等 gamma/beta 和词表偏置、bf16/float32、V 行和 O 列的梯度、最终输出层梯度、回放排除和独立开关。一优化步测试表明，两项辅助均为零时的 checkpoint 与标准训练逐字节一致；仅启用 QK 时与原 QK 实现也逐字节一致。开启 V/O 后仍能由普通 GPT 加载。

探针原始文件 `out/name-value-probe-b2k-cpu-v1/raw.jsonl` 的 SHA256 为 `73b817a5e5f5ffd3497edaf6025bf8e82215187d2df53a1fe9a1f908b313396c`，同目录 `inputs.json` 锁定模型、persona、题面和实现；`summary.json` 含各题型与字序的分母。可运行的训练代码压缩包 `name-value-training.tar.xz` SHA256 为 `78e39d813e7d9ce2ee8e4309c016596cbd47b0c706ac7e06956ac44855251906`。本次没有启动 GPU 或在真实研究权重上训练。实际干预效果及六能力回归仍需同批次控制对照。
