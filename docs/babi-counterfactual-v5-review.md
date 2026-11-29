# bAbI counterfactual v5 修复复审

2026-11-28。**规格 PASS，修复质量 PASS；v4的Important根世界排除缺口已关闭，无新增 actionable finding。** 未训练或运行模型，未读取模型holdout预测，未修改数据/生产代码。

v5 manifest SHA256：`61a70a0136c997bf71a0991bc4e4df6810a61da47776c5d9d599c85a5319d3c8`。

## 定向独立证据

- manifest所列全部v5文件、构建器、父构建器、官方reference及71份旧来源的当前SHA吻合。reference还与v1原manifest的字节SHA吻合，不是临时无绑定输入。
- v4原数据文件仍与原manifest一致；新增的 `prepare_babi_counterfactual.py.snapshot` SHA等于v4 manifest记录的原脚本SHA。没有用静改v4来消除原问题。
- 独立从官方train reference的**当前快照facts**归一出13882个唯一root，闭域key到open key映射与load_root_scenes逐项一致。没有对完整事件历史静态相交。
- main在所有source split装载时先取得并reserve实际官方root统一key；候选旧排除、所有权和DSU通过lineage_worlds使用同一组key。直接parent逻辑key单列为parent_semantic_scene，root_semantic_scene现在是实际官方root。
- 用v4实际parent重现原遗漏：信息step2的train51、dev25、holdout25个parent，统一官方root均已进入每条v5子题的lineage_worlds；把该root视为旧世界时，排除交集全部命中。原反例不再漏检。
- 无文件内存fixture直接执行公开函数：missing root、同一闭域key对应两个不同open语义、reference出现official-test，三者均抛ValueError拒绝。

以上定向脚本退出码0，输出PASS；没有重新执行准备器或重复模型/广域测试。

## v4 / v5 差异及继承证据

逐行比较全部两视图、两协议的20480条渲染记录，覆盖5120道逻辑题：

- question、answer、facts、support、查询端点、parent、来源、源拆分、counterfactual_group、group/scene_group及所有其他原字段完全不变。
- 唯一元数据变化是新增parent_semantic_scene，并修正root_semantic_scene；新parent字段逐条等于v4旧root_semantic_scene，新root字段逐条等于独立reference归一的实际官方root。
- 12个bucket的全部统计、接受的parent集合、配对数量和连通组数量不变；按新的实际lineage key检查无跨split所有权冲突。词表/persona字节不变。

因此无需重做未变化的全量标签/最小支持计算。继承 [v4审查](babi-counterfactual-v4-review.md) 的独立证据：5120题Floyd/枚举标签与真实最小支持、双射视图、零OOV、长度148/165与122/133、50%/1⁄3 query-only上界、700连通组及与指定旧6717语义世界零重叠均仍适用。信息step2继续包含支持1/2及unknown/null，未变成“全两步证明”。

v4记录保留其历史Important；本报告只关闭该问题的新版本修复。计分器已修复的大小二类字段统计及此前离线分组分母核验没有被本次改动影响。审计通过仅证明冻结数据和排除保护符合本轮范围，不证明训练能力或自然中文推理达标；后续模型选择和holdout开启继续按预声明执行。
