# 单位 10k：unseen-first 调度对照

## 日期

2026-12-03

## 问题

在同一 10k、同一 run1、同一 simple/mixed 新行配额（2,600/17,380）下，只把新行采样从有放回随机改为 unseen-first（每个源先打乱遍历一遍再重洗），观察：

- 覆盖率是否从 D 的 mixed 82.8% 提高到接近 100%；
- 训练拟合与 dev/迁移是否改善；
- 六能力是否仍满足单权重回归门。

## 设置

- 数据：`data/units-elementary-10k-v1/train.jsonl`，SHA256 `11b751c8ce20c211f421309e524e5f4345804c4844b08befb855c04d7aff7a6e`；
- 两个新源（同一批行）：
  - simple 145 行，`4a0b31e94c4312c5a17956b233fe3da50187ee255460328a0adfe1d5b46906b8`；
  - mixed 9,855 行，`fc6aa2c4a1eea66f19b9fd7ee65fc36e79470ad6ff83b123126165a4c119fafa`；
- 固定源配额：`--source-pair-counts 1300,8690`，即 simple 2,600 行、mixed 17,380 行（与 D 相同）；
- 新行采样：`--sampler unseen-first`，每源独立 shuffle，队列不足 2 时重洗；
- 回放、batch 60、lr 1e-4、seed 42、bf16 与 D 相同；
- 检查点：`/root/autodl-tmp/unit-course-probe-20261202/scheduler-out/candidate.json`，SHA256 `a0e9e25e7bf42d4f94bfe57a2a17ce3dce75caa13c74723ea6e3712d0f917b53`，`deployment=false`；
- 完成时间：`2026-12-03T06:10:33+08:00`；日志 `/root/runs/unit-course-probe-20261202/scheduler.log`。

## 证据

### 覆盖

| 源 | 实际曝光 | 唯一行 | 每行次数 | unseen |
|---|---:|---:|---:|---:|
| simple | 2,600 | 145 | 17–18 | 0% |
| mixed | 17,380 | 9,855 | 1–2 | 0% |

D 的 mixed 是 8,157/9,855（17.2% 未见）；S 达到 100% 覆盖。

### 训练与留出

| 指标 | D 固定配额（有放回） | S unseen-first |
|---|---:|---:|
| 训练全体 strict | 9,813/10,000 | 9,866/10,000 |
| simple fit | 145/145 | 145/145 |
| mixed fit | 9,668/9,855 | 9,721/9,855 |
| 单位 dev | 4/10 | 4/10 |
| 改述留出 | 3/34 | 2/34 |
| canonical 留出 | 9/34 | 10/34 |
| 迁移 strict | 54/384 | 58/384 |
| 迁移数值+单位 | 82/384 | 88/384 |
| 组合 units | 0/12 | 0/12 |

S 在训练拟合、canonical 留出和迁移上有小幅提升，dev 不变；仍未达到规则门槛。

### 六能力

带标签、每能力 100、tools 滚动整轨迹：

| 能力 | run1 | D | S |
|---|---:|---:|---:|
| math | 5 | 6 | 5 |
| reasoning | 67 | 75 | 66 |
| chat exact / rubric | 37 / 75.00 | 32 / 73.15 | **30 / 72.25** |
| essay rubric | 73.76 | 75.99（截断36） | 73.00（截断27） |
| tools rolling | 24 | 25 | 25 |
| cot | 42 | 43 | **35** |

S 的 chat exact 比 run1 掉 7 点、cot 掉 7 点，按冻结 exact 门不能交付。后续逐题归因（`docs/logs/2026-12-03-unit-error-attribution.md`）显示 chat 的 17/17 条 run1→S 丢失都是同义/拒答变体，没有内容/格式/早停回归；不能把 chat exact 下降解释为内容能力下降。D 的 chat -5、cot +1，至少没有超过门，但单位能力仍不通过。

## 结论

1. **unseen-first 确实提高覆盖率**：mixed 未见率 17.2%→0%，simple 也已全覆盖。
2. **覆盖率提升只带来小幅迁移收益**：迁移 strict 54→58、数值+单位 82→88，dev 4/10 不变；仍远低于规则门槛。
3. **按 exact 不能通过旧能力门**：chat/cot 各 -7；但逐题归因显示 chat 全部是变体，cot 的下降仍需单独处理。不能用“覆盖率更好”直接换掉旧能力，也不能把 chat exact 变化当作内容损失。
4. **仍不能交付**：S `deployment=false`；单位 dev/迁移/组合未通过，六能力回归门未过。

## 状态

部分解决：调度对照完成。unseen-first 是覆盖率工具，不是规则泛化的充分条件；当前证据支持“需要同时解决结构/目标/回放，而不是只换调度”。

下一步应保持 D 的配额，先查 S 的 chat/cot 回放损失是否被新行稀释，或单独做单位对扩展；不要同时改调度、单位对和输出目标。

回放审计已完成：`docs/logs/2026-12-03-unit-scheduler-replay-audit.md`。D/S 回放均为 24,000 行、每类 4/更新、0.555 epoch；S 的 chat/cot 回放 loss 反而更低。chat/cot 在快照间波动，final 比 step500 掉 chat 7 点；step500 的 cot 仍只有 36（baseline 42），不能交付。回放稀释不是主因。
