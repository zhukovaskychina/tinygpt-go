# 2026-12-04 v10 当前 97 题文配对与 17 改稿联合独审

问题：root 为当前 97 正文写自然学生问题，其中 80 正文有先前非作者审稿，17 root 改稿尚无独立内容裁决。需要一遍读实际问题和全文，同时读 17 原/新/卡/ops，不能把已有正文 A 替代新题文匹配，也不能由编辑者重新批准自己改的 13 正文。

输入：`data/balanced-writing-v1/body-batch-v10/natural-query97-candidate-v1/pairs.actual97.candidate.jsonl` SHA256 `691c8317f0e304e4489fd8062755fce2dc414dc8b350c6fdd3fe4dfc113d19ba`。17 编辑源 `451-500-root-editor-v1/edits.actual17.candidate.jsonl` SHA256 `c637c1a3b62f7b020893414030b56e178d7c0d6ada8a6403a4680078860a23c7`。

根因与处理：按 50+20+27 批次逐条完整读完 97 个实际问题与正文。前 37 原稿、root 后 30 原稿和我编辑的 13 只引用各自先前正文批准；13 的非编辑者 root 收据精确绑定 `5375015f3c0dc725595bd7d3789b171dae47862bb026742b44a3f17d3e7520b9`，新记录正文裁决为 `prior_independent_approval_only`、`new_body_semantic_verdict=null`。这 13 的新问题由 root 写，本审只做非问题作者配对判断。

实际结果：97 联合记录 96 accepted / 1 minor（433）。433 新问题指定《古城墙脚下》，正文“目光越过高高的垛口”“站在转角的高处”，实际是城墙高处步道视点。建议仅把自然问题改为沿古城墙步道看风景，不改正文、不判成科学失败。未编辑作者稿或新问题。

17 改稿已全部由非编辑者完整独审，均 body accept，保存独立 11 rubric 和逐字证据，不是仅 diff/机器通过：

- 451 补主动举手再受邀；455 从脚边滚球改身前轻抛及自然“来了”；457 等候/系鞋带旅人角色分清；459 保留观察虫与画稿；460 邻居位置不再在夜空。
- 461 实际读到样本册描写而非现实触故事内物、先前误解时间线；464 可成形糕料入模，去米浆浸润决定光泽的未核机制。不强加所有糕点相同工艺或新的食品门。
- 472 去浑浊却清澈与油菜树；473 多数落叶避免全落尽后仍落叶；474 去风吹半世纪导致石桥歪的因果；477 时刻牌发车字不再当指针钟；479 黑板粉笔与引号统一。
- 483 奶奶先返回屋顶后收桥，是明确公开的源卡行动桥接；487 司机停车后休息；488 半天至中午与计划一致；492 看护下识别池壁终点、不再闭一眼看水底牌；495 小提琴主角拉响琴弦。

15 读后感全部实际全文阅读：426/427/456–462/495–500。问题明确给原创梗概且允许一致细节展开，现实读者翻页/重读/合书与角色行动分开；仿佛成为朋友、花眼神等按阅读感受和拟人，不硬判现实穿越或植物科学错误。原稿和改稿中未来计划与已发生动作分别读，不因为正文有获准 system 就批准。5 文书全部读字段，405 新题已明确十一点回社区门口原集合地结束，与现文相符。原隔离父 0468/0487/0489 仅按 ID 排除，未重读或带回。

证据目录 `data/balanced-writing-v1/body-batch-v10/natural-query97-joint-independent-v1`：

- `reviews.actual97.joint.jsonl` SHA256 `c9e10f9f78693c93098a9dea5880e3a97d82197af40351fa467b8d35b3805d03`。
- `reviews.edited17.joint.jsonl` SHA256 `0a1c2dcc23ed068168ab1f9c9ba668b396e272a40231d4c59595a69b0c6f7c13`，是同 97 记录中 17 的可复用视图，不增加 17 父。正文判断在 `body_review.decision=accept`，附完整 root 原/改/卡/ops 与源文件/规范行 SHA。
- `summary.actual97.joint.json` SHA256 `4f692c5f8d24247a53174f23240cc5066db391b534e8e0883832111343542d21`；index SHA256 `d36fddb2f0c2ba62a5ea9854960ebcc71be18cb18a734f67e9ed9b94ccc621f1`。

复现：`python scripts/review_writing_v10_joint97.py` 首次绑定；三份 `review_writing_v10_joint97_notes*.py` 仅写实际阅读批；`python scripts/finalize_writing_v10_joint97.py` 严格唯一 97 行、17 正文与 80 引用。核原始 raw/job、prior approval 文件/行 SHA、parent/query/raw/derived/messages SHA，17 操作 count/前后 SHA/完整 unified diff，六任务标签和 640 持出名零命中，逐字 evidence offset 和 rubric 完整。五份脚本 py_compile 通过，无 GPU/模型加载或 Go 训练推理路径更改。

状态：本联合审完成，433 问题修改仍待非作者审；17 新版正文候选接受不增加原稿全通过数字。AI 代理全文审不是专家或学生评测。0 新父、未自批自身 13 改稿，`training_ready=false`、`deployment=false`；最终 Go 编码、学生停止、全局近重复、split、独立情节数和预算未由本记录放行。
