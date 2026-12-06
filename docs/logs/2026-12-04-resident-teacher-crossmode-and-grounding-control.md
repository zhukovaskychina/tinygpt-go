# 常驻教师跨模式复用与事实约束小对照

- 日期：2026-12-04（真实执行本地日期）
- 问题：用户要求跨作文、审稿、逐轮对话不再每批重载教师；须真实验证复用，同时不能拿进程复用代替内容质量。
- 根因：原单独worker的from_pretrained按进程重复；已由常驻队列生命周期解决。本次对话内容问题是擅补未提供的原因与用途，具体教师内部机制未定位；原system‘没说细节先问’过宽可能导致多余追问，但单system小对照仍有失败，不能说已经解决。
- 处理：沿用v5 PID568546/model1，未改冻结runtime-v2、模型/词表/环境，nativeFalse；在作文单轮请求后发两个旧场景、每场4轮真实rolling任务0009。续以完全相同2行只改system、同seed20261204、batch2、原temperature.5/max128运行0010；所有之前实际模型回答均原样进入下一轮，没有注入金标、没有清洗历史或替教师纠错。
- 冻结：model manifest45dcede59e01983eaaf809cf8a89ca6334c56920e03e8e31725af54ff2335113；service2829512bb2df2d18558b1294ce6bd4bab19ec2bd29242fbf9dea76c542c8e6df；stepworkera223e420539d5f98370c15489ed62ac76555043e836e6b37ca182f492ebe21c5；input baseline2dcfd97ccbf482577b0026d32fa3ef2d5e0675c4cc5ff258a1f4a77868d42a5f / system-only e73503025d46c7781ab4e11a358d5bef3679391265297e43c125dfd557877620。

## 真实结果与原文

- 0009：02:00:29–02:00:42，8/8EOS、442生成tokens，原raw852f95b0b48c5644ed2d5b0d2388111aebf15de62f0493ee7686db4b83f7d479。
- 0010：02:05:10–02:05:16，8/8EOS、160tokens，原raw487a0ef3dbd4d2972d98500e3ae3c4f4a55b50375aae5cb5f87f0ce2d39bba09。
- 两任务同model_instance=8d438529d44442548a2a6acf528da1f5-model1、model_load_count=1；没有另启动CUDA副本。raw/meta/worker进度在out/balanced-course-training-20261203/teacher-service-v5-omp1-control/stepwise2-{crossmode-completed-evidence-v1,grounding-completed-evidence-v2}。
- 16条真实input_messages逐一与system+当前user+此前实际assistant重建全等；input_sha与trajectory_sha全部重算通过，观察EOS248046在声明EOS集合中，未空答/长度截断/任务标签污染。
- baseline改写事实‘午后教室很安静。窗边的小风车没有转动。’最后原答新增‘因为缺乏风力’，而用户明确禁加原因；还书场景又编‘我急着要用它复习’。两条最终答均不合格。
- system-only收紧‘只有用户事实算事实，先前建议不变真实，必要信息才追问、改写直接给’后，还书不再编复习用途；风车最后仍写‘因为没风’。这是打开的2场诊断，最终答内容候选由0/2到1/2，不能称教师多轮事实绑定已过关，也不是学生20M实测。
- 全文root审data/stepwise-dialogue-course-v1/qwen35-resident-crossmode-content-audit-v1/actual16-turn-content-review.jsonl SHA5fb5af476de7caf90796e38abeb05cc72a570a33609695128f27b0eb5ca246a9；summary有逐组raw/metaSHA。root写新system，未写模型原答；不是盲审或专家认证。
- 两组是同2个旧scene，新增唯一场景0，所有training_ready=false。没有把试到更好的诊断当成新语料或留出泛化；不再为此追加特例提示。

## 状态

复用已解决且有实际跨模式证据；教师事实约束部分未解决，失败原答隔离，后续正式课程仍须逐轮独立校对/明确编辑，不能自评分放行。该服务正式学生训练前必须STOP并确认进程退出及显存释放；当前仅为课程准备常驻，未启动学生模型迁移、训练、推理或部署。

## 13个跨批任务的实际复用累计
root重新读取13个已完成请求各自完整meta（含两批rolling run.meta），核对13个唯一request_id、同一model_instance_id=8d438529d44442548a2a6acf528da1f5-model1、model_load_count均为1。冻结索引out/balanced-course-training-20261203/teacher-service-v5-omp1-control/resident-reuse-through0013-observed-v2.json SHA69a0bcf0380f0c928e5363c837733ab26e31a0df114b2e90c8320fe74e7c5ca3，含每个实际meta SHA/参数引用/开始结束时间。相比每请求重启方式，13任务只加载一次，避免12次重复加载；未把这一计数当作模型能力分数，也未据此声称课程已完成。最近两批100篇各约144秒，代码/模型快照不变。正式学生开训前仍须在批边界停止服务并实际检查PID和显存释放；当前尚未开学生训练。
