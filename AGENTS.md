# AGENTS.md

给在此仓库工作的自动化代理的说明。以本文件为准，遇到冲突优先遵守项目文档里更具体的合同。

## 项目是什么

Golang 推理 + Python 训练的教学项目：Go 负责 checkpoint 加载、前向、生成、评测、OpenAI 风格 HTTP 服务与网页聊天；Python/PyTorch 负责主训练路径（`tools/torch_train.py`）；Go 的 `train`/`train-chat` 保留为 legacy 教学/兼容路径。推理计算只用标准库，Gin 只用于 Web。

当前研究主线是**推理能力**（大小比较、信息不足），尚未达标。结论与证据见 `docs/reasoning-diagnosis-summary.md`、`docs/reasoning-33pct-diagnosis-and-optimization.md`、`docs/fit-diagnostic-v1.md`。

## 硬性约定

1. **不改生产模型。** `out/*.json` 里的角色、作文、常识、推理检查点都是已发布的产物，任何实验只能写到新目录。
2. **不部署实验检查点。** 新训练一律标 `deployment=false`。
3. **冻结输入。** 实验前记录数据、初始化、persona、二进制、用例的 SHA256，训练后保留原始逐题输出。
4. **区分三类数据**：训练集拟合 / 已打开的开发或测试 / 真正封存的留出。不要把已打开集叫盲测，也不要把窄课程分数说成原任务已解决。
5. **不用总分掩盖整组。** 三态任务必须同时报"同场景整组全对"、"答案位条件 CE"、"严格格式与停止"。
6. **运行时禁止题型路由和规则求解器。** 求解器只能出现在离线造题与判分脚本里。
7. 常规测试必须保持可运行：`go test ./...` 与 `go vet ./...`。昂贵的历史探针用环境变量显式开启，默认 SKIP。
8. **每次训练、每次问题解决都要留档。** 结束前在 `docs/logs/` 下新建记录，写明日期、问题与解决的问题；不得只在对话、提交信息或临时脚本里交代。格式见下方"训练与问题解决必须留档"。
9. **单一权重交付，回放不许丢能力。** 最终交付是一个 checkpoint，必须同时具备聊天、作文、工具、数学、推理、思维链能力。每次训练新任务都必须保留旧能力回放，训练后对候选权重跑六能力矩阵；任一能力比基线掉超过 5 点即为回归，先查回放比例并重训，**不允许用"另一个权重补上"**。细则见下方"能力遗忘与单权重交付"。

## 常用入口

```powershell
# 主训练路径：Python + PyTorch（GPU 建议）
python -u tools/torch_train.py --init out/base.json --data data/persona/train-v2.jsonl --out out/next.json --steps 1200 --batch 8 --lr 2e-5 --max-seq 4096 --device cuda

# Go 推理/服务
go run . serve -addr 127.0.0.1:8080
go run . eval-reasoning ...

# legacy Go trainer：只用于教学/历史实验/兼容
go run . train-chat ...
```

主训练关键参数（Python）：

- `--init` 初始化 checkpoint；`--data` 课程/对话 JSONL；`--out` 新 checkpoint；`--max-seq` 最大序列。
- `--batch`：每个 Adam 更新使用的样本数；`--device` 选择 `cuda` 或 `cpu`；`--log-every`、`--save-every` 控制日志与中间检查点。
- `--steps`：**更新次数，不是 epoch**。换算同样是 `epochs = steps × batch ÷ 训练行数`。

legacy Go trainer 仍使用 `-data`、`-init`、`-batch`、`-workers`、`-steps` 等参数，语义相同；不要把它当作当前主训练路径。

## 训练预算：先换算 epoch

本项目历史上绝大多数推理实验是 `steps=500–2000, batch=8`，在 4032 行数据上只有 **1–4 个 epoch**，低于拟合所需一到两个数量级。`docs/fit-diagnostic-v1.md` 实测：

| 数据 | 拟合所需 | 结果 |
|---|---|---|
| 192 题 | 166.7 epoch | 逐题 97.4%、完整组 14/16、答案位 CE 0.080 |
| 4032 题 | 32 epoch 时仅 61.4%，每 8 epoch 增量从 +5.6 降到 +2.2 | 未拟合 |

