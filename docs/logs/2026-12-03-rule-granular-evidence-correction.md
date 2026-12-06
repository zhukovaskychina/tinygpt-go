# 2026-12-03 规则库存的子格捷径与证据分级更正

- 日期：2026-12-03，Asia/Shanghai。
- 问题：独立复查指出，先前按shape或fact_count分别聚合的审计，掩盖了shape×fact_count子格内的已知捷径；不能据此将整个库存标为规则证据可用。
- 根因：数据在两个事实数/拓扑之间相互抵消了启发式准确率。源标签和闭包答案可以正确，聚合捷径低于50%却并不使每个子格都合格。我此前没有做这个交叉层级，`validation.json`的`rule_evidence_ready=true`口径过强。
- 处理：不修改冻结JSONL、manifest、历史validation或72M库存；新增离线 `scripts/audit_rule_granular_shortcuts.py`，逐行解析真实题目、输出、拓扑与事实数，按split×实际shape×事实数及每个存在的format子格统计八个固定启发式。报告通过manifest及三个reasoning文件SHA绑定冻结库存，拒绝hash不一致、拓扑metadata错配及覆盖输出。
- 状态：证据口径已更正；合法两事实任务保留基础训练用途，但全部排除出规则泛化证据。没有跑模型、训练或部署；数据门通过不是模型规则能力通过。

## 结果

真实子格而非聚合值：

| 两事实子类 | 主要启发式 | train准确率 |
|---|---|---:|
| path | query缺名则unknown，否则恒yes/no | 66.6667% |
| path | query缺名则unknown，否则按首次出现顺序 | 66.8607% |
| branch | 只看首边，否则unknown | 66.6687% |
| branch | 只看末边，否则unknown | 66.6647% |
| disconnected | 只看首边，否则unknown | 66.6647% |
| disconnected | 只看末边，否则unknown | 66.6687% |

opened-dev/sealed同样失败：path缺名66.6667%，首出现顺序dev69.4611%/sealed66.0679%；branch/disconnected首末边约66.47–66.87%。branch的首出现顺序在train50.3470%、sealed51.0978%，也如实列入失败项，没有只挑有利指标。

八个预先列出的基线为恒yes/no/unknown、首事实否则unknown、末事实否则unknown、缺query否则恒yes、缺query否则恒no、缺query否则按首次提及顺序。没有把闭包或连通分量求解器这种任务算法伪装成“模型已理解”的证据；也没有声称这八项穷尽全部捷径。

全部3/4事实的每个shape×split子格及每个存在的direct/proof格式子格，所列启发式均未超过50%；实际最大值与完整计数见JSON。它们只获得“可用于后续规则证据的候选子格”资格，不代表模型已泛化。

| split | 基础用途/排除规则证据的2事实行 | 3/4事实候选规则证据行 |
|---|---:|---:|
| train | 200,004（66,668个三态scene） | 399,996（133,332个scene） |
| opened-dev | 2,004（668个scene） | 3,996（1,332个scene） |
| sealed | 2,004（668个scene） | 3,996（1,332个scene） |

新报告明确 `whole_inventory_rule_evidence_ready=false`，每个两事实子格均 `exclude_from_rule_generalization_evidence=true`。旧冻结 `validation.json`中的true仅是历史错误分级，不再作为有效资格；不为改分数删合法数据、不重造或重训。

## 证据

```powershell
python -u scripts/audit_rule_granular_shortcuts.py --root data/rule-expansion-v1/inventory-v2 --out out/rule-granular-shortcuts-20261203
```

命令退出0；输出为 `out/rule-granular-shortcuts-20261203/granular-shortcut-audit.json`，内含完整分子/分母口径对应的rows与accuracy、实际标签分布、format子格失败项、manifest/历史报告/三个输入JSONL及审计脚本SHA。冻结manifest SHA仍为 `d4646648a16ffd9ef20d9a29f6724c6ab9f6f861c3adfba626f60d1b5acb5b4e`。

后续评测应分报训练拟合、新图/组合、新实体、整组三态、答案位CE和停止格式，并按此证据分级选择或分别报告子格；不能用全库存总分宣传规则泛化。数学库存本次没有重跑，其独立数值正确性结果与模型能力未验收的边界不变。
