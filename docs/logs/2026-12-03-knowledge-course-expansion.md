# 2026-12-03 基础知识扩展、源内容冲突与隔离

日期：2026-12-03。问题：旧综合候选仅189条基础知识，缺少可追溯学科/年级知识和语文事实。

根因：既有知识库存薄弱，原数量标签不代表课程覆盖。公开科学数据本身也包含字段和科学语义问题，不能依据论文“高质量”描述直接全部使用。

处理与最终来源：

- CSQ固定D-Lee419/CSQ commit 9c1f1cef296d78a218d196e7bed7706aea1233f1，CSQ_V1.5.json实际12039条，Git blob 0c3600ff7ff3b00e5681b9467ed56b7d382f58eb，SHA256 83cf864c3d5c92420907f425b04002754647f9c6c1c1810028b48ed21076ded6；原文/README/Apache2许可证/技能框架保存在data/course-expansion-sources-v1/csq。scripts/fetch_csq_source.py用固定HTTP Range并验证完整blob；直连大响应不稳定时不能以部分文件冒充完成。
- scripts/build_knowledge_course.py逐题检查grade/四科学领域/选项/0-based索引/所有明确结论一致性/缺图条件；不能把相互冲突结论按出现顺序覆盖。规范化同题与选项集合来分组，保留百分号/小数/负号/分数语义，避免选项乱序或标点变化跨split。独立复核发现的csq-11004混淆全部淡水与可利用淡水，整事实排除。
- 独立内容审查发现漂浮受力和否定推导错误，故**所有CSQ解释只存explanations.unreviewed.jsonl，不作训练目标**。最终data/knowledge-course-v4仅直接判断或字母+选项正文，6752唯一源题；train5445、opened-dev632、opened-test675。416索引/解释冲突、4410无法确认显式结论、291无效索引等隔离，22重复合并。科学事实未全部专家审定，不把格式一致认证为科学全对。
- 上游README描述80/10/10，但固定JSON/repo无可恢复split；不能宣称避开了原官方test。由于源审查已查看部分题，明确opened-test，不再叫完整盲测。v1/v2/v3调查版本保留，不入最终合并。
- 补data/curated-knowledge-v1的84条原创语文/方位/地理/科学/信息素养事实或例子，全部入训；eval.memory同事实新指令，不叫新知识泛化。原措辞非专家认证，参考文献与局限保留。
- 字表固定pwxcoo/chinese-xinhua commit fe6d6c2e8baa82187f4c96bbe042e43f96c05666，word.json blob 257b3e8061dd631c1f0f607e05e9c04fd1e219dd，SHA256 8ae3453eacc5b0f3fdfba47eac8bb686cd73914d278e8b851ae6ef81082f80e7；原文及MIT声明在data/course-expansion-sources-v1/character-facts。只取字、笔画、部首和一种字表读音事实，**不将释义/例句原文放进训练messages**。scripts/build_character_knowledge.py限定现有run1词表，处理同字冲突、多读音不完整与IPAɡ→g，产出data/character-knowledge-v1：3934字、11052属性（3934笔画/3900部首/3218读音），12个常用字固定笔画独立金标通过。未映射官方年级/3500或6500字表，不把一种读音当唯一读音。

证据：knowledge模块6 tests、character模块3 tests通过；两套数据源SHA与实际输出见各manifest。rule_expansion代理独立复核知识v4修订门，state_expansion代理不导入字表builder而逐字段复核全部11052条，报告在out/knowledge-review-20261203/knowledge-v4-delta.json、out/course-expansion-20261203/character-source-fields-recheck.json。其他独立语义证据见docs/logs/2026-12-03-knowledge-independent-review.md和composer-character-independent-review.md。

最终选入综合候选新增知识16581行（科学5445+字表11052+原创84），加原189条为16770行；这些是问答库存/事实字段覆盖，不是完整小学教材或模型已掌握的证明。知识记忆与数学规则泛化是不同验收；字表所有事实在train，memorydev只测已学事实的新指令。

状态：知识来源/覆盖扩展、已发现错标与解释隔离已落实；全科年级知识图谱和全部科学事实语义审定未完成。没有训练、没有改权重/部署；batch/steps/epoch不适用，training_ready=false。
