# 20M 小学模型：数据审计、训练与评测管线

- 日期：2026-12-01
- 相关：[mixed-7m](2026-12-01-mixed-7m-corpus.md)、[泛化集](2026-12-01-generalization-7m.md)、[推理链](2026-12-01-cot-7m.md)

## 目标

按用户要求，把目标规格定为 **20M 参数** 的小学模型，并补全三件套：数据质量审计、训练脚本、训练结果评测。

## 1. 20M 初始化

新增 `cmd/elementary-init/main.go`，按显式配置创建随机初始化：

```powershell
go run ./cmd/elementary-init -vocab data/vocab/unified-v1/vocabulary.txt `
  -out out/elementary-20m/init.json -dim 384 -layers 9 -heads 12 -context 1024 -gelu -seed 42
```

结果：`vocab=4161 parameters=19528704 context=1024 dim=384 heads=12 layers=9 gelu=true`，检查点 `out/elementary-20m/init.json`。

参数构成：token 嵌入 1,597,824；位置嵌入 393,216；9 个 Transformer 块 15,939,072；最终 LN 768；输出头 1,597,824。

## 2. 数据质量审计

新增 `scripts/audit_mixed_corpus.py`，检查：

- 六能力行数与不同文本数、重复倍数；
- 消息数偶数、user/assistant 交替、前缀只在第一条 user；
- 全部字符属于 4,161 字统一词表；
- 估计上下文长度（字符 + 问/答标签 + 人设前缀）不超过 1024；
- 工具调用 JSON 可解析，`结果：` 紧跟调用；
- train/dev/gen 与泛化集的文本哈希交集。

运行：

```powershell
python -I scripts/audit_mixed_corpus.py
```

结果：`status: ok`

| split | math | reasoning | chat | essay | tools | cot |
|---|---:|---:|---:|---:|---:|---:|
| train | 600,000 | 120,000 | 200,000 | 50,000 | 300,000 | 120,000 |
| dev | 30,000 | 6,000 | 10,000 | 363 | 15,000 | 5,000 |
| gen | 0 | 0 | 14,944 | 323 | 0 | 0 |

- 结构/词表错误：0。
- train/dev、train/gen 交集：0。
- 报告：`out/elementary-20m/audit.json`。

## 3. 训练脚本

新增 `scripts/train_elementary_20m.ps1`，支持本地与远程：

```powershell
# 本地（需要带 torch 的 python）
powershell -NoProfile -File scripts/train_elementary_20m.ps1 -Epochs 10 -Batch 256

# 远程 GPU（上传 + nohup，日志固定）
powershell -NoProfile -File scripts/train_elementary_20m.ps1 -Remote -Epochs 10 -Batch 256

# 远程冒烟（2000 行、5 步、下载检查点）
powershell -NoProfile -File scripts/train_elementary_20m.ps1 -Remote -Smoke -Download
```

固定参数：`--sampler rows --loss-normalization sample --lr 0.0003 --seed 42 --log-every 200`。

- `--sampler rows` 保持混合文件的六能力配比。
- `--loss-normalization sample` 每条样本先算自身平均损失，避免长作文主导。
- `--save-every` 默认每 1/10 步保存一次，远程用 nohup 写 `train.log`。
- 远程主机、密钥与端口沿用 `AGENTS.md`：`connect.cqa1.seetacloud.com:33090`，`~/.ssh/tinygpt_gpu_ed25519`。

## 4. 评测脚本

新增 `scripts/evaluate_elementary.py`（torch 侧，需 GPU 机）：

```powershell
/root/miniconda3/bin/python -u scripts/evaluate_elementary.py `
  --model out/elementary-20m/run1.json `
  --cases data/mixed-7m/v1/dev.jsonl data/generalization-7m/v1/*.generalization.jsonl `
  --max-cases 500 --tokens 64
```

评分规则：

| 输出类型 | 判定 |
|---|---|
| 直答（解题/推理/对话） | 空白归一后逐字相等 |
| 推导（【推导】） | 以「推导：」开头，且「答案：」后的最终答案相等 |
| 工具调用（调用：） | 解析 JSON，工具名与 arguments 完全相等 |
| 作文 | 长度在 100–1200 字之间且非重复字符占位；只作粗略格式分 |

报告：`out/elementary-20m/eval.json`，含每文件、每 kind 的正确数与格式数。

## 5. 状态

- 20M 初始化：已完成。
- 数据审计：已通过（status ok）。
- 训练脚本：已实现，远程冒烟正在 GPU 机上执行（上传 20M 初始化 + 2000 行子集，5 步）。
- 评测脚本：已实现，需在 GPU 机上用冒烟检查点验证。
- **尚未开始正式训练**。

## 6. 下一步

1. 远程冒烟确认 20M 前向/反向、保存、下载都正常。
2. 用 `-Remote -Epochs 10 -Batch 256` 跑首轮正式训练。
3. 用 `evaluate_elementary.py` 在 dev + 六类泛化集上评测，按能力分列，不用平均分。
4. 任何「训练拟合高、泛化低」的能力都只能记为记忆。

## 7. 冒烟验证（同日）

远程训练：

- 输入：20M 初始化 + `data/mixed-7m/v1/train.jsonl` 前 2,000 行。
- 日志：`dialogs=2000 categories=110 vocab=4161 device=cuda`，`max_seq=95 mean_seq=75.1`，`saved=run1.json elapsed=26.9s`。
- 远端检查点：`/root/runs/elementary-20m/run1.json`，424,486,111 字节。
- 本地下载仍在进行（截至记录时 294 MB / 424 MB），以远端为准。

远程评测：

- 30 条冒烟用例（六能力各 5 条），逐 assistant 轮次评测，共 51 轮。
- score types：text 31、cot 7、essay 5、call 8。
- 随机 5 步模型 overall 0.0，符合预期；关键点是评测脚本能跑通并覆盖工具调用轮。
- 报告：`/root/runs/elementary-20m/eval-smoke.json`。

结论：20M 管线端到端跑通（初始化 → 审计 → 训练 → 评测）。**正式训练尚未开始。**

## 8. 上传与启动（2026-12-01）

- 打包：221.1 MB（xz），包含 20M 初始化、混合 train/dev/gen、7 个泛化集、persona、torch 训练器与评测脚本。
- 传输校验：远端 `sha256sum -c` **15 个文件全部 OK**。
- 启动命令：`--steps 54297 --batch 256 --lr 0.0003 --save-every 5430 --sampler rows --loss-normalization sample`，默认每 200 步打印 `step/loss/elapsed`，每 5,430 步保存检查点。
- 实际结果：我们的进程打印 `dialogs=1390000 categories=143 vocab=4161 device=cuda` 后退出，未产生 step 日志。
- 原因：GPU 已被另一个会话的训练占用——`/root/runs/elementary-20m-runs`，batch 128、max-seq 768、steps 108,594，11:41 启动，约 0.144 s/步，显存 22.3/24.6 GB，预计 16:00 左右结束。
- 两个目录不同，未互相覆盖；未终止对方进程。
- 当前状态：数据已上传并校验通过；训练因 GPU 占用未启动，等待调度决定。
