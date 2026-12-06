# 16个日常多轮世界：真实rolling语料准备

日期：2026-12-04（原始任务时间，Asia/Shanghai）。

问题：综合课程必须有实际普通对话，不能把数学追问或合法messages格式当成多轮能力。已知旧候选会混淆用户事实与固定persona，需要补充用户昵称/宠物更名、信息来源、偏好纠正、日常沟通与未完成计划等自然场景。

根因：普通对话覆盖仍不足；此次新造语料不是旧模型已学会的证据，亦不把教师成功作为学生能力。

处理：在已批准综合课程内root手工写16个新虚构世界，8个4轮与8个6轮共80个用户轮。无金标assistant，无外部模型运行时路由，无数学求解专项。每轮用户自然语言；语义约束放非输入元数据，worker只传system、已发生用户轮和教师此前真实回答。不得注入期望回答、替教师纠错后继续、静默剥离其失败输出。最终按实际题文与跨轮状态独立审，未通过则隔离/显式编辑，不为通过不断重试同一诊断题。

- 输入 `data/stepwise-dialogue-course-v1/natural-everyday16-v1/user-trajectories.jsonl` SHA256 `5734e9d583374de63c0bbaadeec810acecea43c288cc5f1d793062e23947ee29`。
- 源生成脚本 `out/balanced-course-training-20261203/author_natural_dialogue16_v1.py`；作者root AI，不作为自己后续编辑文本的独立批准者。所有场景construction-opened，非封存盲测。
- 六标签全量0；使用 `out/course-expansion-20261203/composition-inputs.json` 的640个forbidden_entities全量检查system及全部user轮，命中0。最终教师输出还须复查。
- 复用冻结v5教师和运行时，不修改生产代码。提交器 `submit_resident_stepwise_v5.py` 从现单轮提交器派生，只改输入/输出载体与mode/受支持参数；先compile，再由队列严格校验请求。batch=8、seed=20261204、enable_thinking=false。
- 唯一请求 `0015_natural_everyday16_rolling`，排在0014作文批后串行执行，04:01:34+08:00开始；启动30秒内实际日志确认teacher_stepwise_model_ready reused=True elapsed=0.0s，首8/80轮tokens305、4.0秒。
- 进度日志 `/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-queue-v5-omp1-control/requests/0015_natural_everyday16_rolling/worker.log`；输出 `/root/autodl-tmp/elementary-balanced-20261203-v1/resident-v5-omp1-control/0015_natural_everyday16_rolling/`。结束时间、逐轮raw、prompt链核验与内容收据待收集，当前不冒称完成。

状态：输入冻结与常驻串行启动已完成，输出/内容验收待完成。training_ready=false、deployment=false、未训练学生。后续分别报告内容正确、用户状态保持、逐轮/整段全对、严格停止及历史依赖，不用字符串相似度代替。正式学生开训前仍须停止常驻教师并实际确认PID/显存释放。

## 实际生成完成与历史链核验
0015于04:02:13+08完成，80/80轮、80 EOS、3208生成token，全程约39秒，同一model1/load_count1。收集器collect_resident_stepwise_result.py保留整段原样历史，逐轮重建system+截至当轮user+此前实际teacher raw，逐字比较input_messages与规范input_sha，80轮全部相等；未注入后续user、元数据约束、金标assistant或清洗回答。raw SHA177b88cc88d6326af572dd8b61d353f67a68948146216c0b6d300df392d53c4d；meta3b5aff71a8240e8f9c819059f8aebab07c3da2f89eb2f6799498869894e6808b；xz归档e02bacb5622cbf030ed1a08c7c430ce236ad8b787a81302f10b95e0d3b7c2cb2。实际完整16对话审查输入data/stepwise-dialogue-course-v1/natural-everyday16-v1/actual-rolling-full-review-input-v1/all16.rolling-full-review.input.jsonl SHAe91491e6f538d77dfe66b8420f0020ab8185b25c8beb0064dd54c507310a5466；first8 51c5e7856de6a71a92b389fc57b1be42b4e5dd6774243cedfeee96f0876fbff9，last8 5bf8970e167a4b5e74aeff28f21c56e26d52a2e4aa721e13b620fc10035231b0。内容尚未审核，结构/80EOS/历史链正确不能冒称80轮内容全对或学生多轮通过。

