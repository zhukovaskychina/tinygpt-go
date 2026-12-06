# 2026-12-03 常驻教师模型与串行文件队列

日期：2026-12-03，Asia/Shanghai。状态：服务与本地实质测试完成；真实 GPU 常驻验证由主任务执行，本文不宣称已测得性能提升或教师/学生能力。

## 问题、根因与范围

主任务报告每个教师新批次重新加载模型，约有 9 秒跨批加载开销。原 workers 各自运行 CLI 时都 `from_pretrained(...).to('cuda')`，没有跨请求共享模型实例的入口。用户明确要求常驻教师与任务队列。

新增 `scripts/teacher_queue_service.py`、`scripts/test_teacher_queue_service.py`。主任务另行负责修改 `teacher_course_worker.py` 和 `teacher_stepwise_worker.py`，提供共享 API `main(args=None, engine=None, service_context=None)`；本子任务没有修改两 worker。服务单进程串行调用函数，只有一个后台线程观察 STOP 文件，没有 subprocess、跨请求 history 容器或运行时题型路由。

## 服务合同与运行

实际命令模板（GPU 启动权归主任务）：

```bash
python -u /root/autodl-tmp/EXPERIMENT/frozen-code/teacher_queue_service.py \
  --model /path/to/verified/model \
  --queue /root/autodl-tmp/EXPERIMENT/teacher-queue \
  --workspace-root /root/autodl-tmp/EXPERIMENT
```

模型目录的父目录必须有 `verified-model.json`，其中 local_model_path 与实际模型目录一致。生产 loader 仅启动时调用一次：BF16、SDPA、left padding、`local_files_only=True`、`trust_remote_code=False`，共享 engine 为 `SimpleNamespace(torch, tokenizer, model, stop_requested=False)`。同一服务无 hot reload。

服务启动冻结自身、两 worker、prompt_contract 和 verified-model manifest SHA；每次领取前、执行前及 worker 返回后核对。漂移停止服务，当前不可信请求留 error/raw，下一请求不领取。主任务部署须复制到独立 frozen-code 子目录，不能在活跃服务上原地覆盖文件。服务 context 至少包括：service_pid、service_session_id、model_instance_id、model_load_count、request_id、service_code_sha256、worker_snapshot_hashes、rng_policy=`manual_seed_at_each_request`；它只进入 metadata。worker 每请求重新 manual_seed；参数 Namespace、history 和 raw/meta 独立。

生产者先写临时文件，再以唯一 ID 原子 rename 为 `pending/<id>.json`，仅接受以下 envelope（禁止额外键）：

```json
{
  "id": "teacher-stepwise-002",
  "mode": "stepwise",
  "input_path": "/root/autodl-tmp/EXPERIMENT/frozen-input/trajectories.jsonl",
  "input_sha256": "64位小写SHA256",
  "out_path": "/root/autodl-tmp/EXPERIMENT/teacher-stepwise-002",
  "parameters": {"batch": 24, "seed": 20261203}
}
```

mode 为 single 或 stepwise。single 的 input 是 jobs，out 是原始 JSONL 文件；stepwise 的 input 是 trajectories，out 是新目录。batch 默认24、seed默认20261203；single额外允许 repetition_penalty（默认1.05），stepwise仍固定1.05。其余参数拒绝，不能通过 queue metadata 注入 system/prompt/history。single 的 Namespace 固定 limit=None、resume=False。输入、输出 resolve 后必须位于 workspace-root 下，输出不得进入 queue 控制目录；拒绝已有输出或对应 worker meta。路径中的父目录 symlink 也按 resolve 后位置检查。

## 领取、失败与停止

独占 `service.lock` 使用 O_EXCL。`pending/<id>.json` 原子移动到 running，同一个 ID 有历史记录即拒绝，不覆盖状态或 raw。完成移 done，失败或停止移 errors。每请求 `requests/<id>/status.json` 与 request.log 从验证阶段就创建；worker.log 保存 worker 原始标准输出和错误输出。worker 原有 raw/双 SHA/时间 meta 不被服务改写。输入 SHA 在前后都核验，普通失败留 traceback 并继续下一任务；CUDA illegal-memory/device-assert 等 fatal 或源码漂移使服务停止。

`queue/service.current.json` 指向当前唯一会话 `sessions/<uuid>/service.meta.json`；会话 metadata 保存 PID、model_instance_id、单次 load count、load elapsed、源 SHA、完成时间，service.log 保留加载、领取、完成事件。启动失败也有带时区完成时间。旧会话不覆盖。

STOP 文件或 SIGTERM/SIGINT 设置共享 engine.stop_requested。后台 STOP 观察线程能在主线程仍执行 worker 时设置标志；实际停止点由 worker 完整批边界控制。停止不领取后续请求，现有 raw 保留。残留 STOP 不自动删除；stale lock 不自动强拆，SIGKILL 后需主任务确认 PID 与 GPU 状态再恢复。没有 queue 自动 resume 或覆盖旧输出。

finally 丢弃模型与 tokenizer 引用、gc、empty_cache，记录 model_references_dropped_at；清理错误也记录并释放独占锁。该字段不是显存已经释放的测量，正式学生训练前仍由主任务确认进程退出和实际显存。

## 证据与验收边界

命令：`python -m unittest discover -s scripts -p test_teacher_queue_service.py -v`，8 项通过。完整输出及 SHA 归档：`out/balanced-course-training-20261203/teacher-queue-service-v2/{tests.log,verification.json}`。此前 v1 是补充前的历史代码测试记录，当前以 v2 为准。

实质覆盖：

- 两请求只 loader 一次、同一 engine/model、独立 Namespace、明确 seed 重置、分别输出与 metadata。
- 直接运行真实 single 和 stepwise worker.main，共 1 个 single job 与 2 个 rolling stepwise 轮次；fake tensor/tokenizer/model 提供离线测试引擎。两个真实 worker 共享同一模型，manual_seed 为101/202；stepwise 首轮没有 single 历史，第二轮仅加入自己的原始回答。service context 不在实际 chat template 输入中。
- patch signal.signal 确认 service 模式 worker 不覆盖 handler；单轮 repetition_penalty=1.2 没有串入 stepwise 的1.05。
- 首请求普通异常保留 partial raw，第二请求仍独立 seed 并完成。
- 错 SHA、逃逸路径、未知参数、已有输出均拒绝；原输出保留。
- worker 内触发 STOP 后，在其返回前看到 engine.stop_requested，后续 pending 不领取。
- 独占锁、加载失败时间戳、源漂移、GPU fatal、清理抛错仍释放锁。

这是 **NOT_A_MODEL_EVAL**。本机没有 import torch/transformers、加载真实 checkpoint 或运行 GPU。没有正式训练、部署学生模型或改生产权重；实际消除多少加载开销、真实连续两批是否仅一次加载，需要主任务的 GPU service/raw/meta 验证。

当前 service SHA256：`e0ae670ce1bde9020fb40319585126820e7260b7e0b2554721659be90c6675bc`；tests：`d4ff4535c66f843c26fc0f7f7d4c76de2c5c3faa718209b4ba6553ffc7d56476`。集成时 worker SHA：single `06af4ca9e63fd24dd719528e480f9b2e9c5a0084e9b82ec76178eefeba030524`、stepwise `dd7cb8625df137ebc38660fb3438f1d24f825fb5aecaa0e307b7edb9458a3bf6`；prompt_contract `ec3a79640f5a8c9989eca0fe03a468ea5414a377087325b6cd1216474c50ddbb`。
