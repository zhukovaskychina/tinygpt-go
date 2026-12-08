# 2026-12-01 Transformer Debug 模式

- 日期：2026-12-01（Asia/Shanghai）。
- 问题：用户希望在聊天页查看模型层级、维度、注意力头与输出头的关系及实际输入输出。
- 根因：此前只有聊天输出，没有模型结构或前向张量检查入口。
- 处理：给原有 Decoder 添加可选 TraceNext，普通 Next 共用原数学路径；新增 `/v1/debug/model`、`/v1/debug/trace` 与 Debug 前端。显示实际模型配置、完整输入 token、最后输入位置各层向量、分头注意力、FFN、残差、完整词表 logits 与下一 token。采样复用聊天解码器，输出预算128；调试输入上限256token。关闭或会话/模型变更取消请求。响应复用有写期限的 writer。
- 证据：`go build ./...`、`go vet ./...`、`go test ./...` 通过；前端协议测试8/8通过。`TestDecoderTraceMatchesForward` 对 ReLU/GELU/ALiBi 验证普通 Next 完全一致，并与 Value 前向 logits 最大差<1e-12，验证残差关系、注意力归一化、因果长度与快照隔离。`TestDebug*` 验证严格请求、鉴权、上下文限制、busy、停机、UTF-8首字节采样预算、真实TCP慢读超时释放槽。
- 原始输出：`out/debug-ui-20261201-152500/{input.json,model.json,trace.json,chat.json}`。真实模型为2层、D=48、H=4、每头12维、FFN192、V=921、参数340800。输入“你是谁？”共48token，下一token“我”，正常聊天“我叫乌拉尔的野兔。”首token一致。
- 浏览器：1280×720、619×747、375×812 检查无横向溢出；切换Block2/Head3、FFN192维、LM Head921项均确认；返回普通聊天可发送且正确处理流式回复；Ctrl+K 新会话自动关闭Debug，无浏览器error。原页面当前历史127token也已实际完成trace。
- 部署：仅本地服务，`out/tinygpt-debug-ready.exe serve -addr 127.0.0.1:8080`，启动时间 `2026-12-01T15:24:18.607+08:00`。未训练、未部署实验检查点，原聊天模型 `out/rabbit-ascii-4k.json` SHA256 `c791edd44615752e347633f0385e7e7ea6ab642a18adc4639eee064c6458f63a` 未变。
- 状态：已解决静态交互检查器需求。代码测试通过；未开展模型能力评测，不代表推理能力通过。随后用户提出动画回放需求，另行实现记录。
