# 常规测试与历史模型探针

## 默认测试

默认 `go test ./...` 只运行常规单元/回归测试。需要加载历史检查点并进行批量前向或读出拟合的 V4 探针默认显示为 `SKIP`，不会悄悄运行，也不计作通过。

运行常规测试并保留逐项日志：

```powershell
New-Item -ItemType Directory -Force -Path out/test-results | Out-Null
go test -json -count=1 -timeout=30m ./... | Tee-Object -FilePath out/test-results/regular-tests.jsonl
```

查看 Go 测试事件中的单项结果：

```powershell
Get-Content out/test-results/regular-tests.jsonl | ForEach-Object { $_ | ConvertFrom-Json } |
  Where-Object { $_.Action -in @('pass','fail','skip') -and $_.Test } |
  Select-Object Test,Action,Elapsed,Output
```

测试命令退出码以 `$LASTEXITCODE` 为准。JSON 流中每个 `Test` 的 `pass`、`fail`、`skip` 和 `Elapsed` 是单项记录；包级记录没有 `Test` 字段。

## 历史检查点探针

历史探针仅用于复现已保存的诊断，不属于常规测试。统一设置以下显式开关：

```powershell
$env:TINYGPT_RUN_HISTORICAL_PROBES='1'
go test -v -count=1 -timeout=60m -run '^(TestV4AnswerStateProbeStep2000|TestV4CounterfactualClassLogitProbe|TestV4PairedRankingCounterfactualClassLogits|TestV4FewshotPromptProbe|TestV4GoldPrefixAnswerProbe|TestV4GoldPrefixAnswerProbeOnDevelopment|TestV4LR003CounterfactualLogitProbe|TestV4RationalePrefixProbe|TestV4SupportOnlyPrefixProbe|TestV4SingleMessageFewshotPromptProbe|TestAnswerMarkerSensitivityProbe乙丁)$' .
```

上述测试加载保存的模型并执行离线诊断；其中批量历史探针可能耗时较长。报告写入 `out/historical-probe-runs/<UTC时间-测试名>/`，已有的固定报告作为输入或历史记录保留，不会被覆盖。`TestV4SupportOnlyPrefixProbe` 和 `TestV4SingleMessageFewshotPromptProbe` 会读取先前生成的冻结报告，因此若输入缺失会明确失败；请按原有先后顺序运行其前置探针。`TestAnswerMarkerSensitivityProbe乙丁`仅计算三个固定检查点对四个乙/丁方向问题在答案值位置的logit，不做自由生成或训练。

另有历史诊断保留各自显式开关：`TINYGPT_ANSWER_STATE_PROBE=1`、`TINYGPT_SLOT_PROBE=1`、`TINYGPT_ANSWER_DECISION_PROBE_OUT=<新报告路径>`、`TINYGPT_REASONING_NUMERICS=1`。这些也不属于默认测试；执行前要检查各测试源码对输出和冻结输入的具体要求，并将报告与常规测试结果分开保存。

## 解释结果

- 默认套件中的历史探针 `SKIP` 仅说明它们按设计未执行，不能写成通过。
- `go test` 通过不表示模型推理能力达标；历史探针完成也只是其对应的离线诊断结果。
- 遇到超时或失败时，应保存原始逐项日志、退出码和运行环境；不能把尚未返回的测试写作成功。
