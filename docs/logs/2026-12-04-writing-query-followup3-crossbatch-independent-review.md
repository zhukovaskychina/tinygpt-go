# 跨批三处问题修改独立配对复核

日期：2026-12-04（Asia/Shanghai）。

## 问题、根因与处理

第三100的247、259及v10旧433，原自然问题分别要求正文没写的旧围裙、已接受第二谜底、城墙脚下位置。root只改问题，正文、年级、scope与父不动。本次逐篇全文重读实际新问题与正文，三项均接受新题文配对；不重新自批曾由本代理编辑的247正文。它仍精确引用root正文独审收据SHA `5a8de5243610ae84b2911ed1c8b7b0212516dc7f91ed74bbb209f044b02d743c`。

247新题细心收材料，原文分类纸条、检查纸船并轻声提醒可支持。259新题肯听理由补清谜面，原文承认线索少、听盘子理由、加刻度指针与末尾反思支持；不要求开放谜语只有全世界唯一答案。433新题沿城墙步道看风景，全文越垛口远望和转角高处站位相符，不再要求人位于墙脚。三项问题作者都是root，本代理未写新措辞。

## 证据与验证

输入：`data/balanced-writing-v1/natural-query-followup3-crossbatch-v1/pairs.actual3.candidate.jsonl`，SHA256 `bd42e6a0a067567e6ff657d1a1d7612f34f10d1c4b299ae42d289a1413880035`。

输出：`data/balanced-writing-v1/natural-query-followup3-crossbatch-independent-v1/reviews.actual3.jsonl`，SHA256 `7a721cc1c14df5c0ddbb21cbe3a4b1ee26faae2cc586c834606bbba4b3e15e4c`。全部原候选、新旧问题SHA、父/原/衍生正文SHA、逐字引句偏移与正文既有独审文件/行/规范行SHA绑定保留。

`summary.actual3.json` SHA256 `525c9bdb1547ec8b4318c85cbf1dec089c3ae5445efa56315f875dac5f31b905`；`artifact-index.json` SHA256 `c920bb4b75379d6e28395d0bcea98b85c2df9d8b93475cec2153be039d82c84c`。

执行：`python scripts/review_writing_query_followup3_crossbatch.py`。严格检查前一candidate源SHA、同父、前一问题SHA、三正文逐字未动、原/衍生SHA与实际messages、新问题SHA、既有正文收据SHA/行SHA、引句偏移和六标签零。第一次验证发现259旧编辑schema正文键为`body_raw`而非另一批的`body_after_raw`，脚本在输出目录创建前失败；按实际拥有的schema修正键名后全部通过，没有修改源或跳过校验。

## 状态

三处新配对独审完成，3A/0minor/0reject，正文零修改、零新父。可供root严格合并第三89+2及旧v10的96+1；仍是91/97父范围内的版本替换，不新增三篇作品。全部`training_ready=false`、`deployment=false`，编码、停止、去重、split/曝光/预算及学生能力未由本审稿通过。无GPU/模型加载/训练/部署，非专家或学生能力评测。

## root按精确身份合并既有候选
独立收据3A（SHA 7a721cc1c14df5c0ddbb21cbe3a4b1ee26faae2cc586c834606bbba4b3e15e4c）到位后，root运行out/balanced-course-training-20261203/finalize_v9third_v10first_pairs.py，逐项断言全文配对深相等、父文、题/原文/派生文本SHA及实际消息一致，无六标签。v9第三批为原89+问题随访2=91，最终文件body-batch-v9/third100-natural-query91-reviewed-v2/pairs.actual91.content-and-query-reviewed.jsonl SHA13a55e39e6f832c2990cb803c29f5677d1363e9726c5849fa055cc65bad2f8da。v10首批为原96+问题随访1=97，最终文件body-batch-v10/natural-query97-reviewed-v2/pairs.actual97.content-and-query-reviewed.jsonl SHA2d2544afe33a43e76d510b23515650b352108bfeabc40a0f74d5fac0dc5066fe。正文未改，问题变体不新增父文，training_ready=false。全局去重/拆分/编码/曝光仍未完成，无学生训练或推理能力通过声明。