## 非作者实际逐轮语义审查到位
comprehensive独立全文读16世界80轮、重建全部实际历史链；场景收据SHAaaed690be6a9c0b7a60be91ea427670647d18fd78ee07ceec8b48102084fa7dd、逐轮SHAe977c3fef27acdb00554f942647d871a14240985001d207d889b1000369e3941、summary.actual16.json SHA6135764a6155121b9b6f28c0606c0e25c23f7a7577bb14635a93c24424a8d7ec。有限AI判分：实质69/80、计一句/两句要求67/80；整段实质8/16、严格内容6/16（01/02/04/05/08/16）；末轮实质12/16、严格10/16；后续状态55/64分母为首轮之后，并非去历史因果证明。80 EOS另报，不因说多一句叫EOS失败。发现无据天气、补风/材质、重复旧分工、休息中说已休好、未摸说已检查等；原raw保留不改，不重跑直到通过。

root实际再读06/09/13完整真实对话核问题，13T2把投进改投到篮筐里确是同目标，09T6未获用户选择却写作陪聊计划也有据；另把13T5转向和助手看未给视频、06T2提前肯定计划当完成的语用边界发独审者复核，未擅改其已冻分数。仅6原始全段通过可作为后续候选来源，其余不得把末轮正确替代整段正确。若后续编辑，须另新版本+完整diff/正确历史范围，不能冒称原rolling已成功；仍未做学生评测或准许开训。

## 原始通过6与显式编辑失败10分开
非编辑者判原始strict全段通过的01/02/04/05/08/16由root按完整源/独审行/规范行SHA精确选择到original6-content-reviewed-candidate-v1/dialogues.actual6.content-reviewed.candidate.jsonl SHAee5abd03d432fc8fb98fae74ea289110c1efa214d3eb98948dccf50cde4f8209；共6世界26个assistant轮。原始未选10索引SHA35b7e56e92b87633848677b1d1fa3971ff9efb4fc08640234a12a1ba019e83c0。全部消息六标签/640名0，段落仍保raw，Go编码/换行停止未验，非正式train。

root实际阅读全文10个失败对话后，显式编修26个assistant回复，用户各轮一字未改，原始raw不改、不重跑教师。root-editorial-failed10-v1/dialogues.actual10.edited-candidate.jsonl SHA352969c99f0368509c873ff26bf0a64f89b2c30d3f11fdaac701163d45b21052，原/新完整消息、逐turn before/after/SHA和完整diff保留。主要恢复未知天气/原观察内容、最新分工、尚在休息/未检查、请老师而非助手看视频、只一句或最终两句等请求。另附清楚措辞调整不扩增原错误计数。12T5明确撤销前稿已下雨，遵最新创作指令恢复尚未雨，合法编故事状态修改不伪装现实时间倒流。15保老师说与自己猜的来源区分，不凭未给品种许诺通用养护。

这10的最终历史是root编辑的正确目标候选，不是教师实际输入过的历史，字段明确original_teacher_input_chain_applies_only_to_original/final_edited_history_not_regenerated_by_teacher。新稿不自批，交comprehensive非作者完整独审，未作为原rolling成功。原始16有效判分最新另见independent-rolling-review-erratum-v2：13T5角色计划漂移补入后实质68/80、strict66/80、后续状态54/64；整段8/16及strict6/16/末轮12/16及10/16不变、80EOS不变。v1冻结原收据不改，新稿保引用v1原审身份，v2语用勘误另关联；不把26改稿条数当原错误数。整体未学生评测、无去历史因果通过、training_ready=false。
