# 2026-11-30 二进制权重容器 .tgpt 与基础权重 base-v2

## 日期

2026-11-30

## 问题

每个检查点的 JSON 是 19,983,807 字节（943,104 个参数），GPU 与本机之间来回传一次就要二十兆，
迭代一轮要好几次。需要一种二进制格式，Go 与 Python 都能直接读写，并且把词表、配置、
版本号一并装进去，作为后续所有能力迭代的权重交换格式。

## 处理

新增 `.tgpt` 容器 v1：

- `internal/weights/tgpt.go`：Go 读写器（magic + 版本 + flags + JSON 头部 + 二进制权重 + CRC32）
- `internal/weights/tgpt_test.go`：f64 逐位等价、f32 漂移上限、损坏/截断/坏 magic 被拒、头部开销上限
- `internal/cli/weights.go`：`weights -in/-out/-inspect/-verify-against` 命令
- `tools/tgpt_weights.py`：Python 读写器，只用标准库
- `docs/weights-format-v1.md`：格式说明（布局、字段、精度选择、版本规则）

产物：

| 文件 | 大小 | 说明 |
|---|---:|---|
| `weights/tinygpt-base-v2.tgpt` | 3,784,988 B | f32，后续迭代的起点 |
| `weights/tinygpt-base-v2-f64.tgpt` | 7,557,351 B | f64，与 JSON 逐位等价，用于严格对照 |

## 证据

体积（同一个检查点 `warm-4161.json`，19,983,807 B）：

| 形式 | 字节 | 相对 JSON |
|---|---:|---:|
| JSON | 19,983,807 | 1.00× |
| `.tgpt` f64 | 7,557,351 | 2.64× |
| `.tgpt` f32 | 3,784,988 | **5.28×** |

精度（`weights -in weights/tinygpt-base-v2.tgpt -verify-against out/capability-plan-v1/warm-4161.json`）：

```
param_max_diff=1.117e-07 logit_max_diff=1.431e-06
```

f64 版本：`python -I tools/tgpt_weights.py verify weights/tinygpt-base-v2-f64.tgpt ...`
→ `max_abs_diff=0.000e+00`（逐位等价）。

跨语言互通：

| 检查 | 结果 |
|---|---|
| Go 写 → Python 读 | 通过（4,159 词表字符、943,104 参数、最大差 1.117e-07） |
| Python 写 → Go 读 | 通过，Go 正常加载并复算 logits |
| 两种语言写出的**权重载荷** | **逐字节相同**（3,772,416 字节） |
| 文件总长差 | 68 字节，仅头部 JSON 的排版不同 |

```
go test ./internal/weights/ -count=1   # ok
go vet ./...                           # 通过
```

## 状态

**格式与基础权重已交付并验证；没有做任何训练。**

未覆盖：

- 容器不保存 Adam 动量与训练随机数状态，续训仍要从 JSON 检查点接着跑，
  或后续给格式加一个可选的优化器状态段（需升 `format_version`）。
- f32 与 JSON 不是逐位等价（logits 差 1.4e-06）。需要逐位复现的对照实验必须用 f64。
- 参数顺序依赖 `NewGPT` 的构造顺序，没有单独的张量表。改参数顺序即等于换格式，
  必须同时升级 `format_version` 并在 Go/Python 两侧同步。
