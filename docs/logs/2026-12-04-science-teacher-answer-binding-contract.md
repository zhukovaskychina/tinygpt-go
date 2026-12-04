# 基础科学复答的选项绑定与文本合同对照

日期：2026-12-04。

问题：旧知识语料不能因教师同意源金标就算正确。新9B在固定47题（已打开校准，34独立可判+13题意歧义/缺上下文）复答中出现理由说蓝色却选A白色、理由2度电却选A120；要区分知识错误、选项绑定和格式缺证，不能继续统一exact总分。

根因：至少两题理由和选项ID直接矛盾；JSON/编号输出合同存在绑定/格式风险，但并非所有错误都属测量问题。围巾热源等真实内容错仍存在，不能笼统归因合同。

处理：同一9B常驻v5，源码/模型/输入question及options/seed20261204/batch12/T0/nativeFalse/rep1.05不变。第一条件沿旧JSON selected_options+reason+confidence+uncertain合同；第二条件只改system，要求逐字输出正确选项原文或无法确定，不输出字母/JSON/解释。离线仅用完整选项文本精确映射原ID，不补全、猜测或用解题规则替模型作答；不是运行时题型路由或求解器。源答案仍仅保metadata，不进入模型prompt。

证据：第一条件0003_science47_nonthinking于01:09:58–01:10:32，47条中46EOS/1length；对固定34独立可判题，28正确/4错误/2不可计分，13歧义全按既有规则排除。原raw SHA315709ab7c526bdfbe137674da0591e8b6792b21f7509e4c25b1525df09dde15。原始回执与比较位于data/science-review-pilot-v1/qwen35-nonthinking-v1/actual-comparison-v1。

第二条件0004_science47_choice_text于01:12:30–01:12:33，47EOS；34题32正确/1错误/1协议不可计分，13歧义继续排除。围巾仍选“人体，少量来自围巾”（独立参考为人体）；过山车题输出B而非要求的完整原文，该B语义可指正确选项，但本合同仍协议不可计分，不事后放宽口径抬分。全47中46严格协议有效、1无效。地球蓝色/2度电两题当前正确，但不把整个变化说成参数学习或知识能力提高。无接触力题也改变答案，具体内部机制未定位。

第二输入SHA2b1f46e8bc386040e1c0ae2f05117b868a5461bae5163410f319d6595e7c882d，raw SHA2e09a89d59500f478e5e463deecda6127154b862655b827b88b38daed5c2db72；独立参考reviews.actual47.jsonl SHAe01049d1c77f69dbaddd36932a6e60bf02694110beb91a0fc847c50fe6135f67。两个完整raw/jobs/worker meta及实际停止在out/balanced-course-training-20261203/teacher-service-v5-omp1-control/{science47-completed-evidence-v1,science47-text-completed-evidence-v1}，经xz下载；严格比较在data/science-review-pilot-v1/qwen35-choice-text-control-v1/actual-comparison-v1。

状态：离线基础知识复答合同问题部分改善，仍不合格为全库自动金标。源5382题未凭这个小校准自动批准/改写；没有追加全库教师复答，没有新学生训练或推理，没有覆盖旧冻结文件。后续知识入训仍需逐行判题、隔离缺图/歧义、独立内容复核；格式有效与事实正确分开。
