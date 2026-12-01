# 大规模算术 / 方程 / 数值比较数据包

- 日期：2026-11-30
- 相关：[fit-diagnostic-v1.md](../fit-diagnostic-v1.md)、[SOURCES.md](../../data/SOURCES.md)

## 问题

用户希望按「力大飞砖」思路尽量扩大训练数据量，覆盖加减乘除、解方程、数值比较（含大数与负数）和逻辑。原数据规模：

| 家族 | 原规模 |
|---|---:|
| `data/arithmetic/v1` + `arithmetic-two-digit/v1` | 7,237 |
| `data/equations/v1` | 5,556 |
| `data/numeric-compare/v1` + `numeric-ge-le/v1` + `numeric-sort/v1` + `sorting/v1` | 52,000 |
| bAbI 中文（`data/babi-zh-stage12`） | 133,940 |

缺口：没有除法课程；数值比较只覆盖小整数；方程只有 E1–E5 的基础采样。

## 处理

新增生成脚本 `scripts/prepare_brute_force.py`，输出新目录 `data/brute-force/v1/`（不覆盖任何现有数据）。

生成内容：

| 家族 | 档位 | 行数 |
|---|---|---:|
| arithmetic | 一位/两位/三位加减、1×1/2×1/2×2 乘法、整除、带余数除法、两步混合运算 | 800,000 |
| equations | E1–E5 | 400,000 |
| comparison | 1/2/3/6 位正整数、负数与混合符号、相等、三数最大/最小 | 400,000 |
| **合计** | | **1,600,000** |

切分：`sha256(question)[:8] mod 20 == 0` 进 dev，其余 train。独立核对 train/dev 交集：算术 0、方程 0、比较 0。

逻辑：bAbI 生成器限制输出必须在 `data/babi-zh-stage12` 下，且只支持 stage 9/10/18。新增 `data/babi-zh-stage12/v2-large`（`--train-per-label 2000`），得到 58,896 行；与现有 v1（约 133,940 行）有重叠，未重复复制进本包，manifest 中以路径和哈希引用。

## 证据

- 生成：`python -I scripts/prepare_brute_force.py --arith-rows 800000 --equation-rows 400000 --compare-rows 400000`，耗时约 20 秒。
- 文件与 SHA256：`data/brute-force/v1/manifest.json`。
- 独立验算：随机抽取算术/方程 3,000 行、比较 5,000 行，逐题重算答案，错误 0。
- 体积：约 873 MB。
- 逻辑扩量：`python -I scripts/prepare_babi_zh_stage12.py --out data/babi-zh-stage12/v2-large --train-per-label 2000 --eval-per-label 200`，耗时 9.6 秒。

## 状态

已完成数据生成。**未训练、未评测**，因此没有任何「能力提升」结论。按 `AGENTS.md`，后续用这批数据训练时，必须先确认进入拟合区间，再按三态要求报整组全对、答案位 CE 与严格格式。

## 已知边界

- 除法答案中的带余数格式 `q余r` 是本次新定义，未来评测必须使用同一解析规则。
- 大量行是同一模板的采样重复（160 万行里只有约 64 万个不同问题）；这符合训练需要，但会拉低「不同场景数」。
- bAbI 逻辑数据无法线性扩量；要更多逻辑题需要扩展生成器到 stage 3–20，或另造中文形式逻辑题。
- 方程只到一元一次；二元、二次未覆盖。

## 追加：几何与词表扩展（同日）

新增 `scripts/prepare_brute_force_geometry.py`，输出 `data/brute-force/v1/geometry/`，400,000 行（train 380,942 / dev 19,058），覆盖长方形、正方形、三角形、直角三角形与圆，共 10 档，答案全部为整数。

词表限制：`勾/股/斜/四/径` 与小数点 `.` 不在 649 字检查点词表内，因此：
- 「勾股定理」「斜边」「平行四边形」「半径」「3.14」无法直接编码；
- 几何题改用同义改写：「直角三角形两条直角边…第三条边」「圆的中心到边」；圆题写「圆周率是3」；
- 生成器在写任何一行之前会用检查点词表校验模板，出现表外字符直接报错。

独立验算：几何 2,000 行抽样逐题重算，错误 0。

词表扩展实测：
- 目标文件 `data/brute-force/v1/vocab-extension.txt`，21 个缺失字符（勾股斜四径互组取约π.×÷=-()[]{}）。
- `extend-vocab -model <中性初始化> -target-vocab ... -out out/reasoning-expansion/vocab-extension/neutral-plus-geometry.json -seed 42`
- 结果：649 → 670 字，参数 493,568 → 496,256，`legacy_logits_verified=5192`，旧字符 logits 逐位不变，新字符未训练。
- 迁移清单：`out/reasoning-expansion/vocab-extension/neutral-plus-geometry-migration.json`。

注意：扩展后的新字符需要训练才能使用；现有冻结检查点仍在旧词表上，属于新的模型分支，不能与旧检查点直接对比。

## 追加：运算优先级、分数与负数词表问题（同日）

新增 `scripts/prepare_brute_force_math_extra.py`，输出两个家族各 300,000 行：
- `precedence/`：10 档，覆盖先乘除后加减、从左到右、文字括号（「a加b的和乘c」）、三运算符组合；答案全部非负整数。
- `fractions/`：6 档，同分母加减、分数乘除、分数比较、化最简；答案用「d分之n」表示，整数结果写整数。

独立验算：优先级与分数共抽样 40,000 行，按题目实际运算符顺序求值，错误 0。

