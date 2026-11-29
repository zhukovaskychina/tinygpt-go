# bAbI counterfactual v4 独立审查

2026-11-28。**当前v4导出数据 PASS；构建器存在一项Important排除保护缺口，不能把代码保护也判为无条件PASS。** 当前71个指定旧来源中未发现实际泄漏。根任务已决定保留v4及其脚本快照，修复后另冻v5；本报告只为v4留证，不提前判定v5。

范围：prepare_babi_counterfactual.py及其3个数据测试、v4 manifest和symbolic/atomic两视图；另快速只读审查新增score_counterfactual.py及测试。没有修改生产代码、数据或训练，未执行模型，也未读取任何模型holdout预测。独立Python标准库脚本只读运行，最终各检查退出码0；没有把构建器自己的标签函数作为预期值。

v4 manifest SHA256：`2370c3c94da483a702cef910cd297b030dc3a912b189f3d7ab9b59f1c68b319b`。其声明的文件、源manifest、构建器/父构建器和71份旧数据SHA均吻合。

## Important：官方root没有统一到旧排除的key域

位置：`scripts/prepare_babi_counterfactual.py:90`、`:92`、`:198`、`:200`。load_old仅产生information-open key；候选的root_source_world保留information闭域key，而root_semantic_scene实际规范化的是直接parent（信息两约束时已经是派生世界），不一定是更早官方root。因此候选四种字符串key与old求交，可能遗漏逻辑相等的官方root。

只读反例使用现有 `babi-qa10-s01556-q0015-derived-3-0-2-0` parent：从其官方源问题时刻重建root，得到对应information-open key。把该key作为一个旧世界加入排除集时，现有四key接受集合仍与它无交集，无法触发old_world拒绝。信息step2中train51、dev25、holdout25个parent存在这个表示缺口。

**这不是当前v4已泄漏的证据**：独立将实际官方root从英文历史的最新状态重建并统一归一后，其与当前旧6717个语义世界交集仍为0。问题在构建器无法持续保证它声明的根世界排除不变量，现有测试也没有覆盖该路径。

最小修复方向：从可追溯官方当前快照获得统一root逻辑key，和直接parent逻辑key分字段保留；旧排除、所有权、DSU均使用统一root key。闭域到开放域若无法唯一对应，应拒绝而非猜测；添加“直接parent不是旧世界，但官方root等价于旧世界”的回归。根任务拟采用reference快照建立唯一映射并新冻v5，尚待复审。

## 当前数据独立核验

|课程（每个step分别统计）|train/dev/holdout题数|完整parent配对组数|query-only上界|
|---|---|---|---|
|大小step1、step2|512/256/256|128/64/64|50%|
|信息step1、step2|768/384/384|64/32/32|1/3|

- 共5120道逻辑题、768个parent配对组，独立统一根/parent/当前语义及来源故事后为700个连通组；四种渲染视图不能算20480道新题。大小仅是/否，信息是/否/无法确定。
- 对全部symbolic direct题独立Floyd求大小闭包/最短路，并核验给定support形成真实最短路径；大小step1/2均为真实路径1/2。信息用地点赋值枚举及支持子集枚举，所有标签和最小支持正确。
- 信息step1训练768题：支持1为512，unknown/null为256；dev/holdout各256/128。信息step2训练768题：支持1、支持2、unknown/null各256；dev/holdout各128。没有把整个step2冒充两步证明，信息proof_depth均未填写。
- 每个大小parent为4题，同查询在两种事实下分别是/否；信息parent为12题，每个相同有序查询/正负问在三种事实下恰各一个三类标签。逐组及逐文件重算query-only最优常数表均为机会水平。该上界仅针对不读事实的查询查表，不排除其他事实表面捷径。
- atomic映射在各任务内完整一一对应；question、查询端点、facts、support逐字段与symbolic变换一致，原root/parent/分组血缘保留，direct/proof除助手目标外一致。所有输入与目标兼容647普通字符+BOS/EOS=649词表。
- 最长完整训练序列（含persona/BOS/EOS）：symbolic direct/proof为148/165，atomic为122/133，均远低于4096。没有修改tokenizer来取得通过。
- 重新解析事实得到的当前语义key、直接parent key及独立英文最新状态官方root均已纳入独立DSU；与导出group完全一致，无跨split连通分量。两视图当前world、直接parent及实际官方root对旧集均无交叉；旧集独立重算为71文件/6717语义世界。
- 信息原历史按人保留最后断言，之后才解释该静态快照中的派生同时约束；未把完整事件历史排序当静态事实。全部新题显式标记derived-counterfactual-matched-controls、parent和源定位，未冒充官方原题翻译。

## 新计分器快速复核

严格direct解析、真实stop要求、完整唯一ID集、question/answer回查，以及与Go记录predicted/correct一致性检查正确。parent、parent+query、parent+semantic_scene、connected group和真实support分组键符合预声明。

对12份实际源文件构造纯离线“全对”测试记录（不是模型输出），独立按集合计算所有分组分母，再调用scorer核对，全部相符：大小每parent有2个跨事实query组、2个同事实query组；信息分别4个、3个。部分/重复预测不会被当作完整组。

初审发现valid_class_fields固定允许三类，会将大小的“无法确定”算作合法类别。根任务已按任务标签集修复并报告4测试通过；本次只读单行反例已直接观察到：大小生成“答案：无法确定。”得到accuracy0/1、valid_fields1、valid_class_fields0，正确总分逻辑没有改变。该Minor已解决。

本报告的PASS只针对已独立全量核验的冻结v4数据；构建器Important需通过新版本修复/回归后关闭。没有模型能力成绩，也未据数据审计通过放行未经复审的新版本。
