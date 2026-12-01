# 2026-11-30 单名替换与行政区抽取诊断

## 问题

copy-expand 的 t01、t02 在训练名字组成的新配对上各为 1000/1000，交换顺序后整组各为 500/500。两个新名字池各为 0/380，整组各为 0/190。需要区分题目中出现新名字的干扰，以及答案必须输出新名字时的失败。

## 处理

复核现有逐题报告。admin 输出子目录补齐后，plain、marked 各有 17 份完整报告，每套 355 行，按顺序核对了每个用例 ID、检查点路径和模型文件 SHA。

对 copy-expand 已取回的检查点追加本机贪心推理。用 Python Random(42) 从 t02-dev-same 每对的第一行抽 40 个不同配对。每个配对保留原题，再分别只换第一个名字、只换第二个名字。前 20 对依次使用 manifest 的 dev-seen 名字，后 20 对使用 dev-unseen，每个新名字在两个位置各测一次。这是已打开开发集上的诊断，两个池使用不同配对。此次没有训练或部署。

## 证据

| 替换用字 | 原题严格正确 | 只换第二名（答案仍为旧名） | 只换第一名（答案变为新名） |
|---|---:|---:|---:|
| dev-seen | 20/20 | 12/20 | 0/20 |
| dev-unseen | 20/20 | 20/20 | 0/20 |

120/120 正常停止，未知字符数为 0。三列严格格式在 dev-seen 依次为 20/20、16/20、16/20，在 dev-unseen 均为 20/20。实际输出如下。

| 题面（均问“谁更大？”） | 模型答案 |
|---|---|
| 菜球比盘球大。 | 菜球 |
| 晶球比盘球大。 | 桃球 |
| 菜球比晶球大。 | 菜球 |

原 t02-dev-unseen 的 380 个预测全部是训练池中的名字加“球”，380/380 格式合法且正常停止。t02-dev-seen 只有 194/380 输出这种训练名，另有格式错误，只能对前一池作“全部替换为训练名”的结论。

t00 四档均未达门槛。按答案内容重新统计，dev-same 的 500 个新数字串正确 61 个，500 个已见名字的新拼接正确 497 个。dev-seen 的单名 0/20、双名 0/230、数字 37/250；dev-unseen 分别为 0/20、0/230、22/250。训练抽样是文件前 500 行，全部为数字串，117/500 不能代表全部训练名字的拟合度。历史 copy-expand 训练共 14000 行、10000 步、batch 128，约 91.43 epoch，训练日志在 `out/l0-copy-expand-v1/train.log`。

admin 的 t10 单实体抽取，plain 和 marked 均为 train 33/33、dev-new 0/9、dev-same 0/33。dev-new 沿用训练问法，9/9 均输出合法格式；dev-same 保留名字但改变问法。plain 把巴西答成中国，marked 把【巴西】答成美国。同样是巴西，题面给出国家类别时，两者均能回答“国家”；t11 的 dev-new 均为 7/9。t12 两实体抽取的 dev-new 两者均为 0/7。

### 复现与原始输出

```powershell
$p = 'out/l0-copy-expand-single-rename-diagnostic'
& "$p/eval.exe" eval-reasoning -model out/l0-copy-expand-v1/l0-copy-expand.tgpt -cases "$p/cases.jsonl" -training data/l0-copy-expand/v1/t02-train.jsonl -out "$p/replay-$(Get-Date -Format yyyyMMdd-HHmmss).json" -answer-format direct -tokens 16 -persona data/persona/rabbit.json
```

- 追加用例、二进制、persona、模型、历史初始化与训练集的 SHA256 清单在 `out/l0-copy-expand-single-rename-diagnostic/inputs.json`。用例 SHA256 为 `807f8cca254f2300f0803b50e94f6761875438a5982e9ff554ac799bb13fa34d`，评测的训练对照文件 t02-train SHA256 为 `b6f2430382a6ad77f0713a92fdc73e6fb81ef89b01e72b3d53c998f78e23c283`。
- 新逐题输出在 `out/l0-copy-expand-single-rename-diagnostic/report.json`，SHA256 为 `2c27ecce22ac1393c661a58b57e4f3600c88e54ac2b8d6883ffc97334f19e7f5`。原 16 档报告在 `out/l0-copy-expand-eval/l0-copy-expand-v1/`，其 summary.json SHA256 为 `98b822cb2d18e87b384b7108fcf0d0e7d472bf8ff22097658875f8cc2fc81399`。
- admin 原始报告在 `out/l0-admin-entities-eval/{plain,marked}/`，数据 manifest SHA256 为 `6299f0dc8c3a6d343ed0f57ad367d6477947ba5915a597c505750edca6a30b8c`。plain 和 marked 的 model.tgpt SHA256 分别为 `449d0c03fbb9363a06722541b7fc798fd2e51b1b5a61e53c81d91dfc642b9414`、`5a0a002acc3bcfe389a9dfeffb2180be502481e1eba7392d8840373acaee0291`，与各自 train.log 匹配。

## 根因与状态

部分解决。行为上，模型能在固定句式下重组熟悉名字，答案必须写入新名字时出现稳定断点。有限名字池和 t02 的固定答案位置允许模型学会从熟悉名字中选择，足以解释表现。此次没有直接测量内部表示，尚不能区分选错输入位置、正确位置未映射到输出字符，以及两者同时发生。

容量在本任务上未作单变量对照。下一项可检验的假设是模型对新名字的角色仍有判断力，但写不出名字。可在同一题面分别要求输出实体名和固定标签“第一个/第二个”，给两个位置等量正确答案，先确认两种问法都已在训练名上拟合，再测新名。记录两种输出各自的逐题、整组、格式与停止结果。
