# 等度两跳六问整场抽样与首答案字损失系数

日期为 2026-12-02（Asia/Shanghai）。本次工作在本地完成，无新增训练或权重。

## 问题与现象

2,000 步时，原训练固定拟合面板的 100 个等度场景里，E 和 F 都答错了全部 200 个断链“无法确定”问题；即使六条原行实际都被优化器看过的 13 场，两臂仍分别是整组 0/13。独立的**已打开开发面板**有另外 100 场，对 200 个金标为是、否、无法确定的题，E 分别答对 34、166、0；F 分别是 41、163、2。开发整组六问 E 0/100、F 1/100。开发集未知金标上，三候选中分给“无”的平均概率 E 0.18615、F 0.19282。两臂在两份面板上的 600 行均格式正确并以换行终止。拟合分层详见同日 `2026-12-02-bridge-fit-optimizer-exposure.md`。

原 `train-broken.jsonl` 有 38,400 行、512 个场景。只计五种视图的两个 probe，5,120 行中是 2,048、否 2,048、未知 1,024。原接线、等价改写、换名、等价重接四种视图均贡献是和否，只有改变结论的接线提供未知。用真实 2,000 步的有序抽样再计数，进入优化器的这些 probe 分别是 1,292、1,280 和 664。旧抽样按二、三行的局部对比组取样，同一更新没有完整六题覆盖保证。尚未用对照训练确定以上两个因素分别造成了多少错误。

## 处理

`scripts/bridge_degree_six.py` 从 SHA256 固定的原训练文件取每场六个原行号，不复制训练全集。顺序为原接线、改变答案的接线、保持答案的重接，各取正反两个方向。独立从中文文本恢复事实和问题，做有向闭包及最短路检查。逐场要求每个名字的入度和出度在三个图完全相同，三图事实集合各异，问句、名单、同图证据不变，两端均直接出现在证据里。已知方向的最短路径严格为两条边，断链时双向均不可达。512 场共 3,072 行，每个金标 1,024 行。

中间端点与两端端点各 256 场，易字名字和已收录名字各 256 场，239 场自然提示、273 场保留原有题型标签。固定训练拟合面板中的 100 场与原行逐字节一致，另有 412 场在该面板以外。独立开放开发的 100 场与这 512 场的场景 ID 和实际六问题面交集均为零。新冻结了 16 个小拟合场景：从原 100 个拟合场景中按名字类型、问题标签和端点度数八个分层各选两个，组内由固定哈希排序，不看模型输出。这里的 16 场均属于原训练数据。

整场采样支持每次 6 或 12 行，使用独立 seed，不放回地打散场景，每轮遍历一次后再洗牌。每次取两场时保证两场不同。`scope` 可取全 512 场、面板以外 412 场或固定小面板 16 场，也可只用自然提示。模型实际接收普通原始用户消息，只生成标准答案。`replace_broken_picks` 在原采样器完成后替换整批中分给 broken 来源的 6 或 12 个位置。调用者在分微批和优化器更新之前一次完成替换，原 LM、普通回放、随机数状态、微批机制和推理入口可直接沿用。

```python
from bridge_degree_six import WholeSceneSampler

whole = WholeSceneSampler(pack_dir, train_broken_path, seed=42)
# 在每次训练更新中，先调用该轮原采样函数。sources[3] 是已校验路径的 broken 训练语料。
picks, bonus = sample(rng, sources, quotas, replay, supplement, supplement_sampler)
picks, selected_scene_ids = whole.replace_broken_picks(picks, sources[3])
# 后续普通语言模型和其他训练样本使用同一批 picks。保存 selected_scene_ids 供核查。
```

## 三态的首判在逐行平均 CE 中的权重

用 E 真 2k 权重的原生字符词表、原 persona 和 `torch_train.encode_row` 核查所有 3,072 条训练消息的 loss mask。对一个完整真场景的六条输入，把冻结训练器 `loss_sum` 的 logits 固定在均匀分布，直接求其首判位置导数，数值与下面的 token 系数一致。该验证没有执行模型更新。三种回答均监督“答案：”、标点、换行与 EOS。

| 金标 | 首判字 | 一行的有损失 token | 单行首判权重 | 对六行平均损失的首判系数 | 三类首判总系数中的份额 |
|---|---|---:|---:|---:|---:|
| 是 | 是 | 7 | 1/7 | 1/21 | 10/27，37.04% |
| 否 | 否 | 7 | 1/7 | 1/21 | 10/27，37.04% |
| 无法确定 | 无 | 10 | 1/10 | 1/30 | 7/27，25.93% |

