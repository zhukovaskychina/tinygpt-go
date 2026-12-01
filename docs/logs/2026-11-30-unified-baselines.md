# 2026-11-30 · 阶段 3.3 的"单独训练基线"补齐，以及沿途发现的两个数据问题

## 问题

阶段 3.3 的验收标准是"每项能力都不低于单独训练的 90%"，`scripts/train-unified-resume.ps1`
也有 `-Baselines` 参数来算地板——但仓库里**从来没有这份基线文件**，所以验收这一步跑不起来，
`summary.json` 只会输出原始数字而不会判定通过与否。

本轮只做离线工作（不训练），把这份基线补出来，并顺带核验共享目录里并行会话新加的算术档位。

## 根因

1. **基线没有定义来源**。"单独训练的 90%"要能算，必须先固定：用哪个检查点、哪份开发用例、
   哪套解码设置。没有这层约定，任何数字都可以自称基线。
2. **常识项根本没有可比模型**。`out/elementary-4k.json` 是纯语言模型检查点：词表 127 字符，
   不含换行与 `问：`/`答：` 标签。`eval-reasoning` 加载即报
   `checkpoint is not a dialog model: newline token missing`，237 条用例全部无法评测。
3. **并行会话新增的 m1（九九表）档存在训练/开发泄漏**（见下）。

## 处理

- 新增 `scripts/build_unified_baselines.py`：只读已有的 raw 评测输出，汇总成
  `baselines.json`，并记录每个数字的来源（检查点、用例集、raw 文件的 SHA256）。拒绝覆盖已有文件。
- 新增 `out/capability-plan-v1/baselines-v1/spec.json`：把"基线是什么"写成可复核的约定。
- 用 `out/capability-plan-v1/accept.exe` 跑三项基线评测（**推理，不是训练**）：
  - `warm-4161.json` × size-dev（`-answer-format proof -tokens 64`）
  - `warm-4161.json` × information-dev（同上）
  - `rabbit-chat-4k.json` × `data/persona/dev.jsonl`（`eval-chat`）
- 把 `data/elementary/eval.jsonl` 转成 `ReasonCase` 结构试评 elementary，确认该检查点不可用于对话协议。
- 扩展 `scripts/verify_arithmetic.py`：覆盖并行会话新增的 `m1` 档（该档 schema 不同，
  没有 `num_a/num_b`，操作数只能从题面解析），并把它并入切分泄漏检查。

## 证据

基线（`out/capability-plan-v1/baselines-v1/baselines.json`）：

| 能力 | 检查点 | 逐题 | 格式 | 90% 地板 |
|---|---|---:|---:|---:|
| reasoning-size | `warm-4161.json` | 142/384 = 0.3698 | 384/384 | 0.3328 |
| reasoning-information | `warm-4161.json` | 279/384 = 0.7266 | 384/384 | 0.6539 |
| persona | `rabbit-chat-4k.json` | 12/12 = 1.0000 | 12/12 | 0.9000 |

elementary 试评：`0/237`，`format=0`，全部报
`checkpoint is not a dialog model: newline token missing` —— 不是模型答错，是检查点协议不兼容。

补充试评（确认不是检查点选错了）：用唯一的对话格式模型 `rabbit-chat-4k.json` 跑同一批题，
`0/20`、格式 20/20，输出形如 `0+15等于几？ → 等于1。`、`1+16等于几？ → 等于2。`
——格式全对但完全不会算，说明它是角色模型而非基础问答模型，不能顶替常识基线。
因此常识项目前**没有任何可比基线**，只能等一个以对话格式训练的基础问答模型。

`m1` 档泄漏：`m1-train` 64 行只有 42 个无序操作数对，`m1-dev` 17 行 16 个无序对，
两组交集 **13 个**。九九表总共只有 45 个无序对，说明它是按行或按有序对切的，
不是按无序对切的——开发集里几乎全是训练中见过的数对，分数会虚高。
`data/arithmetic/v1/README.md` 里"训练与开发的数字对互斥"对 m1 不成立。

同一份 README 还有两处与现状不符：档位规模写的是 A1 28/8、S1 44/11，实际文件是 324/324；
协议示例写成「推导：…。答案：85。」少了分号，而实际数据是「；答案：」。

三个核验器在并行会话重建过的数据上仍然全部通过（numeric / arithmetic 含 m1 泄漏项 / equations）。
`go build ./...`、`go vet ./...`、`go test ./...` 通过。

## 状态

**部分解决。**

- 已解决：阶段 3.3 的基线机制与三个能力的实测数字；m1 泄漏已定位并已上报给 GPU 会话。
- 未解决：
  1. elementary 仍无对话格式基线，阶段 3.3 的常识项**没有地板**，不能宣称通过。
  2. ~~m1 的切分需要按无序对重做~~ → **当晚已修**：可交换运算改为按无序对切分，
     `m1` 训练/开发无序对交集从 13 降为 0，详见 `2026-11-30-arithmetic-split-fix.md`。
  3. 基线只是退化参照：size 基线本身只有 37.0%，不能当成能力达标。
