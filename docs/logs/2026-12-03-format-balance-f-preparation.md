# F 准备：方向内格式平衡 A/B（未开训）

## 日期

2026-12-03

## 问题与边界

128 重评确认 coarse/fine 仍不能交付；`build_units_format_ratio.py` 的 384 条旧数域题存在**方向与格式绑定**：正向全 trace、反向全 direct。下一步 F 只改变这 384 条的格式分配，检验“去掉方向绑定”是否改善最终数值+单位迁移。

本文件是待批准方案与已生成数据/测试记录；**没有启动训练、没有连接 GPU、没有做性能试跑**。

## 已生成两臂

| 臂 | 文件 | 行数 | SHA256 |
|---|---|---:|---|
| F-A（原 coarse 格式） | `data/units-format-f-v1/f-a.jsonl` | 817 | `becabae96bd4d354ff8cfd293e81ff1a507e1ce93500f5871da368c2b6aaeef9` |
| F-B（方向内 4/4） | `data/units-format-f-v1/f-b.jsonl` | 817 | `e07048c7758738586ab38c3b6c33a07c4019586d8ddbd5cfee7b6bf826d010d8` |

共同来源：

- ratio 577：`data/units-format-ratio-v1/train.jsonl`，SHA256 `c35e38f9b4218666e4faabb2baf0263e48580819f6a40bf1832d7f7d1fef260b`；
- calc 240：`data/units-numeric-calc-split-v1/train.jsonl`，SHA256 `69d9a4f14d5332d27a8e9528190c36c3ab6a335590212c56d4f32d31ba8af935`；
- F-A 与历史 coarse 文件 `data/units-format-ratio-calc-v1/train.jsonl` 完全相同（SHA256 `becab…`）。

### 审计结果

| 项 | F-A | F-B |
|---|---:|---:|
| 总行数 | 817 | 817 |
| calc trace 行 | 240 | 240 |
| 384 条旧数域：trace / direct | 192 / 192 | 192 / 192 |
| 每单位对每方向 trace/direct | 正向 8/0、反向 0/8 | **4/4** |
| 方向×格式桶数 | 48（每桶 8） | 96（每桶 4） |
| 两臂问题集合 | 相同 | 相同 |

F-B 使用冻结种子 `20261203-F`，按问题散列在每方向 8 条中选 4 条 trace；不是简单按数值奇偶。manifest 另按单位族/数值记录分布，可用于检查新捷径。

Manifest：`data/units-format-f-v1/manifest.json`。
问题集合 SHA256：`d8ac20634f35aa0cf62bf7af55b605843e40a9bcc6793df81771570d851975e2`。

## 不改变的项

- 193 行 facts/apply、240 行 coarse calc trace、mixed、回放、题目文字、数域、单位对、行顺序（相对源）和损失定义；
- 每个原问题只保留一个目标，不复制成两个格式；
- 不添加提示、不缩短 trace、不改容量、不加答案位损失；
- 两臂从同一 run1、相同 Adam 初态开始；不从 coarse/fine 中间权重续训。

## 诊断预算（仅建议，未授权）

| 项 | 值 |
|---|---:|
| 更新数 | 500 |
| 有效 batch | 60（36 新 + 24 回放） |
| 新行总数 | 18,000 |
| simple / mixed 新行 | 1,200 / 16,800 |
| source pairs | 600 / 8,400 |
| simple 曝光 | 1,200/817 ≈ 1.47 遍（平均） |
| mixed 曝光 | 16,800/9,855 ≈ 1.70 遍（平均） |
| 回放 | 12,000 行，六类各 2,000，0.5 遍/类 |

replacement 下这是平均曝光；必须同时报告唯一覆盖和逐行曝光，不能声称每行恰看 1–2 次。817 行是窄课程，F 只能作诊断对照，不能作为通用规则证据。

## 开训门与主指标

- **未获用户明确开训授权前不训练**；GPU 空闲、数据就绪、拟合差一点都不构成授权。
- 两臂相同预算、相同 seed/样本索引/源配额/回放/优化器/有效 batch/步数/推理配置。
- 主指标：**最终数值+单位**（不是猜中 direct 格式）；同时报告 strict、按方向/单位对/倍率/数值分组、trace 正确、实际停止/截断。
- 继承 `out/baseline-audit-20261202/thresholds.json` 的绝对门与 run1 五点回归门，不放宽；240 条混合迁移池只作诊断，不替代 60% 的原 384 分母面板。
- 未拟合只能报告“本预算未拟合”，不能判格式干预无效；不自动加 epoch。
- 出现 NaN、mask/样本不一致、权重散列异常或旧能力掉超过 5 点，先停止并定位。

## 本轮验证

```powershell
python -m unittest scripts.test_build_units_format_balance -v
```

结果：2 个测试通过（方向内 4/4、问题集合保持）。未训练、未跑 Go build/vet/test（未改 Go 路径）。

## 后续

F 获授权后按同一预算跑 F-A/F-B；先报告拟合/覆盖，再报告共同迁移最终数值+单位、等倍率保数、方向内格式错误和答案位 CE。L（最终答案位辅助损失）只在 F 解释清楚、数据冻结并获后续授权后另行准备；不自动串联，不做 lambda 网格。

## 状态

F 数据、审计、测试与预算已准备；**未开训、未交付、未提交**。

开训后结果见 `docs/logs/2026-12-03-format-balance-f-results.md`：500 步两臂均未拟合（F-A 299/817、F-B 253/817），共同迁移数值+单位均 19/240；提高预算到 2,500 步见 `docs/logs/2026-12-03-format-balance-f-high-budget.md`：F-A 90.9%、F-B 77.7%，共同迁移数值+单位 71/240 vs 70/240。
