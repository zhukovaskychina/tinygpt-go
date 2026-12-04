# 单轮教师原生thinking有界质量控制接口

日期：2026-12-03。

问题：Qwen3非thinking科学对照仍有选项/理由矛盾，用户授权准备有界native-thinking控制；不能以更大教师或thinking开关承诺质量提升，也不能把thought当公开多轮历史。需保原始生成/停止/模板证据而不改活跃frozen-v2。

处理：只改本地scripts/teacher_course_worker.py、teacher_queue_service.py及stepwise最小拒绝守卫，新增test_teacher_native_thinking.py。teacher_generation_contract(model,enable_thinking=False)严格bool，True仅model.config.model_type==qwen3接受，模板原生apply_chat_template(enable_thinking=...)，没有提示文字注入/题型路由。single CLI可--enable-thinking，队列parameters.enable_thinking可严格JSON true/false、缺省False；非bool和非Qwen3True拒绝。stepwise可显式False但拒True/非bool，即使绕过队列直接main也拒，不让thought进入public history。请求status、worker meta和service context记录requested_enable_thinking；实际模板参数、原始decode策略与prefix约定写teacher_generation_contract。模型/RNG/批次/请求隔离、源码漂移快照保护和单次加载规则不变。

True raw约定：raw_text=tokenizer.decode(generated_token_ids,skip_special_tokens=False)，generated_token_ids保生成续段直到首次真实EOS（包括EOS），其后批padding不算真实续段。保generation_prompt_text（实际native模板完整渲染，含现有generation prefix）、generation_prompt_token_ids和attention mask、observed_stop_token_id、生成含停止token数。completion_tokens仍按历史计数为EOS前数量，另字段解释与IDs差异。若native模板自身含开thought前缀，它仍属于prompt，绝不人为拼回raw。没有EOS就保持length，未闭合thought原样留，不加闭合/最终答案。False原raw字段和skip_special_tokens=True、EOS前截取约定不变。resume禁止False/True换策略混写同一raw路径，连meta原哈希也保不被改写。

证据：先跑新增tests出现预期RED（旧contract无第二参数、队列拒新参数），再最小实现。out/balanced-course-training-20261203/teacher-native-thinking-implementation-v1/report.json及3套原始log记录15 tests全通过、源码SHA。真实worker+真实service只替换fakeengine：同一resident两single批False→True模板参数不同、原system/user完全一致、seed101/202重置、loader1次/model_instance相同；False raw仍仅答且无额外token字段，True保<think>/</think>/<|im_end|>与IDs/真实prompt；严格bool/非Qwen3/stepwiseTrue拒绝；未闭thought无EOS保length、无伪终止；resume切策略拒绝且原raw/meta不动。现有queue9tests保单次加载/两模式隔离、停止、异常、漂移；stepwise3tests保实际滚动历史/标签污染拒绝/不伪造停止。py_compile通过。本机未导入真实Torch/transformers、未加载真实模型、未推理GPU，全部身份NOT_A_MODEL_EVAL。

状态：接口和CPU假引擎实质回归完成，等待root按正常停止旧v2、冻结新snapshot/v3并运行有限科学47控制。旧GPU frozen服务/进程完全未动，未开学生训练、未部署模型。后续thought/最终答案分离必须是新离线派生审稿字段，原raw和特殊tag不能静默改写；本次不宣称thinking能修复错误。


## root实际GPU控制已启动（未出内容结论）

旧v2五批complete后正常STOP23:43:44，确认进程退出/GPU1MiB/无compute才冻结v3新源码与runtime-environment。新快照out/balanced-course-training-20261203/teacher-service-v3-native-control/{code,requests,inputs,freeze.json}，对应远端同名目录/teacher-queue-v3-native-control；PID558017，23:49:58首行model_loading，23:50:16 load1次18.268527秒。root又独立运行本地3 native-thinking实际worker假引擎回归通过（测试不是GPU结果）。

