# 小学模型交付候选 v0（989c）

- 状态：`delivered_v0_scoped`（用户于 2026-12-06 接受按 v0 交付），`deployment=false`（尚未接生产）
- 定位：单权重，聊天、推理、完整思维链可用；作文、数学、工具标注为未就绪
- 创建日期：2026-12-06

## 交付结论

用户已选择按 v0 交付：以 989c 作为当前单权重交付版本，产品口径限定为“聊天 + 推理 + 思维链”。作文、数学、工具未就绪，不宣称六能力全过；生产接线尚未执行，`deployment=false`。

## 文件

| 文件 | 说明 |
|---|---|
| `model.json` | 检查点，499,196,584 字节，SHA256 `989c6c2b0a1657c8851de0b5dcf19687adb63ebe3f92275d39d4ff118da8fba4` |
| `model.json.meta.json` | 原始训练 meta，SHA256 `c69599195184a90abe69a4c281156974fc4813b5cff662f4a85d66f4d6104c7d` |
| `model.json.xz` | 传输用压缩件，174,192,644 字节 |
| `model.json.sha256` | 权重校验文件 |
| `model.json.meta.sha256` | meta 校验文件 |
| `delivery.json` | 机器可读交付清单 |

## 六能力（已打开保留面板，每项 100 题）

以下数字要求“内容正确 + 严格停止”同时通过，不是单看格式：

| 能力 | 989c |
|---|---:|
| 聊天 | 77/100 |
| 作文 | 0/100（正常停止 89/100，但内容 0/100） |
| 数学 | 6/100 |
| 推理 | 54/100 |
| 工具旧协议整链 | 4/100 |
| 完整思维链 | 36/100 |

补充证据：

- 标准协议单工具闭环：47/100
- 真正 1–3 步工具规划：0/100
- 古诗全文：训练问法 0/306，新问法 0/306
- 12-05 核心数学附加面板：开放新算式 169/800、显式过程 141/800（与上面的 100 题六项面板不是同一分母）

## 能交付什么

- 日常聊天：77/100，是本轮所有候选里最高的。
- 推理：54/100，完整思维链 36/100。
- 可以作为“聊天 + 推理 + 思维链”v0 使用。

## 不能宣称什么

- **不是六能力全过。** 作文、数学、旧协议工具整链都未就绪。
- **不是盲测。** 所有面板都是已打开的开发/保留集。
- **不能把 47/100 单工具当成多步闭环。** 规划面板是 0/100。
- **不能用另一个权重补作文/数学/工具。** 交付规则仍是单一权重。
- **尚未接入生产。** `deployment=false`，需要用户明确批准后才做服务接线。

## 运行配置

- 词表 5190，上下文 8192，dim 384，heads 12，layers 9
- GELU，fused，23,071,488 参数
- 需要支持 GELU/版本 4 检查点和 8192 上下文的运行时；不要加载到只支持旧 4096 配置的服务里
- master 的运行时上限仍是 4096；必须使用 `codex/units-contract-20m`（含 82876ce 的 8K 支持）或先把该提交合入

## Go 加载烟测（2026-12-06）

在 `codex/units-contract-20m` 工作树实际执行：

```powershell
go run . generate -model "D:/workspaces/GolandProjects/tinygpt-go/out/delivery-v0-elementary-989c-20261206/model.json" -prompt "你好" -tokens 2
```

结果：exit 0，输出 `你好放`，耗时约 9.5 秒。该结果只证明 989c 能被 Go 运行时加载并完成前向/贪心生成，**不是质量评测**，也不能用这两个字判断模型能力。

## 建议的 v0 产品口径

在网页/API 中保留聊天、推理、思维链入口；作文、数学、工具先隐藏或明确标注“未就绪”。不要用系统提示或规则求解器替模型答题。

## 证据

- `D:/codex/worktrees/units-contract-20m/tinygpt-go/out/elementary-unified-repair-20261204-v1/content-review-v1/report.json`
- `D:/codex/worktrees/units-contract-20m/tinygpt-go/out/elementary-unified-repair-20261204-v1/content-review-v1/annotations.jsonl`
- `docs/logs/2026-12-05-unified-repair-full-course-training.md`
- `docs/logs/2026-12-06-delivery-v0-elementary.md`（待写入 codex 分支）

## 校验

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath 'model.json'
Get-FileHash -Algorithm SHA256 -LiteralPath 'model.json.meta.json'
```

期望值见 `model.json.sha256` 和 `model.json.meta.sha256`。
