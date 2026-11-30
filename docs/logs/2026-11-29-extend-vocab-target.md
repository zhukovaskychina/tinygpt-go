# 2026-11-29 extend-vocab 支持显式目标词表

## 问题

统一词表把词表从 649 扩到 4,161。用 `-vocab` 从随机初始化训练时，拟合 192 题需要约
500 epoch（见 `2026-11-29-new-vocab-fit-gate.md`）。按这个预算，阶段 3 的 17,238 行
× 500 epoch ≈ 1,077,000 步，CPU 上要几十小时，不可行。

出路是"扩词表但保留旧权重"：旧字符的嵌入行与输出列、3 层块全部继承，只有新字符随机
初始化。这样可以用已训练到 127 epoch 的 `d-step40000` 作为起点继续训练。

## 根因

现有 `extend-vocab` 只能追加固定的一组 ASCII 字符并开启字节回退（`ProtocolTokenizer`），
不能接受任意目标字符集。底层的 `model.CopyParameterPrefix` 已经能按前缀逐矩阵拷贝，
缺的只是"按给定文件构造目标词表"这一层。

## 处理

`internal/cli/protocol_vocab.go`：

1. 新增 `-target-vocab <file>`。语义：**源词表的原始顺序保留，目标文件里多出来的字符
   追加到末尾**。追加而非重排是旧 token ID 不变的前提，也让前缀拷贝成立。
2. 新增 `targetVocabTokenizer(old, target)`：返回新词表与"新增字符清单"。
3. 新增 `copyModelToVocabulary(source, tok, seed)`：按目标词表大小新建模型，
   `CopyParameterPrefix` 拷贝旧权重，新行/列由 seed 随机初始化。
4. 新增 `verifyLegacyLogits(source, target, old)`：用只含旧词表 ID 的输入前向两个模型，
   比较旧词表范围内的全部 logits，**必须逐位相等**，否则命令直接失败。
5. 迁移 manifest 增加：`target_vocab`、`target_vocab_sha256`、`added_characters`、
   `added_character_list`、`legacy_logits_verified`、`legacy_logits_checked_values`。

未改动任何模型结构、损失或训练路径；只做词表扩展。

## 证据

端到端实测（源 `d-step40000.json`，目标 `data/vocab/unified-v1/vocabulary.txt`）：

```powershell
go run . extend-vocab -model out/fit-diagnostic-v1/d-step40000.json `
  -target-vocab data/vocab/unified-v1/vocabulary.txt `
  -out out/capability-plan-v1-fork/d-step40000-unified.json -seed 42
```

输出：

```
saved=out/capability-plan-v1-fork/d-step40000-unified.json vocab=649->4161
parameters=493568->943104 context=4096 legacy_logits_verified=5192
new_tokens_untrained=true
```

| 项 | 值 |
|---|---|
| 源检查点 SHA256 | `2d391d1975a260ed8bee647571a9aea18eb43183f8294f5cd4a3e6aab8f17552` |
| 目标词表 SHA256 | `1b75117f6c1ee5453ec51784660b57ff6ec42ac860d14c607c7107fd2f0f1d5a` |
| 新检查点 SHA256 | `0556da23e6d13e9f582c5faa3bb944c18b01df34975067a7bfa77a1d5f13a274` |
| 新增字符 | 3,512 |
| 逐位校验的 logits 数 | 5,192（8 个位置 × 649 列） |
| 行为对照 | 同一提示下两个模型贪心输出完全相同（`答案：是。`） |

新增测试（`internal/cli/protocol_vocab_test.go`）：

- `TestTargetVocabExtension`：新增字符为「丁戊」、大小 +2、旧字符顺序与 ID 不变、
  参数增长、旧 logits 逐位相同。
- `TestTargetVocabRejectsEmptyExtension`：目标词表不含新字符时不产生扩展。

代码测试：`go build ./...`、`go vet ./...`、`go test ./...` 全部通过（20 个包，退出码 0）。

## 状态

**已解决。** 接口与验收标准均满足：扩完之后，只含旧字符的输入在两个模型上的 logits
逐位相同，这是硬指标而非近似。

## 补充：新字符的输出列必须置零（2026-11-30）

初版只校验了旧词表范围内的 logits，没有处理新列对 argmax 的影响。实测暴露出问题：

| 配置 | information-dev 384 题 | 格式错误 | 现象 |
|---|---:|---:|---|
| 原模型（649） | 279/384 | 0 | — |
| 扩展后，新列随机初始化 | 272/384 | 9 | 输出出现「糊/幡/厂/鸵」等未训练字符 |
| 扩展后，新列整列设为 −20 | — | 316 | 更糟，旧答案的竞争格局被打乱 |
| **扩展后，新列整列置 0** | **279/384** | **0** | **逐题预测差异 0/384** |

**为什么常数无效：** 输出层没有 bias，`logit_j = Σ_i LN(x)_i · head_ij`。整列设成常数 `c` 时 `logit_j = c · Σ_i LN(x)_i`；LayerNorm 的归一化输出在 `gamma=1, beta=0` 附近和为零，任何常数都只能得到约 0，压不住旧答案，反而扰动了原有的 logit 分布。

**为什么置 0 有效：** 新字符的 logit 恒为 0，与输入无关，因此不会超过旧答案的 argmax。

**实现：** `copyModelToVocabulary` 在 `CopyParameterPrefix` 之后把 `j >= oldSize` 的输出列写 0，并附注释说明常数为什么不行。

**独立复核（本人用 fork 会话的二进制重跑）：**

```powershell
go run . extend-vocab -model out/fit-diagnostic-v1/d-step40000.json `
  -target-vocab data/vocab/unified-v1/vocabulary.txt `
  -out out/capability-plan-v1-fork/d-step40000-unified-zeroed.json -seed 42
```

| 模型 | information-dev | 格式 |
|---|---:|---:|
| 源 `d-step40000.json` | 279/384 | 384/384 |
| 扩展后（置零） | **279/384** | **384/384** |

逐题预测差异 **0/384**。

**测试已同步调整**（`internal/cli/protocol_vocab_test.go`）：断言改为
① 未训练输出列整列为 0；② 全词表 argmax 仍落在旧词表内。不再使用任何负常数。

## 已知边界

新列置 0 后，理论上仍存在一个极端情形：若某位置全部旧列 logit 都小于 0，未训练字符会以 0 胜出。当前信息不足任务 384 题上未观察到（0/384 差异），但这不是数学上的保证。若后续出现，需要改为解码期屏蔽或给输出层加 bias。

## 边界与后续

- 本次没有验证"新字符训练后能否正常工作"，只验证了扩展本身不破坏旧行为。
- 扩展后的模型带着旧模型的全部行为（包括大小题 37% 的缺陷），继续训练能否改善是另一件事。
- 新字符的嵌入是随机初始化，未训练前对它们的输出没有意义。
