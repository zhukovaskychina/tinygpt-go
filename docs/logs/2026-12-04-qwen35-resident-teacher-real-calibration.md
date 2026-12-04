# Qwen3.5常驻教师真实加载、连续任务和审稿校准

日期：2026-12-04。

问题：用户要求教师不要跨批重复加载，且旧7B/8B审稿会漏检正文矛盾；需要验证常驻复用和实际内容质量，两者分开。

根因：跨进程加载浪费可以用串行resident队列消除；审稿失败是内容识别/有效完成问题，成功加载与JSON外形均不能证明审稿可靠。

处理：使用已冻结Qwen3.5-9B完整16文件、独立Transformers5.3.0环境和runtime-snapshot-v2启动一个服务。model manifest SHA45dcede59e01983eaaf809cf8a89ca6334c56920e03e8e31725af54ff2335113；运行四源码SHA与snapshot精确相符。首次远端bootstrap误用无PATH的python，命令exit127且未创建目录/加载GPU，改为绝对/root/miniconda3/bin/python3.12后启动。PID565602，00:44:02首行model_loading已在30秒内检查，00:44:17加载完成，14.404606738秒。实际Qwen3_5ForCausalLM loading_info missing/mismatched/unexpected/error全部空，不接受随机缺失文本权重；实际generate及观测解析共用EOS[248044,248046]。

队列teacher-queue-v4-qwen35-calibration，模型实例59415ea8e56741be93bd2cb769037e81-model1。原body-only12小样不送金标。先6篇native thinking/batch3/4096cap/T.6，00:44:38至00:50:43：6篇全length，无完整final和EOS，不可批准或静默截成JSON。思考文字部分提到真实伞归属问题，但那不是已完成合格审稿。原待跑第2个同模式6篇在claim前移到held-before-claim，完整envelope及原因保留，未计已完成任务；避免再消耗一整批相同失败配置。

随后同一个model实例复用原12篇nativeFalse/batch6（其余正文审稿prompt保持，metadata明确新教师），00:50:43至00:51:23全部EOS。原始输出独立逐篇读：2份JSON无效，另1份问题引文非原文连续子串（含省略拼接）；有效receipt9/12。已知严重问题6篇中，4篇被content_ok放过，另2篇receipt无效。借伞角色、把纸放书上却说托住书、裁判原地不改、归书后带走等问题仍漏；另一原可用幻想稿被指主观珍贵与一次规则相斥，不能机械采信。审稿器未获准自动放行，不因模型较新而声称改进。

证据：本地out/balanced-course-training-20261203/teacher-service-v4-qwen35-calibration/control-completed-evidence-v1保留两个完整任务raw/meta、请求、jobs、独立worker日志、held原请求、源SHA、实际prompt/ID/attention mask/观察停止、服务在两控制任务后的meta快照。rawFalse SHA82b688061bb04ba7abb8ff3c36e74edc793e59ab99096bfc845419e38d6667b7。独立校准summary/reviews在同目录上级independent-calibration-v1。证据经xz传输，首次归档为运行中快照，不冒称最终shutdown证据。

真实连续2个完成任务只加载1次，避免1次加载，按实际本服务启动耗时节省约14.405秒；每批teacher_model_ready reused=True elapsed=0.0，种子每请求重置、历史不跨任务。首任务6篇耗365秒是长思考生成，不是重新载入，不能把这部分叫加载节省。

后续为补作文，复用该模型生成冻结v8还未生成的176父（已排除native24），T0/nativeFalse/batch12，任务0004_writing_v8_remaining176。仅草稿，不采用其自评分；全量正文仍需独立全文审查与局部校正，生成数不等于合格数。输入SHA4ba0e699bb83003b42db0423d43af2dd48af8e055888c00473d0488261dfc140，来源data/balanced-writing-v1/body-batch-v8/qwen35-remaining176-v1。实际进度日志位于GPU队列requests/0004_writing_v8_remaining176/worker.log；完成结果稍后按同一调查阶段追加，不把在跑说成已完成。

状态：常驻连续复用已证实，审稿自动批准仍不合格。服务仍为离线草稿任务常驻，正式学生训练前必须STOP并确认进程退出与显存释放；尚未开始20M学生迁移、训练、baseline推理或部署。纯代码测试和真实内容结论分开。


## 阶段：v4停止与线程对照

176草稿任务在24/176完整batch边界于01:01:40停止，24EOS原文全部保留，原v4进程565602退出；final-stopped-evidence-v1是真实最终证据，不再把前2控制任务运行快照当结束状态。暂停是已测首批286秒吞吐异常，随后同12/同模型/同参数仅OMP1真实A/B原文全部相同，21.276秒（13.456倍）；细节见2026-12-04-qwen35-host-thread-throughput-control.md。新resident-v5接剩余152，原24排除，不重复计作品。课程远未正式冻结，审稿能力未因提速获得批准。
