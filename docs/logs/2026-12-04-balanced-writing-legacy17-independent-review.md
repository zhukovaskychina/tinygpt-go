# legacy17局部修稿及34自然提问独立全文复审

日期：2026-12-04，Asia/Shanghai。

问题：此前100篇中18篇minor未计合格正文。legacy_review针对17篇生成局部修文与34个自然写作请求，另1篇缺实际分时段表继续隔离。本次需要完整读原文、新文、实际编辑操作及两个query，不能仅凭编辑声明、补落款或哈希放行。

输入：`data/balanced-writing-v1/body-batch-v5/legacy-minor18-editor-v1/bodies.actual17.candidate.jsonl` SHA `7711f74514fcd73b8d67b1cc93fc4b7f7981c64702040b0a2bc0a7003f8a7e82`；实际编辑回执 SHA `62d18e9800b9c512d322158fbd743cf77f588fd86d1a9b347b0e85eecbe3aa30`；34query SHA `5ab1693f4d34af2da6fd1382ef9722a7a4408e71b925bab0b56a7c5cddbce6b8`。来信简称的 `bodies.candidate.jsonl` 实际不存在；使用上述真实文件并核对给定SHA一致，没有按文件名猜测另一版本。

处理：essay_scale作为独立于编辑者及Qwen教师的AI逐篇阅读全文，不是人类、专家或盲审。按scope-v2的11项rubric保留parent、原grade、实际体裁/scope，grade不推人物年龄。8篇文书追加署名与日期逐条回溯原卡；正文受众、事项、已经完成与未来计划均单独核对。单行文书内容通过不等于正式分行排版或Go停止验收。片段不计完整作文。

结果：17正文14accept、3minor、0reject。14accept中1低年级短写话、6实用文书、4完整叙事/描写习作、3片段；排除片段为11个完整作品scope，其中G4–6完整叙事/描写习作3。34query与各当前成文匹配均accept；这不覆盖3份正文minor。修改没有产生新父作品，原100篇及原minor判定保持不变。

剩余问题均为明确可删减的重复表达，不指控未证实的物理错误：5-019已经写“通过画图的方式”后又要求“准备好…画图资料”，并多次“期待…精彩分享/精彩表现”；5-025具体建议后连续多轮共同保护、守护、共同努力号召；0-051删除写作元指令后仍依次总结观察报告、团队价值、收获很多、帮助判断、成长财富。逐字句子及偏移保存在新回执，建议保一次必要准备说明/呼吁/具体感受，交编辑者修后再独审。本代理未改这17份候选。

证据：新目录 `data/balanced-writing-v1/body-batch-v5/legacy17-independent-essay-scale-v1/`，`reviews.actual17.jsonl` SHA `9626eadbb798784bc49d9754951d62d5420c144b80677c4fd5c9a0c5beed3b14`；`query-reviews.actual34.jsonl` SHA `3e79cd6aeca0e8613afdecaf014a1cfa50d5c253f0796e49209abadc2e4910fb`；机械审计 SHA `20a206b7f661d26f51475796166a78e385dcf7757c6d09d21dce38820c74d2d8`。脚本 `freeze_actual_reviews.py` 从真实source重读核文件/行/body SHA，逐操作重建新文，并独立计算完整字符diff对照作者diff；逐字审稿证据偏移、34query SHA、六marker/640名全位置零均核验。脚本只是冻结已逐篇写出的语义判定，不充当语义裁判；重复运行会拒绝覆盖已冻结输出。

状态：本轮17全文复审已完成；5-030时段表缺失仍deferred，未生成或重新纳入。3minor待后续局部修订、分区/跨库情节独立性/最终Go停止及正式packing仍待。没有GPU、teacher调用、训练、部署或生产代码改动。6000/3000目标未因此达标，正式可训不由本回执自动放行。
