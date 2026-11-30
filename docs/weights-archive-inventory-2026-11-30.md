# 权重归档清单（2026-11-30）

**只读盘点，没有移动或删除任何文件。**

- 权重文件：**531** 个，合计 **6.33 GiB**
- 机器可读清单：`out/weights-archive-inventory.csv`（含每个文件的 SHA256、引用、重复组、动作建议）

## 动作汇总

| 动作 | 文件数 | 容量 GiB | 含义 |
|---|---:|---:|---|
| `KEEP-FINAL` | 184 | 2.30 | 同 run 的最后一个 step 快照 |
| `REVIEW-ADAM` | 177 | 1.73 | Adam 优化器状态，只有续训需要 |
| `KEEP-CITED` | 77 | 1.12 | docs/scripts 里有精确路径引用 |
| `ARCHIVE-CANDIDATE` | 47 | 0.65 | 中间 step 快照，未被引用，可考虑归档 |
| `REVIEW` | 26 | 0.34 | 未命中规则，人工判断 |
| `DEDUPE-CANDIDATE` | 6 | 0.09 | 精确重复，且另有一份受保护/被引用，可考虑去重 |
| `DEDUPE-REVIEW` | 4 | 0.05 | 精确重复，但没有受保护/被引用副本，需人工选保留哪份 |
| `KEEP-PROTECTED` | 7 | 0.04 | preservation-check 受保护，不能删 |
| `KEEP` | 3 | 0.01 | .tgpt 二进制交付格式 |

## 受保护模型（必须保留）

| 路径 | MiB | 当前 SHA 与登记一致 |
|---|---:|---|
| `out/elementary-4k.json` | 3.72 | 是 |
| `out/essays-4k.json` | 4.50 | 是 |
| `out/essays-demo-4k.json` | 4.51 | 是 |
| `out/model.json` | 0.11 | 是 |
| `out/rabbit-ascii-4k.json` | 8.31 | 是 |
| `out/rabbit-chat-4k.json` | 7.52 | 是 |
| `out/reasoning-4k.json` | 12.06 | 是 |

服务当前模型列表：`tinygpt-rabbit`。

## 最大的 20 个权重文件

| 路径 | MiB | 类型 | 动作 |
|---|---:|---|---|
| `out/capability-plan-v1/warm-128-init.json` | 53.55 | weights-json | `KEEP-CITED` |
| `out/capability-plan-v1-fork/cf-128b-500ep-step003000.json` | 53.52 | weights-json | `KEEP-FINAL` |
| `out/capacity-128/cf128-l3.json` | 45.22 | weights-json | `KEEP-CITED` |
| `out/reasoning-expansion/v4-width-contrast-v1/random128-step500.json.adam.json` | 32.63 | adam | `REVIEW-ADAM` |
| `out/fit-diagnostic-v1/dim128-step1000-step000250.json` | 31.47 | weights-json | `ARCHIVE-CANDIDATE` |
| `out/fit-diagnostic-v1/dim128-step1000-step000750.json` | 31.47 | weights-json | `ARCHIVE-CANDIDATE` |
| `out/fit-diagnostic-v1/dim128-step1000-step000500.json` | 31.47 | weights-json | `ARCHIVE-CANDIDATE` |
| `out/fit-diagnostic-v1/dim128-step1000.json` | 31.47 | weights-json | `KEEP-FINAL` |
| `out/reasoning-expansion/v4-width-contrast-v1/random128-step500.json` | 31.47 | weights-json | `KEEP-FINAL` |
| `out/fit-diagnostic-v1/v1-gate-step4000-step001000.json` | 23.11 | weights-json | `ARCHIVE-CANDIDATE` |
| `out/capability-plan-v1-fork/arith/sub-500ep.json` | 23.11 | weights-json | `REVIEW` |
| `out/capability-plan-v1-fork/arith/core2-500ep.json` | 23.10 | weights-json | `REVIEW` |
| `out/fit-diagnostic-v1/v1-gate-step4000-step002000.json` | 23.10 | weights-json | `ARCHIVE-CANDIDATE` |
| `out/capability-plan-v1/cf-gate-step4000.json` | 23.10 | weights-json | `KEEP-CITED` |
| `out/capability-plan-v1-fork/num/d3-500ep.json` | 23.09 | weights-json | `REVIEW` |
| `out/capability-plan-v1-fork/num/d1-500ep.json` | 23.09 | weights-json | `REVIEW` |
| `out/fit-diagnostic-v1/v1-gate-step4000-step003000.json` | 23.09 | weights-json | `ARCHIVE-CANDIDATE` |
| `out/capability-plan-v1-fork/num/sametens-500ep.json` | 23.09 | weights-json | `KEEP-CITED` |
| `out/capability-plan-v1-fork/eq/e12-500ep.json` | 23.09 | weights-json | `KEEP-CITED` |
| `out/fit-diagnostic-v1/v1-gate-step4000.json` | 23.09 | weights-json | `KEEP-CITED` |

