# 旧作文120/126的root局部后续版交叉复核

- 日期：2026-12-04，Asia/Shanghai。
- 问题：120原文已给取经经历，末却说头次人间；126怎么愿意给自己花钱的语病。root已独立全文读前版本，另写两个单处跟进，需要非该最终改动作者复核。
- 根因：120编辑者先漏判内部状态，把差异只归可不同外部原著；126编辑保留了原句式不通。均不能以校字保真冒充内容全过。
- 处理：只读root新2的完整原文/近版/当前正文、全部逐字变化、来源和grade，不改root文件或90冻结索引；独立重算完整diff/近版diff并逐步重放操作。

## 120文内经历修订

新文仍从孙悟空保唐僧取经回天庭起；末改为“因为这次来到某地，吃到了好吃的水果和其他的东西”，撤去无据的首次人间/首次水果广称，保所有定身偷食、饮酒和原富有愿望结尾。中段刚来可指此次刚到，并不等于以前从未去过人间，不需要再编异世界/失忆理由。单处收窄忠实，全文衔接接受；不由此认证所有社会/事实旁白或最终课程准入。

## 126语病修订

原前后都明确大儿不是没钱、为自己买衣食却拒绝给父亲花钱。怎么愿意改为很愿意保该对照，原经济/工作/考学三个借口和照顾病父结论均未换，不增加实际探视/悔悟新行为。局部语病修复接受。

## 证据、角色披露与状态

输入`root120-126-followup2-v1/bodies.actual2.local-only.candidate.jsonl` SHA `9c7c7d7bd762241097c8d8ea72ee693249cdf9fcce502f8028f6c21748f8d970`。新收据`root120-126-crossreview-local-v1/reviews.actual2.local-only.jsonl` SHA `548cabc72414ab43e61a2ca7a3a187e9d7a2cc7babe8ed96e13c02e3ce40d8c9`。

执行`python data/balanced-writing-v1/legacy-lines111-200-local-editor-v1/review_root120_126.py`：frozen source/job/body/grade与原近版文件SHA匹配，原→current全部74/36操作和近版→current各1修改逐步SHA精确重放，两个完整diff均独立重算逐字一致，没有继承失效的相对diff；六标签/CR0。

复核者legacy_review AI是**前版本底稿编辑**，不是整篇全独立新审稿者；本次独立于root最终单处修改，root此前已全文独立读前稿。此角色限制写入每条receipt，不能称人类/专家审核或作者自批。两处均接受局部保真与全文衔接，但自然query/隐私/同题/最终编码及课程内容仍false，local-only/deploymentfalse，两个同父，新增父0。没有GPU、学生训练或源/生产改动。
