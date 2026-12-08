# 有向直接关系伙伴检索的成组评测

日期为 2026-12-02（Asia/Shanghai）。评测样本于 12 月 1 日夜间冻结。

## 问题与处理

给定四条比较事实，目标是生成查询名字的唯一直接伙伴；有多个伙伴、没有该方向的伙伴或名字完全缺席时输出“无法确定”。原多跳评测器采用基本题/换名题和三分类答案。这里每个独立场景包含 7 个问题 × 3 个变体（原始、交换伙伴、反转单边）× 2 种提示（原生、带标签）= 42 行。

新增 `scripts/eval_partner_retrieval.py`。冻结阶段核对输入 manifest 的 SHA、独立场景数和行数，检查全套 42 个格位、原始与带标签成对一致、实际训练消息等。从排序后的场景 ID 中按固定 seed 无放回抽取，选中场景带齐所有变体。评测阶段直接复用 `eval_binding_multihop.measure_chunk` 的真实贪心生成、实际停止原因与 teacher-forced token CE，保留原始 token、生成文本、目标及所有分组字段。

指标单列人名正确、错误人名、弃答、非法输出/未及时停止，并分别报告 unique、ambiguous、missing-direction 和 anchor-absent、名字类型、原生/标签和比较方向。每个问题分别计算三个变体全对，原始与交换/反转变体的配对按“正确答案改变/稳定”拆开。每个独立场景同时计算原生 21 行、带标签 21 行、全部 42 行全对。token CE 仅覆盖开放答案本身，另报首答案 token CE。

## 证据

冻结数据位于 `out/partner-retrieval-eval-v1/`。原始包每个评测 split 有 1,000 个场景。seed 20261201 在 dev、holdout 各抽 **100 个独立场景**、各 4,200 行；不足 100 个场景的调用会明确标记为小样本。

| 文件 | SHA256 |
|---|---|
| selection.json | `6590f623ba57afebbcc83ea9e5df7a739ab43be36e4ea5a9bca54177d61234f6` |
| 冻结 dev.jsonl | `a21f9960c1aca140300372d1ffff6158fe98165badbdd7b1f6467bde2d2bd394` |
| 冻结 holdout.jsonl | `7603ca25be05c0ea4041e84610e3812aae4e7e274595ebb1097c7590d72b7b7b` |
| scripts/eval_partner_retrieval.py | `81422356b4c8adeb3098ab067d1fd8511ecfda94067f0b44a221992090391fcd` |

```powershell
python -X utf8 scripts/eval_partner_retrieval.py freeze --pack data/reasoning-diagnostics/name-partner-binding-v1 --out out/<new-selection> --scenes 100 --seed 20261201
python -u scripts/eval_partner_retrieval.py eval --model <checkpoint.json> --persona data/persona/rabbit.json --selection out/partner-retrieval-eval-v1 --tools tools --device cuda --batch-size 32 --out out/<new-evaluation>
python -X utf8 -m unittest discover -s scripts -p test_eval_partner_retrieval.py -v
```

两项回归测试通过，覆盖固定随机种子在输入场景顺序变化时仍选相同场景、完整性校验、变体变错时成组计分、实际截断与格式分别计数。随后用本机 CPU 版 PyTorch 2.15.0+cpu，普通评测入口加载旧信息传递检查点（SHA `f558c7124b661fd2f06dcc49142668b80b582f03fd67155251bc34c354ccca0d`），对一整个 42 行场景、12 token 上限做功能验证。42 个不同 ID 均输出逐题记录；所有样本实际换行停止，格式正确 0/42。组内有 20 行唯一伙伴、10 行方向缺失、6 行歧义、6 行锚点缺席。核对 raw SHA `446956b4cd321498ac76677f4d75d1c17f1bdbfb0b59c49cd546c3231df5fa14` 及全部逐题 token/正确标记一致。

原始 smoke 记录在 `out/partner-retrieval-cpu-smoke-20261202/`，对应冻结用例在 `out/partner-retrieval-smoke-selection-20261202/`。

## 状态

评测入口和固定 100 场景样本已验证。CPU smoke 的权重与伙伴检索任务不匹配，成绩只用于验证评测器实际行为。新训练候选在这两套正式样本的生成结果由对应训练记录汇报。