## 精确重复组（按可回收容量排序）

| 重复 SHA | 份数 | 单份 MiB | 可回收 GiB | 路径 |
|---|---:|---:|---:|---|
| `114b64e71ba6e5a6` | 2 | 19.48 | 0.02 | `out/l0-entities/l0-entities.json.step2000.json`<br>`out/l0-entities/l0-step2000.json` |
| `87b79ec32d571b62` | 2 | 19.36 | 0.02 | `out/capability-plan-v1/unified-b128.json`<br>`out/unified-gpu-b128/step030000.json` |
| `13ebd0c383787dd6` | 2 | 19.06 | 0.02 | `out/capability-plan-v1/warm-4161.json`<br>`out/capability-plan-v1-fork/d-step40000-unified-zeroed.json` |
| `db20603d44959af0` | 2 | 12.10 | 0.01 | `out/reasoning-expansion/fresh-size-v1/init.json`<br>`out/reasoning-expansion/position-v1/init/fresh-learned-s42.json` |
| `3f1f869504750bdf` | 2 | 12.06 | 0.01 | `out/reasoning-4k.json`<br>`out/reasoning-batch-stage3-step000500.json` |
| `a825739359ca38c0` | 2 | 12.05 | 0.01 | `out/reasoning-expansion/v4-lr003-1000step-v1/step001000-step000500.json`<br>`out/reasoning-expansion/v4-lr003-contrast-v1/step000500.json` |
| `2ef26d0b57a58684` | 2 | 12.05 | 0.01 | `out/reasoning-expansion/v4-lr003-1000step-v1/step001000.json`<br>`out/reasoning-expansion/v4-lr003-2000step-v1/step002000-step001000.json` |
| `ea4bec1a0a1361ba` | 2 | 12.05 | 0.01 | `out/reasoning-expansion/original-33-paired-sampler-v1/step000500.json`<br>`out/reasoning-expansion/original-33-counterfactual-ranking-v1/control/step000500.json` |
| `3e66088f2672da58` | 2 | 12.05 | 0.01 | `out/reasoning-expansion/rename-consistency-ab-v1/control-lambda0.json`<br>`out/reasoning-expansion/same-scene-sampling-ab-v1/control.json` |
| `15ac0f199bd142de` | 2 | 12.05 | 0.01 | `out/reasoning-expansion/answer-only-values-ab-v2/control-step500.json`<br>`out/reasoning-expansion/semantic-contrast-v1/size/size-direct-s42/step000500.json` |
| `f0874a87756b6dca` | 2 | 12.04 | 0.01 | `out/reasoning-expansion/size-stability-v1/size/size-direct-s42/step001000.json`<br>`out/reasoning-expansion/gelu-control-v1/initial/relu.json` |
| `59acf778f3cecb7d` | 2 | 7.53 | 0.01 | `out/rabbit-chat-4k.json`<br>`out/rabbit-v6-4k.json` |

## L0 相关

