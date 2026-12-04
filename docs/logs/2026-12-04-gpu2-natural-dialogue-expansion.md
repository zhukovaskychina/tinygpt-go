# 自然多轮对话扩量

- 日期：2026-12-04（Asia/Shanghai）。
- 问题：用户要求让对话更自然，并明确增加数据量。原 1200 段是固定记忆课程，不能当成已覆盖自然聊天。
- 根因：固定姓名/物品/约定反复提问，用户轨迹预先写定，缺少接上一轮实际回复的自然交流；扩大同一模板数量不能解决该覆盖问题。
- 处理：保留原记忆课，新建独立 `out/gpu2-natural-dialogue-6000-20261204-v1/` 和同名远端目录。目标 6000 段普通自然多轮，每段 4–8 个 user/assistant 轮次，共目标 36000 个 assistant 回复。30 生活主题 ×10 交流意图 ×10 限制条件对 ×2 推进方式；这是受控组合，不是 6000 个真实人类独立场景。
- 用户 actor 只生成当前用户话语，读取实际公开历史与私有创作卡；assistant 只看到普通 system 和真实公开历史，不看到创作卡、未来用户话语或 gold assistant。非复制完整教师对话、非每轮考记忆。允许表达感受、短建议、自然追问/转折/收尾，限制重复套话与连续列表。该数据归 ordinary dialogue 候选，不能重复计入记忆课程。
- 运行：2 号机独立后台等待当前五能力任务完成及 GPU 释放，再为本批常驻加载一次 Qwen3.5-9B；当前冻结任务无法热追加，故不声称两个任务共用同一模型实例。当前任务不重启、不改输入或源码。新任务 batch64、OMP1、actor T0.65 / assistant T0.55、每批原始输出/真实 token/EOS 留存；结束释放模型。
- 检查：无标签、角色、EOS、空文本、重复回复/套话/列表过密、保守上下文长度和完整轨迹；失败隔离。不新增人工或教师内容审稿，不能据此宣称语义自然度或记忆正确率已经通过。与总体普通对话 12% / 用户状态 10% 权重分开，未调整训练配方或启动学生。
- 证据：`source/check_history.py` 实际历史流测试，检查下一用户拿到真实上一 assistant、assistant 不见私有卡、坏标签阻止后续；输入与代码 SHA 由本批清单/运行元数据记录。
- 产物：远端 `/root/autodl-tmp/gpu2-natural-dialogue-6000-20261204-v1/driver.log`、`progress.json`、`outputs/{raw-generations,candidates,rejected}.jsonl`、`result-manifest.json`。本地自动收集记录另见 `collection-status.json` 与 collector 日志。新候选保留 `training_ready=false, deployment=false`，最终分组/词表编码待主任务。
- 状态：已实际排队；等待实际教师 pilot 与完成结果，不把输入数量当已生成/合格数量。

## 排队证据

- 2026-12-04T10:41:09+08:00 启动等待进程 PID 3899；日志已出现 `waiting_prior ... phase=bulk:cot`。此时 GPU 仍由原五能力任务使用，新自然对话没有抢占、重启或第二份并发模型。
- 输入 `natural.jsonl` 6000 卡 SHA `f2af19d1db7c9c77dea946aa57cdcfa8e202aeddea85bce21bfc6363b858e9dc`；payload SHA `c5e1be65ba537a9296f512bdcd7b60b19a06d51fd3bca411373bd3e3aa8826c6`，远端 sha256sum 通过。
- 2 项实际历史流与坏输出阻断测试通过；不是自然度或事实正确率验收。
- 本地隐藏收集进程 PID 71836 于 10:41:12 启动；首行 10:41:13 读到远端等待状态。完成后自动压缩、下载并核对候选 SHA；产物保存本地 `collected/outputs/candidates.jsonl`。原五能力任务的收集进程独立保留。
- 训练池归属以 `capability=dialogue` 为准；通用基类的默认 category 不作为科学知识分类证据，后续正式 pack 时需按 topic 统一普通对话 category，原始产物保留来源。
- 原五能力的完成时间估计不包括本批新增自然多轮；新批须看实际 user/assistant 双角色 pilot 吞吐后再估计，不能沿用原时间。