**任何"某干预无效"的结论，必须先确认训练已进入拟合区间。** 否则它只说明还没开始学。

## 答案位必须等权

**为什么写这条（2026-12-02 实测）**：三分类（是/否/无法确定）按每条样本的被监督 token 数取平均时，答案位只占 1/7（是/否，7 个 token）到 1/10（无法确定，10 个 token）。12,500 步后 是/否 的答案位 CE 到 0.846 / 0.783，**无法确定 1.320、argmax 0/100**，官方面板该类 **0%**——长度归一化把唯一的多字答案压没了。

改成"每条样本的答案字符位置额外算一次等权 CE"（aux 权重 0.5）后，同一初始化同一数据同样步数：

| 官方面板两跳 | 基线 | 答案位等权 |
|---|---:|---:|
| 总分 | 50.6% | **78.0%** |
| 是 / 否 | 74.1 / 77.8 | 88.1 / 91.1 |
| 无法确定 | 0% | **54.7%** |
| 答案位 CE | 0.940 | 0.503 |

规则：

1. 任何**答案只占少量 token、且各类答案长度不同**的任务，都必须报"题级正确率 + 答案位条件 CE"，并优先用答案位等权损失，不得只用长度归一化的 token 平均。
2. 固定除数（`--fixed-divisor`）不可替代：它把 unknown 抬到 46/100，同时把 是/否 的 argmax 从 66/73 打到 43/38。
3. 判据：训练过程中若某一类的 CE 连续 5k 步不动、而其他类在降，先查损失权重，不要归因于容量或步数。

实现与复现见 `docs/logs/2026-12-02-answer-token-equal-weight-loss.md`。

## 数据生成质量

### 所有新蒸馏语料统一格式

遵守 `docs/course-data-contract.md`，所有能力都用 `tinygpt-course-row-v1`，通过 `scripts/export_course_contract.py` 从显式路径/SHA来源导出新目录。不得只统一作文；聊天、记忆、知识、数学、推理、思维链和工具也要统一。原始输出不覆盖，作者/教师提示不作学生问句，六种历史任务标签不得进入模型文本。当前训练器要求消息单行，段落转空格须保留可逆账本；工具wire角色/调用ID/参数/结果必须可无损还原。metadata分类不喂给模型。

每批结束后，必须用当前真实训练encoder全量校验角色、字符、答案监督与EOS，再跑trainer `--plan-only`读取预检；不能只验JSON。格式检查不提升内容质量、不开放训练门，正式分区、词表和配方仍需冻结。来源未齐或仍在生成时明确标pending，不修改正在运行的冻结任务以补格式。

**为什么写这条（2026-12-02 实测）**：同一个 19.5M 模型、同一套 2 事实任务，只有数据规模与 epoch 数不同：

| 训练数据 | 每行被看次数 | 训练行 | 新题 |
|---|---:|---:|---:|
| 15,000 行 | 128 epoch | 100% | **33%** |
| 600,000 行 | 1 epoch | 87% | **92%** |

同样的模型，前者是记忆器，后者学会了规则。**"模型学不会"经常是数据被反复喂成了记忆器。**

### 硬性要求

