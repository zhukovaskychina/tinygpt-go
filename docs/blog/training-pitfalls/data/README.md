# 图表数据来源

CSV 由仓内原始报告或权威文档手工摘录，供 `scripts/blog_charts/` 生成图。不要在这些 CSV 里做未经来源支持的估算。

| 文件 | 来源 | 说明 |
|---|---|---|
| `01-controls.csv` | `docs/reasoning-diagnosis-summary.md`；`docs/reasoning-33pct-diagnosis-and-optimization.md` | 96 题训练集的控制变体；公开留出 `176/528`、`272/816` 以原始报告为准 |
| `01-confusion-size.csv` | `out/reasoning-expansion/original-33-output-target-pair-v1/comparison-summary.json`，模型 SHA `3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc` | 大小题 528 题逐题混淆 |
| `01-confusion-information.csv` | 同上 | 信息题 816 题逐题混淆；1 条答案字段无效 |
| `02-fit-192.csv` | `docs/fit-diagnostic-v1.md` 阶段 A | 192 题在 0/1000/2000/4000 步的准确率、完整组与 CE |
| `02-fit-4032.csv` | `docs/fit-diagnostic-v1.md` 阶段 B | 4032 题在 4000–16000 步的准确率与答案位 CE |
| `02-steps-epoch.csv` | `docs/fit-diagnostic-v1.md`；AGENTS.md | 4032 行与 192 行的 steps→epoch 换算 |
| `02-width.csv` | `docs/fit-diagnostic-v1.md` 附录 | 64/128 维在 192 行上的准确率与耗时 |
| `03-train-vs-dev.csv` | `docs/fit-diagnostic-v1.md` 阶段 A/B/C | 训练、大小开发、信息开发准确率 |
| `03-groups.csv` | `out/fit-diagnostic-v1/d-step40000-*.raw.json`，按 `case.group` 统计 | 完整组全对；127 epoch 开发组由原始逐题输出重算 |
| `04-answer-ce.csv` | `docs/logs/2026-12-02-answer-token-equal-weight-loss.md` | 三组损失口径的逐类答案位 CE 与 argmax |
| `04-panel.csv` | 同上 | 官方两跳面板基线与答案位等权 |
| `05-scale-repeat.csv` | `docs/logs/2026-12-02-direction-course-and-dag.md`；`2026-12-02-timeline.md` | 15k×128 epoch 与 600k×1 epoch 的训练行/新题对照；B0 明细 262/277/272 |
| `05-exposure-cap.csv` | `docs/logs/2026-12-05-typed-finite-exposure.md`；AGENTS.md | 分类累计曝光上限 |
| `05-category-weights.csv` | `scripts/build_stage_mix.py`；`docs/logs/2026-12-06-chat-multiturn-v9.md` | v9 续训的 15 池采样权重，合计 100（回放 24） |
| `05-dag.csv` | `docs/logs/2026-12-02-direction-course-and-dag.md` | 随机 DAG 1 vs 3 epoch 的训练/新题/官方面板 |
| `06-format-vs-content.csv` | `out/reasoning-expansion/original-33-output-target-pair-v1/original-baseline.proof.raw.json` | 大小/信息字段合法数与内容正确数；报告 SHA `c3f91a9c…` |
| `06-total-vs-group.csv` | `docs/fit-diagnostic-v1.md`；`out/fit-diagnostic-v1/d-step40000-{size,information}-dev.raw.json` | 训练/开发的题级正确率与完整组全对；开发组由逐题输出重算 |
| `07-six-ability.csv` | `docs/logs/2026-12-08-copy-training-negative-results.md` | copy mix 15k 与仅回放 3k 的六能力；chat_mt 为诊断列 |
| `07-updates.csv` | 同上 | 各配置更新次数、六能力最大回退与 copy select |
| `08-kernel.csv` | AGENTS.md「扁平训练内核」 | 同一 100 步、batch 8 下 Value 图与扁平内核的 64/128 维耗时 |
| `08-dim-scaling.csv` | `docs/fit-diagnostic-v1.md` 附录；AGENTS.md | Value 路径 0.57→3.92 秒/步（6.9×）与扁平内核 0.156→0.477 秒/步（3.1×） |
| `09-batch.csv` | AGENTS.md「GPU 训练」 | RTX 4090 D 上 batch 8→2048 的每步、每样本耗时与显存 |
| `09-pipeline`（示意图） | `tools/torch_gpt.py`；`docs/logs/2026-11-30-gpu-torch-port.md` | Go ↔ checkpoint JSON ↔ PyTorch 的转换路径与版本号；无数据曲线 |
| `10-coverage.csv` | `docs/long-context-plan.md` | 39M 模型配置 8192 位置与训练文本覆盖约 800 的对比；示意图，不是梯度直方图 |
| `10-long-eval.csv` | `docs/logs/2026-12-04-context8k-training.md` | 受控 8K 评测四桶（2048/4096/6144/8192）的阅读与记忆正确数；总 3/64、1/64 |
| `11-mcp-gap.csv` | `docs/mcp-feasibility-summary.md` | v12（Stage P）严格留出：读返回 297/300、读错误 92/97、选工具 0/600、重试 0/200、json/kv/template 各 0/50 |
| `11-copy-tradeoff.csv` | `docs/logs/2026-12-08-copy-training-negative-results.md` | 各 copy 配置的 select 留出与六能力最大回退；#7 90.5% 但六能力未评 |

原始报告 `original-baseline.proof.raw.json` 的 SHA256 为 `c3f91a9cd97880ab058a2b5a97ca359a19329e5f643b6f8a763362b0de9a7de7`。`out/` 不入库，文章引用这些数字时同时给出模型与报告 SHA。
