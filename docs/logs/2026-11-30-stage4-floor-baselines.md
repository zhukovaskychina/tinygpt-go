# 2026-11-30 阶段 4 各开发集的训练前地板

## 问题

阶段 4.2–4.4 的课程数据（数字比较 D1–D3、算术 A/S、方程 E1–E5）都已生成并核验，但**没有一份"训练前"的分数**。
只有 D1 后来单独训过（`2026-11-30-numeric-compare-result.md`，开发 17/22）。其余档位在 GPU 训完之后，
无论报 30% 还是 70%，都没有参照物说明它是"学会了"还是"本来就能蒙对"。
阶段 3.3 就是因为基线没人产出，验收根本跑不起来——同一个缺口。

## 处理

用现有检查点 `out/capability-plan-v1/warm-4161.json` 直接推理，**不训练**，对 11 个开发集各出一份地板：

- 数字比较、算术：`out/fit-diagnostic-v1/tinygpt-uni.exe`，`-answer-format proof`
- 方程：`out/capability-plan-v1-fork/tinygpt-eq.exe`，`-answer-format equation`

**为什么方程要换二进制**：`tinygpt-uni.exe` 构建于 11-29 21:44，早于方程的协议支持，
`-answer-format equation` 直接报 `invalid evaluation arguments`；源码 `internal/eval/eval_reasoning.go:102`
已支持 `proof|direct|equation|raw`，只是那个二进制是旧的。`tinygpt-eq.exe`（11-30 02:49）可用。

统一设置：贪心解码、`-tokens 64`、dev 集全量、不设 limit。

## 证据

检查点：`out/capability-plan-v1/warm-4161.json`，SHA256 `13ebd0c383787dd651a230d14521fba9ffc6c72e9aa4f8b8cfaa92d08a8a7890`，
配置 3 层 / 64 维 / 4 头 / 词表 4,161 / context 4096 / fused。

| 开发集 | 行数 | 逐题正确 | 格式正确 |
|---|---:|---:|---:|
| D1 数字比较（一位数） | 20 | 0 | 0 |
| D2 数字比较（一位 vs 两位） | 360 | 0 | 0 |
| D3 数字比较（两位 vs 两位） | 1,623 | 0 | 0 |
| A0 两位数+一位数（不进位） | 99 | 0 | 22 |
| A1 两位数+一位数（进位） | 81 | 0 | 16 |
| A2 两位数+两位数（进位） | 727 | 0 | 76 |
| S0 两位数−一位数（不退位） | 81 | 0 | 0 |
| S1 两位数−一位数（退位） | 81 | 0 | 0 |
| S2 两位数−两位数（退位） | 324 | 0 | 2 |
| E1 `x+5=12` | 27 | 0 | 0 |
| E2 `3x=12` | 15 | 0 | 0 |
| E3 `2x+5=13` | 130 | 0 | 0 |
| E4 `2(x+3)=14` | 130 | 0 | 0 |
| E5 `3x+2=x+8` | 584 | 0 | 0 |

原始输出：`out/capability-plan-v1/floor/floor-*-dev.raw.json`，运行日志 `out/capability-plan-v1/floor/run.log`。

失败形态不是"答错"，是**输出协议根本没建立**。样例（D3）：

```
推导：否。
```

样例（E5）：

```
推导：根据已知信息判断；答案：根据已知信息判断；答案：是。
```

模型把大小题的输出习惯（`推导：否。`）搬到了数值题上。这一档的意义是：**这些协议在没有对应课程时不可达**，
所以 GPU 训完后任何非零分数都只能归因于课程本身，不存在"瞎蒙也能得几分"的干扰。

算术是个例外：A0 22/99、A1 16/81、A2 76/727 能解析出 `推导：…；答案：…` 的骨架——因为模型本来就会写这个句型，
但它写不出正确结果，正确率仍是 0。所以对算术而言，**地板约束的是正确率，不是格式**；
后续报结果时必须把"格式正确"和"答对"分开说，不能用格式分掩盖答案为 0。

## 与已有结果的对照

| 档 | 训练前地板 | 训练后 | 出处 |
|---|---:|---:|---|
| D1 数字比较（开发 20 行） | 0/20 | 17/22（77.3%，500 epoch） | `2026-11-30-numeric-compare-result.md` |
| D3 零样本（未见两位数） | — | 1,175/1,638（71.7%），十位相同仅 44.3% | 同上 |