| 路径 | MiB | step | 最终 | 动作 |
|---|---:|---:|---|---|
| `out/l0-entities/l0-entities.json.step2000.json` | 19.48 | 2000 | 是 | `KEEP-CITED` |
| `out/l0-entities/l0-step1200.json` | 19.53 | 1200 |  | `ARCHIVE-CANDIDATE` |
| `out/l0-entities/l0-step1600.json` | 19.48 | 1600 |  | `ARCHIVE-CANDIDATE` |
| `out/l0-entities/l0-step2000.json` | 19.48 | 2000 | 是 | `DEDUPE-CANDIDATE` |
| `out/l0-entities/l0-step400.json` | 19.57 | 400 |  | `ARCHIVE-CANDIDATE` |
| `out/l0-entities/l0-step800.json` | 19.54 | 800 |  | `ARCHIVE-CANDIDATE` |

## Go 直接读取权重的入口

底层只有两个读取器：
- `internal/training/checkpoint.go:82` `LoadCheckpoint` / `:90` `LoadCheckpointBytes`：先识别 `.tgpt` magic，命中走 `weights.Decode`，否则按 JSON 解析（2026-11-30 接入）。
- `internal/weights/tgpt.go:120` `Decode`：**只解析 `.tgpt`**；`Encode` 只写 `.tgpt`。

| 入口 | 文件:行 | 读取 | 默认路径 |
|---|---|---|---|
| `serve` | `internal/server/server_cli.go:106` | JSON / `.tgpt` | `out/rabbit-ascii-4k.json` |
| `chat` | `internal/cli/chat_cli.go:669` | JSON / `.tgpt` | `out/rabbit-ascii-4k.json` |
| `eval-chat` | `internal/eval/eval_chat.go:37` | JSON / `.tgpt` | `out/rabbit-ascii-4k.json` |
| `eval-reasoning` | `internal/eval/eval_reasoning.go:113` | JSON / `.tgpt` | `out/reasoning-4k.json` |
| `generate` | `internal/cli/commands.go:179` | JSON / `.tgpt` | `out/model.json` |
| `train-chat -init` | `internal/cli/chat_cli.go:252` | JSON / `.tgpt` | 用户路径 |
| `model-init -template` | `internal/cli/model_init.go:31` | JSON / `.tgpt` | 用户路径 |
| `inspect-protocol` | `internal/cli/protocol_io.go:133` | JSON / `.tgpt` | `out/rabbit-ascii-4k.json` |
| `generate-protocol` | `internal/cli/protocol_io.go:179` | JSON / `.tgpt` | `out/rabbit-ascii-4k.json` |
| `extend-vocab` | `internal/cli/protocol_vocab.go:153` | JSON / `.tgpt` | `out/rabbit-chat-4k.json` |
| `weights -in` | `internal/cli/weights.go:45/51/60` | `.tgpt`→`weights.Decode`；JSON→`LoadCheckpoint` | 用户路径 |

测试/探针（`internal/training/*_probe_test.go`、`internal/eval/*_test.go`、`internal/cli/*_test.go`）多数由环境变量开启；运行时默认入口都经 `LoadCheckpoint`，JSON 与 `.tgpt` 都支持。`internal/data/defaults.go:3` 把 `DefaultChatCheckpoint` 固定为 `out/rabbit-ascii-4k.json`。

## 建议的下一步

1. 先看 CSV 的 `action` 与 `refs` 两列；`KEEP-PROTECTED` / `KEEP-CITED` / `KEEP-FINAL` 不要动。
2. `DEDUPE-CANDIDATE` 去重前，确认被删除路径没有被 contract/manifest 以外的脚本硬编码；CSV 的 `referenced` 只覆盖 docs/scripts，不覆盖运行时配置。
3. `ARCHIVE-CANDIDATE` 与 `REVIEW-ADAM` 建议移动到 `out/archive/` 并保留原相对路径，写一份 `archive-manifest.json` 记录原路径/SHA/大小；不要直接 `rm`。
4. 若要转 `.tgpt`：f32 约省 80%，f64 约省 62%；Adam 状态不能转。转换前先核对 `est_tgpt_*` 列和引用。
5. **`training.LoadCheckpoint` 已识别 `.tgpt` magic（2026-11-30 接入）**；`weights` 子命令仍可 `-inspect`/`-verify-against`。`weights` 和 Python `convert` 仍只写 `.tgpt`，没有 `.tgpt`→JSON 的反向命令。

本清单不改变任何文件；归档/删除需要另行确认。
