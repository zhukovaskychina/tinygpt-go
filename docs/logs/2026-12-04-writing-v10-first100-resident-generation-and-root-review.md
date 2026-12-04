# v10首100常驻生成与后50正文审查

- 日期：2026-12-04。
- 问题：继续补作文须跨批复用教师，读后感与实用文书使用适合的生成合同，不能按完成输出计合格。
- 输入冻结：data/balanced-writing-v1/body-batch-v10/401-500-frozen-v2/jobs.body.jsonl SHA94f8cf1e7c9af165c1b5202f7dfb93ed2ff63f365e4d64d36f7086241b0708e4；cards SHAcfbb26db170ea91ae1cf0c91df7a21c59e61392c34d564c504f370bfc3d8ee30。root核全部输出文件SHA/100 card canonical SHA/brief相等/T0/六标记零，实际读17整job样本及全部20反思与文书brief，非100卡独审。
- 参数：现有Qwen3.5-9B常驻v5，batch12/seed20261204/T0/repetition_penalty1.05/native thinking false。grade10/13/17/20/20/20；含15阅读反思、5direct文书；cap总109000是上限，不是实际token。
- 提交问题：首次新out提交助手的嵌套Python字符串把\n解释成换行，远程脚本解析失败，发生在入队前。已上传独占目录及压缩包保留；改raw字符串后新恢复助手只重验同一上传的SHA并唯一原子入队，未覆盖冻结输入、未重复生成、未重载模型。通用助手out/balanced-course-training-20261203/submit_resident_teacher_v5.py，单次恢复resume_submit_0012_after_literal_fix.py。修复后实际新请求证明提交可用，未宣称旧失败是模型故障。
- 实际进度：0012_writing_v10_first100于02:53:22开始，30秒内首日志 teacher_acquiring_model jobs=100 reused=True / teacher_model_ready reused=True elapsed=0.0s。02:55:46结束，100/100 observed EOS，25292生成token，model_instance8d438529d44442548a2a6acf528da1f5-model1/load_count1，与旧请求同进程。没有启动第二教师或学生训练。
- 日志：远程teacher-service-v5-omp1-control/service.stdout.log和teacher-queue-v5-omp1-control/requests/0012_writing_v10_first100/worker.log，base均/root/autodl-tmp/elementary-balanced-20261203-v1。独立raw/meta与请求完整归档至本地teacher-service-v5-omp1-control/writing-v10-first100-completed-evidence-v1。
- 证据：raw SHA1c10e8c21fe3dbc9de8c3902aa1cfbce9b9ac38734310f3ff4443d78e54ec321，meta SHA57183b8b469757bbbec093049b2e2525cc8897d891a6a3ab6f864d6eef97e1f4；all100审稿输入SHAfe8a82a20116d5f1ac31da227ce91f077964fe841c37d3915cbedf7ed044fd77。
- root原后50逐篇全文：30正文候选可用/17局部修订/3原稿隔离，receipt451-500-root-independent-v1/reviews.actual50.jsonl SHA f57e8e4d5b423d5253c2f9c66709c7c8311d63ac00a9ea36f2785d32d4af6b8e。17改稿451-500-root-editor-v1/edits.actual17.candidate.jsonl SHAc637c1a3b62f7b020893414030b56e178d7c0d6ada8a6403a4680078860a23c7，原/新/分步SHA/完整diff保留，交essay非改稿作者独审。
- 隔离：468补胎流程跨段倒置；484特定真实文物纹饰/牌文未核且明日必有确答承诺；489计分区域和发话人反复错位。未查证不叫已证伪；3x3可有扣篮1分，不能单句按5v5否定，本文另有三分/近筐及发话人问题。
- 篮球复核来源：[FIBA2024规则16.2.1](https://assets.fiba.basketball/image/upload/documents-corporate-fiba-official-rules-2024-v10a.pdf#page=21)，罚球1、两分区2、三分区3；[FIBA 3x3介绍](https://www.fiba.basketball/en/news/fcom-3x3-v2-inside-fiba-3x3-rules-of-the-game)，弧内1弧外2。只用于核计分口径，不声称故事已明确使用哪种正式赛制，也不把2024版说成2026最新版。
- 文学边界：幻想魔法、仿佛进入故事、联觉、普通拿取/移动省略与实际科学/状态错误分开；不因目标年级给角色捏造年龄；若仅源卡逐细节不同另报，不全当正文事实错。读后感可用框架不等于真实阅读能力通过，后续还要带材料的独立阅读验收。
- 状态：部分解决，100已生成而非100合格独立作文；17待独审、前50由comp负责。全体training_ready=false/deployment=false，当前0学生训练或部署。正式学生开训前仍需完成作文/旧审、综合冻结门，并停止教师确认显存释放。

## 前50改稿及97联合配对审转接

comp原前50为37A/13局部，13改稿SHA267dd822aa40a8b4d0c49783c860719b22d29a19fb62f4e06745fb6ad2019691已root全文原/新/卡独审并完整重放，13A收据5375015f3c0dc725595bd7d3789b171dae47862bb026742b44a3f17d3e7520b9。405原卡“十一点原地”自然指代有歧义，最终题设明十一点回原集合社区门口，现正文据此匹配，不宣称原卡无歧义。

现新natural-query97-candidate-v1/pairs.actual97.candidate.jsonl SHA691c8317f0e304e4489fd8062755fce2dc414dc8b350c6fdd3fe4dfc113d19ba：80已有正文独审+17root编辑待非作者审；root作者问题，comp接97题文匹配与17原/新/卡内容联合审，取消essay对同17的排队以免重复。comp对自己旧13编辑只引用root精确独审，不自批正文。阅读感想给原创梗概并允许一致展开细节，不假托真实书原句；普通题短自然，文书给字段。全部readyfalse。

后续501–600起，essay冻结卡时同步另写final自然问题草稿，收raw即按父ID合并审稿输入；非作者一次阅读同时核正文与题文匹配，改稿跨审也带实际问题。减少顺序重复阅读全文，非删除检查门，不能倒签当前没读过的query。冻结旧卡/jobs保持不动。
