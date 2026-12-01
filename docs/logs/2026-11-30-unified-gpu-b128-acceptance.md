# 2026-11-30 · 阶段 3 统一语料 GPU 大 batch 训练与分能力验收

## 问题

阶段 3 的目标是"一个权重同时保住四类能力"。CPU 上一轮统一语料训练只做到 13.9 epoch（batch 8），
远低于拟合所需预算。本轮把训练搬到 GPU，用大 batch 提高有效曝光，验证两件事：

1. 提高曝光后，大小题（size）能不能突破 36% 的天花板；
2. 统一训练会不会把其他能力（信息不足、常识问答、角色）冲掉。

## 处理

### 尝试一：batch 256（失败）

```
nohup python -u torch_train.py --init warm-4161.json --data unified-train.jsonl \
  --out unified-b256.json --persona rabbit.json --steps 40000 --batch 256 --lr 0.0003
```

启动后只打出两行就再无进度，进程随后消失，无任何 checkpoint：

```
dialogs=17238 categories=4 vocab=4161 device=cuda
max_seq=1814 mean_seq=341.6
```

**根因**：统一语料的 `max_seq=1814`（长作文），`torch_train.py` 按 `max_seq` 补齐，
batch 256 × 1814 token 的激活把显存推到 23.1 GB / 24.5 GB，跑不动。

### 尝试二：batch 128 + 截断到 768（完成）

```
nohup python -u torch_train.py --init warm-4161.json --data unified-train.jsonl \
  --out unified-b128.json --persona rabbit.json --steps 30000 --batch 128 \
  --max-seq 768 --lr 0.0003 --log-every 1000 --save-every 10000
```

- 每步 81.6 ms，30,000 步共 2,447 s（约 41 分钟）
- 等效曝光 = 30,000 × 128 ÷ 17,238 = **222.7 epoch**
- `max_seq_truncation=768 truncated_rows=2485/17238`（14.4% 的长作文被截断）
- loss：5.6440（step 1000）→ 3.1453（step 30000）

checkpoint：`out/unified-gpu-b128/step030000.json`
SHA256 `87b79ec32d571b62fcacabc170ddad40a9c7a8ba76d140eebd2ae994d08abd0d`
（远端 `unified-b128.json` 哈希一致）

## 证据

验收用 `scripts/train-unified-resume.ps1 -SkipTraining`，四项能力一次跑完：

| 能力 | 结果 | 完整组 | 单独训练基线 | 判定 |
|---|---:|---:|---:|---|
| reasoning-size | **131/384 = 34.11%** | **0/32** | 36.98% | 未突破；完整组全错 |
| reasoning-information | 301/384 = 78.39% | 13/32 | 72.66% | 高于基线 |
| elementary | 37/237 = 15.61% | 2/79 | 无对话格式基线 | 无法判定 |
| persona | 9/12 = 75.00% | — | 100%（12/12） | 低于 90% 地板 |

### 大小题是单类塌缩，不是"差一点"

size dev 三类标签各 128 条。模型预测分布：

```
无法确定 274 / 否 71 / 是 39
```

即 71% 的题一律答"无法确定"。三类各占 1/3，全答一类就是 33.3%——34.11% 基本等于
这个退化解。**222 epoch 的大 batch 训练没有改变塌缩形态，只是把塌缩目标从历史上的"是"
换成了"无法确定"。**

对照：information 的预测分布是 `是 142 / 否 131 / 无法确定 111`，三类均衡且准确率 78.4%，
说明模型有能力做三分类判别，问题不在"三分类"本身。

## 状态

**部分解决（代码链路通过；推理能力未通过）**

- 阶段 3 的工程链路（GPU 训练 → 导出 → Go 严格评测）完全跑通。
- 阶段 3 的验收条件不满足：size 完整组 0/32，persona 低于 90% 地板。
- **"大力出奇迹"这条路在 size 上被证伪**：曝光从 13.9 → 222.7 epoch，跨了 16 倍，结果没变。

## 下一次要验证的假设

1. size 的塌缩与 batch 大小无关，但可能与"统一语料里 size 只占 4,032/17,238 = 23.4%"有关：
   单类解在混合分布下损失更低。下一步应做 size 单独 222 epoch 对照，判断是"曝光不够"还是"类别不平衡"。