paired47任务两边使用完全同一冻结jobs：原题/选项/原system不变，T0.6、worker固定top_p0.9、generation_config的top_k、cap3072、batch12/seed20261203/repetition1.05一致，仅队列enable_thinking false/true不同。不能把这组与历史T0/cap512的差异归因到唯一开关。原始True保prompt/token IDs、actual续段含EOS，后续显式派生final字段必须保原raw父SHA，不偷偷删除错误或修答案。非thinking23:50:30完成47，thinking正在按批打印12/24/36进度，当前不是成绩。

同resident第三批12已知作文审稿校准：原75独立审稿中全部6reject+seed抽6accept，父input/正文/题卡和对照receipt SHA在data/balanced-writing-v1/body-batch-v5/qwen3-review-calibration12-v1。每份旧教师审稿system/prompt完全复用，原expected好坏不进提示；T0.6/cap3072/batch6/nativeTrue，原生成者7B与审稿8B明确元数据，仅已打开校准，不叫盲测或直接通行大规模。需要同时看漏检及误杀，未验证前不得据自动accept批准语料。


## 跨日阶段：真实控制的结论与正常结束

paired47原始结果完整下载及显式final提取代码在out/balanced-course-training-20261203/teacher-service-v3-native-control/extract_science_pair.py。它拒绝未实见EOS、ID/计数不符、非唯一thought边界，生成带原文件/逐receiptSHA的派生final；绝不修改原raw。两边相同jobs/采样参数仅native开关不同，已独立审定34题：False 26对7错1uncertain，True33对1错；其余13问题原题歧义单列不进入分母。root阅读全文47最终理由与原题/选项，仍错8086蚕卵形状（教师选椭圆而本小学观察课材料为扁圆），还存在理由泛化，不能把teacher reason或thought自动喂学生。result summary.json记录所有逐题；仅已打开小校准，不代表全部知识准确率。

作文原12套11rubric审稿仍失败：6已知严重缺陷中4accept/2minor，0明确reject；还捏造末尾缺句号等。实际源码没有改变题目、父正文原SHA，错误属于教师理解/证据可靠性，不能靠JSON合法认定正确。另去掉desired source_card/生成metadata、只给实际title/body并先列逐步事实的12控制，同一原bad6中4content_ok/1needs_edit/1reject，good6均content_ok。reject条把到家后放自己书架误当回图书馆，未精准指出真正的图书馆放回→包中再出现；拼图有冲突引句却说明次序颠倒且major与needs_edit不一致。更明显的是裁判原文“我站在原处”被教师事实列表擅自概括为“主角调整站位”，直接补掉错误，仍不能做自动放行器。完整原文与known6判断再次root复核，未把文学拟人误当实质错误；body-only12-independent-calibration-summary.json保逐条与literalquote检查。

同resident又完成旧10 thinking校对和v8分层24新作文，均保原始thought/token/prompt/EOS及显式final，不据此自动扩剩176或旧1939。旧10 root全final读：1057终于拒绝，但0573断尾、1460树木防龙卷风、0778不适来源G01的密集战斗仍保留；0252因题名与正文人物不符拒绝有过度拒收成分，不能把拒绝率当质量。v824已交essay_scale独立全文审。

6个实际请求同一次load，全部complete/0fail，root于2026-12-04T00:06:49+08:00正常STOP，实测PID不存在、GPU1MiB0%、无计算进程。证据v3/shutdown-evidence/shutdown-evidence.json。新一轮离线审稿工具准备才可进行，旧服务v1/v2/v3均保只读；不是每批重载，下一学生训练前仍必须明确查无教师占用。

新的必要假设是较强的中文文本审稿器可否在同小控制中可靠识别实际借还/位置/时序错误。官方Qwen3.5-9B原生文本类/配置已只读查明（https://huggingface.co/Qwen/Qwen3.5-9B/raw/main/config.json 、 https://huggingface.co/docs/transformers/model_doc/qwen3_5），legacy_review接手新隔离目录CPU下载/环境/兼容准备，尚未加载CUDA、尚无实际新质量结果。只改变离线准备工具，学生保持约20M，不能用model card承诺校对合格。
