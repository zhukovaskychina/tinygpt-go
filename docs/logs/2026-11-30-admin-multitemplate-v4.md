# 2026-11-30 行政区实体 v4：每实体多模板（plain / marked）

## 日期

2026-11-30

## 问题

v2 的模板同义改写只把 6 种问法按实体分配，每个实体在每项任务里只见到一种；
`t10 dev-same` 只有 plain 3/33、marked 1/33，`dev-new` 0/9。v3 加了
`原文：… / 问题：…` 边界，`t10 dev-same` plain 1/33、marked 3/33，仍没有稳定提高。
本轮只改一件事：每个训练实体见 2 种问法，`dev-same` 用 2 种留出问法，`dev-new`
用 4 种训练问法，继续保留边界。

## 处理

新增：

- `scripts/prepare_l0_admin_multitemplate.py`
- `scripts/verify_l0_admin_multitemplate.py`
- `data/l0-admin-entities/v4-multitemplate/`（新目录，不覆盖 v1/v2/v3）
- `scripts/train-l0-admin-entities-gpu.sh` 增加 `DATA_ROOT` / `RUN_ROOT` / `MANIFEST` /
  `EXPECTED_MANIFEST` 参数，默认仍是 v1

数据规模（每套 plain/marked）：**314 训练 / 314 dev-same / 164 dev-new**。

| 任务 | train | dev-same | dev-new |
|---|---:|---:|---:|
| t10 | 66 | 66 | 36 |
| t11 | 66 | 66 | 36 |
| t12 | 50 | 50 | 28 |
| t13 | 50 | 50 | 28 |
| t14 | 16 | 16 | — |
| t15 | 66 | 66 | 36 |

训练：每个源实体/对用 `i%4` 和 `(i+1)%4` 两种模板；`dev-same` 用模板 4、5；
`dev-new` 用模板 0–3。边界仍为 `原文：{fact}\n问题：{instruction}`。
核验器 PASS；manifest SHA256
`d9b8c0127cbfaa51b045e431d9d0f096506a0a601b998e05bc7c549dc60de49b`。

训练口径：CUDA PyTorch，batch 128，lr 0.0003，seed 42，2,000 个 Adam 更新
（2,000×128÷314 ≈ 815 epoch），初始化 `weights/tinygpt-base-v2-f64.tgpt`，
`deployment=false`；本机不训练。

## 证据

GPU 输出：

- plain：loss 0.0070，`.tgpt` SHA `3afc1460f8baea9aff73656c73b0ae176b36916b1b40dd1f8e95498c49ec6c39`
- marked：loss 0.0083，`.tgpt` SHA `b863537036da93855e01af23e2be9a431b1084681762c7d936707ad16488628d`

关键评测（t10/t12，`eval-reasoning`，direct、贪心 16 tokens、rabbit persona）：

| 档 | plain | marked |
|---|---:|---:|
| t10 dev-same | **2/66**（整组 1/33） | **4/66**（整组 0/33） |
| t10 dev-new | **0/36**（整组 0/9） | **0/36**（整组 0/9） |
| t12 dev-same | **0/50** | **0/50** |
| t12 dev-new | **0/28** | **0/28** |

对照：

- v2：t10 dev-same plain 3/33、marked 1/33；dev-new 0/9。
- v3：t10 dev-same plain 1/33、marked 3/33；dev-new 0/9。
- v4：per-row 2/66、4/66；整组 1/33、0/33；dev-new 0/36。

所以多模板没有带来稳定提升；训练 loss 很低，模型仍在背固定题面/实体。
本轮只评了 t10/t12 关键档；t11/t13/t14/t15 未评，不影响“实体抽取未学会”的结论。

## 根因与状态

**未解决。** 已排除“每个实体只见过一种问法”这个混杂因素；结果仍接近零。
当前证据支持：模型没有学会“读原文并定位/复制实体”这一操作，而不是单纯训练不足或
模板见得太少。下一步不做更多模板/数据/维度，先做 **pointer/span 诊断**：只预测原文里
实体的起止位置，不生成名字，分离“定位”与“生成”；如果 pointer 能定位新实体和留出问法，
再加 copy 机制；如果定位也不行，则改输入表示（显式实体槽位/位置编码）。

## 代码与产物

- 未改 Go 训练/推理代码；复用现有 Go 评测二进制。
- 新数据、生成器、核验器、训练脚本与 README 均为项目原创或项目内派生；未复制外部文本。
- 详细数据说明：`data/l0-admin-entities/v4-multitemplate/README.md`。
