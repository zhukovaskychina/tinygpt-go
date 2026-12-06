# 纯正文教师合同与单变量小批诊断

日期：2026-12-03。

问题：作文300候选有25个JSON/格式问题；新20先导改成纯正文时，生成器误复用“唯一JSON对象”system，和user指令冲突。root提交前未检查完整system+user，不能用该批证明纯正文格式效果。

根因：只校验了新parser和user提示，没有检查完整任务对象。不是每篇/每轮重载模型；本轮全部使用同一常驻teacher实例。

处理：冻结保留plain-body-pilot20原任务及#0008实际输出，仅作冲突诊断；新v2只改system为纯正文，其余20题所有字段逐值相同，常驻#0009。新v3只改temperature .7→0，其余字段同v2，常驻#0010。worker代码/模型/seed20261203/batch20/repetition_penalty1.05固定，不覆盖活跃snapshot或旧数据。生成器新增whole-job system+user红绿回归，不能仅看parser测试。

证据：v1任务SHA6c4947e2e5ac50a350e45e3566df80132c5ec9fd4974a898dbb9ab07cb0c8f31；v2任务SHA8187791eb340ccfa7242b734a6dc10b2d82a378d7b5b13deeca9aae24a50d19a；v3任务SHA8b86909b7fccfd4a87d80d23080c7ed91ce8126d1d6983f2e196d3b6b57a9677。原始输出及meta/worker/status分别在out/balanced-course-training-20261203/resident-v1-completed8、9、10；对应服务请求0008_writing_plain20、0009_writing_plain20_fixedsystem、0010_writing_plain20_greedy。完成时间分别22:12:09、22:13:49、22:16:27（+08:00），每批20EOS。

结果：旧冲突批与v2均20可读纯文本，不能由此声称改system提高格式率；真实问题已在输入合同消除。root全文阅读v2实际20：7内容保留/12需修/1拒绝；v3实际20：11保留/6需修/3拒绝。raw及SHA绑定的逐篇证据分别out/balanced-course-training-20261203/writing-plain20-v2-independent-review-v1、writing-plain20-v3-independent-review-v1。评价为未盲探索性筛稿，不宣称温度带来可靠因果改进；贪心仍写出青椒为绿叶菜、抽底板撑盒子等明确错。两版本共20父作品，可保留候选并集仅12个父ID，不将7+11算18篇，不将再生成/再修订计新作品。

状态：输入合同冲突已解决，22项写作回归由任务执行者报告，root另对提交的20任务字段和实际输入SHA逐项核验。真实成品质量部分解决；有界下一批以候选生成→全量独立全文筛选/有据修订推进，不自动放行。它们是离线教师数据诊断，不是学生推理能力结果，20M训练仍未启动，deployment=false。
