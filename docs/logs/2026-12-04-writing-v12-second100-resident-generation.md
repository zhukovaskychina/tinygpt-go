# v12后100真实生成与前50题文校对

日期：2026-12-04（原始日志+08:00）。问题：继续综合写作补量并校验实际题文，不让常驻教师完成/EOS替代内容质量；本批仍在原6000/3000目标内，无学生训练。

输入`data/balanced-writing-v1/body-batch-v12/901-1000-frozen-v1/` jobs SHA `9984c43d6b5c69d9f970e140cb4ce8e0da46e5958542cb1ea267309c3e386cc2`，cards `a61e1cdcbb0bc87564b5c4c5e2a69a30fa1ba5d1b2d0fd04e9201e6542e1b194`，自然Q `fee1e9ec214105527005789637a9b7f7e7eaddc6edf31b7591c9e76ea7f6bd59`。root全100卡/job/Q身份/六标签/640池及whole-job合同实际核通过；抽读前5+2阅读梗概+2游戏完整prompt，没冒全部卡全文独审。grade10/14/16/20/20/20，六类35/19/17/13/11/5，15梗概感受/5文书/2玩法。T0、batch12、seed20261204、rep1.05、native nonthinking；cap500×28/1100×34/1500×38是上限非实际长度。

0019_writing_v12_second100于05:08:16开始、05:10:34+08完成，100 EOS、24993生成token、约138秒。首30秒日志核reused=True/ready elapsed0.0s，同一实例`8d438529d44442548a2a6acf528da1f5-model1`、load_count1。GPU日志`/root/autodl-tmp/elementary-balanced-20261203-v1/teacher-queue-v5-omp1-control/requests/0019_writing_v12_second100/worker.log`。

本地`out/balanced-course-training-20261203/teacher-service-v5-omp1-control/writing-v12-second100-completed-evidence-v1/`：raw SHA `e7ed456117b769f4f3764cc592c53373387b399b3a18507dda947d44a9e04482`，meta `3e185e65b2c2280ef20192e04b390589834a005046b1109bb3e4dc0598284d4d`，xz `8a562180ecd3397c3033481da57ac61ace3edb95da33655a84d076c11030d4d7`。按父/raw/job/card/Q绑定，配对all100 SHA `ea9628403eb8cc25b4fb3cad428f18623cf3fd5f0a90c808263f19c0454da069`，first50 `4450515f3efdc2148b9639971fcfb86ce09102b9d7214aea8d4b427dbf1618f0`，last50 `12500554733da2322705deec7f0f41de67e54c1dec30fabb9ec300e84c360a54`。所有实际问答6标签0，不覆盖旧冻件。

root实际完整读901–950的50问题/正文/卡，32接受/17局部/940隔离。原审`901-950-root-joint-independent-v1/reviews.actual50.joint.jsonl` SHA `e814b180569773626e2b137f5043cb4acc3d3b8dc6281af5a2435887402c2a1d`。17显式编辑`901-950-root-editor17-v1/pairs.actual17.candidate.jsonl` SHA `877bae88e33ad606ef9568521ca399e4e060787d3801327740e57ee9551cdfe4`，问题未改、全原/新/操作正反重放/完整diff保留，交非编辑者复核不自批。940松鼠/人类主人/影子所有者、请允和邀约角色多处混，需重构，隔离不大改剧情冒原教师任务成功。

主要局部：文书未给姓与日期/进度字段、中文低年级突入chatter、端菜盆与倒台面、门牙掉落空位、梗概愿望非未给位置因果、未到朋友的预测感受、池水称谓、并排纸字、系绳珠的运动解释、引号、夜晨/晚安、积木路线与纸圈的尺度、拨号后问候先后。放鸭入水等是清楚化，不能每一处都说成硬物理失败。诸如叔辈幽默、花听歌、普通时空省略、颜色/声响修辞仍按上下文，不增伦理或安全审批门。

复现`python out/balanced-course-training-20261203/review_edit_v12_901_950_root.py`，已实际完整运行50源/Q/body SHA、17正反编辑/输出无六标签核。仅任务数据/helpers/日志变动，无生产训练/推理代码改动，没有重复无关Go测试。后50交comprehensive，在当前任务与自然32审后执行；未宣称root已读后50。

状态：生成及前50原审完成，17编辑非作者审/后50原审未完成，最终候选数未知；本批不是100合格独立作品。training_ready=false/deployment=false，无20M迁移/基线/开训/部署，steps/epoch/init/fast-kernel不适用。后续v13按覆盖实际缺口倾斜G4/5/6=50/60/90，综合essay20%等每更新系数不变，旧1939只按用户format-only保留。

## 完整100局部题文审与98当前版本整合

后50完整实际原审完成22A/27minor/956隔离，原审SHA `3faea63f1fd510c4de3129d9e32fc55fa2fc7e9ef9058e9b397e95ef0490233f`。root完整读27当前全文/Q/card及全部原edit spans，22接受、5后续（976工具、996/999/1000仅梗概范围、998记忆/动作执行者/未给事件区分），root收据`e0400ecae0c3d060318312f15b8857b86b66eb58bfcd65236bb4d73236b4fad4`。不是把未改旧段重复另读第二遍，完整源与正反操作/全文diff机械相等；普通幻想、合理省略与比喻未新增事实门。

前17编辑comprehensive非作者审16A/946仅引号小修，SHA `7ca4cff5079acdec2d972f101b609c80600c9dd7847171bb8d49376fe1dae7b9`。946单处引号与上述后5均完成非新操作作者批准，6份收据SHA `37195b15bff9b4401342885efa4967f1cd5991c1179a623f3faacb4a47c88760`；后5基底继承root确切全文批准，不自批prior27。

实际整合98题文/98父：54原教师正文+44显式编辑，0问题变更，940/956隔离；G1–6=10/14/16/18/20/20，raw38564字符。成品`data/balanced-writing-v1/body-batch-v12/901-1000-content-and-query-reviewed98-v1/pairs.actual98.content-and-query-reviewed.jsonl` SHA **`16ba7ff4c095c4f43555434aaeb702cb98a4763143d54a4dd90f69c73ebf6db7`**，每题准确原/source/approval版本保存，六标签/640实体0。helper `merge_v12_second100_reviewed98.py`实际执行通过。新目录拒绝覆盖、原raw不改、0新父由编辑产生。

状态更新：本批局部审稿与整合完成；最终全局剧情相似/分组、编码/停止、比例曝光未完成，training_ready=false/deployment=false，仍不是学生能力或98全局剧情独立认证。固定行数quota与全库存1–2遍冲突已另立可复现审计，原训练器尚未改动。