1. **唯一内容预算与分类曝光**：不得对所有能力一刀切规定 epoch。唯一内容按真实 tokenizer 与去重合同核算，应至少达到实际模型参数量的 2–3 倍；输入、assistant 监督、完整作品、事实、场景与问答行分别报告，重复或换问法不能虚增唯一内容。2026-12-05 用户批准的当前综合对照采用以下**训练行累计上限**（包含同一初始化分支已有曝光，必须读取冻结 prior 账本）：古诗准确记忆最多 5 次；作文、自然对话、知识最多 4 次；数学、推理、CoT 规则及阅读、多轮状态、工具等上下文过程仍最多 2 次。当前新增访问：古诗额外 3 遍，作文/对话/知识额外 2 遍，其余仅对累计未到 2 次的行额外 1 遍；不是重新给每个阶段清零预算。每个来源显式记录学习类型、次数、累计上限及原文/事实/场景曝光；保持已冻结六能力损失权重与旧能力回放，不能以重复次数暗中放大某能力权重。次数是本次有界对照预算，不是拟合或泛化已通过的保证；继续扩大上限必须另行明确授权。记忆验收看准确原文/事实提取与换问法；作文/对话看独立内容质量；规则看训练拟合与新数字、新名字、新结构迁移，六项能力必须在同一权重上共同验收。具体合同与证据见 `docs/logs/2026-12-05-typed-finite-exposure.md`。
2. **结构多样性**：不能只换名字。问法、事实条数、事实顺序、正反表述（大/小）、无连接位置都要变。单一模板即使 100 万行也会被背成查表。
3. **类别均衡且齐全**：三分类各约 1/3；训练集必须包含评测出现的每一类——训练里没有"无法确定"，评测该类必然 0%。
4. **训练/评测结构对齐**：事实条数、事实中名字数、分量数、查询名是否在证据中、标签比例必须一致。用 `scripts/audit_train_eval_alignment.py` 当开训门，TV>0.05 不得开训。
5. **捷径审计**：每族先跑 `scripts/audit_rule_shortcuts.py`。全量求和、首/末数字、常量答案等启发式超过 50% 的族不能作为规则学习证据，必须加干扰事实/乱序，直到基线降下来。
6. **名字池隔离**：训练名与留出名双向零重叠；训练行的任何位置（含干扰事实、链外查询名）都只能用训练池名字。
7. **逐行程序校验**：生成时重算答案（闭包、算术、引用），任何一行与标签不符立即丢弃。
8. **冻结**：写 manifest（规模、池大小、类别分布、设计说明、每个文件 SHA256），冻结后不再改动。

### 验收口径

每次训练必须同时报**训练行准确率**与**新题准确率**（熟名/生名分开）。两者接近才是规则；训练行明显更高就是记忆，先改数据再谈模型。

## 能力遗忘与单权重交付

**为什么写这条（2026-12-01 实测）**：在规则语料上继续训练会把旧能力挤掉。规则语料 60/40 混合训练 78k 步后，旧的 size-step2 从 97/100 掉到 60/100，重命名题只剩 30/100。这不是"模型分了家"——同一个权重只是顾此失彼；靠再训一个权重补能力也不成立，交付要求是**一个文件覆盖全部能力**。

**每次训练必须做的四件事**：

1. **训练前记录**：训练数据 SHA256、初始化检查点 SHA256、回放比例、被排除的回放类别及原因（例如 `size-step1/2` 是为去捷径而排除）。
2. **训练后跑六能力矩阵**：同一份抽样（每能力 ≥100 题）同时评基线与候选，数据集为
   `data/generalization-7m/v1/{math,reasoning,chat,essay,tools,cot}.generalization.jsonl`。
   提示格式与各自训练格式一致（带标签训练的模型用带标签提示，无标签训练的模型用无标签提示），并在日志里写明口径。
3. **判定回归**：任一能力比基线掉超过 5 点即为回归。先查回放——比例是否低于 40%、该能力的回放是否被排除或被稀释；调整后**重训一个权重**，不允许"两个权重分别覆盖"。
4. **交付**：最终只保留一个 checkpoint，写入 `out/`，验收前标 `deployment=false`，记录 SHA256 与六能力矩阵。

**不能靠加参数或加数据绕开**：20M 与 94 万参数在留出集上同样失效；遗忘发生在同一权重内部，只能用回放比例与训练预算控制。

**训练日志必须包含六能力前后对比**；只有训练损失和单任务分数视为未完成（见硬性约定 8）。

## 性能现状与瓶颈

以下数据来自 legacy Go trainer；当前主训练路径是 GPU/PyTorch，见下方「GPU 训练」。实测（i5-13500H，12 物理核）在 `batch=8` 下：

| 手段 | 结果 |
|---|---|
| workers 4 → 8 | +7% |
| GOGC=800 | 0%（略慢） |
| batch 8 → 16 | 每样本 +4% |
| 64 维 → 128 维 | 每步 0.62s → 3.72s，**6 倍** |
| `gctrace` | GC 仅占 2% CPU |

