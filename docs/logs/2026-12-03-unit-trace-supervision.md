# 单位推导监督：6–15 trace → 16–25 迁移

## 日期

2026-12-03

## 问题

基础 facts 已能记住 48/48，但 6–15 迁移仍以数值错误为主。按“只改一个因素”，给 6–15 加入“单位关系 + 乘除步骤 + 答案”的推导监督，并另建 16–25 未见迁移集，检查是否能从 trace 拟合迁移到新数值。

## 数据与设置

- 推导训练：`data/units-elementary-trace-6-15-v1/train.jsonl`
  - 384 行，值 6/7/8/9/12/13/14/15，24 个单位对，双向；
  - SHA256 `9a822e75b6a1c2459072b4875012df3d2fc29f4e2f3bc10d319e56840e69ea5d`；
- 新迁移：`data/units-elementary-trace-6-15-v1/transfer-16-25.jsonl`
  - 480 行，值 16–25，target 为 `答案：...。`，不参与训练；
  - SHA256 `c72546d0e43e380b1c1ed5c886c2dcc7c4484577355f69994d5269965c66f0b7`；
- 合并源：`simple-facts-direct`（145 apply + 48 direct facts） + 384 trace = 577 行，SHA256 `984e2a283f5d06d1643257334745447e832dc2a7147e3423a9cb168b857ec08e`；
- mixed 源不变，simple/mixed 配额保持 D 的 2,600/17,380；
- run1 初始化、replay v1、batch 60、lr 1e-4、bf16、seed 42。

两档预算：

| 运行 | 步数 | simple/mixed 配额 | 检查点 |
|---|---:|---|---|
| T555 | 555 | 2,600 / 17,380 | `/root/autodl-tmp/unit-course-probe-20261202/trace-out/candidate.json` |
| T1111 | 1,111 | 5,200 / 34,796（2×） | `/root/autodl-tmp/unit-course-probe-20261202/trace-fit-out/candidate.json` |

T555 SHA256：`7ca05bc2c8e9cecbef5e1fa2cdddb817b1900b9521ac072a6c14c3b342bc30f3`；
T1111 SHA256：`d8aef6aff6a0298aea5881ce0af477698954c2b041528a3053f439c5f955f32c`。

## 证据

### 训练拟合

| 运行 | apply | fact | trace | 总 |
|---|---:|---:|---:|---:|
| T555 | 119/145 | 38/48 | 254/384 | 411/577 |
| T1111 | 142/145 | 47/48 | 347/384 | 536/577 |

T555 的 trace 只有 66%，还不足以判断；T1111 的 trace 到 90.4%，训练行已接近拟合。

### 16–25 未见迁移

| 模型 | strict | 数值+单位 | 无/歧义 | 单位错 | 数值错 | 两者都错 |
|---|---:|---:|---:|---:|---:|---:|
| run1 | 0/480 | 0/480 | — | — | — | — |
| T555 | 0/480 | 45/480（9.4%） | 46 | 16 | 166 | 207 |
| T1111 | 0/480 | **70/480（14.6%）** | 34 | 2 | 209 | 165 |

T1111 的 final correct 70 条全部是 `final_correct_non_exact`：模型输出 trace/推导，金标是 direct `答案：...。`，所以 strict 仍 0；数值+单位比 T555 提升，但仍只有 14.6%。数值错 209/480（43.5%）、两者都错 165/480（34.4%），单位错只有 2/480。

### 其他指标

| 指标 | T555 | T1111 |
|---|---:|---:|
| 单位 dev | 4/10 | 5/10 |
| 改述留出 | 2/34 | 2/34 |
| canonical 留出 | 7/34 | 11/34 |
| 组合 units | 0/12 | 0/12 |

六能力：

| 能力 | run1 | T555 | T1111 |
|---|---:|---:|---:|
| math | 5 | 6 | 5 |
| reasoning | 67 | 65 | 72 |
| chat exact / rubric | 37/75.00 | 36/74.55 | 31/72.50 |
| essay rubric | 73.76 | 73.90（截断18） | 77.42（截断40） |
| tools | 24 | 25 | 25 |
| cot | 42 | 40 | 39 |

## 结论

1. **trace 可以拟合**：T1111 的 trace 347/384（90.4%），不是“没学会训练行”。
2. **仍未迁移到 16–25**：数值+单位只有 70/480（14.6%），strict 0；错误集中在数值（209）和两者都错（165），单位错只有 2。
3. **格式也造成 strict=0**：模型倾向输出 trace，而 16–25 金标是 direct；不能把 strict 0 全部解释为计算错，但数值+单位也只有 14.6%，能力仍弱。
4. **不能据此改容量**：训练行已拟合而新数值仍差，下一步是数值/算术泛化或更细的拆解监督，不是加大模型；组合题仍 0，基础单步尚未稳定。

## 状态

部分解决：推导监督能拟合训练 trace，但没有形成 16–25 规则迁移；候选不能交付。未修改生产权重，未提交。

证据：

- `out/unit-course-probe-20261202/trace/run.json`
- `out/unit-course-probe-20261202/trace-fit/run.json`
- `out/unit-course-probe-20261202/trace-probes/summary.json`
- `out/unit-course-probe-20261202/trace-fit-probes/summary.json`
- `out/unit-course-probe-20261202/error-taxonomy-trace-candidate1111.json`

后续纯数值泛化见 `docs/logs/2026-12-03-unit-numeric-generalization.md`：numeric 源 144/144，但 16–25 单位迁移只有 56/480 数值+单位，trace 被三源配额稀释到 68%；纯算术没有自动绑定单位上下文。
