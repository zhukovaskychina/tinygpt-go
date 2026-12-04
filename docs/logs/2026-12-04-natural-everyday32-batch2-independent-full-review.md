# 自然32段真实多轮全文独审

日期：2026-12-04（Asia/Shanghai）。

问题：新增32个日常世界、192轮真实rolling只通过链路与停止核验，尚未通过内容审。目标是核实用户事实、最新纠正、未知信息、角色、请求与整段保持，不能拿EOS或末轮正确代替中间内容。

根因与发现：18处实质失败分布于13段，另5处仅请求边界失败。包括帮助行为凭空肯定、姐姐帮助对象反、窗边双方位置错、已述操场感受换成暖阳/风、助手建议变用户喜好或动机、未问下午变未收到回复、请哥哥听变发故事给哥哥看。普通条件建议、文学想象、提前鼓励不机械判成事实错；27T8发言者未指明的人称歧义、观察细节和食物口感等另弱注，未用未知专业事项新增硬门。

处理：逐段完整阅读全部user与真实assistant，前16段80轮、17–24段48轮、25–32段64轮分阶段笔记。新脚本scripts/review_natural_everyday32b2_rolling.py仅归档手工判断并核验来源，不是模型推理或自动语义求解器。未修改、清洗、修复、重跑任何原回答，也未生成新训练target。新独审收据保完整实际prompt、逐轮raw及原始世界、逐字引句offset、SHA。

证据：输入all32.rolling-full-review.input.jsonl SHA9603fd43dabe9e80b469c64ff429a918ce07005b5c394c627f459496736c7c3b；实际raw SHA27c97db84b7449613596d346e7ac39331a5ef851b955a695e9b7c5b96f09f4d6；trajectory SHA87dcf77e34bb90cc77c22892ca7a450efd29eec78ff41a7ea06f9a0a38b6dd6e。输出data/stepwise-dialogue-course-v1/natural-everyday32-batch2-v1/independent-rolling-review-v1/。192轮真实历史逐链重建、canonical row SHA、source文件、EOS id/未cap及无六标签均核验；另独立readback全部引句offset/正文SHA/唯一轮/汇总重新计数，py_compile通过。代码/收据核验不等于学生能力通过。

结果：内容174/192；内容+请求边界169/192；post-first用户状态保持145/160（不是历史因果消融）；整段内容19/32、严格15/32；末轮内容28/32、严格23/32。4轮场景严格4/8，6轮7/16，8轮4/8。EOS192，newline-stop0，cap0。Teacher原输出中的内嵌换行不据此认证学生Go逐action newline编码；实际学生编码另门。

严格整段候选编号：1,3,4,5,12,15,17,19,21,23,24,25,26,30,32。其余17段保原始失败，不拿末轮改正掩盖。

身份与状态：AI非用户轨迹作者/非教师回复作者的全文审稿，已打开construction，非专家、非盲测、非学生模型能力分。知悉root先前少量草审示例，因此不称双盲独立。教师回答可接受不等现实知识全部认证；未做有/去/置换历史因果评测。training_ready=false、deployment=false；仍缺最终Go编码、场景split、全局去重与曝光合同以及正式学生实际验收。部分解决，内容缺陷完整留证，未开训/推理/GPU。