结论：**调参没有空间**。瓶颈是教学用的 `*Value` 计算图——每个元素一个堆对象，每次乘加两次随机指针解引用。想显著加速只能换实现。扩大维度在这个实现里代价是超线性的。

## 扁平训练内核（legacy Go trainer，带开关）

`internal/training/fastkernel.go` 是训练专用的扁平 `[]float64` 前向/反向实现，绕开 `*Value` 的指针开销。**数学与 Value 路径等价**，由 `internal/training/fastkernel_test.go` 逐参数对照（ReLU / GELU / ALiBi 三种配置，最大梯度差约 2e-16）。

用法：

```powershell
go run . train-chat -fast-kernel -data ... -vocab ... -batch 8 -workers 8 ...
```

限制：

- 只用于训练；推理、教学与探针仍走原路径。
- 要求 `batch >= 2` 和 fused 配置；与非默认的自定义损失（rename-consistency、counterfactual ranking）不兼容，命令会直接报错。
- 工作区按训练集最长序列分配，不是按 context 4096，所以长上下文不会撑爆内存。

实测（i5-13500H，batch 8，同样 100 步、同一随机序列）：

| 配置 | Value 图 | 扁平内核 | 加速 |
|---|---:|---:|---:|
| 64 维 / workers 4 | 87.3s | 15.6s | **5.6×** |
| 64 维 / workers 8 | — | 11.5s | — |
| 128 维 / workers 4 | 392s（3.92s/步） | 47.7s | **8.2×** |

第 100 步的 `answer_loss` 两种实现完全相同（0.757186），说明训练轨迹一致。128 维与 64 维的每步成本比也从 6.9× 降到约 3.1×。

注意：改动 `internal/training/fastkernel.go` 的任何数学后，必须让 `TestFastKernelMatchesValuePath` 保持通过，否则训练结果不可信。

## GPU 训练（PyTorch + 导出回 Go 格式）

**这是当前主训练路径。** 项目用 Python/PyTorch（`tools/torch_train.py`）训练；Go 保留推理与 legacy 训练器。权重仍以同一个 checkpoint JSON 交换。

| 文件 | 作用 |
|---|---|
| `tools/torch_gpt.py` | 模型定义、checkpoint 读写、贪心生成；参数扁平顺序与 `internal/model/gpt.go` 的 `NewGPT` 逐项一致 |
| `tools/torch_train.py` | GPU 训练；损失口径对齐 `internal/data/dialog.go`（`问：`/`答：` 标签、只算 assistant 内容与 EOS、persona 前缀） |

**已验证**：同一份权重下 PyTorch 与 Go 的贪心输出**逐字相同**，包括模型的两处已知错误。
端到端闭环：GPU 训 200 步 → 导出 → Go `eval-reasoning` → 138/384，与 64 维热启动基线一致。
详见 `docs/logs/2026-11-30-gpu-torch-port.md`。

**复刻时踩过的三个坑**（改动模型代码时务必注意）：

1. Go 的线性层权重是 `w[输入][输出]`，`nn.Linear.weight` 是 `[输出][输入]`，导入导出都要转置。
2. 注意力缩放是 `1/sqrt(每头宽度)`，不是 `1/sqrt(dim)`。
3. 是多头（4 头 × 16 维），必须 reshape 成 `(B, heads, T, width)` 再走 SDPA，不能当单头。
4. checkpoint 版本号规则：**1 默认 / 2 字节回退 / 3 ALiBi / 4 GELU**，写错会被 Go 拒绝加载。

**batch 扩展性**（RTX 4090 D 24 GB，3 层/64 维/词表 4,161/序列 140）：

