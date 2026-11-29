# 信息判断：原中文肯定问句子集

已进行一次1500步的同任务课程诊断，不新增推理能力。筛选来源为冻结V5 symbolic information-step1，只保留question_negated=false，**JSONL每行原字节照搬**：模型输入、目标、ID、事实世界、分组和拆分均未改变。

train384/dev192/holdout192，三类分别128/64/64。父组64/32/32，每组6题，源连通组63/31/30。direct/proof只是同题视图。它是已使用V5开发集及未开留出集的子集，不是新的独立盲测；不能把同题不同课程累计为新样本。

manifest SHA256：b5b525e63ab092b04e1d0a1f4d98659c69051549864dacdefc3460a4c13104f5。scripts/prepare_information_positive.py可输出到新目录复现，拒绝覆盖。2项测试PASS，独立精确子集审核PASS。原V5来源/许可/血缘适用，没有新增下载、造答案或扩词表。

结果：开发最佳95/192，同查询换事实三态全对0/64；最终86/192。去掉否定问没有解决地点比较，未达到基础门槛，未继续负问课程。完整报告 `.superpowers/sdd/reasoning-v3/information-positive-v1-step1-runs.md`。manifest的training_performed=false描述构造当时状态，历史数据清单保持冻结；实际训练状态以本说明和报告为准。
