# 多跳名字评测按冻结组名单重新计分

日期为 2026-12-01（Asia/Shanghai）。

## 问题

同一个完整生成结果需要按训练前冻结的“字面未见”组名单重新计分。单行筛选会割裂 base/rename 或同场景三态问题，遗漏未选中组中的生成失败也会使数据来源难以核实。两跳题的每组有 2 行，名字识别和多跳诊断的每组有 14 行。

## 根因与处理

原评测入口在加载权重前选组，完整评测完成后缺少直接复用逐题生成结果的入口。新增 `scripts/summarize_multihop_cohort.py`，根据 `inputs.json` 的 pack 选择冻结的两跳或名字识别用例。核对冻结题集 SHA256、原始输出对源 summary 记录的 SHA256、组名单及其登记数量。全部用例必须有唯一 ID、全套视图/任务槽位；所有原始行（包含未被选择的行）必须唯一匹配题目、答案、跳数与名字类型，并核对严格正确标记与 token IDs、停止原因是否一致。

通过后，只给原评测器 `eval_binding_multihop.summarize` 传递完整的目标组。报告列出原始组数量、所选组数量、每个“跳数 × 名字类型”的组数（含零支持单元格）、组指标、条件 CE、严格格式与停止指标，以及度量代码哈希。支持使用交接时冻结的名单或指定其他名单和对应 SHA。输出路径必须是新文件。

## 证据与使用

```powershell
python -X utf8 -m unittest discover -s scripts -p test_summarize_multihop_cohort.py -v
python -X utf8 scripts/summarize_multihop_cohort.py --eval-dir <full-eval-dir> --cases data/reasoning-diagnostics/name-binding-multihop-v1/holdout-pool.jsonl --cohort clean-only --registry-sha256 0423a99cc5590b3d267cab9280b257b6714c2817d77731e2f6e37fb8b23dc57d --out <new-summary.json>
```

`full-eval-dir` 包含 `raw.jsonl`、`inputs.json`、`summary.json`。选择范围为 `clean-only`、`run1`、`run1-and-clean`。普通自定义名单可用 `--group-list <file> --group-list-sha256 <hash> --cases-sha256 <hash>` 代替 `--cohort` 与 `--registry-sha256`。

三项回归测试覆盖两种题包的完整组、组内截断导致整组错误、零支持单元格、乱序原始输出、未选中组也有缺失/重复/槽位错误、原始文件哈希错误、题集被改写、名单被篡改、未知组号及名单重复。另对两份实际题集和六个登记名单核对 SHA、组归属与完整视图。四千行两跳数据的 clean-only / run1 / run1-and-clean 分别选中 1,571 / 1,899 / 1,497 个组；4,536 行名字诊断分别选中 110 / 263 / 90 个组。

## 状态

已解决同一份完整预测的精确组筛选与重新计分问题。上述功能验证使用合成的预测记录和实际冻结用例，具体模型成绩取决于相应完整推理输出。
