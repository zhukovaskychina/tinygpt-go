# .tgpt 二进制权重格式 v1

## 为什么不用 JSON

64 维 / 3 层 / 词表 4,161 的检查点有 943,104 个参数，JSON 存下来是 **19,983,807 字节**。
绝大部分体积来自 `"weights": [0.0123456789012345, ...]` 这种十进制文本——每个浮点数平均要 19 字节，
而二进制只需要 4 或 8 字节。

| 形式 | 体积 | 相对 JSON |
|---|---:|---:|
| JSON（现状） | 19,983,807 字节 | 1.00× |
| `.tgpt` f64 | 7,557,351 字节 | 2.64× |
| **`.tgpt` f32** | **3,784,988 字节** | **5.28×** |

浮点数组之外的东西（配置、词表、版本号）本来就很小，继续用 JSON 存在头部里，
既不会显著增加体积，又能让人直接读懂、能 diff。

## 布局

全部小端。

| 偏移 | 长度 | 内容 |
|---:|---:|---|
| 0 | 4 | magic `TGPT` |
| 4 | 2 | uint16 格式版本，当前 `1` |
| 6 | 2 | uint16 flags：bit0 = ByteFallback |
| 8 | 4 | uint32 头部长度 `H` |
| 12 | `H` | 头部 JSON（UTF-8） |
| 12+`H` | `N × w` | 权重，`w` = 4（f32）或 8（f64） |
| 末尾 | 4 | uint32 CRC32（IEEE），覆盖它前面的所有字节 |

头部字段：

| 字段 | 含义 |
|---|---|
| `format` | 固定 `"TGPT"`，用于和文件头互相校验 |
| `format_version` | 容器格式版本，目前 `1` |
| `model_version` | 模型本身的版本号，沿用 JSON 检查点的规则（1 默认 / 2 字节回退 / 3 ALiBi / 4 GELU） |
| `config` | `vocab_size / context / dim / heads / layers / fused / alibi / gelu` |
| `vocabulary` | 词表原文，字符顺序即 token id 顺序 |
| `byte_fallback` | 是否启用字节回退 |
| `dtype` | `f32` 或 `f64` |
| `count` | 参数个数，必须等于 `len(NewGPT(config).Parameters)` |
| `note` | 可选备注，写给人看 |

**权重顺序没有单独的表**：它与 `internal/model/gpt.go` 里 `NewGPT` 构造参数的顺序完全一致，
和现有的 `CopyParameterPrefix`、`tools/torch_gpt.py` 用的是同一套顺序。这样做的代价是
**改动参数顺序就等于换格式**，因此改 `NewGPT` 时必须同时升级 `format_version`。

## 精度怎么选

- `f64`：与 JSON 检查点**逐位等价**（参数差 0、logits 差 0），适合做严格对照实验的冻结基准。
- `f32`：体积减半，参数最大绝对差 **1.117e-07**，logits 最大绝对差 **1.431e-06**（实测于
  `warm-4161`）。贪心解码下几乎不会改变输出，但不是逐位等价。

默认用 `f32`；凡是"必须逐位可复现"的对照，用 `f64` 并在记录里注明。

## 校验

CRC32 覆盖除末尾 4 字节以外的全部内容，任何损坏都会在读取时直接报错，不会静默加载出错误权重。
文件头还会和头部 JSON 里的 `format`/`format_version` 互相比对，避免"改了个字节但 CRC 刚好没变"这种理论情况。

## Go 用法

```powershell
go run . weights -in out/x.json -out weights/x.tgpt -dtype f32
go run . weights -in weights/x.tgpt -inspect
go run . weights -in weights/x.tgpt -verify-against out/x.json
```

`-verify-against` 会同时比较参数和 logits，输出两个最大绝对差。

代码在 `internal/weights/tgpt.go`，单测覆盖：f64 逐位等价、f32 漂移上限、损坏/截断/坏 magic 被拒、
头部开销上限。

## Python 用法

`tools/tgpt_weights.py` 只用标准库（`struct`、`array`、`zlib`），GPU 端不需要装任何东西：

```bash
python -I tools/tgpt_weights.py inspect weights/base-v2.tgpt
python -I tools/tgpt_weights.py convert out/x.json out/x.tgpt --dtype f32
python -I tools/tgpt_weights.py verify out/x.tgpt out/x.json
```

## 已验证的互通性（2026-11-30）

| 检查 | 结果 |
|---|---|
| Go 写 → Go 读 | 通过，`param_max_diff=1.117e-07`、`logit_max_diff=1.431e-06` |
| Go 写 → Python 读 | 通过，参数个数、词表长度 4,159、最大差 1.117e-07 |
| Python 写 → Go 读 | 通过，Go 能正常加载并复算 logits |
| Go 写与 Python 写的**权重载荷** | **逐字节相同**（3,772,416 字节） |
| 两者文件长度差 | 68 字节，来自头部 JSON 的格式（Go 用缩进、Python 用紧凑分隔符） |

## 以后改动格式时

1. 只加字段、不改布局 → `format_version` 不变，读取方忽略未知字段即可。
2. 改布局、改权重顺序、改数值类型 → `format_version` 必须 +1，读取方遇到未知版本要直接报错。
3. 任何改动都要同步更新 Go 与 Python 两个实现，并让
   `go test ./internal/weights/` 与 `python -I tools/tgpt_weights.py verify` 都通过。
