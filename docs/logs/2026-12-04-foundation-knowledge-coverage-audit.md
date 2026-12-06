# 基础知识覆盖不能由字表或候选文件规模代替

日期：2026-12-04。

问题：综合课程要求基础知识。需要核实际内容与可选入状态，不能把字表3934或科学候选5445的存在等同知识已补齐。

实际读取`character-knowledge-v1/manifest.json`：11052属性事实覆盖3934字（笔画3934、部首3900、单读音3218），165402内容字符；只列字属性，不是课标全知识或每字段专家核验。`curated-knowledge-v1`有84补充语言/地理/科学/信息素养题，2428字符，不是整本教材。

`knowledge-course-v4/manifest.json`：CSQ原12039条，经机械筛选/拆分为6752唯一问题，train5445、opened-test675、opened-dev632；train376114内容字符，覆盖G1–6的生命/物质/地球宇宙/技术工程各来源类别。train文件SHA `9abf62bc886fde1d2e664d66007e5d22517304f92b1583f30ca5a6a2c9f25e32`。这些候选不能自动当正确金标。

实际读取`legacy-reviewed-course-v1/knowledge-review-v2/manifest.json`：科学5445+补充84=5529行待既定审查，不能把manifest里的selected_rows当正式可训通过。旧review-jobs prompt中可见源assistant答案，若让教师同意源答会有确认偏差；source_thought不得成为学生监督或独立真值依据。此处初稿把thought审计信息也写成入prompt，实际全5529解析后已纠正：所有payload只含category/messages/row_id/source，source_thought_audit_only字段出现0；源assistant答案5529/5529可见。不要把审计字段保留在本地候选metadata与喂入教师混淆。

复核已冻`2026-12-04-science-teacher-answer-binding-contract.md`：47已打开校准中34独立可判、13歧义/缺上下文。只输出完整选项文本的合同使34中32正确/1错误/1协议无效，仍有围巾热源内容错，不能批准其余全库。不是新一轮科学推理，也未擅启全部5529教师任务。

处理：旧作文format-only变更仅覆盖1939作文，不扩大到科学知识。legacy完成v8新Q作者工作后接独立CPU科学内容筛选首100：真实train内按grade×subject确定性分层、先冻index/源SHA，完整实际题意/选项/源答审；缺图、条件不足、歧义、真错分别记录，不能凭源答案存在判对。明确且稳定的基础事实可有据接受；不确定/具体专业事实须访问primary权威来源核实，核不了hold。必要修正另版本留依据，不补条件救歧义，不改原集。无GPU/外部教师或学生调用；不是以关键词扩大安全审核，不对旧1939重新语义审。

状态：覆盖缺口定位，首100筛选已派但尚无完成/通过数字，基础知识未称补齐。现有官方打开dev/test身份保持，不包装盲测；最终知识12%题级系数与全课程配比不变，选入行和曝光仍待冻结。无20M迁移/开训/基线推理/部署；本次仅只读来源与任务安排，没有生产代码变化，学生训练参数不适用。