未知每行的首判 CE 系数是其他两类的 70%。每个 120 行更新有两整场六问时，仅计算这 12 行对整个更新的首判系数，依次是 1/210、1/210、1/300。这些系数描述在优化目标上的权重，实际梯度还取决于当时预测。新调度把各标签的样本数平衡到 1:1:1，保留原普通 LM 的损失计算。

## 复现、验证与入口

生成的小包 `out/bridge-degree-six-sampler-20261202-v1/degree-six-kit.tar.xz` 为 28,532 字节，SHA256 `2edbe9e249204dac6699c0630b9743ed96960c9684fb3f0941a58ec4bda0fdd8`，包含轻量场景索引、16 场小面板、抽样和普通自由生成评测脚本。原训练文件 SHA256 为 `f69d86e65a023425458c9c3c27f63dc2acad5d6b9515e17ce8c22fa2db3dfbc6`，索引 `scenes.json` 为 `1e10af2baf1ed84510f5cfd7cd8a0c517bfeccbf64b8f7d85e12ce233bbb115d`，`manifest.json` 为 `7970968f77924d2769c9945d1440047f3ff3bfe229c0c249f6cf9cc468ab9555`。

```powershell
$pack = 'out/bridge-degree-six-sampler-20261202-v1'
$bridge = 'data/reasoning-diagnostics/entity-bridge-course-v2'
$draws = 'out/bridge-fit-exposure-20261202-v1/ordered-source-row.bin'
$e = 'out/reasoning-expansion/clean-goal-20261201/weights/mixed-2026-12-02-011457-bridge-ce-replay-2k.json'
$persona = 'out/matched-binding-names-20261202-v1/persona.json'
$py = Join-Path $env:TEMP 'tinygpt-binding-cpu-20261201/Scripts/python.exe'
& $py -B -X utf8 scripts/bridge_degree_six.py freeze --bridge $bridge --tools tools --model $e --persona $persona --trainer out/bridge-trainer-20261202-v1/train_char_identity_tools.py --out out/degree-six-new-index
& $py -B -X utf8 scripts/bridge_degree_six.py draw --pack $pack --source "$bridge/train-broken.jsonl" --seed 42 --rows 12 --steps 512 --out out/degree-six-new-draws.jsonl
& $py -B -X utf8 scripts/check_bridge_degree_six.py check --pack $pack --source "$bridge/train-broken.jsonl" --draws $draws --out out/degree-six-new-check.json
```

把原 E/F 真实有序采样前 512 步逐步传入适配器，其他来源、旧能力回放与工具补充合计 55,296 个原位置和行号逐个一致。512 个两场更新严格完成两个整轮，每个训练场实际出现两次，配额均为每场六个不同问题。6 行和 12 行模式均检查，九种面板与提示筛选的组合均可用。seed 42 的两轮顺序保存在 `seed42-two-passes.jsonl`，SHA256 `c7c8c7d270e4ba7a52eb1d1a66c58889c55a3f3c96ca6856bc5c74b0878b0dde`。

本地可用普通贪心解码器对真实 GPU 检查点做 16 场、96 道严格自由生成。它只读源问题及普通模型权重，输出原始 tokens、停止原因、条件 CE、原接线配改变/稳定接线的整组指标。已有整份 fit 的真实输出时，可直接按 ID 反查而无需重新生成。

```powershell
& $py -B -X utf8 scripts/eval_entity_bridge_degree.py --model $e --tools tools --persona $persona --pack "$pack/tiny-fit" --split fit --device cpu --cpu-threads 4 --batch-size 16 --tokens 32 --out out/degree-six-new-weight-fit
$attempt = 'out/reasoning-expansion/clean-goal-20261201/bridge-training-audit-20261202/E/step-2000/evaluations/step-2000/fit/attempt-1'
& $py -B -X utf8 scripts/check_bridge_degree_six.py rescore --pack $pack --fit-attempt $attempt --out out/degree-six-new-rescore.json
```

已从 E/F 两份真实 2k 原输出反查这 16 场。E 逐题 33/96、整组六问 0/16、三候选条件 CE 1.1881；F 35/96、0/16、1.1817。二者均为 96/96 格式正确并换行停止。完整 token 与题面在同目录 `E-2k-tiny-fit.json`、`F-2k-tiny-fit.json`。真实开发分子分母、三候选概率和原始输出 SHA 在 `baseline-comparison.json`。整场调度及索引验证已完成，其对拟合、开发泛化和六能力回放的影响仍待后续单权重训练对照验证。