| batch | 每步 | 每样本 | 显存 |
|---:|---:|---:|---:|
| 8 | 14.3 ms | 1.79 ms | 110 MiB |
| 128 | 14.4 ms | 0.11 ms | 1.3 GB |
| **256** | **15.5 ms** | **0.06 ms** | **2.6 GB** |
| 512 | 27.4 ms | 0.05 ms | 5.2 GB |
| 1024 | 56.2 ms | 0.05 ms | 10.4 GB |
| 2048 | 113 ms | 0.06 ms | 20.8 GB（不要用，贴 24 GB 上限） |

- **追求吞吐用 batch 256**：步耗时与 batch 8 相同，每步多处理 32 倍样本。
- **与历史 CPU 实验对照时必须保持 batch 8**，否则梯度更新次数变了，不可比。
- 显存远未吃满；瓶颈是每步的调度开销，不是算力。

**数据传输**：JSON 检查点压缩率很高。20.4 MB 的检查点 gzip 后 6.7 MB（3.0×），xz 后 3.9 MB（5.3×）。
上传/下载一律先 `xz -c -6` 再传，落地后 `xz -d`。Git Bash 下 pscp 的本地路径要用 `cygpath -w` 转成 Windows 路径。

**连接**：GPU 训练机（AutoDL，RTX 4090 D）

```powershell
ssh -p 33090 root@connect.cqa1.seetacloud.com
```

**已改为公钥登录（2026-11-30 装好）**，主机密钥指纹固定为
`SHA256:6zkijTPdPT6WfS5rwH9cKmrjcUOEAXfeneFegE8bUbw`（ssh-ed25519）。本机私钥
`~/.ssh/tinygpt_gpu_ed25519`，免密批处理：

```powershell
ssh -i ~/.ssh/tinygpt_gpu_ed25519 -p 33090 -o BatchMode=yes root@connect.cqa1.seetacloud.com "命令"
```

首次连接用 `-batch` 拿到主机密钥指纹后固定 `-hostkey`，再以批处理模式执行。

### 2 号临时 GPU（2026-12-04 验证）

- 地址：`root@connect.cqa1.seetacloud.com`，端口 `32837`。
- 实测显卡：`NVIDIA RTX 6000D`，总显存 `85651 MiB`。
- 使用本机现有私钥 `~/.ssh/tinygpt_gpu_ed25519`，已验证仅公钥认证、禁止密码回退的免密登录。
- 主机密钥：`ssh-ed25519`，指纹 `SHA256:6zkijTPdPT6WfS5rwH9cKmrjcUOEAXfeneFegE8bUbw`；已登记本机 `known_hosts`。临时实例更换后须重新核对，不能直接忽略主机密钥变更。

```powershell
ssh -i ~/.ssh/tinygpt_gpu_ed25519 -p 32837 -o BatchMode=yes -o PreferredAuthentications=publickey -o PasswordAuthentication=no -o StrictHostKeyChecking=yes root@connect.cqa1.seetacloud.com "命令"
```

这里只记录连接和公钥使用方式，不保存密码或私钥内容。本次仅配置并验证访问，未启动蒸馏或学生训练；2 号机的数据盘、环境与任务目录须使用前单独确认，不能假设与 1 号机共享。

**密码不入库**：`AGENTS.md` 是受版本控制的文件，写进去会永久留在 git 历史并可能被推送到远端。
凭据放在仓库内、已被 `.gitignore` 忽略的 `.secrets/gpu-ssh.txt`（不要提交、不要贴进对话或日志）。
更彻底的做法是用公钥：登录一次后 `ssh-copy-id -p 33090 root@connect.cqa1.seetacloud.com`，
之后即可免密批处理，然后把 `.secrets/` 里的文件删掉。

## GPU 存储（2026-12-01 实测）

| 路径 | 类型 | 容量 | 可写 | 用途 |
|---|---|---|---|---|
| `/root/autodl-fs` | 未挂载 | — | — | 本实例不存在；跨实例共享需在 AutoDL 控制台开通后才会出现 |
| `/autodl-pub/data` | AutoFS 共享 | 4.0T（剩 1.5T） | 只读 | 公共数据集；写入报 `Read-only file system` |
| `/root/autodl-tmp` | xfs 本地数据盘 | 270G | 可写 | **实验数据、检查点、日志优先放这里** |
| `/`（overlay） | 系统盘 | 30G（约剩 28G） | 可写 | 代码与少量产物 |

