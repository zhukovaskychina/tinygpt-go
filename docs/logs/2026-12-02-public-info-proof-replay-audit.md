# 无标签信息不足推导的回放审计

日期为 2026-12-02，时区 Asia/Shanghai。

## 问题

同一组已公开的信息题上，原 run1 到名字绑定训练第 2,000 步的严格推导正确数从 37/200、43/400 降至 2/200、0/400。此次审计追踪原回放中信息题所用的输入格式，核对训练来源，并冻结一个供后续对照的回放版本。

| 同题指标 | dev，run1 → 2k | test，run1 → 2k |
|---|---:|---:|
| 生成以“推导：”开头 | 127 → 5 | 239 → 17 |
| 推导通过原 Go 格式解析 | 81 → 3 | 124 → 4 |
| 严格推导答案正确 | 37 → 2 | 43 → 0 |
| 允许推导的规范终端标签正确 | 49 → 25 | 60 → 74 |
| 给定正确推导后的答案位三类 CE | 0.685 → 0.998 | 0.680 → 0.951 |

基线权重 SHA256 为 `d3f19ca27bf0cb08d27ec8844d7ee2e194a439cbc25dc1e5577af0f7ef6b422e`，2k 为 `49dd6a9a5b5d15300f05e49e52f48f11e27e282c3770f70f9705511515996a33`。逐题输出在 `out/reasoning-expansion/clean-goal-20261201/foundation-8k/raw/binding-foundation/legacy-run1-A2k/`。本次按落盘的输出复算。给定正确推导后答案位分布也发生变化，开头格式漂移只能解释部分现象。

## 回放实际包含什么

通过 2k 元数据和行号，在 run1 原训练文件中逐一复核旧回放的 24,000 条消息、能力与任务。旧文件 SHA256 为 `cf015266fb6131b8534c7c57548dc11a780e985980d7dbcce7ebeac3f61b1297`。六项能力各 4,000 条，第一轮用户消息全部带各自任务标签。

| 回放来源 | 首轮提示 | 信息题形式与数量 |
|---|---|---:|
| reasoning / information | 【推理】 | 869 直答，131 推导 |
| cot / bAbI 信息课程 | 【推导】，题尾“请写出推导过程。” | 用原转换脚本的规则精确匹配完整训练对话得到 479 推导 |
| 无任务标签的旧公开信息问法 | 无标签，无显式索要推导 | 0 |

131 条来自旧 reasoning-v4 的 basic 40、two 41、three 42、variation 8。479 条 CoT 按原文和原答案完整匹配 bAbI 的 train proof，其中 step1 有 161 条、step2 有 318 条。run1 原训练文件中带 `task=information` 的 10,020 行也全带【推理】，含 9,008 道直答与 1,012 道推导。一阶和二阶 bAbI、reasoning-v4 与公开信息原生问法须分开比较。六能力矩阵中的得分不能单独说明无标签 proof 得到保持。

## 新的可选训练输入

使用已存在的 `data/reasoning-diagnostics/info-transfer-v1/train.information.proof.jsonl`，SHA256 `6fc8dab74b842e39b9fc11bd6aeb996d2336077501ecca1eb90c3dfb0a70fef8`。该训练文件为 2,000 行、1,998 个标准化题面。先剔除与旧回放重复的 132 行和训练文件内的 2 个重复行，两种原因重合 1 行，剩余 1,867 行。与 1,200 个旧回归题的题面、旧公开信息 dev/test 的场景组和七个公开泛化文件中任一用户轮次均无新增命中。题面匹配去除任务标签和空白。另复核去除“请写出推导过程。”后也无旧回归题重合。

四个难度 × 三种答案每格按原生对话内容的 SHA256 排序，各取 50 条。新增 600 条、461 个训练场景。原 24,000 行保留为新文件完全相同的字节前缀。600 条中有 286 道题曾以带【推理】形式出现在 run1 原训练文件，适合用于检验旧问法和回答格式的恢复。全部新增样本保留来自 train 的原始无标签问句与 proof 目标。封存题未开封，通过封存维护方的聚合扫描器检测全部 47,852 个保留名，对新输入命中 0。

| 产物 | 位置与 SHA256 |
|---|---|
| 回放 24,600 行 | `data/multihop-six-replay/v2-public-info-proof/replay.jsonl` · `fe7ffdded550c4fce87f3212bb23d9182d4cab5e6ad92cc29c601e2d635b2358` |
| 完整机器审计 | `data/multihop-six-replay/v2-public-info-proof/audit.json` · `09ece928927c500d58c7201b779d17d89cefb5553889facc5f1157cfc2b66838` |
| CoT 原始训练对话逐项匹配 | `out/public-info-replay-format-audit-v1/cot-info.json` |
| 可传输 xz | `out/public-info-replay-format-audit-v1/replay.jsonl.xz` · `14008bebaa881a5c847788303ab6bd2ed4437478d96caec1924fbd8f7c145406` |

现有训练器先按能力等额抽样，再在该能力的回放库中均匀抽行。使用这个文件时，训练仍可保持每 120 行中 48 行回放、六能力各 8 行。新无标签 proof 占推理回放的 600/4600，期望占全部更新行的 0.870%。同一推理能力下原有各任务的期望出现频率随分母增大而下降，其余五项的抽样分母保持 4,000。600 条、每格 50 条为本轮冻结的候选配比，尚无剂量对照证明这是恢复能力所需的量。

## 验证与边界

```powershell
python -X utf8 scripts/audit_public_info_replay.py --out <新目录>
python -X utf8 scripts/audit_replay_cot_info.py --out <新审计目录>
python -X utf8 scripts/seal_name_corpus.py --recheck data/multihop-six-replay/v2-public-info-proof/replay.jsonl
```

本地使用现有课程训练器的 Corpus、原始统一词表、persona 及 encode_row 加载全部 24,600 行，最长 950 token，模型上限 1,024。压缩件已解压逐字节核对。实际回放比例、源行、真实已开评测基线均可比；现有资料没有一次“只改变无标签 proof 回放”的训练对照，因果归因与恢复效果尚未验证。工具回归的定位由另一项调查承担。此次没有训练或连接 GPU。
