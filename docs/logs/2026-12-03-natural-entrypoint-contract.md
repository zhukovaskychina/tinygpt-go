# 当前Go/CLI/Web/API入口的自然无标签合同

日期：2026-12-03（Asia/Shanghai）。

## 问题与根因

用户明确当前训练、回放、评测、CLI/chat/Web/API/Agent入口不能自动补六个历史任务标签，实际所有user轮和assistant历史均需检查；能力分类只留metadata。显式带标签输入应清理或拒绝，未知【重点】与工具JSON保持，不加路由/求解器。

实际源码核查：当前chat、HTTP、Web未自动补标签或按自然题型分派模型；但 `EncodeDialog`、`ChatPrompt`、`BuildChatPrefix` 原来直接编码所有消息，显式标签会进入模型。raw generate/GenerateProtocol/inspect-protocol、研究extract-entity亦有直接编码入口。回归在旧实现实测失败，真实tokenizer解码含全部六标签及persona标签；不是只依据rg推断。

## 处理

- 新增 `internal/data/task_markers.go`：只对六个精确历史标签做全位置替换；新消息副本保持role，不改调用者原始历史。未知括号标题/结构JSON/普通字符不变。raw协议有显式拒绝函数，不用剥除去偷偷改写byte-exact JSON。
- 当前训练 `EncodeDialog`、CLI/eval用的 `ChatPrompt`、HTTP用的 `BuildChatPrefix` 使用同一清理。persona最终前缀同样检查/清理；完整tokenizer输入做防御断言。清理后空消息拒绝；问/答边界、assistant监督、换行/EOS保持。Category等metadata不拼prompt。
- Go train-chat在构建词表前清理所有训练messages；通用train/generate CLI同样清理实际输入。只改当前入口，旧JSONL不落盘重写。
- GenerateProtocol和inspect-protocol作为byte-exact路径，遇六标签明确报错，不变更结构内容；无标签协议仍逐字保持。extract-entity字符偏移依赖原文，选择明确拒绝标签，避免清理后原偏移错误。
- Web buildMessages与postChat均清理所有实际发送content，包含后续轮、assistant历史和引用；role保持。存储/显示的模型原始回答不改。HTTP生成输出也原样返回，模型自己生成标签不能被粉饰成正确输出。
- Go eval-chat/reasoning走同一Reply/ChatPrompt，因此当前默认提示不再携带六标签。历史结果复现需明确使用冻结旧binary/code和SHA，不能把旧keep结果称当前入口通过。
- 未发现独立Go Agent执行器；外部Agent若使用此HTTP或raw协议，接受相同输入合同。此处不宣称已实现/验收真实Agent工具回环；根任务负责Python当前eval/Agent路径及rolling输出污染失败判定。没有添加任何intent router或规则求解器。

## 实质回归证据

- `internal/data/task_markers_test.go`：直接调用真实EncodeDialog/ChatPrompt/BuildChatPrefix，用包含六标签字符的真实tokenizer解码，精确比对完整自然prompt；验证多轮角色、工具JSON、未知【重点】、metadata不入prompt、persona、空内容及监督EOS。
- `internal/cli/task_marker_entry_test.go`：实际chatCommand加载临时小模型和真实tokenizer，context只够自然prompt+一token；任何隐式补标签会超长。自然输入与全位置标签输入均通过。GenerateProtocol的零生成真实codec证明结构JSON逐字保持、六标签全部拒绝。
- `internal/server/task_marker_http_test.go`：实际HTTP路由/请求解析/预算/真实tokenizer，到dummy model生成边界截获prefix解码，精确比较user/assistant历史与JSON；同时确认模型返回含标签原文不被清理。
- Web9项测试全部通过，新增mock fetch验证buildMessages及postChat的真实请求体、原始历史不突变、空清理消息拒绝。

## 验证

使用 `C:/Users/zx187/go/go1.27.2/bin/go.exe`，并为子进程临时设置相同bin至PATH；未安装或更换工具。

```powershell
go build ./...
go vet ./...
go test ./...
node --test internal/server/web/app.test.mjs
```

最终全部退出0；Web9/9通过。原始日志与12个改动/测试文件SHA保存在：

`out/balanced-course-training-20261203/go-entrypoint-contract-v1/{build.log,vet.log,test.log,web.log,verification.json}`。

Go常规测试中的已有临时小模型fixture允许运行；没有启动正式学生训练或GPU，没有改生产权重/原数据/封存评测。`go test`通过只证明代码及入口合同，不证明小学综合能力、无标签实测能力或真实Agent规划已通过。

## 状态

已解决本次已定位入口标签泄入问题；当前Go/CLI/Web/API输入回归与常规检查通过。原persona值及模型数学未更换；模型是否真正学会不依赖标签，仍须根任务新学生的同口径自由生成与工具回环实测。
