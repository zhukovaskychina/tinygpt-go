# 2026-11-30 Pointer 诊断：编码器有实体位置，瓶颈在生成/复制

## 日期

2026-11-30

## 问题

v4 多模板版在 `t10` 上：train 拟合，但 dev-same 2/66（plain）/4/66（marked），
dev-new 0/36。需要判断：是模型没有表示实体位置，还是表示有、但生成/复制失败？

## 处理

冻结 v4 plain 检查点 `out/l0-admin-multitemplate-v4/plain/model.tgpt`
（SHA `3afc1460f8baea9aff73656c73b0ae176b36916b1b40dd1f8e95498c49ec6c39`），
取最后一层 LayerNorm 后的隐藏态，训练一个小的 BIO 指针头，只预测 `原文` 里的实体起止，
不生成名字。

数据：v4 plain t10 的 66 训练行、66 dev-same、36 dev-new。源句做 4 种位置变体：

```
0 {e}是一个{t}。
1 这是一个{t}，{e}。
2 我们说的{t}是{e}。
3 {e}，这个{t}。
```

训练用变体 0/1；`dev-pos` 用变体 2/3（同实体、新位置）；`dev-new` 用 9 个新实体 × 全部
变体；`dev-question` 用 dev-same 的留出问法 × 变体 0/1。对照：只给“位置 + 问题隐藏态”的
位置-only 头。

脚本：`scripts/pointer_probe_v4.py`；输出 `out/pointer-probe-v4/result.json`。
冻结 LM 不训练；只训练指针头；本机不训练。

## 证据

指针头（BIO 精确起止）：

| 切片 | exact | token acc |
|---|---:|---:|
| train（实体 0/1 位） | **131/132 = 99.2%** | 99.9% |
| dev-pos（新位置 2/3） | **74/132 = 56.1%** | 84.3% |
| dev-new（新实体） | **83/144 = 57.6%** | 90.5% |
| dev-question（留出问法） | **125/132 = 94.7%** | 99.4% |

位置-only 对照：所有切片 exact **0**，token acc 53–59%（多数类 O）。指针头显著高于位置
基线，说明它用的是隐藏态里的内容/结构，不是单纯位置。

与 LM 生成对照：v4 plain `t10 dev-same` 2/66、`dev-new` 0/36；指针头在同类新实体上
57.6% 精确起止、90.5% token。**编码器隐藏态里有实体位置，LM 的生成/复制路径是瓶颈。**

## 根因与状态

**已定位；能力未修复。**

- 表示层：实体位置在最终隐藏态中可线性读出（新实体 57.6% 精确、90.5% token；
  留出问法 94.7%）。
- 生成层：LM 需要从输出词表里逐字生成名字；这是 v4 `t10` 接近零的地方。
- 下一项不是继续加模板/数据/维度，而是加 **copy/pointer 头**：在答案位置预测原文
  span 的起止并复制，或把指针头作为实体抽取读出。指针 dev-pos 56% 说明还有提升空间
  （更好的指针/CRF/联合训练），但方向已经被证据支持。
- 位置-only 基线 exact 0；本诊断没有用运行时模型，也没有改 Go 推理路径。

## 阶段 2：start/end pointer head

在同一个冻结 v4 plain 检查点上训练 start/end 指针头（`scripts/train_pointer_v4.py`）：
输入原文 token 隐藏态 + 决策隐藏态，输出 start/end 位置并复制 span；训练 400 epoch，
train loss 0.0043，训练集 132/132 精确。

| 切片 | start/end 指针 exact | BIO 头 exact |
|---|---:|---:|
| train | 132/132 = 100% | 131/132 = 99.2% |
| dev-pos（新位置 2/3） | **46/132 = 34.8%** | **74/132 = 56.1%** |
| dev-new（新实体） | **73/144 = 50.7%** | **83/144 = 57.6%** |
| dev-question（留出问法） | **119/132 = 90.2%** | **125/132 = 94.7%** |

start/end 指针在 dev 上**全面差于 BIO 头**；尤其 end 位置只有 52/132，说明“一个 query
打两个位置”的简单指针不适合这份数据。BIO 的逐 token 判定更稳。

结论：编码器有位置这一点仍然成立；但**不要接这个较弱的 start/end 头**。下一步应升级
BIO 为 CRF/span-constrained 头，或让指针头与编码器联合训练，再考虑 Go 运行时接入。

输出：`out/pointer-head-v4/result.json`。

## 阶段 3：BIO → CRF

在同一个冻结 v4 plain 检查点上，把逐 token BIO 升级为线性链 CRF
（`scripts/train_crf_v4.py`）：emission `[h_src, h_q] → 3 类`，合法转移
O→O/B、B→I/O、I→I/O，Viterbi 解 span；300 epoch，train loss 0.0527，训练 132/132。

