# v9第三100后50原文与局部编辑

- 日期：2026-12-04（实际运行日期）
- 问题：新稿须实际全文核验，避免卡片数量替代合格正文；同时防止把开放写作当封闭状态算题。
- 根因：部分生成将读后感写成无阅读框架的亲历童话、人物/物件主线倒换、专业说明无据；另一部分只是引号、代词或源要求回声，不能混作同一失败率。
- 输入：201-300-full-review-input-v1/last50.full-review.input.jsonl SHA0ba41f68f28028b0fcb66b781bfdb6b44ea75f282f2fcde8adbb33fa629a31fe；原rawf020c640ba4683e22e979b75f12073f34d5ded08aa35b78d08130db04efda1a5；job73555b4dc59b8b15f883e761df33421d372d095595d0513911dfccedc89c9f29。
- 处理：root逐篇读完sequence251–300所有完整卡与正文，写reviews.actual50.jsonl SHAcbe35fd1aeb7ba2dc7196fec7c20958eacb9f09188069fea7ae6a0cde8ded958。18原正文候选、24小修、8需重构隔离；前50由comp另审，互不重叠。
- 判断边界：年龄目标不是角色年龄；打印照片、取回道具等日常省略不自动判物理错误；手工/阴影场景不假设唯一相机/光源模型；人物对旧物的误解可被后文纠正。源卡改写/任务未覆盖单列，正文成文候选不反推原卡全部细节正确。
- 核验：289把猎户腰带排近直线当成偏离真实的例子，NASA主站明确腰带三亮星近成一直线，故改无名创作点位而不反教星座。来源 https://science.nasa.gov/universe/stories/quick-reads/discovering-the-universe-through-the-constellation-orion/ 及 https://www.nasa.gov/universe/more-than-meets-the-eye-delta-orionis-in-orions-belt/ （12-04实际检索）；未把虚构图当精确星图。
- 实际编辑：251-300-root-editor-v1/edits.actual24.candidate.jsonl SHA f1e345a47e48a5d3efaf5c9a1dec28a4cf8c6df4aeae60a6a7a083e5ab911722；全部操作目标/count/前后SHA在写文件前内存预检，正文原/新及给定卡完整保留。增加给定的沟通符号约定等为显式合成编辑，不冒称教师原稿已写，新增父0。
- 状态：部分解决。24编辑仍待非作者全文独审、8隔离，自然问题/最终编码/近重复分区/曝光仍待完成。未训练或部署学生、未声称小学能力通过。
