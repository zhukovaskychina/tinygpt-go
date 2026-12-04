# 日常五轮对话新来源与全文抽审

日期：2026-12-04。

问题：普通聊天与多轮语料需要真实覆盖，旧Belle初筛数据的150段独审暴露分类和内容问题，需要检查新的公开来源，不能继续用messages合法代替内容正确。

根因：公开合成对话可能带乱码、把助手话写入user、编造现实执行和时效知识；来源声称五轮/高质量不代表符合本项目。

处理：取回发布者opencsg/smoltalk-chinese的everyday.parquet，并保留README、完整社区许可协议PDF及提取文本、HTTP元数据。该16,703,662字节文件SHA为8c7ccee012ec1486a673d2a09970d6263ea3abe34e4f3fa788f30febb30957e4，与HF精确该文件SHA一致，不宣称其余文件跨源全同。来源：https://huggingface.co/datasets/opencsg/smoltalk-chinese/tree/main 。当前仅research/deployment=false准备，README的Apache2与附带OpenCSG条款同时留存；不宣称已获商业授权、不发送邮件。

使用项目out目录内隔离DuckDB1.4.4读取，不修改学生环境。官方PyPI cp314 win_amd64 wheel SHA59c8d76016dde854beab844935b1ec31de358d4053e792988108e995b18c08e7，安装与哈希证据见out/balanced-course-training-20261203/parquet-reader-runtime/verified-runtime.json。

证据：全量7388行均为10条交替user/assistant消息，实际正文合计10,034,928字符，<=1600字符5426行、<=1900字符5937行，5008行含换行；六任务标记全量0。这里是原始来源规模，不是合格或选入规模，更不是学生已见曝光。metadata未当自然输入。先读原始前3行，再以seed20261204在<=1600字符子集无放回抽30段，逐段完整读全部10消息；不是整体无偏错误率。30条判断：20隔离、3事实待核验、2不属于当前小学课程、2需修、2普通对话内容候选、1其他表达能力候选。具体原文/原因/hash见data/course-expansion-sources-v1/smoltalk-everyday-v1/inventory-v1/independent30-v1/。

样本包括用户字段的随机多语乱码及整段助手回话、无地点日期就生成明日22至28度天气、助手承诺亲自旅游拍照、虚构或污染书名餐馆。未静默清洗后把它们计成优质原文。通过内容初审的2条为失落安慰/关系沟通；出版社建议1条分其他表达能力。三条均仍需布局、词表编码、去重与最终分区审计；不证明用户记忆或长期状态保持。健康类三条只标待专业核验，未批准。

样本输入SHA5623eb1b7e00e7c25c47e82a697ee02f1c363337df0d1502ebf520bbfc8f7900；独审receipt SHAe8ff2280fff77feb896a5478738f09edcd77e33cf438f7fc80e50c17bb1306dd。原始全量保留在source-rows.actual7388.local-only.jsonl，SHAaf4c1b10b6bf6bf5d85a6a63f05b4ff006748f091edbda2a91269ec8e0fa9a06。

状态：来源核验与30段全文抽审已完成；整源未获准入训，正式ready=0。未开启学生训练、推理、迁移或部署；后续只选逐条合格数据，不能靠10M原始字符凑课程门。