| 切片 | CRF exact | BIO exact | start/end exact |
|---|---:|---:|---:|
| train | 132/132 = 100% | 131/132 = 99.2% | 132/132 = 100% |
| dev-pos（新位置 2/3） | **4/132 = 3.0%** | **74/132 = 56.1%** | 46/132 = 34.8% |
| dev-new（新实体） | **68/144 = 47.2%** | **83/144 = 57.6%** | 73/144 = 50.7% |
| dev-question（留出问法） | **132/132 = 100%** | 125/132 = 94.7% | 119/132 = 90.2% |

CRF 在 train 和 dev-question 上完全拟合，但 `dev-pos` 的 end 只有 **4/132**，整组 4/132；
`dev-new` 也低于 BIO。说明 CRF 学到了训练位置/问法的结构，遇到新位置时 end 直接崩，
不是升级。BIO 仍是三者中 dev-new/dev-pos 最稳的。

结论：不接 CRF，也不接 start/end；当前最好的读出仍是 BIO（dev-new 57.6% 精确、
90.5% token）。下一步要么让 BIO/CRF 头与编码器联合训练，要么把位置变体 2/3 加进训练
（当前训练只见过 0/1）。在 head 的 dev-new 稳定过 80% 之前不做 Go 运行时接入。

输出：`out/crf-v4/result.json`。

## 阶段 4：联合训练 encoder + BIO

`scripts/joint_pointer_v4.py`：v4 plain encoder 与 BIO 头一起训练，132 个 t10 指针样本，
120 epoch；model lr 1e-4、head lr 1e-3；train loss 0.00116，训练 132/132。

| 切片 | 联合训练 | 冻结 BIO |
|---|---:|---:|
| train | 132/132 = 100% | 131/132 = 99.2% |
| dev-pos（新位置 2/3） | **63/132 = 47.7%** | **74/132 = 56.1%** |
| dev-new（新实体） | **87/144 = 60.4%** | **83/144 = 57.6%** |
| dev-question（留出问法） | **132/132 = 100%** | 125/132 = 94.7% |

联合训练只把 dev-new 提高了约 2.8 个点（+4 题），dev-pos 反而下降 8.4 个点；
dev-question 到 100%，但它和训练共用位置 0/1，不能算位置泛化。总体仍是
“位置不变性”没解决，而不是简单欠拟合。dev-new 60.4% 仍远低于 80% 的接入门槛。

结论：不接 Go 运行时。下一步把位置变体 2/3 加进训练，另留 4/5 做 dev-pos；或者做
位置不变的指针/槽位表示。联合训练本身不是答案。

输出：`out/joint-pointer-v4/result.json`；模型与头状态在 GPU
`out/joint-pointer-v4/model_head.pt`，未导出 Go 格式。

## 阶段 5：位置变体 0–3 训练，4/5 留出

`joint_pointer_v4.py` 支持位置列表；本轮训练位置 **0–3**，`dev-pos` 用新源句
**4/5**（`有一个{t}，{e}。`、`这个{t}是{e}。`），`dev-new`/`dev-question` 用 0–3。
训练 264 个指针样本，120 epoch，train loss 0.00319。

| 切片 | 联合训练（0–3） | 冻结 BIO（0/1 训练） |
|---|---:|---:|
| train | 261/264 = 98.9% | 131/132 = 99.2% |
| dev-pos（新源句 4/5） | **0/132 = 0%**（token 70.3%） | 74/132 = 56.1%（旧位置 2/3） |
| dev-new（新实体，0–3） | **117/144 = 81.25%**（token 98.1%） | 83/144 = 57.6% |
| dev-question（留出问法，0–3） | **260/264 = 98.5%**（token 99.8%） | 125/132 = 94.7% |

第一次把 `dev-new` 推过 80%：新实体在训练见过的源句/位置上能抽出 81.25% 精确起止。
但新源句 4/5 的 `dev-pos` 是 0：模型并没有对**未见过源句措辞**做泛化；4/5 不只是新位置，
还是新短语。`dev-pos` 0 和 `dev-new` 81.25 要分开读。

结论：

- 新实体 + 已见源句：**过 80%**，指针读出已经可用；
- 新源句/新位置：仍为 0；下一步应加更多源句**措辞**并留出新的，而不是只挪位置；
- 是否接 Go 运行时：可以先接“已见源句”的实体抽取读出，但必须明确它不覆盖新源句；
  若要覆盖新措辞，先做源句模板扩充。

输出：`out/joint-pointer-pos-v5/result.json`；模型与头状态在 GPU
`out/joint-pointer-pos-v5/model_head.pt`，未导出 Go 格式。

## 产物

- `scripts/pointer_probe_v4.py`
- `out/pointer-probe-v4/result.json`
- v4 数据：`data/l0-admin-entities/v4-multitemplate/`
- v4 训练/评测留档：`docs/logs/2026-11-30-admin-multitemplate-v4.md`