- 大文件不要放 `/root` 系统盘；放 `/root/autodl-tmp/<实验名>/`。
- `/root/autodl-tmp` 只在本实例内可见；换实例或释放后不保证还在，最终产物仍要下载回本仓库。
- 只有需要跨实例共享时才用 `/root/autodl-fs`；未开通时不要假设它存在。

## GPU 侧必须输出可跟踪的进度

**硬要求：任何在 GPU 上跑的训练都必须留下可随时查看的进度，不允许静默运行。**
静默运行时无法区分"在慢慢跑""卡住了""已经死了"，等于把实验变成了盲盒。

必须做到：

1. **无缓冲**：`python -u`。否则 stdout 被块缓冲，`tail` 看到的是几十分钟前的旧输出。
2. **落到固定日志**：`nohup python -u torch_train.py ... > /root/runs/<名字>.log 2>&1 &`，
   日志文件名与实验名一致，不要用 `/dev/null`。
3. **周期性打印**：`--log-every` 不超过 500 步（长任务用 1000）。每行必须同时含
   步数、当前 loss、已用时间；`tools/torch_train.py` 已经这样输出：
   `step=12000 loss=3.1421 elapsed=982.3s`。
4. **中间检查点**：`--save-every` 必须设置（长任务 10000 步一存），中断时至少还有最近的权重。
5. **启动后 30 秒内确认首行日志已出现**，再离开；没出现就当场查，不要"等等看"。
6. **完成时间戳**：训练结束（成功、失败或手动停止）时，必须留下完成时间，CPU 训练同样适用：
   - 日志最后一行打印 `finished_at=<ISO-8601 含时区>`，例如
     `finished_at=2026-12-01T16:03:12+08:00`；
   - 检查点旁写 `<checkpoint>.meta.json`，记录 `started_at`、`finished_at`（或 `stopped_at`）、
     `steps`、`final_loss`；
   - 手动中止也要写 `stopped_at` 和停止时的步数。
   没有完成时间戳的训练视为未完成，不得在汇报、路线图或后续实验里引用。

从本机跟踪（不需要登录交互）：

```powershell
# 最近进度
ssh -i ~/.ssh/tinygpt_gpu_ed25519 -p 33090 -o BatchMode=yes root@connect.cqa1.seetacloud.com "tail -n 5 /root/runs/<名字>.log"
# 是否还活着 + 显存占用
ssh -i ~/.ssh/tinygpt_gpu_ed25519 -p 33090 -o BatchMode=yes root@connect.cqa1.seetacloud.com "ps aux | grep torch_train | grep -v grep; nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader"
```

汇报训练结果时，进度日志路径要写进 `docs/logs/` 记录，别人才能复核"跑没跑完"。

## 模型权重命名与交付

中间检查点可以随便叫，但**要保留、要交付、要拿来评测的权重**必须按下面的格式命名——文件名自己说明是什么：

```
<系列>-<YYYY-MM-DD>-<HHMMSS>-<slug>.json
```

| 段 | 规则 | 例子 |
|---|---|---|
| 系列 | 主线：`base` / `chat` / `essay` / `tools` / `rules` / `mixed` | `rules` |
| 时间戳 | 训练结束（或选定）的本地时间，`YYYY-MM-DD-HHMMSS`；文件名不能带空格，用连字符 | `2026-12-01-192832` |
| slug | 3–6 个英文小写词，写清数据与关键超参 | `rh-v2-cold-lr1e-4` |

完整示例：`rules-2026-12-01-192832-rh-v2-cold-lr1e-4.json`

每个正式权重必须同时写 `<权重名>.meta.json`，至少包含：

```json
{
  "description": "一句话：这个权重能做什么、用什么数据训的",
  "series": "rules",
  "init": "初始化权重路径 + SHA256",
  "data": "训练数据路径 + SHA256",
  "steps": 30000, "batch": 128, "lr": 0.0001,
  "started_at": "2026-12-01T19:28:32+08:00",
  "finished_at": "2026-12-01T21:00:00+08:00",
  "final_loss": 0.0781,
  "evals": {"holdout_cc_all3": "3/43", "chat": "95/100"}
}
```

