# 帆布帽局部修稿的独立全文复核

- 日期：2026-12-04。
- 问题：真实父ID `body-v9-plain-0136`、sequence129《一只洗旧的帆布帽》，文件名0126为编辑草稿误号；原缺宾语句经上一编辑补齐后，“这帽子比你高”仍含混，root再改为“这帽子留了好多年啦”。不把含混原句定性为物理绝不可能。
- 原因：旧照片指代缺对象及家庭比较话语缺明确含义。附带归档问题：candidate继承的full_unified_diff只反映原文至上一版，未包含root最新改句。
- 处理：全文读取原文、上一版、当前版、真实源卡/实际job，独立接受当前正文。读写目标G3不推人物年龄，具体年份、品牌、价格或功效未新增；周末郊游仍是计划。候选及继承diff不修改；新归档另算原文至当前完整diff，重放两阶段实际操作。
- 证据：源 `data/balanced-writing-v1/body-batch-v9/101-150-root-followup1-v3/body0126-hat-seq129.candidate.jsonl` SHA256 `f6421f0464a4cb83fa40801b062ded3d1b2f753cde1c0539ac99f72d9bea5e21`。当前正文SHA256 `2fa38b29097e791a5a06cdad42e52a99c7e9d177d123247590a776d3f4ca9839`。输出 `data/balanced-writing-v1/body-batch-v9/hat-followup-independent-essay-scale-v1/`，含逐ID11rubric receipt、源全文和实际完整diff；真实raw对应source逐字一致，job/input双hash及两阶段操作SHA重放一致，六标签/640封存名正文0。
- 状态：当前正文accept；作者为独立于教师正文/legacy编辑/root新措辞的AI，同时曾写源卡，不称人类专家或盲审。最终自然题、跨库独立性、分区、Go编码/停止未完成，training_ready=false、deployment=false，同父新作品增量0。未GPU、训练或改生产代码，未跑无关昂贵测试。
