# 2026-11-30 · 用 GPU 训练 TinyGPT：PyTorch 复刻 + checkpoint 互转

## 问题

新词表（4,161）下随机初始化的拟合预算升到 **400–500 epoch**，而 CPU 上 64 维约 0.15 秒/步。
阶段 3 的统一语料 17,238 行 × 400 epoch = 86 万步，CPU 要一天以上，实验无法迭代。

用户提供了一台 GPU 服务器：`root@connect.cqa1.seetacloud.com:33090`。
实测配置：RTX 4090 D（24 GB，驱动 595.71.05）、Xeon Platinum 8352S（128 线程）、503 GB 内存、
877 GB 磁盘、Ubuntu 22.04、miniconda base 自带 **torch 2.12.1+cu130**。

## 根因

不是算法问题：项目训练器是纯 Go，GPU 上没有可用的执行后端。要把 GPU 用起来，必须能
① 用 PyTorch 复刻同一模型、② 读写 Go 的 checkpoint 格式、③ 证明两边行为一致。

## 处理

新增两个文件：

- `tools/torch_gpt.py`：模型定义 + checkpoint 读写 + 贪心生成；参数扁平顺序与
  `internal/model/gpt.go` 的 `NewGPT` 逐项对齐（token、position、每层 q/k/v/out/fc/proj/
  gamma1/beta1/gamma2/beta2、finalGamma/finalBeta、head）。
- `tools/torch_train.py`：GPU 训练，损失口径对齐 `internal/data/dialog.go`（`问：`/`答：`
  标签、只对 assistant 内容与 EOS 计算损失、persona 前缀）与 Go 的分类均匀采样。

复刻过程中修掉三个真实 bug：

| # | Bug | 现象 | 修正 |
|---|---|---|---|
| 1 | 线性层权重方向 | `load_flat` 直接 copy，形状不匹配 | Go 是 `w[输入][输出]`，`nn.Linear.weight` 是 `[输出][输入]`，导入导出都要转置 |
| 2 | 注意力缩放用错维度 | 输出错乱（答案变成"否"） | Go 用 `1/sqrt(每头宽度)`，我一开始用了 `1/sqrt(dim)` |
| 3 | 单头注意力 | 输出乱码（"推导：断；答案：是。"） | Go 是 4 头、每头 16 维，需 reshape 成 `(B, heads, T, width)` 再走 SDPA |

另外 checkpoint 版本号也必须按 Go 规则写：**1 默认 / 2 字节回退 / 3 ALiBi / 4 GELU**；
一开始硬编码成 2，Go 加载时报 `checkpoint version/tokenizer mode mismatch`。

## 证据

**行为一致性**（`warm-4161.json` → PyTorch 前向 → 贪心生成，与 Go 逐字对照）：

| 问题 | Go | PyTorch |
|---|---|---|
| 丁球比小己球大。庚球比辛球大。庚球比辛球大吗？ | `推导：根据已知信息判断；答案：是。` | 同左，逐字相同 |
| ……辛球比庚球大吗？ | `……答案：是。`（模型的已知错误） | 同左 |
| ……丁球比小己球大吗？ | `……答案：无法确定。`（模型的已知错误） | 同左 |

两条已知错误都被如实复现，说明前向不是"看起来对"。

**端到端训练闭环**：

```
GPU 200 步（5.8 秒）→ 导出 smoke-200.json → 下载 → Go eval-reasoning
→ 138/384（35.9%），格式 384/384
```

与 64 维热启动基线 L3 的 35.9% 完全一致，说明权重导出、版本、布局都正确。

**速度**：GPU 训练 200 步 5.8 秒（含数据加载与保存），纯前反向约 20 ms/步；
同规模 CPU 约 150 ms/步 → **约 7–8 倍**，且显存只用了 1 MiB，远未吃满。

## 状态

**已解决（代码测试通过；推理能力未变）**——这条是工程链路，不改变任何能力结论。

## 下一次要验证的

1. 训练侧数值对齐：同一批固定样本上，PyTorch 与 Go 的 loss 曲线是否一致（目前只验证了前向与端到端）。
2. 把阶段 2.3（最小反事实语料）、2.4（推导链路）、阶段 3（统一语料）迁到 GPU 重跑。
3. 显存有大量余量，可以考虑把 batch 从 8 提到 32–64，进一步压低每步开销。

## 复现

```powershell
# 上传
pscp -P 33090 -hostkey <fp> -pw <pw> tools/torch_gpt.py tools/torch_train.py `
  data/persona/rabbit.json data/reasoning-expansion/v4-all-kinds-v2/size-train.proof.jsonl `
  root@connect.cqa1.seetacloud.com:/root/

# 训练 + 导出
plink -ssh -P 33090 ... "/root/miniconda3/bin/python torch_train.py \
  --init warm-4161.json --data size-train.proof.jsonl --out smoke-200.json \
  --persona rabbit.json --steps 200 --log-every 100"

# 下载后在 Go 侧评测
.\out\fit-diagnostic-v1\tinygpt-uni.exe eval-reasoning -model out\capability-plan-v1\gpu-smoke-200.json ...
```
