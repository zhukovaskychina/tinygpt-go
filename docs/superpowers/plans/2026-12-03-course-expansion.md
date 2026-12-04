# Course Expansion Implementation Plan

> **For agentic workers:** Use superpowers:subagent-driven-development for independent dataset builders; coordinator owns integration. No training, commit, deployment or frozen-file overwrite.

**Goal:** 补四类薄弱课程，并扩大可校验数学/推理唯一库存。
**Architecture:** 独立builder/validator输出同一dialogue schema，协调者按内容和来源整合到新版本，保留全量库存与候选训练清单的区别。
**Tech Stack:** Python标准库、JSONL、SQLite，原Go/模型不改。
**Spec:** docs/superpowers/specs/2026-12-03-course-expansion-design.md。

- [x] 用户状态课程：最终clear-coreference-v4，150k源场景、147359实际入选；13族×4桶。控制集单独修至user-state-controlled-v1，旧全局替换缺陷不进入最终评测入口；不宣称所有自然聊天覆盖完整。
- [x] 作文：reviewed-v2，全候选74作品、实际train59作品/77行，6×6格覆盖；未审BNU隔离。补充模块完成，仍不是大规模优质作文库存充分或旧作文全合格的证明。
- [x] 数学/推理：inventory-v2各600k源train；实际数学599997、推理600000入选。独立重算；两事实捷径只作基础数据，三/四事实限定证据；5004分因子诊断仅相对新源，不声称全局盲结构外推。
- [x] 知识：最终knowledge-course-v4仅6752源直接题分组，train5445；错误解释隔离。character-knowledge-v1新增11052属性事实，curated-knowledge-v1新增84，非完整官方年级课表/全量科学正确认证。
- [x] 整合：elementary-expanded-v1冻结1821734行/128304350内容字符，8明确来源全局交错。输入快照、SHA、640名字隔离、除法余数底层事实筛除及词表/context报告完成；仍是大候选库存，采样/损失配方未通过。
- [x] 独立交叉审查/最终stream验证及57相关Python tests、Go build/vet/test通过；docs/logs留档。本轮未训练/部署或修改权重，training_ready=false。

Ledger: out/course-expansion-20261203/progress.md。所有执行者仅写自己负责的新脚本/数据/日志，独立接口稳定后协调者整合。
