# L0 admin entities v4：多模板版（2026-11-30）

目的：v2 的 6 种问法只按实体分配一种，v3 只加了 `原文/问题` 边界；两版 `t10 dev-same`
都没有稳定提高。v4 保持 3L/64D、小课程和 2,000 步，只改一件事：**每个训练实体在每项任务
里见 2 种问法，`dev-same` 用 2 种留出问法，`dev-new` 用 4 种训练问法**，继续使用
`原文：{fact}\n问题：{instruction}` 边界。

## 数据

- 每套：**314 训练 / 314 dev-same / 164 dev-new**
- 训练：每个源实体/对 `i%4` 和 `(i+1)%4` 两种模板
- `dev-same`：模板 4、5（留出）
- `dev-new`：模板 0–3（训练见过的问法），新实体
- `t14` 无 dev-new

| 任务 | train | dev-same | dev-new |
|---|---:|---:|---:|
| t10 | 66 | 66 | 36 |
| t11 | 66 | 66 | 36 |
| t12 | 50 | 50 | 28 |
| t13 | 50 | 50 | 28 |
| t14 | 16 | 16 | — |
| t15 | 66 | 66 | 36 |

manifest SHA256：`d9b8c0127cbfaa51b045e431d9d0f096506a0a601b998e05bc7c549dc60de49b`

生成器 `scripts/prepare_l0_admin_multitemplate.py`，核验器
`scripts/verify_l0_admin_multitemplate.py`；复用 v2 的模板和 v3 的边界逻辑，不修改 v1/v2/v3。

## 训练与结果

plain / marked 各 2,000 步，batch 128，lr 0.0003，init `weights/tinygpt-base-v2-f64.tgpt`：

- plain：loss 0.0070，`.tgpt` SHA `3afc1460f8baea9aff73656c73b0ae176b36916b1b40dd1f8e95498c49ec6c39`
- marked：loss 0.0083，`.tgpt` SHA `b863537036da93855e01af23e2be9a431b1084681762c7d936707ad16488628d`

关键评测（t10/t12）：

| 档 | plain | marked |
|---|---:|---:|
| t10 dev-same | **2/66**（整组 1/33） | **4/66**（整组 0/33） |
| t10 dev-new | **0/36**（整组 0/9） | **0/36**（整组 0/9） |
| t12 dev-same | **0/50** | **0/50** |
| t12 dev-new | **0/28** | **0/28** |

训练 loss 很低，但 `dev-same`/`dev-new` 仍然接近零；和 v2/v3 的 1–3/33 同一水平。
**每实体 2 种问法没有让模型学会抽取**；它仍然在背固定题面/实体，`原文/问题` 边界也没解决。

## 结论

- 不继续加模板、不加数据、不加维度：v4 已经排除了“每实体只见过一种问法”这个混杂因素，
  结果仍未起来。
- 下一步应做 **pointer/span 诊断**：只预测原文里实体的起止位置，不生成名字，先分离
  “能否定位”与“能否生成名字”。如果 pointer 能定位新实体/留出问法，再加 copy 机制；
  如果定位也不行，说明模型没有真正读 `原文`，需要改输入表示（显式实体槽位/位置编码）。
- t15 闭卷和 t11 带上下文类型是另一条线：它们不能替代 t10 的实体抽取。

数据与训练记录：`docs/logs/2026-11-30-admin-multitemplate-v4.md`。
