# 有界离线教师升级质量对照（进行中）

日期：2026-12-03。

问题：Qwen2.5-7B教师生成正文仍有确定的人物位置、物品机制、数字/单位错误，T0并未解决。逐句人工返修限制合格作文和自然语料产量，需要比较新的固定离线教师配置；不是扩大学生参数或外接运行时模型。

处理：保持学生约20M同权重综合课程目标。新私有目录teacher-qwen3-quality-control-v1，仅离线下载官方Qwen/Qwen3-8B并按ModelScope下载前全文件SHA表核验；HF官方参考revision b968826d9c46dd6066d109eabc6255188de91218，不宣称跨供应商blob自动相同。16,397,443,036预期字节，验证未完成前不能load。新环境4.51.3 transformers /0.21.4 tokenizers/原系统torch2.12.1+cu130，不修改旧teacher-env或已冻结snapshot1。公开文档：https://huggingface.co/Qwen/Qwen3-8B/blob/main/README.md ，原生Qwen3需transformers>=4.51.0，并用enable_thinking=False关闭隐式思考。

代码：teacher_course_worker.py用模型配置固定原生模板policy（Qwen3 nonthinking），识别logits_to_keep或旧num_logits_to_keep只返回最后位置logits；逐轮worker复用同一规则。实际system/user/history不注入任务标签、金标或service元数据，完整原始输出仍保留，不静默剥思考或错误。service和各批meta记录teacher_generation_contract。原GPU snapshot1源码保持不变，只有新runtime将使用新冻结源码。原7B连续13个请求只load1次，全部完成后22:53:41正常STOP，22:53:43实测进程不再存在、GPU1MiB0%、无计算进程；证据out/balanced-course-training-20261203/teacher-service-v1/final-session-evidence/shutdown-evidence.json。不得同时加载两个教师。

证据：先添加跨真实worker调用的原生Qwen2/Qwen3假引擎回归，旧代码Qwen3不传新logits参数及元数据缺失测试失败，接入后9项队列/实际worker集成回归+3项rolling历史回归通过。回归验证模型同实例、逐请求种子重置、历史仍为真实生成、两种last-logits关键字、Qwen3模板False且Qwen2不加此参数、meta契约绑定。主机Go build/vet/test全通过（全套有cached项）；未更改学生数学内核。这些不是新8B实际推理或学生能力成绩。

当前状态：部分解决。新模型仍下载/逐文件验证，隔离环境已22:51:57完成并实际导入Qwen3类/核验forward签名；尚未加载新8B/尚无对照输出。后续仅在完整SHA验证和单教师显存门后，先同冻结20任务实跑并独立全文审，证明成品更可靠才扩大候选生成。若未改善不得宣称质量解决；保留原始输出与所有版本，不自动批准数据或开学生训练，deployment=false。

## 阶段二：实际单加载五批与质量未解决

完整权重13文件已23:10:27逐SHA核验，manifest SHA9a9e7ead0b21870481eeea2b90bae3c9ea801c9f65cdc94f0a999c0b43357013。独立环境/Python二进制已先于加载冻结，runtime-environment.json记录transformers4.51.3/torch2.12.1及二进制0c05a22b0b180580a76437114a95cf138f67c8f46245acad26017c803b42b8c1。新冻结code/requests与freeze.json在out/balanced-course-training-20261203/teacher-service-v2-qwen3-control；旧snapshot1未改。

23:35:06首行model_loading、23:35:18加载完成11.661782秒，PID555795、session95c22787412c4c8bbde8e5e4992027f9、instance后缀-model1。连续5请求：同20作文greedy、同47科学、旧200首10纯校对、同40真实rolling、47科学reason-first格式控制，23:39:41全部完成；model_load_count始终1，四次额外加载被避免（以此次单次加载耗时估算约46.65秒，不是测得五次重载对照）。原raw、各批meta/status、服务日志和session在completed-controls-2to5快照，后续正常STOP以冻结新兼容升级，不对每批重载。

新20全文由root读完及comprehensive_trainer独立逐题对实际prompt审查，初稿11接受/6轻修/3重写，独审回执out/.../qwen3-writing20-independent-review-v1/reviews.initial20.before-7b-contrast.jsonl SHA916c199f04bb4f7b2c99ff8aeae23b5342717a9c0239837a3ffd19cc0f23d967。与旧7B同组相同计数不能证明新教师更好；每题仍需配对。20有自然段是此次教师输入明确允许，单列学生编码转换门，不能静默截断或判正文格式错。

47科学source-gold同意36/47不等于真确率。按先前独立审定的34道可判题，新教师27对/7错；13问题含糊题不计正确率。新错含1558/8086/2555/2769/5697/5974/11707，原输出保留。2555理由蓝色却选A白色、5974理由2度却选A120是内容/选择不一致；不能据理由替换答案冒充教师成功。root全文读47题干选项与新理由后核对既有独立expected。reason-first去固定A示例只改单一system字段另冻结，问题/选项/模型/T0不变；47中31同意/2不同/2uncertain/12无效，12中多条selected_options为空而uncertain=false，因此不算修好。所有无效是教师收据不合格，不是学生0分。

旧纯校对10全部EOS却没有一条正确拒绝，0573断尾、1460树木防龙卷风等仍原样保留；legacy_review正独立审源和实际全文/diff。不得据此放大至200或1939。未改变学生任何金标或开训。下一项有界假设：原生thinking是否改善此种理由与选择不一致及不可忠实校对识别；仅离线单轮显式可选、默认False保持，原始thought与最终答案分别保留，不能把教师隐式思维带入rolling公开历史。若无改善仍隔离，停止该路线扩量。

正常STOP完成23:43:44+08:00；新鲜进程不存在、GPU1MiB0%、无计算进程、5请求complete/0fail/1load，完整meta及观测见out/balanced-course-training-20261203/teacher-service-v2-qwen3-control/shutdown-evidence/shutdown-evidence.json。新snapshot代码扩展与质量控制准备期间不保留占用显存的旧模型。
