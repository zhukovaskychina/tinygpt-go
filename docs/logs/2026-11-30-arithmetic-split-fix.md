# 2026-11-30 · 算术数据目录冲突与切分泄漏修复

## 问题

两个会话在同一天各自往 `data/arithmetic/v1/` 写课程，档位名完全相同：

| 来源 | 档位语义 | 规模 |
|---|---|---|
| 本会话 | A0/A1/A2 = 两位数与一位数/两位数的加减，S0–S2 同理 | 5,582 / 1,393 |
| 并行会话 | A1/A2 = **一位** + 一位，S1/S2 = 一位减一位，M1 = 九九表 | 262 |

后果有三：

1. 本会话写的 `scripts/prepare_arithmetic.py` 覆盖了对方的生成器，对方
   `docs/logs/2026-11-30-arithmetic-data.md` 里"`python -I scripts/prepare_arithmetic.py` 可复现"
   这句话在实际工作树上不再成立。
2. `data/arithmetic/v1/README.md`（对方写）与实际文件对不上：写的是 A1 28/8、S1 44/11，
   实际文件是本会话的 324/324。
3. 双方都没发现的真 bug：**可交换运算按有序对切分**。`a1`/`a2`/`m1` 的
   `(a,b)` 与 `(b,a)` 被分到两侧，`m1` 的 16 个开发数对里有 **13 个**在训练集出现过。

## 根因

- 目录冲突：两个会话没有约定所有权，`data/arithmetic/v1/` 变成共用路径；同名的档位字母
  又掩盖了语义差异，看文件名看不出是两套不同的课。
- 切分泄漏：`items = sorted(items); items[:cut] / items[cut:]` 对加法与乘法直接按有序对切。
  数学上 `a+b == b+a`，但切分只看元组，不看交换等价类。

## 处理

- **拆分所有权**：
  - 本会话的两位数课程改为 `data/arithmetic-two-digit/v1/`，
    生成器 `scripts/prepare_arithmetic_two_digit.py`（`source_version` 同步改为 `arithmetic-two-digit-v1`）。
  - 对方课程留在 `data/arithmetic/v1/`：从 `HEAD` 取回原 `scripts/prepare_arithmetic.py`
    （本会话覆盖前的版本）后重跑，目录回到对方的一位数+九九表形态。
- **修切分**（在恢复后的 `scripts/prepare_arithmetic.py` 里）：减法不可交换，仍按有序对切；
  加法与乘法先按无序对聚合，再把整组落到同一侧。
- **同步文档**：
  - `data/arithmetic/v1/README.md`：行数改为 29/7、37/8、44/11、36/9、66/15；示例改成真实样本
    `请计算7加8。` 并补上 `；答案：` 分号；"方程需协议扩展"改为已实现。
  - `docs/logs/2026-11-30-arithmetic-data.md` 文末加"补记"，说明旧开发集分数不可比。
  - `docs/capability-plan-v1.md` 的 4.3 节标明两套课程并存，引用必须带目录。
- `scripts/verify_arithmetic.py` 增加 `--m1-root`：两位数课程与九九表分处两个目录，
  默认同时检查，m1 的切分泄漏继续被守住。

## 证据

修复后的切分：

| 档 | 训练 | 开发 |
|---|---:|---:|
| A1 一位+一位，不进位 | 29 | 7 |
| A2 一位+一位，进位 | 37 | 8 |
| S1 一位−一位，不退位 | 44 | 11 |
| S2 退位（10..18 减一位） | 36 | 9 |
| M1 九九表 | 66 | 15 |

`m1` 训练 36 个无序对、开发 9 个无序对，**交集 0**（修复前交集 13）。

```
python -I scripts/verify_arithmetic.py   → OK: 全部通过
python -I scripts/verify_numeric_compare.py → OK: 全部通过
python -I scripts/verify_equations.py      → OK: 全部通过
go build ./... && go vet ./... && go test ./... → 通过
```

两位数课程已重新生成并全部通过核验（训练 5,582 / 开发 1,393，SHA256 见
`docs/logs/2026-11-30-arithmetic-curriculum.md`）。

## 状态

**已解决。**

遗留提示（不是缺陷，是口径）：对方日志里 `M1 开发 5/17`、`A1 3/8`、`A2 1/9` 这些数字基于旧切分，
与新数据不可比；若已按旧数据排了训练，需要用新文件重跑。已通过会话消息告知。
