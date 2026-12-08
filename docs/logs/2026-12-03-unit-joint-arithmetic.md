# 单位上下文联合算术：16–25 直接换算迁移

## 日期

2026-12-03

## 问题

纯数值源 144/144 但没有改善 16–25 单位迁移（56/480 数值+单位）。本轮把纯算术替换成**单位上下文联合算术**，其余三源配额保持完全不变，判断“算术会做”是否能被单位问法绑定。

## 设置

- 联合源：`data/units-joint-arithmetic-v1/train.jsonl`，144 行，值 16–21，24 个单位对：
  - `16千米是多少个1000米？` → `答案：16个。`
  - `17个1000米合多少千米？` → `答案：17千米。`
  - 不含 `等于多少` 的直接换算题；16–25 的直接换算仍是未见迁移；
- 三源固定配额与 pure numeric 对照相同：simple 2,600 / joint 800 / mixed 16,580；
- run1、replay v1、batch 60、555 步、lr 1e-4、bf16、seed 42；
- 检查点：`/root/autodl-tmp/unit-course-probe-20261202/joint-out/candidate.json`，SHA256 `0079f7a6082b6d8ea0c5652b21f7632be8b7bd287c282edf1a0701f6a1978dc5`，`deployment=false`；完成 `2026-12-03T09:37:04+08:00`。

## 证据

### 拟合

| 源/kind | 拟合 |
|---|---:|
| joint-arithmetic | 139/144（96.5%） |
| simple apply | 124/145 |
| facts | 37/48 |
| trace | 256/384（66.7%） |
| simple-basic 总 | 417/577 |

联合源本身拟合，但 simple/trace 仍被三源配额稀释；trace 66.7%，低于 T1111 的 90.4%。

### 16–25 直接换算迁移

| 指标 | joint |
|---|---:|
| strict | 4/480 |
| 数值+单位 | 72/480（15.0%） |
| 无/歧义答案 | 38 |
| 单位错 | 24 |
| 数值错 | 165 |
| 两者都错 | 181 |

对照：run1 0/480；T1111 trace 70/480；pure numeric 56/480；joint 72/480。联合算术只比 trace 多 2 条，单位错反而升到 24。

### 其他指标

| 指标 | joint |
|---|---:|
| 单位 dev | 4/10 |
| canonical 留出 | 8/34 |
| 组合 units | 0/12 |

六能力：math 5、reasoning 66、chat 28/71.40、essay 75.85（截断27）、tools 25、cot 39；无单位能力通过。

## 结论

1. **单位上下文联合算术能拟合训练题**（139/144），但没有迁移到直接换算：16–25 strict 4/480、数值+单位 72/480。
2. **联合形式并不优于 trace**：trace 70/480、joint 72/480，基本持平；单位错从 2 增至 24，说明 joint 的“个数/单位”问法没有形成稳定映射。
3. **三源配额仍稀释 trace**：trace 66.7%，本轮结果同时受配额影响；不能用它单独判“联合算术无效”，但当前配方没有通过。
4. **下一步若继续**：应把联合监督和直接换算放进同一源并按比例控制，或先把 trace 曝光恢复到拟合区间；不同时改三源配额、格式和容量。

## 状态

部分解决：联合算术训练本身拟合，直接迁移未通过；候选不能交付。未改生产权重，未提交。

证据：

- `out/unit-course-probe-20261202/joint/run.json`
- `out/unit-course-probe-20261202/joint-probes/summary.json`
- `out/unit-course-probe-20261202/split-transfer-joint.json`
- `out/unit-course-probe-20261202/error-taxonomy-joint.json`
- `out/unit-course-probe-20261202/six-abilities-joint.txt`
