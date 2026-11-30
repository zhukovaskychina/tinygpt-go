# 2026-11-29 统一词表 v1

## 问题

现有推理检查点的词表只有 649 字（647 字符 + BOS/EOS），而项目自己的语料就用到 4,150 个不同字符。作文语料（北师大小学生作文 7,315 篇）单独就贡献 4,143 个汉字。用旧词表训练时，大量字符只能走字节回退或直接报错，模型**读不全自己的训练数据**。

## 根因

`data/reasoning-expansion/v4-all-kinds-v2/vocabulary.txt` 是从推理语料生成的，只覆盖推理任务用到的字符。角色、作文、常识三类语料从未参与词表构造。

## 处理

新增 `scripts/build_unified_vocab.py`，按固定规则构造统一词表：

1. 保留源词表 647 字的**原始顺序**（旧字符 ID 不变，这是"扩词表但保留旧权重"的前提）
2. 追加可打印 ASCII 32–126 与 `\t\r\n`
3. 追加六份语料中出现过、但原词表没有的字符，按 Unicode 码点排序
4. 不启用字节回退（当前语料已全覆盖，回退只会多 256 个无用 token）

输出 `data/vocab/unified-v1/vocabulary.txt` 与 `manifest.json`。

## 证据

| 项 | 值 |
|---|---|
| 源词表字符 | 647 |
| 新增 ASCII 与控制符 | 98 |
| 新增语料字符 | 3,437 |
| 总字符 / 含特殊标记的词表大小 | **4,159 / 4,161** |
| SHA256 | `1b75117f6c1ee5453ec51784660b57ff6ec42ac860d14c607c7107fd2f0f1d5a` |
| OOV（8 份语料合计） | **0** |

分来源字符数：作文 4,143、角色 585、常识 136、推理 61、阶梯数据全部命中。

生成命令：

```powershell
python -I scripts/build_unified_vocab.py
```

冒烟训练（确认管线接受新词表）：

```powershell
go run . train-chat -data data/reasoning-expansion/v4-all-kinds-v2/size-train.proof.jsonl `
  -vocab data/vocab/unified-v1/vocabulary.txt -persona data/persona/rabbit.json `
  -dim 64 -layers 3 -batch 8 -workers 4 -lr 0.0003 -seed 42 -steps 5 -alibi `
  -log-every 5 -save-every 0 -loss-samples 16 -out <tmp>
```

输出确认：`vocab=4161 parameters=943104`，训练正常推进。

## 遗留问题

**ALiBi 没有真正省下位置参数。** `NewGPT` 无条件分配 `Context × Dim = 4096 × 64 = 262,144` 的位置矩阵，开启 ALiBi 后该矩阵只是不被使用。因此配置 B 的实际参数是 **943,104**，而不是计划文档里写的 680,960。

回收这 262K 需要把位置矩阵改成"仅非 ALiBi 时分配"，这会改变参数布局，影响已有 ALiBi 检查点的加载（`parameterCount` 与实际权重数不一致）。计划把它安排在阶段 3 之前单独处理，并需要版本兼容方案。

## 状态

**已解决**（词表层面）。统一词表可用、OOV 为零、训练管线接受。

**未解决**（参数层面）：ALiBi 的位置参数回收，见上。

## 边界

本次只改变词表，**没有**改变任何模型权重、训练目标或已有检查点。因为词表变了，历史上所有分数（信息题 72.7%、大小题 37.0%、训练集 91.0% 等）与新词表下的结果**不可直接比较**，必须重新测量。
