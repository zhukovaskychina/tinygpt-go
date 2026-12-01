# 2026-11-30 行政区模板同义改写实验（marked）

## 问题与处理

固定 3 层、64 维，检验每个任务见过多种提问后，模型能否抽取熟名和新名。原版 t10 熟名换问法为 0/33，新实体为 0/9。此次每个任务 6 种问法，按实体轮换分配，每行只用一种。训练模板 0–3，dev-same 的已有实体改用留出的模板 4–5；dev-new 的新实体复用模板 0–3。t14 无新实体集。开发实体和旧模板的开发成绩已打开，本轮属于开发对照。

训练数据 `data\l0-admin-entities\v2-paraphrase/marked/train-all.jsonl`，157 行，batch 128，2000 个 Adam 更新，2000 × 128 ÷ 157 = 1630.57 epoch。生成器保持 v1 训练实体、答案及打乱后的行序。原始事实、标记、每个任务的行数与原版一致。初始化为 `weights/tinygpt-base-v2-f64.tgpt` 转成的 `/root/l0-admin-entities/out/init-admin.json`。CUDA PyTorch、LR 0.0003、seed 42、最长 768、每 100 步报进度、每 500 步存档；Go 的 -fast-kernel 不适用。deployment=false。

GPU 日志 `/root/runs/l0-admin-paraphrase-v2-marked.log`；GPU 中间权重在 `/root/l0-admin-paraphrase-v2/marked/`。本机输出目录 `out\l0-admin-paraphrase-v2/marked/`。

step=2000 loss=0.0052 elapsed=53.4s；truncated_rows=0/157。

## 证据

| 任务 | v2 训练正确 | dev-same 旧 → 新 | dev-new 旧 → 新 | v2 dev-same 格式 / 正常停止 | v2 dev-new 格式 / 正常停止 |
|---|---:|---:|---:|---:|---:|
| t10 | 33/33 | 0/33 → 1/33 | 0/9 → 0/9 | 23/33，29/33 | 8/9，9/9 |
| t11 | 33/33 | 3/33 → 3/33 | 3/9 → 5/9 | 18/33，33/33 | 8/9，8/9 |
| t12 | 25/25 | 0/25 → 0/25 | 0/7 → 0/7 | 11/25，24/25 | 6/7，7/7 |
| t13 | 25/25 | 0/25 → 0/25 | 1/7 → 0/7 | 22/25，25/25 | 5/7，7/7 |
| t14 | 8/8 | 2/8 → 0/8 | — | 6/8，8/8 | — |
| t15 | 33/33 | 6/33 → 3/33 | 1/9 → 2/9 | 17/33，24/33 | 8/9，8/9 |

旧、新模型在上表评的是相同题目。每个实体每项任务只分到一种问法，分模板分数对应不同实体。该设计没有测同一实体在多个问法上同时成功的比例。原版基线在 v2 新实体题上也可能遇到原版训练未覆盖的问法。

| t10 留出问法 | 旧模型 | 新模型 |
|---|---:|---:|
| 〈原句〉文中写的是哪一个地方？ | 0/17 | 1/17 |
| 请找出句子里的实体：〈原句〉 | 0/16 | 0/16 |

训练集 SHA256 `b3276d4b6f33cc50d994adf546d3e492955ee9f9f9539d6d2dee97bcca3356bb`；输出模型 SHA256 `89c98e5f0319231ea593bd39316f056ae84f78b7256bfb212e6c318dcbdd882c`，已与 GPU 的 outputs.sha256 对照。输入与开发用例、persona、评测二进制的摘要在 `out\l0-admin-paraphrase-v2/local-inputs.json`，实际 GPU 初始化、训练器和解释器摘要在 `out\l0-admin-paraphrase-v2/gpu-inputs.sha256`。

新模型逐题输出 `out\l0-admin-paraphrase-v2/new-eval/marked/`，旧模型同题对照 `out\l0-admin-paraphrase-v2/baseline-eval/marked/`。两套均用相同 Go 二进制、rabbit persona、direct、贪心、16 tokens。

复现数据：在仓库根目录运行 `python -I scripts/prepare_l0_admin_paraphrases.py --out <新目录>`。训练的完整命令在 `out/l0-admin-paraphrase-v2/train.sh`。评测命令示例：

```powershell
& out/l0-copy-expand-single-rename-diagnostic/eval.exe eval-reasoning -model out/l0-admin-paraphrase-v2/marked/model.tgpt -training data/l0-admin-entities/v2-paraphrase/marked/train-all.jsonl -cases data/l0-admin-entities/v2-paraphrase/marked/dev-same-all.jsonl -out "out/l0-admin-paraphrase-v2/replay-marked-$(Get-Date -Format yyyyMMdd-HHmmss).json" -answer-format direct -tokens 16 -persona data/persona/rabbit.json
```

## 根因与状态

部分解决。t10 熟名换问法 1/33，新实体配训练问法 0/9。这是固定数据量、单个随机种子的结果。不同问法和不同实体分别影响生成，内部失败机制及模型容量上限未定位。下一项诊断可在相同事实、实体和问法上比较实体位置选择与名称生成。

代码验证：go build ./...、go vet ./...、go test ./... 通过；生成器复跑逐字节一致，实体集合、原始标签与模型词表已核对。抽取能力按上方开发指标判读。
