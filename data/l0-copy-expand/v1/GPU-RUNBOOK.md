# L0 copy-expand GPU 训练与评测 runbook

本文件只描述在 GPU/独立环境训练、再回本机评测的流程。**本机不跑训练。**

## 0. 前置

- 仓库至少包含提交 `cc55a0e`（`data/l0-copy-expand`）和 `1be3961`（运行时 `.tgpt` 加载）。
- 训练数据：`data/l0-copy-expand/v1/train-all.jsonl`（14,000 行）。
- 初始化：`weights/tinygpt-base-v2-f64.tgpt`（f64，逐位保留；f32 也行，但会先损失精度）。
- 数据 manifest SHA256：`c8e6dfca26c00595b3d3ce4e44e7f73be6eb5f807b00218687305cec096784ab`。
- 数据文件按 LF 生成；如果 Windows 检出开启 `core.autocrlf` 导致 SHA 不一致，先关掉 autocrlf 重新检出，或核对 manifest 的实际字节。
- 预期输出目录：`out/l0-copy-expand/`（脚本拒绝覆盖已有目录；重跑请换 `RUN=`）。

## 1. GPU 训练（PyTorch 路径）

在 GPU 机器上，仓库根目录执行：

```bash
bash scripts/train-l0-copy-expand-gpu.sh
```

AutoDL 的非交互 SSH 可能没有 conda 在 PATH；脚本会自动回退到 `/root/miniconda3/bin/python`，也可显式：

```bash
PYTHON=/root/miniconda3/bin/python bash scripts/train-l0-copy-expand-gpu.sh
```

脚本会：

1. 校验 manifest SHA；
2. 从 `weights/tinygpt-base-v2-f64.tgpt` 生成 `out/l0-copy-expand/init.json`；
3. 用 `python -u tools/torch_train.py` 训练 10,000 步（batch 128、lr 0.0003、seed 42、每 2,000 步存档）；
4. 写 `out/l0-copy-expand/l0-copy-expand.json` 和 `.tgpt`；
5. 把进度写入 `out/l0-copy-expand/train.log`。

常用覆盖：

```bash
STEPS=10000 BATCH=128 LR=0.0003 RUN=out/l0-copy-expand-v2 \
  bash scripts/train-l0-copy-expand-gpu.sh
```

### 后台启动（AutoDL）

```bash
mkdir -p /root/runs
cd /root/tinygpt-go
nohup bash scripts/train-l0-copy-expand-gpu.sh \
  > /root/runs/l0-copy-expand-launch.log 2>&1 &
```

启动后 **30 秒内**确认首行日志出现：

```bash
tail -n 5 out/l0-copy-expand/train.log
ps aux | grep torch_train | grep -v grep
nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader
```

正常进度形如 `step=100 loss=... elapsed=...s`。如果 30 秒内没有首行，先检查
`/root/runs/l0-copy-expand-launch.log`、`which python`、`python -c "import torch; print(torch.cuda.is_available())"`，
不要“等等看”。

### 取回产物

```bash
# 在 GPU 机器上
sha256sum out/l0-copy-expand/l0-copy-expand.json \
          out/l0-copy-expand/l0-copy-expand.tgpt \
          out/l0-copy-expand/train.log

# 本机（Git Bash；端口/主机按 AGENTS.md）
scp -P 33090 -i ~/.ssh/tinygpt_gpu_ed25519 \
  root@connect.cqa1.seetacloud.com:/root/tinygpt-go/out/l0-copy-expand/l0-copy-expand.tgpt \
  out/l0-copy-expand/
```

## 2. 本机评测（Go）

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/eval-l0-copy-expand.ps1 `
  -Model out/l0-copy-expand/l0-copy-expand.tgpt `
  -OutRoot out/l0-copy-expand-eval/run1 `
  -TrainLimit 500 `
  -Go C:\Users\zx187\go\go1.27.2\bin\go.exe
```

- `-TrainLimit 500`：训练集每任务抽前 500 题做拟合检查；最终验收可用 `-TrainLimit 0` 跑全量
  （4,000/4,000/4,000/2,000 行，耗时明显更长）。
- `dev-same` / `dev-seen` / `dev-unseen` 默认全量。
- 想只冒烟：`-Task t00 -Split dev-seen -Limit 100`。
- 结果：`<OutRoot>/summary.md`、`<OutRoot>/summary.json`，以及每个 `task-split` 的原始报告和日志。

## 3. 验收 gate

每档单报，禁止用总分掩盖：

| 任务 | train | dev-same | dev-seen | dev-unseen |
|---|---:|---:|---:|---:|
| `t00` 纯复制 | ≥99% | ≥95% | ≥90% | ≥90% |
| `t01` / `t02` | ≥99% | ≥95% | ≥90% | ≥80% |
| `t04v` 字段取值 | ≥99% | ≥95% | ≥90% | ≥80% |

同时必须有：

- 严格格式与正常停止：`format == total`；
- `t01`/`t02` 同组两个方向全对的比例；
- `t04v` 同场景两个字段全对的比例；
- `dev-seen` 与 `dev-unseen` 分列，不能用 `dev-same` 替代。

## 4. 失败判据

- **T0.0 的 `dev-seen`/`dev-unseen` 仍为 0**：扩名字池没有迫使复制。下一步按
  `docs/capability-plan-v2.md` 改输入表示（显式槽位标记/指针），不先加维度、不继续加数据。
- **T0.0 过、T0.1/T0.2 不过**：问题在长上下文里的复制/绑定；先减上下文或加槽位标记。
- **T0.1/T0.2 过、T0.4v 不过**：问题在字段绑定，不是复制；下一步只做字段选择对照。
- **三档都过**：再进入比较（`t04v` 的“谁大”）和多设备组合，不提前混入。

## 5. Go 备选（CPU，非 GPU 加速）

如果 GPU 机器没有可用的 PyTorch，但装了 Go，可用与 L0 相同的训练器；在 GPU 机器或独立环境执行，
**不要在本机跑**：

```bash
go run . train-chat \
  -data data/l0-copy-expand/v1/train-all.jsonl \
  -init weights/tinygpt-base-v2-f64.tgpt -tokenizer-from-init \
  -dim 64 -layers 3 -lr 0.0003 -batch 128 -workers 8 -steps 10000 \
  -fast-kernel -save-every 2000 -log-every 100 -seed 42 \
  -persona data/persona/rabbit.json \
  -out out/l0-copy-expand/l0-copy-expand.json
```

该路径需要提交 `1be3961` 之后的代码，才能用 `.tgpt` 作为 `-init`。

## 6. 边界

- 不部署：新检查点 `deployment=false`。
- 不改生产模型/角色/作文/常识/推理检查点。
- 训练和评测的输入、检查点 SHA、原始逐题输出都保留；结论只引用 `docs/logs/` 留档。
