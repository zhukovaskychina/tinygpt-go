# 2026-11-30 “麻雀是鸟”的名称与类别抽取

## 问题与处理

以单个例句检验模型能否原样给出名称“麻雀”和题面类别“鸟”。使用 copy-expand、admin plain、admin marked 三个既有检查点，各跑 7 条开放诊断题，贪心、direct、16 token、rabbit persona。含英文 name、中文问法、无上下文分类和复述。marked 在含完整事实的题中给“麻雀”加括号。此次只做推理。

## 证据

三个检查点均为 0/7，全部正常停止。copy-expand 对“麻雀是鸟。name 是什么？”生成“答案：北球79799。”，对“麻雀是鸟。麻雀属于哪一类？”生成“答案：答案：25959。”，对“请重复：麻雀。”生成“答案：25。”。plain 在中文名称题回答“城市”，marked 在带标记的类别题回答“国家”。

输入、二进制、persona 和三个模型的 SHA256 已在评测前写入 `out/l0-sparrow-name-probe/inputs.json`。同目录有三份原始用例和 `copy.json`、`plain.json`、`marked.json` 逐题输出。以下为 copy-expand 的复现命令。
```powershell
$p = 'out/l0-sparrow-name-probe'
& out/l0-copy-expand-single-rename-diagnostic/eval.exe eval-reasoning -model out/l0-copy-expand-v1/l0-copy-expand.tgpt -cases "$p/copy-cases.jsonl" -training data/l0-copy-expand/v1/t02-train.jsonl -persona data/persona/rabbit.json -answer-format direct -tokens 16 -out "$p/copy-replay-$(Get-Date -Format yyyyMMdd-HHmmss).json"
```

## 根因与状态

已确认该例在这些问法下失败；内部根因未定位。题面含有目标答案，所有报告均无未知字符，中文问法也失败。单个动物的样例不能估计整体动物识别准确率。若继续定位，可在同一检查点上交叉变化实体领域与问法，分开测名称和类别。