D1 的训练后结果说明协议是可学的；D3 的零样本结果说明"十位不同"那部分靠比首位字符就能过，
不是位值推理——这也正是 D2/D3 必须真训的理由。

## 数据状态的两处变化（测量时发现）

1. **算术课程被拆成了两个目录，第一轮把目录测错了。** 计划 4.3 对应的 A0–A2 / S0–S2 在
   `data/arithmetic-two-digit/v1/`（开发 99 / 81 / 727 / 81 / 81 / 324，与计划表逐项吻合）；
   而 `data/arithmetic/v1/` 是并行会话新建的**一位数**档（A1/A2/S1/S2 + 九九表 M1）。
   第一轮误用后者，已按正确目录重测，上表就是重测结果。一位数那份也顺手测了，全部 0 分、格式 0：

   | 一位数档（`data/arithmetic/v1`） | 行数 | 正确 | 格式 |
   |---|---:|---:|---:|
   | A1 / A2 | 7 / 8 | 0 / 0 | 0 / 0 |
   | S1 / S2 | 11 / 9 | 0 / 0 | 0 / 0 |
   | M1 九九表 | 15 | 0 | 0 |
2. **数字比较的开发集也比计划里的小**：D1 20（计划写 22）、D3 1,623（计划写 1,638）。
   差值是相等对只生成一条所致（生成器注释已说明），计划表未同步。

这两处不做修改，只记录——数据由并行会话维护，避免两处同时改同一份产物。

## 顺带补上的一个验证缺口

方程的逐步判分器此前只在合成用例上验证过，从没跑过真实模型输出。本轮拿 886 条真实地板输出跑了一遍
`python -I scripts/verify_equations.py --score out/capability-plan-v1/floor/floor-e*-dev.raw.json`：

```
e1  27 题   答案 0 / 代回 0 / 步骤全对 0 / 两者都对 0
e2  15 题   同上全 0
e3 130 题   同上全 0
e4 130 题   同上全 0
e5 584 题   同上全 0
```

没有崩溃、没有把垃圾输出误判为正确，四项指标分开报。这说明"训练 → 导出 → `eval-reasoning` → 逐步判分"
这条链路对真实输出是通的，GPU 训完后可以直接用。

## 状态

- 地板测量：**已完成**。15 个开发集**正确率全部为 0**；格式分只有算术 A0/A1/A2 不为 0（22/99、16/81、76/727），
  其余（数字比较、一位数档、方程）格式也是 0。
- 未完成：算术/方程的训练仍然只在 GPU 会话里做，本机没有训练。
- 下一次要验证的假设：D2/D3 在 GPU 训完后能否超过"比首位字符"的浅层线索（D3 十位相同子集 > 44.3% 才算学到位值比较）。

## 复现

```powershell
# 数字比较
.\out\fit-diagnostic-v1\tinygpt-uni.exe eval-reasoning -model out\capability-plan-v1\warm-4161.json `
  -cases data\numeric-compare\v1\d3-dev.proof.jsonl -training data\numeric-compare\v1\d3-train.proof.jsonl `
  -answer-format proof -tokens 64 -out out\capability-plan-v1\floor\floor-d3-dev.raw.json

# 算术（两位数课程，注意目录是 arithmetic-two-digit）
.\out\fit-diagnostic-v1\tinygpt-uni.exe eval-reasoning -model out\capability-plan-v1\warm-4161.json `
  -cases data\arithmetic-two-digit\v1\a2-dev.proof.jsonl -training data\arithmetic-two-digit\v1\a2-train.proof.jsonl `
  -answer-format proof -tokens 64 -out out\capability-plan-v1\floor\floor-2d-a2-dev.raw.json

# 方程（必须用带 equation 支持的二进制）
.\out\capability-plan-v1-fork\tinygpt-eq.exe eval-reasoning -model out\capability-plan-v1\warm-4161.json `
  -cases data\equations\v1\e5-dev.equation.jsonl -training data\equations\v1\e5-train.equation.jsonl `
  -answer-format equation -tokens 64 -out out\capability-plan-v1\floor\floor-e5-dev.raw.json
```