**负数词表问题**：基础 649 字表里没有 `-`、`负`、`零`。`comparison` 家族中的负数题使用了 `-`，因此这部分无法被基础词表编码，必须用扩展词表训练，或删除负数比较行。已在 `data/brute-force/v1/manifest.json` 的 `vocabulary_requirement` 中记录。

词表扩展更新：目标文件扩为 23 个字符（新增 `负`、`零`），实测 649 → 672 字，参数 493,568 → 496,512，`legacy_logits_verified=5192`；输出 `out/reasoning-expansion/vocab-extension/neutral-plus-math.json`。

当前总规模：2,600,000 行（train 2,474,032 / dev 125,968），约 1.1 GB。

## 追加：第二批题型（9 个家族，180 万行）

新增 `scripts/prepare_brute_force_math_extra2.py`，输出到 `data/brute-force/v1/`：

| 家族 | 档位 | 行数 |
|---|---|---:|
| inequalities | 不等式 5 档 | 200,000 |
| systems | 二元一次方程组 2 档 | 200,000 |
| percent | 百分数 2 档 | 200,000 |
| averages | 平均数 3/4/5 个数 | 200,000 |
| volumes | 长方体/正方体体积 | 200,000 |
| sequences | 等差序列求下一项 | 200,000 |
| conversions | 时间/长度/质量/容积换算 12 档 | 200,000 |
| square-root | 平方根 2 档 | 200,000 |
| gcd-lcm | 最大公约数/最小公倍数 | 200,000 |

独立验算：9 个家族共抽样 45,000 行，逐题重算，错误 0。

第一版生成后因重复率过高（换算 200,000 行只有 396 个不同问题、数列 1,188 个）重做了一次：扩大参数范围（方程组 x/y 到 999、数列 3–6 项且公差到 99、换算数值到 9999 并补足 12 种单位对、平方根到 999），重生成后不同问题数分别为 190,262 / 181,485 / 97,314 / 96,110 等。

**词表扩展**：基础词表还缺少 `=` 和 `余`，即方程答案 `x=1`、带余数除法 `7余2` 原本无法编码。扩展文件扩到 48 个字符（补充 `=`、`余`、`百`、`倍`、`约`、`米`、`克`、`升` 等），实测 649 → 697 字，参数 493,568 → 499,712，`legacy_logits_verified=5192`；输出 `out/reasoning-expansion/vocab-extension/neutral-plus-math2.json`。

当前总规模：4,400,000 行（train 4,183,973 / dev 216,027），约 2.4 GB。

## 追加：函数调用轨迹（第五个能力，300,000 条）

新增 `scripts/prepare_brute_force_tools.py`，输出 `data/brute-force/v1/tools/`：300,000 条轨迹（train 284,767 / dev 15,233），固定 4 个工具（`add`、`multiply`、`get_time`、`get_weather`）。

轨迹格式为两组普通 user/assistant 消息，不改编码器：

```
用户：帮我算一下12加34。
助手：调用：{"name":"add","arguments":{"a":12,"b":34}}
用户：结果：46
助手：12加34等于46。
```

分类：add 90k、mul 60k、time 40k、weather 60k、no-call 30k、error 20k。切分按类型分层（每 20 个不同轨迹取 1 个进 dev），保证六类都有 dev。

独立验算：抽样 20,000 条，检查消息数、角色顺序、`调用：` JSON 可解析、工具名与参数精确匹配、`结果：` 与最终答案引用关系、无调用题不含 `调用：`，错误 0。

词表：JSON 语法字符只在 4,161 字的 `data/vocab/unified-v1` 里齐全，基础 649 字表不够；本家族必须用统一词表训练。

宿主契约：模型只生成调用动作，宿主解析、校验、执行、追加结果；不按关键词替模型选工具，无效 JSON/未知工具/缺参计失败。

当前总规模：4,700,000 行（train 4,468,740 / dev 231,260），约 2.5 GB。

## 追加：小学缺口五类 + 7.1M 统一初始化（2026-12-01）

新增 `scripts/prepare_brute_force_elementary.py`，输出到 `data/brute-force/v1/`，每类 200,000 行：

| 家族 | 覆盖 | 不同问题 |
|---|---|---:|
| decimals | 一/两位小数加减、小数乘整数、小数乘小数、小数除以整数、小数比较 | 136,738 |
| mixed-numbers | 假分数↔带分数、同分母带分数加减、带分数比较 | 33,775 |
| areas | 平行四边形面积/周长、梯形面积 | 195,614 |
| ratios | 解比例、化简整数比、按比例分配 | 193,400 |
| word-problems | 购物、找零、平均分、行程、读书、工作量、两步购物 | 105,318 |

独立验算：五类共抽样 15,000 行，错误 0。

**修掉的 bug**：带分数减法在交换两个操作数时只换了整数部分、没换分数部分，导致题干与答案不一致。重生成后复验通过。

词表：五类所需字符（`.`、`又`、`梯`、`例` 等）全部在 4,161 字统一词表内，无需再扩词表。

新增 `cmd/elementary-init/main.go`，按显式配置创建随机初始化检查点：

```
go run ./cmd/elementary-init -vocab data/vocab/unified-v1/vocabulary.txt \
  -out out/elementary-7m/init.json -dim 256 -layers 6 -heads 8 -context 1024 -gelu -seed 42
```

结果：`vocab=4161 parameters=7117824 context=1024 dim=256 heads=8 layers=6 gelu=true`，检查点 `out/elementary-7m/init.json`。

当前总规模：5,700,000 行（train 5,419,022 / dev 280,978），约 3 GB。
