# ASCII / UTF-8 byte fallback scoped review

日期：2026-11-27。仅审查 tokenizer、checkpoint、显式词表迁移、原始协议 I/O、UTF-8 生成约束及其必要调用方；HTTP、前端、流式接口和模型语义能力不在范围内。未修改代码、模型或语料。

## 结论

- **规格：基本符合，有一项 Minor 的损坏 checkpoint 处理缺口。** 旧 token ID/旧 logits 保留、ASCII 与有效 UTF-8 无损、协议原文及生成预算处理已有直接测试证据；不能据此推断 MCP 理解或调用能力。
- **工程质量：未发现阻断性的实现问题。** 迁移按矩阵字段复制，不依赖扩词表后改变的参数数组下标；生成约束只处理 UTF-8 语法，不替模型选择语义答案。完整包当前有并行开发中的编译阻断，不能据本报告宣称整个应用构建通过。

## 发现

### Minor — checkpoint 中的未配对 UTF-16 转义会被静默替换

位置：`checkpoint.go:51–63`。置信度：高；依据是当前加载代码与本机 Go 标准库明确规定的解码行为。这是现有加载器的 malformed-input 边界，不是字节滤器的错误。

`utf8.Valid(data)` 只能验证 JSON 文件的原始字节。原始 JSON 中的 `"vocabulary":"\ud800"` 全为合法 ASCII，但 `json.Unmarshal` 会把未配对 surrogate 替换成 U+FFFD。随后 `tokenizerFromVocabulary` 看到的是有效 UTF-8，无法识别损坏。配置和权重数量匹配时加载成功，损坏的词表被静默改写，与本次明确拒绝 malformed input、不插入替换字符的方向不符。

最小示例：v1、上述单字符 vocabulary、`vocab_size=3, context=1, dim=2, heads=1, layers=1`、74 个零权重。加载后 ID 2 被解释成 U+FFFD，而非拒绝损坏词表。本次未额外编写或运行该构造用例；静态链路由 SDK `encoding/json/decode.go:99–102,1278–1279` 支持。

建议：在有损 JSON 字符串解码之前，对原始 vocabulary 字符串的 Unicode 转义进行严格校验，拒绝未配对高/低 surrogate；保留合法 surrogate pair、字面 U+FFFD 和转义后的字面反斜杠。补充这几类 checkpoint 回归用例。不要通过拒绝所有 U+FFFD 来处理，因为原文中的该字符属于有效内容。

## 需求与证据

| 要求 | 审查结果与证据 |
|---|---|
| 旧 ID、参数及 checkpoint 兼容 | `protocolTokenizer` 只追加；`copyParameterPrefix` 按字段复制；迁移测试比较所有旧 logits，v2 保存加载及重复迁移拒绝通过。v1 默认模式保留。 |
| 全可打印 ASCII、CR/LF/TAB、有效 UTF-8 无损 | 测试逐个检查 95 个可打印字符；10 个协议文件精确往返；补充未知汉字、emoji、组合字符及控制字符测试通过。 |
| 不裁剪、不按换行停止、不改变原文 | `GenerateProtocol` 先校验 BOS+输入+预算；原始 I/O 无 TrimSpace/重序列化；换行继续生成及零生成原样输出测试通过。 |
| 最大 4096 与文件边界 | 复用 Config 上限；按实际 token 数预留预算，文件先按上下文的字节上界拒绝超限；相关超限测试通过。 |
| 非法 token、UTF-8 与半个字符 | Encode/DecodeStrict 显式报错；滤器在剩余预算不足时禁止启动多字节字符；无效续字节、surrogate 字节编码及半字符测试通过。JSON 转义词表例外见上述 Minor。 |
| 显式迁移与语义边界 | 新 checkpoint v2 明确记录 byte_fallback；源/目标/manifest 碰撞检查通过；文档明确新增参数未训练、概率可变化、未验证 MCP schema/连接/理解。 |

## 执行记录

首次定向 `go test -run ... .` 在测试执行前被并行新增的 `generation_stream_test.go` 编译错误阻断：当时 `newTextStream`、`GenerateStream`、`GenerationOptions`、`decodeStatus.Sampled`、`GPT.Head` 尚未就绪。归类为范围外并行开发状态，未修改或回退这些文件。

随后使用显式源文件清单隔离验证，不运行完整仓库测试：

```powershell
& 'C:/Users/zx187/go/go1.27.2/bin/go.exe' test -count=1 -v tokenizer.go autograd.go fused.go gpt.go train.go inference.go checkpoint.go grow.go protocol_vocab.go protocol_io.go utf8_filter.go dialog.go tokenizer_test.go protocol_vocab_test.go protocol_io_test.go
```

退出码 0，7 个测试全部通过，覆盖旧分词往返、迁移 ID/logits/v2 往返、manifest 碰撞、协议文件/ASCII/Unicode/非法输入、换行与预算、字节生成约束、文件大小拒绝。没有复跑 broad suite、执行正式推理测试、连接 MCP 或改动训练产物。

## 非阻断覆盖建议

增加直接针对 UTF-8 滤器边界的表驱动测试：U+0080、U+07FF、U+0800、U+D7FF、U+E000、U+FFFF、U+10000、U+10FFFF；以及过长编码、U+110000、EOS 遇到未完成字节序列。这些是补充覆盖，当前代码检查未发现对应缺陷。