2. 若单独训练同样塌缩，则回到阶段 2 的结论：64 维 3 层的容量/归纳偏置不足以在"多条事实里定位 + 判方向"。
3. `max-seq 768` 截断了 14.4% 的长作文，作文能力本轮无法评测；后续若要做长文本，需要换成长序列方案（分块或更长 max-seq + 更小 batch）。

## 复现

```powershell
# 远端训练（已完成的产物在 /root/unified-b128.json）
python -u torch_train.py --init warm-4161.json --data unified-train.jsonl `
  --out unified-b128.json --persona rabbit.json --steps 30000 `
  --batch 128 --max-seq 768 --lr 0.0003 --log-every 1000 --save-every 10000

# 本机验收（不训练）
powershell -NoProfile -File scripts/train-unified-resume.ps1 -SkipTraining `
  -Run out/unified-gpu-b128 -Steps 30000 -SnapshotEvery 30000
```

产物：`out/unified-gpu-b128/summary.json`、`step030000-*.raw.json`。

## 补充（2026-11-30 12:13）：训练集拟合

前文只报了开发集，AGENTS.md 要求训练类记录同时报训练集拟合。补测同一检查点
`step030000.json` 在两项推理训练集上的表现（各 2,016 题，贪心生成、严格解析、
与开发集同一套解码设置）：

| 集合 | 逐题 | 格式合法 | 完整组 |
|---|---:|---:|---:|
| size 训练集 | **715/2,016 = 35.5%** | 2,016/2,016 | **0/168** |
| information 训练集 | **1,811/2,016 = 89.8%** | 2,016/2,016 | 97/168 |

原始输出：`out/capability-plan-v1/stage3/size-train.json`、
`out/capability-plan-v1/stage3/information-train.json`。

**这是比开发集更有力的证据**：

- 大小题在统一模型里**连训练集都没有拟合**（35.5%），与开发集 34.1% 几乎相同。
  若是"过拟合但泛化差"，应看到训练集高、开发集低；实际两者一样低，说明 222 epoch
  之后模型在输入上根本没有建立大小题的判别，只输出单类常量。
- 同一份权重、同一套 `问：/答：` 模板、同样三分类，信息题能拟合到 89.8% 且完整组 97/168，
  所以不是容量、不是格式、也不是三分类本身学不会。
- 与并行实验的对照：size **单独**训练 222.2 epoch（`size-only-222ep.json`，3500 步 ×
  batch 128 ÷ 2,016 行），训练损失降到 0.0015。同一份数据、同样的 epoch 数，
  单独训能拟合、混训不能——问题落在混训本身，不在 size 任务不可学。

这条把"下一次要验证的假设"里第 1 项（类别不平衡 vs 曝光不够）拆开了：
曝光已经足够（222 epoch 混训 + 222 epoch 单独训对照），剩下的解释是混训下的干扰或采样比例。

## 补充（2026-11-30 12:50）：persona 75% 的三种失败形态不是同一件事

`step030000-persona.raw.json` 只有 12 题，失败 3 题，但三题的失败方式完全不同，
不能合成一句"角色能力掉了 25 个点"：

| 用例 | 问 | 模型答 | 失败形态 |
|---|---|---|---|
| `dev-add` | 1加1得多少？ | `等于1。` | **算术错**：句式对了，结果错。角色本身的自我介绍、承认不会都没问题 |
| `dev-derivative` | x²怎么求导呀？ | `我叫乌拉尔的野兔。` | **超出范围时答成身份陈述**：该说"没学/不会"，实际把身份句套了上去 |
| `dev-after-explanation` | 那你能自己算了吗？ | `我会克隆一个是我会克隆专家乡，…地球上的地球上的…`（900 token 不停止） | **多轮退化成长篇重复**：输出被作文语料的腔调接管 |

第三例尤其说明问题：它的输出是作文体（"有一片美丽的…""地球上的"反复出现），
而不是对话体。结合本文件上面的长度统计（作文中位数 629 字、监督 token 是推理题的 7 倍以上），
**最可能的解释是统一语料里作文的 token 占比压过了对话**，222 epoch 之后模型在开放式追问上
滑回散文生成，而不是"角色数据不够"。

这条给下一步一个可证伪的实验：把作文采样占比降到与推理/问答相当，或把作文截断到 500 字，
其余不动，重训同一预算，看 `dev-after-explanation` 是否还退化。
若仍退化，才轮得到"角色语料不足"这个解释。

另注：`dev-add`（1+1 答成 1）与 persona 无关，是基础算术没进对话格式的语料——
它对应 4.3 的缺口，不应算在 3.3 角色头上。
