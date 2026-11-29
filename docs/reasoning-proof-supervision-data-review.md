# 相关事实监督 v2-grounded 数据审查

2026-11-28。**规格 PASS，限定数据/实现质量 PASS；无 actionable finding。** 仅只读数据和构建代码审计，没有训练、模型推理或读取模型holdout预测；唯一新增文件为本报告。

manifest SHA256：`ef074763dc249eb887adf5a56eb6bd917cab472f735eddbd1de015c9b731abe7`。

独立Python标准库全量检查六份JSONL，退出码0。核验内容：

- 源V5 manifest固定为`61a70a0136c997bf71a0991bc4e4df6810a61da47776c5d9d599c85a5319d3c8`；六个来源文件、六个输出文件、persona和当前生成器SHA全部一致。实际初始化文件SHA为声明的`3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc`。保留v1脚本snapshot与v1 manifest也吻合。
- 按`SHA256(proof-supervision-v1/{split}/parent_id)`及parent ID平局规则独立重选：每fold恰8个完整12题parent、96题、每类32。各fold均8个连通组，跨fold的ID、parent、配对组、源故事、全部声明world/root/parent key、question和group均无重复。
- 全部选择ID及顺序与保留v1一致。direct文件逐字节等于对应V5源行筛选结果，也与v1 direct字节相同，没有JSON重写或改变目标。
- proof逐条与对应V5 proof源行深比较，唯一变化是`messages[1].content`；所有其他字段，包括输入、label、ID、来源、fold、分组和支持元数据完全不变。
- 独立解析facts中的actor，恰有一句与query_subject精确相同；目标严格为`推导：<该原句去末句号>；答案：<原label>。`。覆盖全部三类，包括96条未知题，不再用通用未知句替代相关约束。
- 未知仍保留空support、null的support_fact_count及未填写的proof_depth；没有把复制约束句变成完整有限证明。两视图相同问题/gold；每parent四个有序查询及正负极性各覆盖三种真值，组结构完整。
- 初始化是原647普通字符+BOS/EOS=649、无字节回退；源V5词表与其顺序完全相同。全部framed persona、问题和两种目标零OOV。

真实token长度按现有字符编码及对话模板重建：

|fold|direct训练输入上限|proof训练输入上限|direct/proof完整序列上限（含末EOS）|
|---|---:|---:|---:|
|train|124|135|125 / 136|
|dev|117|132|118 / 133|
|holdout|118|134|119 / 135|

manifest记录的是训练input长度，已排除最后作为target的EOS，数值正确。gold生成长度含换行停止token：direct最大9、proof最大25，分别在32/64额度内，且远低于4096上下文。

该包是288道既有源题的两个目标视图，不是576道新题或新的独立盲测。v1未训练的历史状态由根任务声明；本次核验其冻结文件和相同选择ID，没有运行它。proof增加输出token及计算，不应称等计算预算；相关事实生成、事实且答案同时正确、严格最终答案需分别报告。审计PASS不证明监督机制有效，也不把96题拟合当泛化成功；后续仍按预声明门槛决定是否打开holdout。
