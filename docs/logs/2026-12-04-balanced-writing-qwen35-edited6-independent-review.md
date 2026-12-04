# Qwen3.5首批6修稿与0118后续局部修订独立复审

日期：2026-12-04，Asia/Shanghai。

问题：9B教师新176父作品计划的实际首12中，root生成6份有据合成修订候选，需独立读实际源文、改文、操作及原任务；不能把改后接受追认为原教师稿正确，不能通过元数据推人物年龄。0109原角色破损隔离稿不在本次6份内。

输入：`data/balanced-writing-v1/body-batch-v8/qwen35-first12-root-review-v1/edits.actual6.candidate.jsonl` SHA `1a960c940ed9f19057c4f96f72198d8e92832856a560c24e26f5d4cdc0c4b125`。真实源 `out/balanced-course-training-20261203/teacher-service-v4-qwen35-calibration/writing176-prefix12-v1/full-review.input.jsonl` SHA `e012108d65f0414f44fb1872386e820cce1b5180962666ed6d5d6f3017b2e0fb`；raw首12快照 SHA `160e0feed8d1840bab58bade836e29a362c0d603cc791f6092f938fd1e873e73`。本代理未读root原12裁决，而是先独立读6的完整原/新正文、全部操作和实际任务。身份为独立于root编辑者及教师的AI，曾编源卡，不称盲审、人类或专家。

阶段一：实际全文2548→2591字符，5accept、1minor。0130统一铅笔材料及两张纸桌面状态，0163保留墨团改到空白处重画，0166先有老师指导再等待小虫爬纸，0112修正水壶搭配，0052明确旗面收拢的影子，均可接受。文学拟人、旗杆高度未明或日常搬椅省略不机械判错。0163和0112开头重复标题只标另行导出格式待整理，不否定正文内容。

发现0118修稿仍有实质位置缺口：“我指指他桌上的笔，再摊开手心”后紧接“他迅速从桌肚里拿出笔递给我”，同次归还的笔位置无过渡改变。已按实际句子列minor给root，未直接修改候选。新冻结 `data/balanced-writing-v1/body-batch-v8/qwen35-edited6-independent-essay-scale-v1/reviews.actual6.jsonl` SHA `01f6e66af2f0ff1f4e997b71e214d8ee3abd44cdbdc4be62ae200eeb70d19d61`；机械审计 SHA `12b86604b80f99203ac678e21dd56c5549c2107aad740c80a6e4d406b2fdb220`。逐实际job/input双SHA、源raw/body、全部操作边界与中间SHA复算，另生成真实完整字符diff，逐字证据偏移及六marker/640名字全位置零。机械检查不代替语义裁决。

阶段二：root另建0118单篇候选，原6冻结不变。`qwen35-first12-root-local-v2/body0118.candidate.jsonl` SHA `1b960721c5de8fadd4d82ca7ee38468224a3bd732c933bd0003d689efce8c57d`，只将“他迅速从桌肚里拿出笔递给我”改为“他迅速从桌上拿起笔递给我”。本代理重新阅读全文，确认暗号唤起注意、另外指物表达请求、借出/归还双方和取笔位置均一致，接受此新版本。新正文SHA `068cd88a49945565aa4faecae06a2ddf743f4ee3d08f4f736cd054a73a328619`；独立回执 `qwen35-edited1-followup-independent-v2/review.actual1.jsonl` SHA `52424de75137bf7b8aec03145c96b913800ea548a2ace14ed947bd38eacaa3c6`。实际重建单次替换，源6文件及前一次minor回执SHA仍一致。

状态：当前6父各有1接受修订版本；原6回执仍5accept/1minor，0118后续1accept单列，没有倒改历史分数。6份原grade4/完整叙事或描写scope不变，局部编辑新增父作品0；需要新自然query独审、单段导出/Go停止、分区与跨库独立性审查，正式可训0。不从少量经过人工代理筛稿的结果宣称教师可靠率或6000/3000达标。没有GPU调用、训练、部署或主代码修改。
