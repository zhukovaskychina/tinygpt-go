# 2026-12-03 写作275剩余分区100篇全文独立复核

日期：2026-12-03，Asia/Shanghai。状态：指定100篇原正文全文复核与54份编辑候选完成；编辑后独立复审通过数0。没有修改原输入、冻结275或其他代理分区，没有模型/GPU推理或学生训练。

## 输入、分区与问题

275原稿路径：`data/balanced-writing-v1/body-batch-v5/parsed/bodies.candidate.jsonl`，SHA `1ebf04a09690bf050b3b9bb5550fddb0fcd4e6248c1c8d14c470f7ba51ef7586`。原75篇独立记录的bodySHA与原文逐一匹配，剩余200 ID盘点在 `out/balanced-course-training-20261203/writing275-remaining-inventory-v1`。这个盘点只用于分配，不把Qwen自审274accept当质量证据。

主任务冻结分配 `remaining200-independent-review-inputs/comprehensive_trainer.input.actual100.jsonl`，SHA `73d5c35e3812ab3828bf6d7f59be9dfbebc8568994c0091a2308c81a139706ef`。实际100 ID与原75及legacy_review另100分区零交集。按实际全正文分五批读取，包含末批被工具输出截断的81–87重新完整读取；不是扫关键字或读取教师判决代替全文。

复核按 scope-v2 合同SHA `9fbeccce33262ae92f87df5ef3b236273182e68afa85d0b220d457e56ffb32fd`，看题名、实际正文的教育目的、人物/因果/物品所有权、事实、数值、完整与重复。原grade、genre均保留，不猜年级或按内容简报字面服从判过。比喻、拟人允许；未附对象结构图不能直接否定可能存在的日常物件。没有把小明用她当成性别错误，也没有把三角龙提一对大角误判成只有两只角。

## 结果与边界

`comprehensive_trainer.reviews.actual.jsonl`：43accept、41minor_edit、16reject。每条有原bodySHA、输入/原rowSHA、完整正文证据、独立实际genre与scope、11项完整bool rubric、具体问题和原因。reviewer明确是独立于Qwen的GPT-6 AI，不是人类/专家认证或盲审。所有record保持training_ready=false、student_go_stop_observed=false。

| 年级 | accept | minor_edit | reject |
|---|---:|---:|---:|
| 1 | 14 | 4 | 1 |
| 2 | 7 | 8 | 2 |
| 3 | 7 | 9 | 1 |
| 4 | 3 | 6 | 6 |
| 5 | 6 | 7 | 4 |
| 6 | 6 | 7 | 2 |

43个原accept中：低年级短写话19、完整实用文书4、完整叙事/描写习作16、独立描写片段4。全部100中7篇被明确记录为片段：41/43/48/54/73/75/87；这不是把短段称为对应年级长作文。scope改变不等于grade降级，原年级和文类不改。

拒绝的实质例子：

- 第9篇借给我的绘本却说晚些还给我，借还方向反转。
- 第28篇倡议回收继续用单面纸却要求撕掉整张纸，操作互相冲突。
- 第30篇纸扇产生微风后又说没有真正的风。
- 第50篇把档案袋磨损发软当成固定文件的设计。
- 第54篇多找顾客五角又把钱还给他，金额回收方向相反。
- 第63篇虚构城市示意图却用于真实回家/搬家导航。
- 第70篇遗漏小明通知单后只查别人，遗漏本人没补却说全员收到。
- 第72篇同一本书拿在手里又说不见，角色/职务也混杂。
- 第85篇用今日天空补过去缺测天气，后来又说保留空白，末尾还宣称补写不影响分析。
- 第86篇事例强替他人决定，却称尊重意愿不强加帮助。

部分minor是语言/时态或重复修剪，不把它们与确定事实错误混成一个“能力错误率”。例如听完话连续重复、应用文计划和已完成时态混用、标题感谢信而实际道歉、坐下后又写站着再站起。第77篇区分可追溯引用与事实真确；把观点冒称原创的诚信问题也不一概等同法定侵权。[WIPO版权说明](https://www.wipo.int/en/web/copyright/protection)明确区分思想与具体表达，本任务只删过宽断言，不提供法律裁判。

## 编辑候选与独立性

`comprehensive_trainer.edits.candidate.jsonl` 保存54个候选：41个原minor和13个原reject可局部修复者。每条保留完整source→edited body、每处精确before/after/count、原新bodySHA、真实SequenceMatcher变化比例、原标题变动、同一个parent_document_id/fact family。原文未原地修改，没有把原文与修文算成两件独立作品凑量。

编辑者与原审稿是同一GPT-6代理的不同角色；**编辑后的文本没有独立复审通过**，`independent_review_passed=false`、next_independent_full_text_review_required=true。修复的13个原reject不能直接加到已通过数。72/86/97三篇需要重构事件证据或角色，记录rewrite-deferred，不假装做了安全一词小修。

程序校验已重放全部54份精确替换，确认都能从原文得到候选且SHA一致；100份证据与原body逐字一致，所有rubric键完整bool，grade/原genre未变，与其他分区零重叠，原275 SHA保持不变。校验是数据完整性证据，不替代新版本语义复审。

输出统一在 `data/balanced-writing-v1/body-batch-v5/remaining200-independent-review-inputs/`：独立receipts、summary、authored notes、edits.candidate与rewrite-deferred。review SHA `64590cb2b51d685bdb01c2e7482bef6d4f066c7e63e9e3fba0014b22fa129a23`；编辑候选SHA `11dbd46b7494dfa396d2c32c196714261f79b911043cfed226eba60e81596711`。主任务可据此再分配修稿独立全文审，不能以教师自审或此处编辑身份合并成最终gates。
