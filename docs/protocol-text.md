# 英文、JSON 与 MCP 文本：已实现的编码层

已生成 `out/rabbit-ascii-4k.json`，作为当前 `chat` 的默认检查点。来源为原角色模型 `out/rabbit-chat-4k.json`，旧文件保留。

|项目|原角色模型|字符扩展版本|
|---|---:|---:|
|检查点格式|v1|v2|
|词表大小|589|921|
|参数数|308,928|340,800|
|隐藏维度 / 层数|48 / 2|48 / 2|
|最大上下文|4096|4096|

新增 76 个缺失的 ASCII/控制字符和 256 个字节回退 token。A-Z、a-z、0-9、全部 95 个可打印 ASCII、空格、制表符、CR、LF 都有字符表示。其他有效 Unicode 字符按原 UTF-8 字节回退，因此未知汉字、组合字符和 emoji 也能无损往返，不替换成 `�`。输入本来就含有的字面 `�` 会原样保留；非法 UTF-8 明确报错。

旧字符 ID、BOS/EOS、Embedding 及旧输出列保持不变，Transformer、位置向量和归一化参数复制。旧 token 的 logits 对照通过；扩大候选词表会改变 softmax 分母，不保证所有生成概率和不确定问题的回答不变。新增参数随机初始化，**本次没有进行 MCP 理解或工具调用训练**。迁移清单及文件哈希见 `out/rabbit-ascii-4k-migration.json`。

## 实际命令

```powershell
cd D:\workspaces\GolandProjects\tinygpt-go
.\run.ps1 extend-vocab
.\run.ps1 chat -question "你是谁？" -greedy
.\run.ps1 inspect-protocol -input data/protocol/mcp-escaped-call.json -out out/protocol-copy.json
.\run.ps1 generate-protocol -input data/protocol/mcp-tools-call.json -tokens 0 -out out/protocol-zero.json
```

`inspect-protocol` 按原字节读文件，验证编码/解码、运行真实模型前向并检查 logits 有限，写出原样文件；两个 SHA256 必须一致。它不连接 MCP 服务器，也不以 `json_valid` 冒充完整 MCP schema 或模型理解验证。

`generate-protocol` 是原始文本续写入口：不加入角色前缀、不 TrimSpace、不重新序列化 JSON，不因换行结束。它只在 EOS 或生成预算结束时停止；正文到文件/原始 stdout，统计到 stderr。`tokens=0` 是无生成的编码检查，不是模型学会复述协议的成绩。`tokens>0` 的内容来自模型，可能不是合法 JSON，更不保证正确工具调用。

原有 `chat` 仍按换行结束一轮；协议入口接受多行和 CRLF。输入、BOS 与预留生成总量不能超过 4096 token，超出明确拒绝，不裁剪协议；文件读取也有与上下文对应的字节上界。

字节模型的解码器屏蔽不合法 UTF-8 字节组合，并为完整字符预留剩余 token 数。它只约束文本编码，不选择工具、参数或答案；不通过插入替换字符、丢掉半个字符来修补输出。

## 继续训练与兼容

v1 检查点仍能加载，v2 显式记录 `byte_fallback`。旧加载规则不会把 v2 当 v1 猜测解释。未来继续训练应保留检查点内的精确词表：

```powershell
.\run.ps1 train-chat -data path/to/single-line-dialogs.jsonl -init out/rabbit-ascii-4k.json -tokenizer-from-init -dim 48 -layers 2 -out out/rabbit-protocol-trained.json
```

此命令只是用法，`path/to` 需替换为实际语料。tokenizer 模式、字符顺序、词表大小和模型维度仍严格校验；不能靠扩词表后忽略不匹配来续训。现有对话训练使用单行回合，多行原始协议从上述独立入口处理；真正工具调用训练还需要工具角色、调用 ID 和观察结果的消息格式。

## 验证边界

10 个实际文件覆盖大小写、全 ASCII、嵌套 JSON、转义、Unicode、MCP 发现/列举/调用/返回/错误及旧版示例，全部编码解码与 SHA256 一致，并通过实际模型前向。原有六个模型文件哈希未变，扩展版本的姓名、爸爸、微积分三个回归问题也实际通过。

单元测试另覆盖非法 UTF-8、非法 token、半个多字节字符、换行停止差异、剩余预算、旧 logits 保持、v1/v2 恢复和带 v2 tokenizer 的真实一步训练。原始记录在 `out/protocol-validation.json`，没有将这些编码检查说成模型已经懂 MCP。
