# run1 基线审计与冻结阈值

## 日期

2026-12-02

## 问题

在开始 60/40 回放训练之前，必须先确认 run1 到底能作为什么基线：

- 六能力（math/reasoning/chat/essay/tools/cot）各 100 题，tools 看滚动整轨迹，gold 只作诊断；
- 官方两/三跳形状留出题；
- 单位 dev、改述留出、数字迁移、组合探针；
- 价格/距离状态探针。

如果 run1 不是有效的多能力基线，后续第一个权重只能标为“basic joint training”，不能用它宣称“旧能力已保留”。

## 根因/范围

run1 是早期混合训练权重，训练时没有针对单位规则、状态语义和滚动工具调用做对齐；`data/state-distance-proto-v3/dev.jsonl` 还包含 run1 字表没有的 `→`。因此本轮不是修 bug，而是建立可复核的基线口径和冻结阈值。

## 处理

新增 `scripts/eval_jsonl_exact.py` 与 `scripts/test_eval_jsonl_exact.py`：

- `exact_match(rows, outputs)` 严格按空白归一后比较；
- `trajectory_match(rows, outputs)` 要求整段所有 assistant 轮都对；
- 单轮、gold-history、rolling 三种模式；
- `--skip-oov` 跳过字表缺失行并记录 `skipped_oov`，不把无法编码的行算成错误。

Task 1 评测器补充 `--tools-mode rolling|gold`，默认 rolling；gold 只作诊断，不进入门。

基线输出在 `out/baseline-audit-20261202/`：

- `summary.json`、`thresholds.json`；
- `raw/`：六能力与各探针原始输出。

## 证据

检查点：远端 `/root/runs/elementary-20m-runs/run1.json`，本地等价 `out/elementary-20m/run1-full.json`，SHA256 `d3f19ca27bf0cb08d27ec8844d7ee2e194a439cbc25dc1e5577af0f7ef6b422e`，420,802,133 字节。

### 六能力

带标签提示（与 run1 训练格式一致），每项 100：

| 能力 | 指标 | run1 |
|---|---|---:|
| math | exact | 5/100 |
| reasoning | exact | 67/100 |
| chat | exact / rubric | 37/100 / 75.00 |
| essay | exact / rubric | 0/100 / 73.76 |
| tools | rolling full trajectory | 24/100 |
| tools | gold-history full trajectory | 24/100 |
| cot | exact | 42/100 |

无标签提示、滚动工具时：math 0、reasoning 33、chat 7/59.95、essay 0/68.19、tools 0、cot 0。带标签是 run1 的正确口径；无标签结果只说明标签前缀对结果影响很大，不作为 baseline。

评分口径限制：essay rubric 只看长度、句号数和不同字符数，不读题目；构造“100 个连续汉字 + 5 个句号”也能得 100 分。chat rubric 主要看包含关系和长度比。因此这张表只能证明“六能力评测入口已运行并留下记录”，不能证明作文/聊天内容能力已被可靠验收；原冻结阈值不因此放宽。

### 探针

| 探针 | 结果 | 备注 |
|---|---:|---|
| 单位 dev | 0/10 | exact |
| 单位改述留出 | 0/34 | exact |
| 单位改述 canonical | 0/34 | exact |
| 单位数字迁移 6–15 | 0/384 | exact |
| 组合 units | 0/12 | exact |
| 官方两/三跳形状留出 | 5/120 | exact |
| 价格 dev | 0/11 整段 | gold history |
| 距离 dev | 0/9 整段 | gold history；`dm-00`/`dm-01` 因 `→` OOV 跳过 |
| 组合 price | 0/6 | exact |
| 组合 distance | 0/7 | exact |

单位探针输出多为“答案：18。”“推导：大小关系。”这类错误风格，说明 run1 尚未形成单位换算规则；这不是解析误判。

### 曝光状态

| 池 | seen_in_init | unknown_exposure | unseen_in_init |
|---|---:|---:|---:|
| 单位 dev | 1 | 0 | 9 |
| 单位改述留出 | 0 | 0 | 33 |
| 单位改述 canonical | 0 | 0 | 33 |
| 单位数字迁移 | 20 | 0 | 308 |
| 组合 units | 0 | 0 | 1 |
| 六能力 | 未审计 | 全部 | 0 |
| 官方两/三跳 | 未审计 | 全部 | 0 |
| 价格/距离 dev | 未审计 | 全部 | 0 |

只有 `unseen_in_init` 能支持“模型没见过”的结论；六能力、官方和价格/距离这轮没有做 run1 全量曝光扫描，不能宣称未见。

### 数据 SHA256

- 官方两/三跳留出：`ecc105f2021e20061a275b86cbbc9eb1ab4ed9b6b339adfa64c3698fcf42eb03`
- 单位 dev：`817bbf72869ce6da1b633bf8153c6ea370fc98c3cf4711a685678b8b89a6802a`
- 单位改述留出：`c33c25a1bae1aa25b225a2b3bc4987968a9e88067a0826e03a5c09b957f289ff`
- 单位改述 canonical：`7303746f2e5a22ad9739ae1efb5a4a38ad1e9cc815b9c2d0a0b07ba588d130d7`
- 单位数字迁移：`ec776c67b3fc23f83b25399b199ac00c53945e2c53aedb083becc1ebaeba10b7`
- 组合 units：`f1d75d8d8a403c2ac6585cd2a8962db11563e9148141e23ff2367e22adb182a9`
- 组合 price：`4d4ab29d672dfd18469517ef307de6bd1311335acc729ae039f237a0999efb3a`
- 组合 distance：`52028511748d781175072235b972da5af66a6814c723025b7b245c48e6cfb284`
- 价格 dev：`d8b3fd7892fe3455a9e735dd897d54e5dd6a5028f003effd5fc948298086b9be`
- 距离 dev：`ebf521b47d04645ef9d76d640257f48875724b64f816b38f5765045a00465ba6`
- 六能力文件：math `5745a504...`、reasoning `3e0785a9...`、chat `d8a8a964...`、essay `ddb1f5df...`、tools `1e0b99d6...`、cot `b9515dab...`（完整值见本地 `data/generalization-7m/v1/`）。

### 冻结阈值

`out/baseline-audit-20261202/thresholds.json`：

- 事实回忆 ≥90%、带内 apply ≥80%、混合 ≥70%、数字迁移 ≥60%、组合 canonical ≥50%、改述 ≥40%；
- 六能力：math 10、reasoning 62、chat 32、essay rubric 68.76、tools rolling 50、cot 37；
- chat rubric ≥50、essay rubric ≥50；
- tools 门固定 rolling，gold 仅诊断；评分不因候选结果调整。

## 状态

已解决基线审计；run1 被标记为 **basic joint training**，不是有效的多能力交付基线：tools rolling 24/100、单位全部 0/…、官方两/三跳 5/120。它仍可作为单位 1k 探针的初始化起点，因为单位基线为 0，后续任何提升都可测；但不能用“旧能力保留”来验收。

下一步：按 Task 9 用同一 run1 跑 1k/55 步覆盖率受限信号探针，固定日志、中间检查点和完成时间戳；结果分开报 `signal_probe_pass` 与 `generalization_pass`。
