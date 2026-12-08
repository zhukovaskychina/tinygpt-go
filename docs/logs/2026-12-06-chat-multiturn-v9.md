# 2026-12-06 v9：提高多轮 chat 曝光

## 问题

v8 加入 LCCC 多轮池后，chat_mt rubric 51.0→51.3（best 53.4→51.9），exact 仍 0；teacher-forcing CE 从 6.78 降到 4.20，但 **train CE 4.07 ≈ dev 4.20**，说明是欠拟合，不是格式错误或过拟合。v8 的 chat.mt 权重只有 0.06（约 2.1 epoch）。

## 处理

从 v8 权重续训 12k 步，把 chat.mt 权重提到 0.15：

| 项 | 值 |
|---|---|
| 初始化 | `/root/autodl-tmp/p0-pilot-20261206-v8/data/p0-pilot-run8.json` |
| 数据 | `/root/autodl-tmp/p0-pilot-20261206-v9/data/mix.jsonl`，209,785 行，SHA `1428ff8a…`（与 v8 同一份行数据） |
| steps × batch | 12,000 × 32 |
| 额外 chat.mt 曝光 | 0.15 × 12,000 × 32 = 57,600 样本 ≈ 2.9 epoch（叠加 v8 的 2.1，共约 5 epoch） |
| 权重 | math .17 / reasoning .15 / tools .09 / cot .07 / essay .07 / chat.p1 .06 / chat.mt .15 / 回放 .24 |
| lr / seed | 1e-4 / 20261207 |
| 额外损失 | UL 0.1、标点 ×3、EOS ×4（同 v6） |
| 输出 | `/root/autodl-tmp/p0-pilot-20261206-v9/data/p0-pilot-run9.json` |
| 日志 | `/root/runs/p0-pilot-20261206-v9.log` |
| 启动脚本 | `scripts/p0-pilot-v9-launch.sh` |
| deployment | false |

## 评测

- 七项：math / reasoning / chat / chat_mt / essay / tools / cot。
- 两套解码：纯贪心；essay-best（penalty 1.3 + no-repeat 4-gram）。
- 复查 chat_mt teacher-forcing CE（dev 与 train），确认是否从 4.2 继续下降。

## 结果

v9 权重 `p0-pilot-run9.json`，`finished_at=2026-12-06T22:25:22+0800`，末步 `loss=1.0841 ul=0.2671`；`deployment=false`。

| 能力 | v6 贪心 | v8 贪心 | v9 贪心 | v6 best | v8 best | v9 best |
|---|---:|---:|---:|---:|---:|---:|
| math | 55 | 57 | **62** | 52 | 54 | **56** |
| reasoning | 80 | 80 | **86** | 80 | 80 | **86** |
| chat（单轮） | 50 | 46 | 47 | 51 | 46 | 47 |
| chat_mt（多轮） | 51.0 | 51.3 | **50.5** | 53.4 | 51.9 | **52.2** |
| essay rubric（截断） | 90.4（49） | 89.9（61） | 84.2（64） | 100（0） | 100（0） | 100（0） |
| tools full/final | 64/64 | 68/69 | **70/71** | 63/64 | 66/67 | **69/70** |
| cot | 41 | 41 | **49** | 39 | 39 | **46** |

多轮仍然没有提升：exact 始终 0，rubric greedy 50.5、best 52.2，低于 v6 的 51.0/53.4。逐轮 exact 在第 1–4 轮全部为 0；输出长度中位从 v6 的 20 字降到 6 字，样例变成“哈哈哈哈哈，你也是个特别的”“你们都是好孩子”这类泛化闲聊。

### CE 复查

| 数据 | v8 | v9 |
|---|---:|---:|
| chat_mt train | 4.0673 | **3.5789** |
| chat_mt dev | 4.1971 | **4.3004** |

train CE 下降、dev CE 上升，说明 v9 从欠拟合转成**过拟合**：继续加权重/步数只会背 LCCC 训练集。多轮问题因此不在曝光量。

### 判断

- v9 不是多轮修复版；但它是目前 math/reasoning/cot/tools 最强的一版（62/86/49/70），chat 单轮与多轮都比 v6 低。
- 多轮要提升，需要换数据而不是加步数：Q→A 过滤后的 LCCC、ShareGPT 中文 90k（instruction 式多轮），并且换评测口径——对开放式闲聊，gold 内容重合的 rubric 不敏感，exact 0 是预期的；应看相关性/人设一致性/复读/长度，而不是与参考回复逐字比。

## 状态

未解决：多轮 chat 仍未达标，且 v9 在 chat_mt 上过拟合。下一步（待 GPU 重启后）：
1. 建 Q→A 过滤的 LCCC 池和 ShareGPT 多轮池，替换当前 20k LCCC；
2. 多轮评测改为相关性/人设/复读/长度四项，gold 重合只作参考；
3. 再训 v10，单变量只换数据，不再加 chat.mt 权重。
