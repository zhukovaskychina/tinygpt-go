# 2026-11-30 copy-expand 答案分布与“麻雀”错答

## 问题与处理

针对“麻雀是鸟”出现“北球79799”的输出，逐行统计 copy-expand 微调训练集。频次按包含目标串的题数，重复题保留，字段取原始 answer 和 question。此次仅统计数据。

## 证据

| 任务 | 行数 | 答案含球 | 答案为整数 |
|---|---:|---:|---:|
| t00 | 4000 | 2500 | 1500 |
| t01 | 4000 | 4000 | 0 |
| t02 | 4000 | 4000 | 0 |
| t04v | 2000 | 0 | 2000 |

整数按 answer.lstrip('-').isdigit() 识别。这两类在本数据中互斥且覆盖全部答案。136 条答案含“雀”，全部含“雀球”；134 条答案含“鸟”，全部含“鸟球”。题面和答案中均无“麻”或“麻雀”。例如“雀球比日球大。谁更大？”对应“雀球”。

复核命令（PowerShell）：

```powershell
$r = Get-Content -Encoding utf8 data/l0-copy-expand/v1/train-all.jsonl | ConvertFrom-Json
$r | Group-Object task | ForEach-Object { $_.Name; ($_.Group.answer -like '*球*').Count }
$r.answer | Group-Object { $_ -match '^-?[0-9]+$' } | Select-Object Name,Count
foreach ($term in '麻','雀','雀球','鸟','鸟球') { $term; ($r.answer -like "*$term*").Count }
```

数据 SHA256 为 345789f7948e7487abfa4c6797cb04fe83fe922793fb3a5e2362c59933fc3065。模型与生成原文见 `out/l0-sparrow-name-probe/inputs.json` 与 `out/l0-sparrow-name-probe/copy.json`。

## 根因与状态

部分解决。数据分布高度偏向球名和整数，直接支持输出偏向的解释。频数覆盖本轮微调，未审计预训练，也未通过重训分离分布、预算和架构的因果影响。下一项对照是在同一初始化、训练行数和更新预算下改变实体名与模板的覆盖，比较熟名和新名在未见问法下的严格抽取结果。
