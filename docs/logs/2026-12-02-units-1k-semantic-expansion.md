# 单位课程语义扩量到 1k

## 日期

2026-12-02

## 问题

单位小样只有 108 行（train 64），数字只覆盖 2–5，混合单位只覆盖 米/厘米、千克/克、小时/分钟、升/毫升 四族。要判断“规则是否学会”而不是“模板是否记住”，需要：

- 至少 1,000 条唯一规则行；
- 数字严格落在训练带 `2 ≤ q < 6`，迁移带 `6 ≤ q ≤ 15` 留在独立留出集；
- 混合单位用精确分数归一，不能截断为整数；
- 同义题（如 `2米30厘米` 与 `230厘米`）共享语义键去重；
- 训练行与 dev、改述留出、数字迁移、组合探针、历史 mixed/replay 的曝光关系可审计；
- 字表 OOV 为 0，标签逐行重算。

## 根因/范围

不是训练失败定位，而是数据覆盖不足：原小样只有 64 条训练行，且四族混合单位无法覆盖面积、人民币、更多时间/体积结构。扩量本身不能替代训练，但它是后续 60/40 训练和覆盖率门的前提。

## 处理

新增：

- `scripts/build_units_1k.py`
  - `unit_scale(question) -> Fraction`：仅简单换算，返回精确 from→to 比例；
  - `normalized_quantity(question) -> Fraction`：统一到较大单位的精确数量，混合形式按 `整单位 + 子单位/进率` 计算；
  - `semantic_key(question) -> tuple`：`(family, target_unit, 目标单位下的精确结果)`；同义形式共享键，反向换算因目标单位不同而保留为不同键；
  - `build_rows(target=1000)`：简单换算 192 条候选 + 混合单位按族轮转生成，去重后取 1,000 条；
  - `verify(rows)`：先查重复语义键，再调用 Task 2 逐行重算；
  - 历史扫描：`data/mixed-7m/v1/train.jsonl`、`data/multihop-six-replay/v1/replay.jsonl`，支持 `等于多少/有多少/是多少/换算成/换成` 与 `公里/公斤/公分/块` 等改述；
  - 评测池排除与 `exposure-audit.json` 输出。
- `scripts/test_build_units_1k.py`：8 个测试，覆盖重复题拒绝、比例与数量分离、混合精确分数、训练/迁移带、同义键、反向键、构建唯一性与排除键。

同时把 `scripts/build_units_prototype.py` 的混合单位校验从四族硬编码改为通用两段式解析，仍逐行调用 `convert` 重算，保持跨维度/非整除拒绝。新增混合族包括 千米/米、米/厘米、分米/厘米、厘米/毫米、吨/千克、千克/克、周/天、天/小时、小时/分钟、分钟/秒、元/角、角/分、平方米/平方分米、平方分米/平方厘米、立方米/立方分米、升/毫升、立方分米/立方厘米。

## 证据

### 数据

输出目录：`data/units-elementary-1k-v1/`

- `train.jsonl`：1,000 行，1,000 个唯一语义键，1,000 个唯一 id；
- `facts.jsonl`：48 条单位事实，单独存放，未混入规则行充数；
- 训练数量范围：`2` 到 `59/10`（即 5.9），全部 `< 6`；
- 族分布：length 221、time 226、volume 199、area 133、mass 131、currency 90；
- 类型：apply 145、mixed 855；
- 逐行 `verify` 通过；`oov_chars` 为空（对照 `out/elementary-20m/run1-full.json` 的 4,159 字表）；
- 评测池直接语义键重叠：0。

改述变体版另存为 `data/units-elementary-1k-v2/`（不覆盖 v1）：

- 1,000 行、1,000 个语义键；约一半题目使用训练侧变体（`公里/公斤/是多少/平米`），不含留出变体（`合多少/公分/块`）；
- `train.jsonl` SHA256：`6c169b87db6fb76c27f52dd42f7fb62134fad61d34fc02f39b47779787c3414b`；
- `manifest.json` 标注 `variant_of=units-elementary-1k-v1`；
- 生成器可用 `--no-paraphrase` 重建 canonical v1，避免覆盖历史 SHA。

SHA256：

- `train.jsonl`：`559dd8fcb30b82b45e00f79476c0c93ea4d6099339678612a8d6f04280fe2d42`
- `facts.jsonl`：`17ddfd750d955f19772e783895e0309f6effb038a477a3936ba9494dc87eef5f`
- 历史 `mixed-7m/v1/train.jsonl`：`1e71908497e5bd3f88c33c22dcf8d27f42a009434a356067c1003eaf19aea94c`
- 历史 replay v1：`cf015266fb6131b8534c7c57548dc11a780e985980d7dbcce7ebeac3f61b1297`

### 曝光审计

`data/units-elementary-1k-v1/exposure-audit.json`：

| 池 | 语义键 | seen_in_init | unseen_in_init |
|---|---:|---:|---:|
| dev | 10 | 1 | 9 |
| 改述留出 | 33 | 0 | 33 |
| 改述留出 canonical | 33 | 0 | 33 |
| 数字迁移 6–15 | 328 | 20 | 308 |
| 组合探针 units | 1 | 0 | 1 |

1,000 条训练行自身：`seen_in_init` 10、`unseen_in_init` 990。历史扫描覆盖两个祖先来源；`history_complete=true`，因此未命中的键标为 `unseen_in_init`，不标 `unknown_exposure`。

组合探针的 12 行中有 2 行是单次换算（可解析），10 行是加减/比较链，不能用单个换算键表示；这 10 行不参与直接重叠判定，保留为独立组合评测。这个限制必须随评测结果一起报告，不能把组合探针的分数说成“单换算未见题”分数。

### 测试

```powershell
python -m unittest scripts.test_build_units_1k scripts.test_units_verifier scripts.test_group_pair_training scripts.test_audit_replay_v1 scripts.test_eval_six_abilities scripts.test_test_harness -v
```

结果：25 个测试全部通过。

构建命令：

```powershell
python scripts/build_units_1k.py
```

## 状态

部分解决：单位 1k 数据已冻结，代码测试通过；**尚未训练，尚未评测，尚无推理能力结论**。

下一步：

1. 在 GPU/venv 环境用 run1 做基线，确认 dev/改述/迁移/组合探针的基线分数；
2. 按计划 Task 9 跑 55 步、batch 60（36 新 + 24 回放）的覆盖率受限信号探针；
3. 结果按 `signal_probe_pass` 与 `generalization_pass` 分开报告，不用 1k/55 步的覆盖分数冒充整组已解决。
