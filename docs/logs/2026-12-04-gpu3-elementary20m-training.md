# GPU3：启动20M综合课程训练

- 日期：2026-12-04（Asia/Shanghai）。
- 问题：用户明确要求使用3号GPU按已冻结方案开始20M训练；开训前须先通知。
- 授权和通知：收到明确开训指令后先在对话中通知，再核对GPU3环境、输入并启动。没有启动部署。
- 状态：**已按用户要求受控停止，停在第91次完整更新；未完成512步。** 后续用户改为独立8K实验，见 `2026-12-04-context8k-training.md`。
- 停止请求：19:00:26+08:00，SIGTERM；完整更新边界 `stopped_at=2026-12-04T19:00:28+08:00`；保存完成日志19:00:51+08:00。保存 `course.stopped.step91.json`，SHA256 `d4719f62a55afbf83f7fe3e9a72123329e23d0b185e8d21e6ca8810671bf89c3`，最终损失2.6949137613，逐行曝光账本保留。

## 机器与登录

- GPU3：`root@connect.cqa1.seetacloud.com:41815`，NVIDIA RTX6000D，85651MiB显存。
- 主机：`autodl-container-gh1ez37ml9-7ffd5a84`。
- 主机密钥：`SHA256:6zkijTPdPT6WfS5rwH9cKmrjcUOEAXfeneFegE8bUbw`，后续使用严格主机密钥检查。
- 已验证本机现有 `~/.ssh/tinygpt_gpu_ed25519` 公钥登录。仅追加该公钥，保留原authorized_keys；用户提供的密码仅用于首次认证，未写入源码、日志或仓库。
- SSH非登录环境PATH中没有python/python3；使用已有完整解释器路径解决，未改全局PATH。
- 解释器：`/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-qwen35-quality-control-v1/env/bin/python`，PyTorch2.12.1+cu130，CUDA13.0。实际CUDA算术检查通过。
- GPU3已有完整冻结包，100个输入文件哈希全部一致，无需重新传输或改变数据。

## 冻结输入与训练参数

根目录：`/root/autodl-tmp/elementary-training-prep-20261204-v1`。

- 定稿清单：`package/manifest.training-v2.json`，SHA256 `ee88a0d0e7c1861fd14d73e364d652d34a1db161b635ff3051783903f7cd6009`。
- 冻结输入：`frozen-inputs-v2.json`，SHA256 `73bc5555edbd07ea0b5b947ca5b4dc8ab9e7f2d4af702dd5b36bf8042249d656`。
- 初始化：`init/mixed-2026-12-04-173456-run1-vocab-context-init.json`，SHA256 `0d2e629ae3574dc5cf91284db1ec61a7eaa20d48407ad77934f0cdcdef15970a`，继承权重与词表，非精确Adam恢复。
- 训练器：私有冻结 `scripts/train_source_components.py` 调用不变的 `train_comprehensive_course.py`；模型定义为同包 `tools/torch_gpt.py`。所有实际代码SHA均由100项冻结清单检查。
- 实际参数20,712,192，D384/L9/H12/GELU，词表5190含特殊符号，上下文2048。
- `-data`等价输入：manifest内15个有限old/new来源分量，545,008训练行，45,778,101有效语义内容字符。
- `-steps=512`，派生macro `-batch=1071`，设备microbatch8。计划548,352次样本访问，总体epochs=`512×1071÷545008≈1.0061`；各分量约1.0005–1.4525，每行计划访问1或2次。
- lr=0.0001，answer aux=0.5，seed=20261204，FP32。
- 旧来源每次更新固定目标系数总份额40%，六项各约6.67%；原始旧行占比19.0784%。不称其为实际损失或梯度份额。
- 无整项旧能力排除；去重和输入保护等逐行排除见准备包的 `reports/package.json`。
- Go `-fast-kernel`：不适用，本次走冻结PyTorch GPU路径。
- 每10步输出日志；每128步保存中间检查点；`deployment=false`。

## 实际启动与首步证据

启动入口：

```sh
sh /root/autodl-tmp/elementary-training-prep-20261204-v1/launch-training.sh
```

- 入口脚本SHA256：`c2a74b204d66a5ca4349ef45b476502cadb8e962fc0e844b5d4f9d0fd8978242`，启动前再次核对。
- 冻结预检通过时间：18:52:31+08:00。
- nohup启动：18:52:32+08:00，PID1612；首行在30秒内确认。
- 全量reader完成、训练生命周期开始：`started_at=2026-12-04T18:53:47+08:00`。
- 首次提交的更新：`step=1 loss=5.128151 elapsed=10.7s`，时间18:53:57+08:00；梯度范数4.602220，有限，随后按配置裁剪。
- 18:54:33检查PID仍存活、状态running，显存6225MiB，未见异常。
- meta中的steps只在检查点等阶段落盘，可能落后于已提交进度；跟踪当前更新应读取 `progress.jsonl` 的step。

固定进度日志：`/root/autodl-tmp/elementary-training-prep-20261204-v1/reports/student-training-v1.log`。

输出新目录：`/root/autodl-tmp/elementary-training-prep-20261204-v1/student-training-v1/`，包含`run.meta.json`、`progress.jsonl`、来源/曝光账本和后续检查点，不覆盖生产权重。

本地启动证据：`out/elementary-gpu3-training-20261204-v1/reports/{machine-probe,training-launch,latest-health}.json`、`start-training.log`、`frozen-preflight.log`。健康检查脚本只读远端状态，不加载模型或修改训练。

```powershell
ssh -i ~/.ssh/tinygpt_gpu_ed25519 -p 41815 -o BatchMode=yes -o StrictHostKeyChecking=yes root@connect.cqa1.seetacloud.com "tail -n 5 /root/autodl-tmp/elementary-training-prep-20261204-v1/reports/student-training-v1.log"
```

## 验证与未完成事项

启动脚本实际执行、GPU3真实CUDA算术、100项冻结输入、真实完整reader及首个训练更新均已验证。4份本次机器控制Python源码语法检查通过。未修改冻结模型数学、优化器或数据配方，因此沿用准备阶段Go build/vet/test及数值对照通过的证据，不重跑无关历史探针。

训练尚在运行，`finished_at`或`stopped_at`尚不存在，这是运行状态，不代表训练完成。训练器结束或受控停止时须保留对应时间戳、步数、最终损失和checkpoint meta；没有这些证据不能汇报完成。

训后评测尚未开始。基线见准备记录 `docs/logs/2026-12-04-elementary-training-preparation.md`：数学0、推理36、聊天45、作文0、工具0、CoT7，各100题；工具使用真实离线执行闭环。候选须用相同实际用例、无任务标签格式和同一语义口径复核，任一能力下降超过5点视为回归。还须检查条件答案CE、三态完整组、严格格式与停止、训练拟合及新题表现。无回归也不等于绝对能力达标。训练完成前不补造矩阵，不宣称可以交付，不部署。
