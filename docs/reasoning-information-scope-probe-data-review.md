# 信息单事实公开范围探针数据审核

结论：**PASS（公开诊断数据合同）**。逐条独立枚举全部8个课程地点加 `OTHER` 的可能位置，核验48题的事实、否定与最终标签；未调用模型、训练或读取留出题，未发现需要修改的数据问题。

实际 cases SHA 为 `7344d6c4393d20bc35013846ca9ea632db69dccb23eebffb634094e1f53542e8`，本次审查的 contract SHA 为 `73c9841f71c10fafcf419778a32ca15ff6f43f8b40a537aba799eec0559f586b`。原 A4 manifest、训练文件、persona、C7 二进制与冻结 strict parser 的实际 SHA 均与合同一致。

每个原8 actor 的开发地点对 A/B 及训练地点0所取 C 均按 assignment 回查，C 均不等于 A/B。每个 actor 有三类各两个相反问句，完整48个 ID 和题面均唯一：

| 诊断类型 | 事实与查询 | 肯定 / 否定问句 gold | 行数 |
|---|---|---|---:|
| outside_candidates | 只能在 A 或 B，问 C | 否 / 是 | 16 |
| excluded_place | 不在 A，问 A | 否 / 是 | 16 |
| other_place_after_exclusion | 不在 A，问 B | 无法确定 / 无法确定 | 16 |

三类 gold 各16题；已知32题 support 为唯一实际事实且计数1，未知16题 support 为空且计数 null，没有伪造未知证明深度。题末位置/否定、消息目标和元数据一致；实际 allowed/excluded 重新组成的 `fact_scene`、`semantic_scene`、`root_semantic_scene`、`root_source_world` 全部一致。源父组、来源连通组及其他未声明变更字段保留原值，parent 场景用于原开发父组溯源。与已读取的原训练/开发完整问题均无精确重复。

实际模型 `f226cab1f3bf248c066e4c8d6a4380da2099e7cd9dfdec1292433613be7da01e` 与已完成阶段 summary 的预选500步完全一致；summary 记录500/1000同分并依较早步数选择。当前文件时间顺序为完成选择后创建探针合同，且本次审查时探针目录尚无 raw 预测产物，符合预测前锁定的当前证据。合同明确不以探针选模，使用 C7、greedy、32 token；后续执行仍应保持这些固定字节与哈希。

固定模型词表647字符加 BOS/EOS 共649、4096上限；含 persona 和完整协议文本零 OOV。最大训练输入90 token，完整含尾 EOS 序列91，gold 生成含换行9，小于32预算。

该包是已选模型的公开语义范围诊断，沿用既有内部开发父组并含既有事实，不是全球新盲测、独立留出或训练材料。每个查询仅一个事实世界，不能称为同查询三态反事实 triplets；应按三种诊断类型及类别统计。数据 PASS 不代表尚未执行的模型能力通过。
