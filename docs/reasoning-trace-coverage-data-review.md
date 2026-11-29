# 逻辑步骤绑定覆盖数据审查

2026-11-28。**规格 PASS，限定数据/构建质量 PASS；无 actionable finding。** 只读核验计划、生成器/测试和冻结数据，未训练、调用模型、读取模型留出预测或修改源文件；唯一新增文件为本报告。

manifest SHA256：`235eccf1cbd67ba78a2108b681b92f5878b60df5b760802d49352bf17fbcda55`。

## 源身份与精确嵌套

- 实际full V5 manifest为`61a70a0136c997bf71a0991bc4e4df6810a61da47776c5d9d599c85a5319d3c8`，narrow manifest为`f26fa8e758e14cfa46b14fac916e2d11433460be71ee03ed9627197ccbce91ff`。三份完整源proof、所有输出、当前构建器及冻结renderer `914268...` 的SHA均吻合。
- small/train逐字节等于narrow原训练文件；按ID过滤wide保留行序后，所得字节与small完全相同。narrow旧dev/holdout的96行也各为新common384的精确保序字节子集，没有仅比较解析后JSON。
- wide/common三份与原V5逐行深比较：仅proof assistant.content重新标注；ID、行序、输入、原label、事实、类别、查询、来源、fold和全部world/root/parent/group元数据不变。
- 实际课程初始化文件SHA为`a5adcb90853210647f15318838af2940818285160ceab1d14ca26cdadce248a2`，与manifest及计划一致；实际词表顺序与固定`3f1f...` tokenizer参考相同。persona在full/narrow/新包中逐字节相同。

## 全量独立语义与分组

独立解析事实，用包含“未列举地点”哨兵的合法赋值集合计算肯定命题和原否定问句，不调用renderer/其combine函数。全1536个唯一ID的事实字段、问地、比、否定、最终答案全部正确；问题尾与元数据一致。未知support为空、support_fact_count为null、proof_depth未填，未改标签或伪造有限证明。

|文件|题数|每类题数|完整12题父组|连通源组及组大小分布|人物-地点绑定数（忽略极性）|
|---|---:|---:|---:|---|---:|
|small/train|96|32|8|8组×12|14|
|wide/train|768|256|64|62组×12＋1组×24＝63组|53|
|common/dev|384|128|32|30组×12＋1组×24＝31组|39|
|common/holdout|384|128|32|28组×12＋2组×24＝30组|39|

manifest逐个counterfactual/group的分布、parent ID清单、query/world组分母、唯一问题数及查询主体频次都与独立计数一致。完整父组各12题；带父组身份的相同查询各3题、相同事实各4题。不能把源连通组全部当成12题或都当成独立父组。

在full三个fold之间，ID、parent、配对组、源故事、完整问题及所有声明world/root/group key无交叉；精确相同问题没有冲突label。small与wide的96条显式重复除外，总唯一ID恰1536，不能按1632行计新增题。

## 实际查询人物覆盖

这里统计query_subject，不是人物在任意事实中是否出现。small有5个主体；wide、common dev/holdout均为7个，**不是8个**。

|主体|small|wide|dev|holdout|
|---|---:|---:|---:|---:|
|甲兔|12|192|108|84|
|乙兔|24|60|36|24|
|丙兔|0|144|60|48|
|丁兔|12|48|48|36|
|戊兔|12|96|84|120|
|己兔|0|120|24|48|
|庚兔|36|108|24|24|

wide增加了丙兔/己兔的查询角色及更多绑定组合，主体频次并不均匀。带正负极性的不同绑定数分别为small28、wide106、dev78、holdout78；这些是覆盖统计，不是模型已学会这些绑定的证据。

## 真实长度与结论边界

固定647普通字符+BOS/EOS=649、无字节回退，全部framed persona/输入/目标零OOV。最大训练input：small151、wide161、dev167、holdout155；含最后作为target的EOS完整序列分别152/162/168/156。gold生成含换行停止均最大41，小于64；上下文远低于4096。独立审计脚本退出码0。

本包只扩大既有information-step1的训练绑定覆盖，未增加逻辑深度或词表，也未生成V5之外的新世界。共同dev沿用既有开发来源，holdout仍是旧源家族，不能称新的独立盲测。初始化此前已训练small，属于共享课程先验；相同更新/样本预算下每行曝光不同，不是等epoch或等计算预算。人数、绑定组合、world数量同时扩大，结果需解释为整体覆盖控制，不能据一次差异断言唯一根因。训练及新评分包装器尚未在本数据审查中执行或验证。