规则：

1. 只有定稿候选才用正式名；训练中途的 `xxx.stepN.json` 保持原名，不进入交付。
2. 已发布产物 `out/*.json` 不改名（见硬性约定 1）。
3. 交付权重必须同时给出 SHA256 与上面的 `meta.json`，缺一项都算未定稿。
4. 同系列多个候选并存时，靠 slug 区分数据与超参，不允许只用 `run1`、`run2` 这种无信息名字。
5. 权重一旦选为交付版，记录进 `docs/logs/` 并注明评测数字；之后不再改动。

## 评测与探针

- 自由生成：`eval-reasoning -answer-format proof|direct`，贪心、`-tokens 64`、严格解析、按 `group` 统计整组。
- 答案位条件 CE：`fit_diagnostic_probe_test.go`，需 `TINYGPT_FIT_CASES` / `TINYGPT_FIT_CHECKPOINTS` / `TINYGPT_FIT_OUT` 三个环境变量，默认 SKIP。
- 历史检查点探针：`TINYGPT_RUN_HISTORICAL_PROBES=1`，输出写时间戳目录，不覆盖冻结报告。

## 训练与问题解决必须留档

每一次训练、每一次问题定位（bug、性能异常、评测异常、数据问题）结束前，都要在 `docs/logs/` 下新建一份记录，而不是只在对话、提交信息或临时脚本里交代。

- 文件：`docs/logs/YYYY-MM-DD-<slug>.md`，日期用跑训练/定位问题当天（本地日期）。新文件不覆盖已有记录。
- 粒度：一次训练或一个独立问题一份；同一次调查的多个阶段写在同一个文件里，用"阶段"小节区分。

必填内容：

| 字段 | 要求 |
|---|---|
| 日期 | `YYYY-MM-DD` |
| 问题 | 要解决什么，附现象与原始输出或指标 |
| 根因 | 定位到的原因；没定位就写"未定位"，并列出已排除的假设 |
| 处理 | 改了什么：文件、参数、数据、检查点；没有改动也要写明试过什么 |
| 证据 | 可复现的命令、输入与检查点的 SHA256、指标前后对比、原始输出路径 |
| 状态 | 已解决 / 部分解决 / 未解决；未解决要写下一次要验证的假设 |

训练类记录额外必填：`-data` 行数、`-batch`、`-steps`、换算后的 epoch（`steps × batch ÷ 行数`）、初始化来源（`-init` / `-vocab`）、是否 `-fast-kernel`、输出目录、回放比例与被排除的回放类别，以及"代码测试通过"与"推理能力通过"分开的结论；若改变了已发布模型的来源数据，还必须附六能力矩阵前后对比（见"能力遗忘与单权重交付"）。

未留档的训练或问题定位视为未完成，其结论不得在汇报、路线图或后续实验里被当作依据引用。

## 文档地图

| 文件 | 内容 |
|---|---|
| `docs/project-roadmap.md` | 工作范围与排期索引 |
| `docs/reasoning-diagnosis-summary.md` | 推理失败的现象与不确定性 |
| `docs/reasoning-33pct-diagnosis-and-optimization.md` | 全部单变量对照的原始记录 |
| `docs/fit-diagnostic-v1.md` | 拟合诊断的两阶段结果 |
| `docs/project-roadmap.md` → 变量赋值后比较 | 已记录、未实施的题型 |
| `.superpowers/sdd/reasoning-v3/progress.md` | 阶段性执行流水 |
| `docs/logs/` | 每次训练与问题解决的留档（`YYYY-MM-DD-<slug>.md`） |

## 提交与改动

- 只做任务要求的改动；不要顺便重构、加抽象或改格式。
- 新实验写新目录，不覆盖已有产物；脚本拒绝覆盖时不要绕过。
- 改动训练或推理路径后，至少跑 `go build ./...`、`go vet ./...`、`go test ./...`，并在汇报里区分"代码测试通过"与"推理能力通过"。
