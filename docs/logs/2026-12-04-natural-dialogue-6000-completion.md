# 自然对话 6000 目标批次完成

日期：2026-12-04。

问题：扩充更自然的普通多轮聊天。根因：旧记忆问答不能代替普通聊天。处理：教师自对话和自动机械检查，未做独立语义审稿。

证据：

```json
{
  "status": "complete",
  "started_at": "2026-12-04T11:10:22+08:00",
  "finished_at": "2026-12-04T14:22:57+08:00",
  "archive_sha256": "45c9ef40149c0c81acf72187da8975e91e9754ce04858cfcb49dfdaeefa93f16",
  "candidate_rows": 5872,
  "counts": {
    "dialogue": 5872
  },
  "local_candidates": "D:\\codex\\worktrees\\units-contract-20m\\tinygpt-go\\out\\gpu2-natural-dialogue-6000-20261204-v1\\collected\\normalized\\candidates.jsonl",
  "normalized_candidate_sha256": "9d92c243d7cdf61182365f8f5cf2cb9dc1da203e2562c94d8f934222803c5d0a",
  "original_candidate_sha256": "614788c8f2c90b49b239556af704a57b46579c12a2fda3cf000e5c7f63daa362",
  "normalization": "subject/category metadata only; messages unchanged",
  "student_training_started": false
}
```

状态：生成及下载完成；候选数量不代表达到目标数量或学生能力通过。未启动学生训练，最终词表编码和全局分区待统一执行。
