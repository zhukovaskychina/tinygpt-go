# 作文局部修订复审与全来源union证据账本

日期：2026-12-04，Asia/Shanghai。状态：正文证据合并完成，课程供给门未解决；未训练/未GPU/未部署。

问题：原v7他方编辑79中4minor由root作新版本，需其他AI独立阅读全文后才能采用；多个批次、派生与同题7B/Qwen3版本并存，也容易把父作品重复计数或把正文通过当正式可训。

4份新稿实际逐篇并读旧/新全文、query与完整逐字符diff：0002声音归手机；0082分小片扫、聚拢及时装袋，结尾明确已装好袋；0132客厅练学校教的广播操；0161统一散文选中的写景短文，并实际互递原有两本书。4正文和query均accept。每处声明替换按原文重放、实际完整字符diff重算，source/正文SHA核验，原grade/parent不变，旧79四minor原判未改。新候选SHA `284b71d07672a6a8f7f05bd55e0f5974a693f50daa0e94ec816175b98b428daf`，完整source/diff SHA `3657c6ebd50c11c1c3a5056b95d69f64e06a8a14db670821cd8083d1c01c013f`。独立回执 `data/balanced-writing-v1/body-batch-v7/minor4-independent-essay-scale-v2/reviews.jsonl` SHA `3ef0e5fd7dfe5ee3069cb2be82957db7feefaa1be4c267718d0a4a890918cb76`。审稿者为essay_scale AI，独立于root编辑者和Qwen，不是人类/专家/盲审。

全来源union新最终目录 `data/balanced-writing-v1/body-review-progress-snapshot-v3-final/`。不重新跑模型或昂贵测试，仅核实际文件/正文/回执及行SHA、来源等级、父映射。443个已接受版本选成429父正文候选，旧82父全保留；QA、提纲、素材不增加原作，14个额外已接受版本列为同父替代。Qwen3同20严格核同冻结job SHA、system/prompt、实际raw与其raw/flatten双SHA，11accept只补此前父union未覆盖0005/0018/0020共3父，不把模型输出每个版本都算新作，也不作模型优劣因果结论。

结果：429正文中完整作品scope409、片段20；G4–6完整习作scope269。当前split train390、opened-dev14、construction-isolated25，其中train完整scope372、train高年级完整scope249。自然query独审92、QA38、提纲18、素材8；其余分别pending或内容空而不适用，逐字段绑定实际正文/教学内容SHA与回执，不信过期pass布尔值。正文总136130字符，147份<300字符，269份高年级完整scope中16份<300；不称全是长作文，不按改grade凑数。跨库情节独立性、最终分区与综合课程曝光未冻结，语义独立作品数null，正式可训数0，6000/3000均未达。

首轮 `body-review-progress-snapshot-v3` 保留7条split pending，最终另写新目录，不覆盖。根因是旧4原编辑稿未携带split，以及Qwen3新增3父不在旧82摘要中；实际root-reviewed旧4源显示1811 construction-isolated、其余3 train，Qwen3三父沿同冻结job源为train。先前进度消息把这4说成root4不准确，最终已按真实源核清；旧82对旧4一律train的摘要未覆盖当前实物。既有原文、回执和旧成绩均只读。

复现脚本 `data/balanced-writing-v1/body-review-progress-snapshot-v3-final/build_union.py`：只写新文件且拒绝覆盖。44份源文件全部在构建前记录、构建后及输出复读再次验证SHA无漂移；429父唯一、443接受版本、每个选定正文bodySHA与独立回执核对，root13按实际新bodySHA而不是历史minor2SHA。最终正文/title/query及已绑定QA/outline/material全部文本的六标签和640留出名字全位置0。教师停止不替代Go学生EOS/换行验收，student_go_stop_observed=false。

证据：账本SHA `d349ce4da195049523b09ecae6638d3f959bf2a147f279309b2bd371d5136346`，summary SHA `6ce3bc5ee8ad2d3a2141234446c4e0f95a2ba6b2bb469deb564aabda681ebf35`，44文件registry SHA `0948bb60004411f127ae4ba219754de5a6c36fba46d9ca36e977207a9b3154e3`。完整逐来源数量与待审字段见该目录README及JSON。未改训练/推理生产代码，因此未额外跑Go或历史模型；本次通过的是数据引用/证据完整性，不是学生六能力通过。
