# chat/cot 回放权重保护对照

## 日期

2026-12-03

## 问题

S（unseen-first）的 chat/cot 比 run1 各掉 7 点。回放审计已确认不是回放被稀释：D/S 回放都是 24,000 行、每类 4/更新、0.555 epoch，S 的 chat/cot 回放 loss 反而更低。本轮只做一个最小保护变量：保持 S 的数据、配额、调度和全部超参不变，把 **chat/cot 回放损失权重设为 2×**，看能否恢复旧能力。

## 设置

- 数据与配额与 S 完全相同：
  - simple 145 行，SHA256 `4a0b31e94c4312c5a17956b233fe3da50187ee255460328a0adfe1d5b46906b8`；
  - mixed 9,855 行，SHA256 `fc6aa2c4a1eea66f19b9fd7ee65fc36e79470ad6ff83b123126165a4c119fafa`；
  - `--source-pair-counts 1300,8690`，unseen-first；
- 唯一变化：`--replay-cap-weights chat=2,cot=2`；
- 相同 init run1、回放 v1、batch 60、555 步、lr 1e-4、seed 42、bf16；
- 检查点：`/root/autodl-tmp/unit-course-probe-20261202/protection-out/candidate.json`，SHA256 `35185393b379d52d7051bf7d451186706413f2fcabc26c2f482da6cc71bccaa3`，`deployment=false`；
- 完成时间：`2026-12-03T06:46:03+08:00`；日志 `/root/runs/unit-course-probe-20261202/protection.log`。

## 证据

### 回放与曝光

| 字段 | 值 |
|---|---:|
| replay 行数 | 24,000 |
| 每类/更新 | 4 |
| 新行 | simple 2,600 / mixed 17,380 |
| 未见率 | 0 / 0 |
| `replay_cap_weights` | chat 2.0 / cot 2.0 |

加权后的最终 loss 0.2228 与未加权的 0.1907 不可直接比较；回放分项 loss：

| 能力 | S | P（chat/cot 2×） |
|---|---:|---:|
| chat | 0.5740 | 0.5675 |
| cot | 0.03676 | 0.03493 |

### 六能力

| 能力 | run1 | S | P |
|---|---:|---:|---:|
| math | 5 | 5 | 5 |
| reasoning | 67 | 66 | 67 |
| chat exact / rubric | 37 / 75.00 | 30 / 72.25 | **30 / 72.00** |
| essay rubric | 73.76 | 73.00（截断27） | 73.33（截断29） |
| tools rolling | 24 | 25 | 25 |
| cot exact | 42 | 35 | **39** |

chat 没有恢复（仍 -7，按冻结 exact 门不能交付）；cot 从 35 回到 39，已恢复到 baseline−3，过 cot 的相对门。后续逐题归因显示 chat 的 exact 下降主要是同义/拒答变体，不是内容回归；权重实验只能说明该权重对 cot 有效，不能证明 chat 内容被破坏。

### 单位指标

| 指标 | D | S | P |
|---|---:|---:|---:|
| 单位 dev | 4/10 | 4/10 | 4/10 |
| canonical 留出 | 9/34 | 10/34 | 10/34 |
| 迁移 strict | 54/384 | 58/384 | 57/384 |
| 迁移数值+单位 | 82/384 | 88/384 | 89/384 |
| 组合 units | 0/12 | 0/12 | 0/12 |

保护没有改善单位，也没有破坏迁移；但单位仍未达标，chat 仍回归。

## 结论

1. **回放权重能单独影响 cot**：cot 35→39，说明权重路径生效；chat 仍 30，说明 chat 的问题不是简单加大回放损失权重能解决。
2. **chat/cot 不是同一原因**：cot 对回放权重敏感，chat 不敏感；不能用一个统一“回放比例”解释或修复。
3. **仍不能交付**：P `deployment=false`；chat 仍 -7，单位 dev/迁移/组合未通过；tools 25 低于绝对门槛。
4. **不再盲目调权重**：下一轮若要保护 chat，应单独做 chat 的 loss/格式/早停或旧能力正则实验；单位对扩展应另起一轮，不能与保护同时改。

## 状态

部分解决：保护实验完成；cot 恢复，chat 未恢复，单位未通过。未改生产权重，未提交。

证据：

- `out/unit-course-probe-20261202/protection/run.json`
- `out/unit-course-probe-20261202/six-abilities-protection.txt`
- `out/unit-course-probe-20261202/protection-probes/summary.json`
- `out/unit-course-probe-20261202/split-transfer-protection.json`
