# 小学模型交付候选 v0（989c）打包

日期：2026-12-06，Asia/Shanghai。

## 问题

用户明确要求：当前核心诉求不是继续做实验，而是让模型能交付。12-05 的连续修复训练全部被拒收，没有任何候选满足六能力全过；需要从现有权重中选出一个可交付的单权重 v0，并明确能力边界，而不是再开一轮开放实验。

## 根因与选择

- 989c（`elementary-unified-repair-20261204-v1`）是现有候选中综合最均衡的：聊天 77、推理 54、完整 CoT 36；作文 0、数学 6、旧协议工具整链 4。
- 主候选 a761（18,526 步）数学/推理略高，但聊天 41、完整 CoT 26，不适合通用对话。
- 低学习率探针 b65 聊天 70、CoT 32，仍超过 5 点回归线。
- 因此 v0 采用 989c，产品口径限定为“聊天 + 推理 + 思维链”；作文/数学/工具明确标注未就绪。

## 处理

- 在不覆盖任何旧产物的前提下，新建交付目录：
  `D:/workspaces/GolandProjects/tinygpt-go/out/delivery-v0-elementary-989c-20261206/`
- 复制权重、meta 和 xz 传输件；写入 SHA256、`delivery.json`、`README.md`。
- 权重 SHA256：`989c6c2b0a1657c8851de0b5dcf19687adb63ebe3f92275d39d4ff118da8fba4`
- 权重大小：499,196,584 字节
- meta SHA256：`c69599195184a90abe69a4c281156974fc4813b5cff662f4a85d66f4d6104c7d`
- 配置：vocab 5190、context 8192、dim 384、heads 12、layers 9、GELU、fused、23,071,488 参数。
- 没有训练、没有改模型、没有部署；`deployment=false`。

## Go 加载烟测

在 `codex/units-contract-20m` 工作树（含 82876ce 的 8K 支持）实际执行：

```powershell
go run . generate -model "D:/workspaces/GolandProjects/tinygpt-go/out/delivery-v0-elementary-989c-20261206/model.json" -prompt "你好" -tokens 2
```

结果：exit 0，输出 `你好放`，耗时约 9.5 秒。该结果只证明 989c 能被 Go 运行时加载并完成前向/贪心生成，不是质量评测。master 的运行时上限仍是 4096，不能直接加载该检查点；必须使用 codex 分支或先合入 82876ce。

## 六能力与实际边界

面板为已打开的保留集，每项 100 题，“内容正确 + 严格停止”同时通过：

| 能力 | 989c |
|---|---:|
| 聊天 | 77/100 |
| 作文 | 0/100（正常停止 89/100，内容 0/100） |
| 数学 | 6/100 |
| 推理 | 54/100 |
| 工具旧协议整链 | 4/100 |
| 完整思维链 | 36/100 |

补充：标准协议单工具 47/100；真正 1–3 步规划 0/100；古诗全文训练问法 0/306、新问法 0/306。12-05 核心数学附加面板的开放新算式 169/800、显式过程 141/800 是另一分母，不能与 100 题六项面板混报。

## 证据

- 交付包：`D:/workspaces/GolandProjects/tinygpt-go/out/delivery-v0-elementary-989c-20261206/`
- 交付清单：`docs/delivery/v0-elementary-989c.json`
- 说明：`docs/delivery/v0-elementary-989c.md`
- 六能力报告：`out/elementary-unified-repair-20261204-v1/content-review-v1/report.json`
- 逐题标注：`out/elementary-unified-repair-20261204-v1/content-review-v1/annotations.jsonl`
- 训练日志：`docs/logs/2026-12-05-unified-repair-full-course-training.md`
- 12-05 日志与脚本提交：`23734cd`

## 状态

**用户于 2026-12-06 选择按 v0 交付，交付包已接受；不是六能力全过。** 作文/数学/工具未就绪，`deployment=false`，生产接线尚未执行。下一步如果要做六能力交付，只允许一次有界修复：从 989c 出发，只补作文/数学/工具，聊天与 CoT 设 5 点回归门；通过则替换 v0，不通过仍交付 v0。不得用另一个权重分别补能力。
