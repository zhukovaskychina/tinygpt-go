# 两跳答案版的名字隔离与数据对齐审计

日期为 2026-12-01（Asia/Shanghai）。

## 问题和根因

旧版单文件审计在 `data/reasoning-multihop-2hop-big/v1/eval-holdout.jsonl` 报出 35 个越界名字，同时给出 `violations=0` 和进程退出码 0。原始输出在 `out/multihop-clean-audit-v1/pre-fix-held.json`。旧实现仅用标签和组检查产生的列表决定退出码。跨池、重复题及非法名字被计数后没有纳入失败条件。每个文件单独检查也无法验证“熟名”是否实际在训练文本出现。

## 处理

- `scripts/audit_multihop_answer.py --pack` 逐行读取三个文件，独立从事实重算传递闭包，对照实际输入及监督输出。每组 base/rename 的有序事实端点与查询端点必须构成一致的新名字双射。检查每档独立场景数、SHA256、重复组/题、乱序后相同的事实场景，以及真实训练文本与两个评测集合的名字交集/差集；计入失败时返回码 1。
- `scripts/audit_train_eval_alignment.py` 解析明确的提示前缀，可识别带 F 序号的事实，核对实际 user 消息。全量按答案比较事实数、实体数、连通分量数、证据中出现的查询实体数，按 JSON 输出每项总变差距离（TV）。保留 0.05 阈值。
- `scripts/test_multihop_audit.py` 覆盖旧缺陷、实际曝光、结构相同且名字越界、同答案却不构成双射的换名、提示或监督错配、乱序复制证据、缺少评测场景、结构错位等。五项测试均通过。

## 证据

在项目根目录运行，下列命令以旧数据作为负对照：

```powershell
python -X utf8 -m unittest discover -s scripts -p test_multihop_audit.py -v
python -X utf8 scripts/audit_multihop_answer.py --pack data/reasoning-multihop-2hop-big/v1
python -X utf8 scripts/audit_multihop_answer.py --pack data/reasoning-multihop-2hop-big/v2-clean
python -X utf8 scripts/audit_train_eval_alignment.py --train data/reasoning-multihop-2hop-big/v2-clean/train.jsonl --eval data/reasoning-multihop-2hop-big/v2-clean/eval-seen.jsonl data/reasoning-multihop-2hop-big/v2-clean/eval-holdout.jsonl
python -X utf8 scripts/audit_train_eval_alignment.py --train data/reasoning-multihop-pool-hard/v1/train.hops2.jsonl --eval data/reasoning-multihop-pool/v1/eval-seen.hops2.base.jsonl
```

| 检查 | v1 扩量 | v2-clean 扩量 |
|---|---:|---:|
| 全包独立审计退出码 | 1 | 0 |
| 训练出现留出池名字（不同名字 / 端点出现次数） | 19,692 / 83,254 | 0 / 0 |
| 熟名新题中实际训练未出现的不同名字 | 132 | 0 |
| 生名新题中实际训练已出现的不同名字 | 636 | 0 |
| 熟名 / 生名评测独立场景（每组 2 行） | 100 / 100 | 2,000 / 2,000 |

v2-clean 的训练有 250,000 组、500,000 行，训练实际出现 810,915 个不同名字。两套评测各 4,000 行，熟名中出现 13,226 个不同名字，生名中出现 9,726 个。三个文件两两比较均为零组号重叠、零问题重叠、零事实场景重叠。三个答案的四个结构指标在训练与两个评测集合间均为 TV=0。历史硬负例负对照仍返回 1，“无法确定”的事实数、实体数、证据中查询实体数这三项 TV 均为 1。

原始 JSON 在 `out/multihop-clean-audit-v1/{old-pack-final,new-pack-final,new-alignment,hard-mismatch}.json`。新数据 SHA256：

| 文件 | SHA256 |
|---|---|
| train.jsonl | `67614dfc93858fa25f78e91cd0b3f6b1e5ed365353c6ac71c1931908991aca16` |
| eval-seen.jsonl | `598f67ddf91d6ed9bc8174f963d2ae0b03de6c05c25718a8c89dddce5af165ca` |
| eval-holdout.jsonl | `39b18e33b7503a8758039a286dd974e2ff6cfba9c85e642d6b159bb5ce63cb32` |
| train-names.txt | `a06551a3d440da7fa1960f6f9398aeed7c7d98e7c8dc57fe72a53552a8c4e994` |
| holdout-names.txt | `a075d2a690fc4367668e80543ec1adf004d777ea41dbee41a1b2c85738e615e3` |

## 状态与适用范围

已解决这份两跳答案版基线的名字隔离和训练评测结构审计问题。本记录没有使用检查点。新包所有“无法确定”题均恰好有一个查询名出现在事实中，“是/否”题均有两个。即使单独通过此次数据审计或之后在本包取得高分，判定模型能否处理两个名字都已出现的不可比较关系，仍需要独立的分叉或非连通场景评测。
