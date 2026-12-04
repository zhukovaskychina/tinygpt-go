# 2 号 GPU 五能力教师蒸馏

- 日期：2026-12-04（Asia/Shanghai）。
- 问题：用户恢复并明确要求在 2 号 GPU 蒸馏阅读、多轮记忆、小学知识、简单工具规划、简短解题；教师模型允许常驻加载。
- 根因/背景：此前四能力仅准备了本地输入和检查脚本，暂停前没有启动远端。新请求新增阅读。2 号机首次检查时 Qwen3.5 文件不齐，恢复时已补齐，故新任务校验完整 9B 快照后使用 Qwen3.5-9B，不使用旧计划的 Qwen3-8B。
- 处理：新建独立本地与远端 `gpu2-five-skills-distill-20261204-v1`，复用冻结 native loader 和 lossless tool adapter，不修改生产训练/推理路径、主任务库存、1 号机或已发布检查点。不进行学生训练或部署。
- 本地目录：`out/gpu2-five-skills-distill-20261204-v1/`；保留原四能力冻结输入，不覆盖原目录。
- 远端目录：`/root/autodl-tmp/gpu2-five-skills-distill-20261204-v1/`；日志 `driver.log`，进度 `progress.json`，原始逐次输出 `outputs/raw-generations.jsonl`，候选 `outputs/candidates.jsonl`，隔离 `outputs/rejected.jsonl`，结束清单 `result-manifest.json`。
- 固定任务：阅读 600 来源正文/目标 1200 QA（G1–6 各 100 正文）；多轮记忆 1200 六轮场景；基础知识 1200 卡（G1–6、语文/科学/生活/社会）；工具 1200 场景（无需工具、缺参、纠正、失败、1–3 步）；解题 2400（算术/应用题/比较/信息不足）。这些是待生成目标，非合格结果数字。
- 阅读复用旧作文正文，保留来源 SHA 与 parent ID；排除该来源账本中 opened-dev/test/isolated 的全部同父记录。两个阅读题与作文同父，不能跨训练/评测分区，也不算新增原创文章。
- 质量口径：自动机械检查，不新增人工/教师内容审稿。阅读证据逐字匹配不能证明问答语义正确；基础知识未经独立事实认证；记忆只核关键字段；数学核末值与可解析算式；工具由教师真实决定调用并执行离线纯函数，核参数、依赖和返回后答案。无需工具与失败边界单列。全部为候选，`training_ready=false, deployment=false`，最终词表编码/全局分区/训练准入待后续统一完成。
- 性能：一次加载，OMP/MKL/OpenBLAS=1，nonthinking、greedy、batch64、OOM 减半；每批落日志和进度，逐条原始 token 与 EOS 保留；先五类各 8 输入 pilot，任一类接受零则停止，不自动伪造补数。
- 本地验证：`python -B out/gpu2-five-skills-distill-20261204-v1/source/check_oracles.py`，4 项通过（错误算式、记忆旧值、参数/依赖损坏、真实失败结果）。这是检查器验证，不是模型能力通过。
- 输入 SHA/来源 SHA：见本地 `input-manifest.json`；远端运行校验全部模型文件与输入 SHA，`progress.json` 记录 model manifest、源码 SHA、开始/结束时间。学生训练数据、batch/steps/epoch 与 checkpoint 不适用，本任务是教师推理造数。
- 状态：已实际启动，批量生成中；不是学生训练完成或模型能力验收通过。

## 启动与初批实证

