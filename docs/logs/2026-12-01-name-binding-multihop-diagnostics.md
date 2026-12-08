# 名字绑定、反事实与 1–9 跳开放诊断

日期：2026-12-01（上海）。

## 问题与根因

已有两跳题中，“无法确定”的查询名可以缺席事实。三类题在名称出现或事实条数上有可观察的差异。单条准确率无法区分改名、找不到实体、把边读反、输出模板错误及真正的路径判断失败。旧通用生成 API 会省略停止符，单看返回文本还会把耗尽预算当成正常结束。

## 处理

新增 `scripts/prepare_binding_multihop.py`、`scripts/eval_binding_multihop.py`、`scripts/test_binding_multihop.py`。前者只离线生成与校验题面，后者复用现有 torch_gpt 的批量贪心解码器。每个场景有两条同长度但互不相连的链，所有事实乱序，比较的两个实际名字对每一种金标都在事实中出现。对一套事实问正向、反向、跨分量三个问题，再保留正向问法、原位置反转一条事实，1 跳从“是”变为“否”，≥2 跳从“是”变为“无法确定”。另有直接抄名、给宾语找直接主语、给主语找直接宾语。所有题的期望形式均为“答案：X。”。每个场景增加双射重命名整组。每个场景 7 × 2 = 14 行。

分三个名字条件：两个竞争名字没有共同字、同首字但非前缀、一个名字是另一个完整前缀。对所有序列，独立解析真正送入模型的字符串，重新搜索关系图、检查有效路径跳数与唯一直接邻居，验证反转恰好一条边和两种视图完全同构，检查每次出现的实体属于对应名字池。两个文件都是公开的开发诊断，train-pool 表示取自训练名字池的新题；是否在特定 checkpoint 的上游训练中出现须另查训练来源。

## 数据与证据

- 生成：`python scripts/prepare_binding_multihop.py --out data/reasoning-diagnostics/name-binding-multihop-v1`。目录必须不存在。manifest 记录 seed、脚本与两个原始名字表的 SHA256。
- `train-pool.jsonl`：4,536 行、324 个场景、7,747 个实际名字，SHA256 `7f4609c5950eedddc562531d0c03bf82619d01282daba2a4f2d16a6e67ed6fb4`。
- `holdout-pool.jsonl`：4,536 行、324 个场景、6,125 个实际名字，SHA256 `c575f8bd1e7245a655982f89578bbcbbf8b2acd370eb257c17f160731c73c55e`。
- 每套逐档 1–9 跳、每档三个名字条件、每条件 12 个场景。两文件使用的实体交集为 0。用 run1-full 的实际词表逐字核验，所有问题的未登录字数为 0。
- 留出名字池总共只有 6 对满足“完整前缀”。在开放诊断的 648 行留出抄名任务中，有 210 行题面重复。汇总中另给去重抄名结果。每种关系/主宾语任务内部本次均无重复题。前缀子项不能推广到任意前缀实体。
- 三分类答案位在教师强制输入“答案：”后，对三个首字“是/否/无”的 logits 重新归一化并算自然对数 CE；另存金标路径每个 token 的全词表 CE，包括完整换行、换行后的 EOS。严格正确需正文 token 完全等于金标且实际停止为换行或 EOS；耗尽预算、缺标点、额外 token 都失败。
- `summary.json` 中的 `groups` 给出同一场景三态全对、跨重命名六行全对、单边反事实两题全对、抽取六行全对，按跳数与名字条件划分。外部两视图数据使用 `--pack paired`，该格式只报告实有的成对正确率。所有任务保存 `inputs.json`（模型、persona、代码和数据的 SHA256）、`raw.jsonl`（逐题原文/输出 ID、实际停止原因与金标 token CE），及含 raw 哈希的 `summary.json`。

```sh
python scripts/test_binding_multihop.py -v
python scripts/eval_binding_multihop.py --model <checkpoint.json> --cases data/reasoning-diagnostics/name-binding-multihop-v1/holdout-pool.jsonl --persona <persona.json> --tools tools --device cuda --batch-size 32 --tokens 64 --out <new-eval-dir>
```

`--groups-per-cell 1 --hops 2` 是每种名字条件取一个完整场景的冒烟模式，不能作为全量成绩。正式训练仍需按项目规范单独跑六能力矩阵，并在合格候选上另做冻结、未参与调参的留出测试。

附加实体曝光审计可用 `--groups-file` 选择完全符合字面新名要求的场景。清洁两跳训练和最初 run1 混合训练均未字面出现的场景有 90 个，仅以清洁两跳训练为参照有 110 个，仅以 run1 为参照有 263 个。清单和冻结哈希见 `out/held-name-exposure-20261201-v1/strict-cohorts/`。检查时也从实际事实中还原两条链的源端点，两个文件各 648 个视图的竞争名字字形全部符合标签。

## 状态

数据与严格判分已实现；本工作没有训练 checkpoint。能力结论以每个候选的实际评测产物为准。

2026-12-02 本机 CPU 验证：`test_binding_multihop.py` 两项通过，Oracle 样本覆盖真实换行/EOS、正文已完整但被 token 上限截断、三类答案位 CE。兼容外部 cohort 汇总的三项回归测试通过（缺失新增的终态答案字段时由 raw 重新解析）。用 `run1-full.json`（SHA256 `d3f19ca27bf0cb08d27ec8844d7ee2e194a439cbc25dc1e5577af0f7ef6b422e`）对一个 14 行开放场景跑完整 CLI。14/14 正常换行停止，严格答案格式 0/14，容许解释并仅比较末尾答案时为 2/14。对同一权重、同一角色前缀和首题，Go CLI 与批量 PyTorch 输出逐字一致：“推导：大小关系可以逐步传递；答案：是。”。逐题结果在 `out/binding-multihop-go-crosscheck-20261201/torch/raw.jsonl`，SHA256 `fb3f2d9efbbf63e2122f10b3cfc65e634c784e79581884191f02e90ba940fbfd`。仅一个场景，用于判分器及提示词对齐冒烟。

