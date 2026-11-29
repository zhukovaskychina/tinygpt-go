# 单事实语义组采样对照 v1

来自semantic/v2；只改训练category。全部4912个问题、gold、消息、世界、ID、fold和词表不变。
信息六语义组各1/6期望采样，三标签各1/3；大小四组各1/4，标签是/否/未知为1/4、1/4、1/2。
使用已有Go均匀category→均匀行采样；category不进入模型输入，不是运行时路由。
主开发、辅助开发、内部留出、persona和assignment逐字复制。不是新语料或新盲测。
只有在当前冻结semantic阶段结束仍弱才按docs/reasoning-cohort-balance-plan.md训练。
新Adam固定1000更新，最后一个模型完整测评，不按中途公开开发挑选。
纯Go/C7/64维/最大4096/direct贪心32；禁止运行时求解或生成答案修复。
