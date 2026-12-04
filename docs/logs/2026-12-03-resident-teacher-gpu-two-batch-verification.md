# 常驻教师连续真实批次验证

- 日期：2026-12-03（Asia/Shanghai）。
- 问题：用户明确要求取消每批重新加载教师；原小批每次约9秒启动成本，应跨作文、审稿和真实rolling对话复用。
- 根因：原两worker的main每次from_pretrained和搬入CUDA，只有进程内批次复用。
- 处理：串行常驻队列与共享engine；两worker保留独立参数、源码/输入/model SHA、seed重置、history/raw/停止原因及完成时间。代码部署为独立冻结快照，禁止活跃源码漂移；后续只原子提交请求。没有并发启动多个模型。

## 真实GPU证据

固定代码快照：`out/balanced-course-training-20261203/teacher-service-v1/{code,snapshot.json}`。服务SHA `e0ae670ce1bde9020fb40319585126820e7260b7e0b2554721659be90c6675bc`；模型文件清单SHA `4131ac66ca1b69d7747f1b990f776f4b316052b6eaadccbff5e909892292d2cc`。

服务 `/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-service-v1/code/teacher_queue_service.py`，queue=`teacher-queue-v1`。加载开始21:35:16，完成21:35:27，实测10.6128秒；PID540456，model_instance_id=`0d2f8ed2b1374e778b236c06317595dc-model1`。

| 连续请求 | 实际执行 | 完成时间 | 模型加载计数 |
|---|---|---|---:|
| 0001_writing_body300 | 300正文，56971生成token，166.7秒 | 21:38:13 | 1 |
| 0002_stepwise40 | 40场景、160/160真实rolling回答，5121token | 21:38:34 | 1 |

两请求同一PID、同一模型实例，worker meta均`model_reused=true`，第二请求日志`teacher_stepwise_model_ready reused=True elapsed=0.0s`。每请求明确重置seed20261203，前一个任务历史不进入后一个提示。第三请求5旧文校对亦在21:38:50复用完成，随后275正文审稿已排入同一服务。

`teacher-service-v1/two-batch-gpu-verification.json` 逐文件核对两份真实meta和服务meta，存各SHA。第一正文raw/meta/log在`resident-v1-body300/`；第二/第三raw和三个request日志/meta在`resident-v1-completed123/`。这些是真教师推理，不是fake engine；也不是20M学生训练或能力成绩。

这两个批次实际少加载1次，按本会话冷载实测节省约10.6秒；没有把假设1000次节省冒称已发生。

## 状态

提速要求已实现并完成真实跨模式验证。服务继续用于已授权的课程准备，不再逐批重启。正式学生训练前必须提交STOP、等待服务退出，并用进程与nvidia-smi实测确认显存释放；目前尚未执行该阶段，不能声称已释放。语料内容、独立作品量及最终曝光门仍待完成，学生未开训，deployment=false。
