# 新32个日常4–8轮场景：真实rolling而非金标历史

日期：2026-12-04（+08:00）。问题：综合课程仍缺普通日常对话，不能以数学追问数量当自然聊天覆盖。沿既有课程授权新增用户情境，用户记忆、故事创作与感受/表达都在自然多轮中，但不自动当各子能力已齐。

root明确创作32个虚构用户轨迹：8个4轮、16个6轮、8个8轮，共192用户轮。涵盖轻声招呼、无聊陪聊、天气喜好、云的想象、分享小成就、预备道歉、听雨感受、半成品/等待回复、他人口述来源、未知观察、未送礼物、发言顺序、独处/陪伴选择、故事设定修订、最新分工、约见未定、阅读进度、物品移动及偏好角色区别。输入只system+users；语义注意点在metadata，不送教师、无gold assistant/未来user注入每轮历史。

`data/stepwise-dialogue-course-v1/natural-everyday32-batch2-v1/user-trajectories.jsonl` SHA `87dcf77e34bb90cc77c22892ca7a450efd29eec78ff41a7ea06f9a0a38b6dd6e`。实际六任务标记/640实体命中0。root为用户轨迹作者，后续编辑不得自行认证为独立审核通过。

请求0018_natural_everyday32_rolling，05:05:23开始、05:06:40+08结束，192/192 EOS、7486生成token。batch8、seed20261204、T0、非thinking、每回复上限160。同一教师实例`8d438529d44442548a2a6acf528da1f5-model1`、load_count1，首30秒内日志reused=True/ready0.0s及8/192进度。GPU日志`/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-queue-v5-omp1-control/requests/0018_natural_everyday32_rolling/worker.log`。

本地归档`out/balanced-course-training-20261203/teacher-service-v5-omp1-control/natural-everyday32-batch2-rolling-completed-evidence-v1/`：raw SHA `27c97db84b7449613596d346e7ac39331a5ef851b955a695e9b7c5b96f09f4d6`，meta `164883100d7fb9e62baf4733600c5ad1a0357eabbde9c115d620e2eadb80a9dd`，xz `fa5d43c593cb05fab792f65d5c4c7dfd54ecad380e7566f8586557da4f53bf13`。192实际prompt链全部按system+本轮user+此前真实raw逐条重建，消息整行及规范SHA相等，未静默清洗或金标替换。EOS与长度/质量分别记录。

完整待审`actual-rolling-full-review-input-v1/all32.rolling-full-review.input.jsonl` SHA `9603fd43dabe9e80b469c64ff429a918ce07005b5c394c627f459496736c7c3b`；前16 `7d864063c55d9bdf9af3d6cd4aa97373d2ae493e0dc3d47c74bd48692ab27ab7`；后16 `5e7e5db7c3bf93e5018dc015dd968d4a3677a8f261d34e17b657e9bf6ec0db19`。正文尚未人工逐轮审，不报内容全对，不拿192 EOS冒严格任务通过。

任务helper`prepare_natural_everyday32_batch2.py`、既有submit_resident_stepwise_v5.py、`collect_resident_stepwise_variable_size.py`实际运行；新collector只把旧16的输出文件切分名改为按实际数量，所有历史链验证原样继承，旧collector/冻结产物不改。不涉及生产训练/推理代码修改，没有重载模型。

状态：准备/真实rolling/机械来源核对完成，独立内容审和最终候选选择未完成。保construction-opened身份，非盲测；不是20M学生评测/训练，不自动扩大课程范围。新32来源独立性/最终分区/编码停止/曝光还待统一课程。全部training_ready=false/deployment=false；学生steps/batch/epoch/init不适用。教师将继续服务其他既定作文批；学生训练前必须明确停服务并核GPU释放。

root后来实际读完前8段共32轮公开user/assistant，预览笔记另存`root-preview-first8-v1/notes.json`。root是user轨迹作者，未把这个预览当独立整对批准或冻结分数；注意06无据声称帮朋友/配合、07施受角色及未给原因、02/08显式一句边界等。05听到分享和08隔屏陪听雨可能只是自然比喻，交独审按上下文判断，不能见关键词就硬判。已派comprehensive在当前作文交叉审后完整逐192轮非作者复核，不重复读未变旧稿。原raw未改、尚无编辑目标。
