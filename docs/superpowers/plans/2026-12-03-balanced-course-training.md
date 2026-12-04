# Balanced Comprehensive Training Plan

> **For agentic workers:** Use superpowers:subagent-driven-development for isolated data/trainer components, coordinator owns teacher GPU execution, final recipe and integration. No commits, production changes or deployment.

**Goal:** 达到作文/旧数据校对/比例曝光门后，训练并逐科验收一个约20M学生。
**Architecture:** 固定开源离线teacher批量生成与审稿→独立质量门→有限队列综合配方→权重/词表迁移→单学生训练→同口径六能力+绝对门。
**Spec:** docs/superpowers/specs/2026-12-03-balanced-course-training-design.md。

- [ ] 作文：按scope-v2完成>=6000可训独立作品及>=3000高年级完整习作，逐类报完整作文/写话/文书，不用片段派生凑数。2026-12-04用户明确变更：旧1939保留原messages，只核格式/编码、机械去重与来源分组，不再错字校订、润色、逐篇内容复审或反复交叉作为保留前提；原审稿照存且不冒全文优质认证。新蒸馏质量门仍按原任务。失败的9000及900事件计划不扩量；阅读/提纲/修订派生分原文计。
- [ ] 旧数据：识别真实普通对话与数学跟进、逐条规则/工具oracle、阅读支持/知识语义审稿任务；无法确认隔离，有实际审查清单。
- [ ] 规划工具：实际1–3步完整执行轨迹、追问/纠正/失败/无需工具、schema变化与独立oracle/mutation审计；明确wire协议和训练载体，独立记分。
- [ ] 教师：私有GPU环境、固定Qwen模型、批量生成/审稿、留raw与review；独立分层全文抽查，修复实际缺陷，不做无上限花费。
- [ ] 训练器：新有限分层队列/精确有效loss配额/逐样本曝光ledger；追加词表/position迁移及logit/梯度/Go一致性；不改Transformer核心。
- [ ] 正式课程：新冻结目录、所有选入/排除、明确subject与原文/事实曝光、>=40M内容、100%无CRLF/标签/OOV/context/泄漏门、完整320诗与基础算术。
- [ ] 冻结配方与基线：同一自然问答/语义和停止口径，基线原始输出+teacher/人工审查。
- [ ] 训练：仅通过门后启动20M档学生，固定日志/中间权重/完成元数据，六能力回归>5点先修再训。
- [ ] 最终逐科报告：代码与能力结论分开，未达标不叫可交付，不部署，单权重与SHA/meta交付。

Ledger: out/balanced-course-training-20261203/progress.md。

调度修订已获用户明确批准：推荐B固定能力损失权重、按库存分配每池样本数。新批准合同见../specs/2026-12-04-balanced-loss-finite-exposure-amendment-approved.md；原固定batch配额仅保留历史模式，新模式使用固定b_i=ceil(n_i/S)有限队列、每行w_i/b_i，resume_supported=false。正式S和数据/编码/基线门不提前通过，课程准备继续，implementation owner comprehensive_trainer。

最新用户覆盖：停止人工/教师逐篇内容审计、交叉审稿、反复修订和额外抽样/卡片全文近邻审核。后续直接复用常驻教师补既定数，按teacher-distilled-not-independently-content-audited机械准入；仅格式/标签/EOS/非空/去重/编码/拆分/统计SHA与数学工具离线oracle继续，旧内容审稿不再作数量前置门。详见../specs/2026-12-04-teacher-distillation-mechanical-admission-override.md。所有前文矛盾内容门以此用户覆盖为准；既有数量/比例/有限曝光/单权重与后续真实能力评测不变。
