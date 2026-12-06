# Comprehensive Natural-Language Curriculum Plan

> **For agentic workers:** Use superpowers:subagent-driven-development for independent components; no GPU/model updates in this preparation phase.

**Goal:** 纠正综合课程入训清单与自然问答合同，完整收录固定版唐诗，提供可检查的统一数据候选及诚实开训门。
**Spec:** docs/superpowers/specs/2026-12-03-elementary-comprehensive-notags-design.md
**Constraints:** 不覆盖冻结输入、不部署、无运行时题型路由；任务标签只存在元数据。词表/context缺口不能靠丢诗或截断隐藏。

- [x] 来源审计：真实课程子类、重复/标签/来源/诗歌及基础算术覆盖，定位薄弱科目。
- [x] 全量唐诗构建器与测试：320条来源全保留、自然问答、简体、全文和版本/词表/context审计、逐篇验收。
- [x] 共享无任务标签合同与评测默认策略，历史keep显式可重现，所有用户轮测试。
- [x] 构建统一混合候选：来源可追踪、各科不被单位挤占、基础算术必含、去重/质量/泄漏检查、词表追加、manifest与readiness。最终v3；候选not_ready，未宣布完整小学课程合格。
- [x] 独立整合审查与相关测试、Go常规检查；在docs/logs写本次问题/解决/未解决/证据，不开训。最终v3数据完整性通过，语义/课程/模型能力仍not_ready。
- [x] 用户补充的多轮检查：实际回放/主池/最终候选的轮数与唯一场景、历史依赖/更新/指代和角色、掩码/EOS/context、滚动场景验收合同与侧聊失败记录归档。最终多轮内容未改变，12项增量核对通过。

Ledger: out/elementary-comprehensive-20261203/progress.md。恢复时先读，避免重做或误启动训练。
