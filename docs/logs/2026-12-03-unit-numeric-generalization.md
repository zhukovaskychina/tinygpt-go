# 单位数值泛化：纯算术源 + 16–25 迁移

## 日期

2026-12-03

## 问题

6–15 trace 在 T1111 拟合到 347/384，但 16–25 单位迁移仍只有 70/480 数值+单位，错误以数值为主。按“只改数值泛化”加入纯算术监督：2–25 的 ×/÷10、×/÷100、×/÷1000；保持 6–15 单位 trace、facts、mixed 和 16–25 单位迁移集不变。

## 设置

- 数值源：`data/units-numeric-arithmetic-v1/train.jsonl`
  - 144 行（2–25 × 10/100/1000，双向）；
  - SHA256 `374ff467784121746b1ed19a80ca89020bace6b66540d1e652361a8c5af306ef`；
- simple 源：`simple-basic-trace.jsonl` 577 行（apply 145 + facts 48 + trace 384）；
- mixed 源不变；
- 固定配额：simple 2,600 / numeric 800 / mixed 16,580（源 pair 1,300/400/8,290；总 9,990 对）；
- run1、replay v1、batch 60、555 步、lr 1e-4、bf16、seed 42；
- 检查点：`/root/autodl-tmp/unit-course-probe-20261202/numeric-out/candidate.json`，SHA256 `82fe1b7c0f165e77dffdc98bca0959027ed83a05bce1457414bc9fe906650f7d`，`deployment=false`；完成 `2026-12-03T09:26:11+08:00`。

## 证据

### 训练拟合

| 源/kind | 拟合 |
|---|---:|
| numeric | **144/144 (100%)** |
| simple apply | 125/145 |
| facts | 38/48 |
| trace | 261/384（68%） |
| simple-basic 总 | 424/577 |

纯算术源完全拟合，但 simple/trace 被三源配额稀释，trace 只有 68%，低于 T1111 的 90.4%。

### 16–25 迁移

| 指标 | 数值 |
|---|---:|
| strict | 1/480 |
| 数值+单位 | 56/480（11.7%） |
| 无/歧义答案 | 43 |
| 单位错 | 15 |
| 数值错 | 178 |
| 两者都错 | 188 |

对照：run1 0/480；T1111 trace 70/480；纯算术 56/480。纯算术没有改善单位迁移，反而低于 trace。

### 其他指标

| 指标 | 数值 |
|---|---:|
| 单位 dev | 4/10 |
| canonical 留出 | 8/34 |
| 组合 units | 0/12 |

六能力：math 5、reasoning 66、chat 31/72.60、essay 75.00（截断30）、tools 25、cot 39；无单位能力通过。

## 结论

1. **纯算术会做，但不会接到单位任务**：numeric 144/144，但 16–25 单位迁移只有 56/480 数值+单位。
2. **三源配额稀释了 trace**：trace 从 T1111 的 90.4% 降到 68%，因此本轮也不能单独判定“算术监督无效”；但即便 numeric 全对，单位迁移仍低于 trace。
3. **下一步不是加更多算术题**：应考虑“单位上下文中的算术”联合监督/课程，或先修复 trace 的曝光与格式；不同时改模型容量、数据和调度。
4. **仍不能交付**：组合 0/12，单位 dev 4/10，六能力 tools 25 低于绝对门。

## 状态

部分解决：纯数值泛化实验完成，证据指向上下文绑定而非算术本身。未改生产权重，未提交。

证据：

- `out/unit-course-probe-20261202/numeric/run.json`
- `out/unit-course-probe-20261202/numeric-probes/summary.json`
- `out/unit-course-probe-20261202/split-transfer-numeric.json`
- `out/unit-course-probe-20261202/error-taxonomy-numeric.json`
- `out/unit-course-probe-20261202/six-abilities-numeric.txt`

后续联合算术见 `docs/logs/2026-12-03-unit-joint-arithmetic.md`：联合源 139/144，但 16–25 直接迁移 strict 4/480、数值+单位 72/480；与 trace 的 70 基本持平，仍不通过。
