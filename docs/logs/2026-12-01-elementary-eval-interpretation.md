# 20M 六能力评测读数的适用范围

日期为 2026-12-01。

## 问题

评估正式训练前的预期时，需要确定默认评测是否能支持六能力格式、作文、工具调用和推导质量结论。

## 根因与证据

- 项目根目录执行下列 PowerShell 命令，输出为 math 500。构建器按能力顺序写 dev，评测器默认逐文件取前 500 条。
```powershell
Get-Content -Encoding utf8 data/mixed-7m/v1/dev.jsonl -TotalCount 500 | ForEach-Object { $_ | ConvertFrom-Json } | Group-Object capability | Select-Object Name,Count
```
- 对照 tools/torch_train.py 的 encode_row、internal/data/build_chat_prefix.go 的 BuildChatPrefix、scripts/evaluate_elementary.py 的 encode_prompt。训练在 assistant 内容前提供“答：”，Go 推理也提供。Python 评测只编码已有消息，结束在用户轮换行，tools/torch_gpt.py 的 generate 原样使用传入的 prompt。
- score_case 对作文要求至少 100 字，默认生成上限为 64 token，当前字符词表无法达到门槛。format 只统计非空输出。CoT 判开头和末尾答案，中间步骤未核验。
- 工具目标有调用前缀但模型漏写前缀或输出非法 JSON 时，score_case 返回 bad_json，call_rows 仅统计返回 call 的轮次。总体准确率会计入这些错误，call_accuracy 的分母会漏掉它们。
- 原始输入可查 data/mixed-7m/v1/dev.jsonl。以上是源码与输入检查，本次没有运行模型或产生逐题输出。

## 处理与状态

已定位上述评测口径问题，未修改评测器。训练和能力均未在本次重新评测。后续可用分层样本、与训练一致的问答前缀、按任务设置的输出预算和以目标类型确定的分母复验。

## 核查版本

- `scripts/evaluate_elementary.py` SHA256 `BFE82C9C79583FBB9577EB5886BAF980813BFAA1C4811B820B49BDDF7339F392`
- `tools/torch_train.py` SHA256 `9D97CDCD93CCC85E93C8D410E9D224AD4423752BEA1DC468E7B74E4F7EC11158`
- `tools/torch_gpt.py` SHA256 `21407A384640EBFC7882CBD3ADAEE1813B1ECF82E0D69C4F8CBE19A05BE87E36`
- `data/mixed-7m/v1/dev.jsonl` SHA256 `F2B5C276D28F9D8F0AEE60C737168F2BB0C46A055F8F47E3F2948E0C230BECA1`