- 2026-12-04T10:18:57+08:00 启动，GPU 教师进程 PID 2778。全部模型文件 SHA 校验完成；manifest SHA `45dcede59e01983eaaf809cf8a89ca6334c56920e03e8e31725af54ff2335113`。
- 原生加载报告 missing/unexpected/mismatched/error 全为空；2026-12-04T10:19:21+08:00 进入运行，`model_load_count=1`。使用冻结 Transformers 5.3.0、torch 2.12.1+cu130 环境；仍用既有 torch 路径，未安装或替换推理库。
- 输入清单 SHA `827050318f9659ff41d733cb02ed4b34d39d18b056d9f1537f5f13cf790869ec`；初始上传 payload SHA `c02f9cf8ab50faf309bd20c639cc1156b05bbfc09f5e97ceecd6f9e648f42b02`；实际运行 `source/run.py` SHA `1a61b2f0749fb32663e7d593063a882b3b05a849fb28d35bf881273c5ee1a0f4`。
- 五类各 8 输入 pilot 完成于 10:19:48：原始检查接受阅读 4 QA（8 正文目标 16 QA）、记忆 7 段、知识 8 QA、工具 3 段、cot 4 QA；其余隔离。不能说五类全部样本通过，也不是学生模型成绩。
- 10:22:37 快照：reading 242 QA、user_state 7、knowledge 8、tools 3、cot 4，仍在 bulk:reading；当前批生成约 335.4 token/s。10:22:44 左右 nvidia-smi 显存 40371 MiB / GPU 97%；这是本机当前任务实测，不是与 1 号机同输入基准比较，不承诺倍数。

## 初批测量修正与自动收集

- 阅读存在完整两对象但漏最外层 `]` 的输出；原始 JSON 解析错误保留。数学有正确 LaTeX `\\times`/`\\div` 被旧纯字符算式扫描误判；工具自然回复前面有单价、最后有总价时旧“首个元数”过严。没有修改运行中的冻结 runner，也没有重启教师。
- 新增独立 CPU `source/finalize.py`，PID 2953；等待整个生成完成，再只恢复缺失外层 `]`、支持 LaTeX 数学记号的判分解析、对真实完整工具链核验后的最后金额重判。原始文本/答案字段不改；结果分别写 `finalized/recovered.jsonl`、`finalized/candidates.jsonl` 与 `finalized/manifest.json`。并非人工或教师语义审稿，任何实质错误/截断仍不通过。
- 本地 oracle 增加格式修复与错误 LaTeX 算式损坏测试，最新 6 项通过；新增 CPU finalizer 的源码 SHA 独立写入最终清单。原始 payload 和运行时源码 SHA 保持不变。
- 本地隐藏收集进程 PID 128712 于 10:23:45 启动，`out/gpu2-five-skills-distill-20261204-v1/collect.py` 使用既有公钥每 30 秒检查。终检完成后自动在本任务目录生成 `result.tar.xz`，下载、校验 archive 与 candidates SHA，解到本地 `collected/`。本地状态 `collection-status.json`，日志 `collector.stdout.log` / `collector.stderr.log`；网络连续失败或超时会明确记失败，不停止远端或假报完成。
- 所有已输出行仍为 `training_ready=false`；最终六能力矩阵、实际模型能力和学生训练均未执行。

## 生成、终检与本地收集完成

- 教师生成于 2026-12-04T10:47:21+08:00 完成，初始候选 4594；独立机械复核恢复后总候选 6320：阅读 864、用户记忆 1141、基础知识 1092、工具 952、cot 2271。复核不代表独立语义认证，原始拒绝、恢复原因及全部原始生成保留。
- 本地收集于 2026-12-04T10:48:17+08:00 完成；archive SHA `b51798515a53bd8f56685be4d4df2c85497f3500cccb461c4ae35203d0437de1`。结果在 `out/gpu2-five-skills-distill-20261204-v1/collected/finalized/candidates.jsonl`，逐文件清单在同目录 `manifest.json`。后续状态查询时再次实际计算 candidate SHA 与 manifest 一致，实际逐行计数与五类数量一致。
- 状态：本轮教师生成、机械复核、下载完成；综合打包/最终分类/词表编码/全局父分组/学生训练尚未执行。不能把 6320 候选称为内容全部正确或模型验收通过。
