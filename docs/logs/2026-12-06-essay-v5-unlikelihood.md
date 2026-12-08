# 2026-12-06 essay v5：repeat unlikelihood 单变量重训

## 问题

v4 + repetition penalty 1.15 把作文 rubric 从 73.79 抬到 96.85、截断 63→13，但残余复读仍在：片段最高重复中位 31，98/100 行仍有 ≥10 次重复，样例仍是“小鸟说：好的”“小鸟在唱歌唱歌”。penalty 只压解码结构，压不住内容层的重复概率。

## 处理

在 `tools/torch_train.py` 增加可选的 token 级 repeat unlikelihood：

- 对每个目标位置，若该 token 在最近 `--repeat-window`（64）个目标 token 内出现过，则加 `-log(1 - p(token))`；
- 只对 `--repeat-categories essay`（前缀匹配 `essay.p1`）的行生效；
- 总损失 = 原损失 + `--repeat-unlikelihood-weight` × UL；
- 默认权重 0，不影响历史命令；训练日志每行打印 `ul=`。

v5 除损失项外全部与 v4 相同：

| 项 | 值 |
|---|---|
| 数据 | `/root/autodl-tmp/p0-pilot-20261206-v4/data/mix.jsonl`，189,785 行，SHA256 `a43c35924d57462cb931d13c3a872630da007b6877a1064e28a8c1d792de50b9` |
| 初始化 | `mixed-2026-12-05-120249-comprehensive-balanced-course.json`，SHA `a7612171…` |
| 类别权重 | 与 v3/v4 相同（math .19 / reasoning .16 / tools .10 / cot .08 / essay .07 / chat .12 / 回放 .28） |
| steps × batch | 22,000 × 32（3.71 epoch） |
| lr / seed | 1e-4 / 20261206 |
| UL | 权重 0.1、窗口 64、类别 essay |
| 输出 | `/root/autodl-tmp/p0-pilot-20261206-v5/data/p0-pilot-run5.json` |
| 日志 | `/root/runs/p0-pilot-20261206-v5.log` |
| 启动脚本 | `scripts/p0-pilot-v5-launch.sh` |
| deployment | false |

冒烟（20 步 batch 4）：第 16 步命中作文 batch，`ul=0.5599`，损失项生效。

## 证据

- 训练：`started_at=2026-12-06T17:27:14+0800`，`finished_at=2026-12-06T18:25:53+0800`，3,519 s；末步 `loss=0.6022 ul=0.2565`；`final_loss=0.5265`。
- 权重：`p0-pilot-run5.json`，SHA256 `9ca912346f6a35d1a837ef4a9dbb76f0b17f57c68b619a2c1296c1619f510236`，`deployment=false`。
- UL 从开训 0.44 降到末步 0.26，说明重复 token 的概率在下降。
- 评测：`p0-pilot-eval-v5-greedy.json`、`p0-pilot-eval-v5-penalty.json` 及两份 `.full.json`。

### 六能力（v4 vs v5）

| 能力 | v4 贪心 | v5 贪心 | v4 penalty | v5 penalty |
|---|---:|---:|---:|---:|
| math | 58 | 58 | 56 | **59** |
| reasoning | 79 | **80** | 79 | **80** |
| chat | 47 | **50** | 47 | **50** |
| essay rubric（截断） | 73.79（63） | **79.04（63）** | 96.85（13） | **97.97（16）** |
| tools full / final | 63 / 64 | **67 / 68** | 63 / 64 | **66 / 68** |
| cot | 41 | **46** | 43 | **44** |

结论：v5 相对 v4 没有一项回归，chat/tools/cot 反而上升；UL 与 penalty 可以叠加。

### 作文全文（100 篇）

| 指标 | v4 贪心 | v5 贪心 | v4 penalty | v5 penalty |
|---|---:|---:|---:|---:|
| 截断 1024 | 63 | 63 | 13 | 16 |
| 零句末标点 | 43 | 26 | 0 | 0 |
| ≥5 句 | 14 | 38 | 84 | **99** |
| 唯一字中位 | 36 | 36 | 100 | **104** |
| 唯一字 ≥80 | 2 | 2 | 74 | **79** |
| 以标点结尾 | 26 | 22 | 68 | **77** |
| 片段最高重复中位 | 127 | 150 | 31 | **18** |
| ≥10 次片段重复的行 | 100 | 100 | 98 | **81** |
| rubric 均分 | 73.79 | 79.04 | 96.85 | **97.97** |

判定：

- UL 明显降低内容重复（penalty 下片段重复中位 31→18，重复 ≥10 的行 98→81），句读与用字也更好。
- 但**没有解决截断**（贪心仍 63/100），也没有消除复读（81/100 行仍有 ≥10 次片段重复）。样例仍有“蜗牛爬呀爬呀爬呀”“大象又香又香又香”。
- rubric 97.97 继续高估可读性，不能作为作文能力通过的单一依据。

## 状态

部分解决：UL 单变量有效、无跨能力回归，复读下降但未清除；v5 仍不是交付候选。下一步假设：

1. 把 UL 权重从 0.1 提到 0.2–0.3，看重复是否继续下降；
2. 加 n-gram（4-gram）unlikelihood，直接惩罚“即将续写已出现片段”的 token；
3. 给 `。！？`/EOS ×2–3 权重，解决贪心 63% 截断；
4. 三项分开跑，仍按单变量 + 六能力矩阵验收。

