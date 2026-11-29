# 逻辑步骤目标的嵌套覆盖对照

构造时未训练。small训练96为wide训练768的原字节保序子集。两者共同开发384、源留出384，1536个唯一ID，small重复行不计新增问题。全部仅information-step1，目标/renderer/词表/role/输入和labels不变。新来源子集不是新盲测，留出不做生成。

从原V5逐条重标同一逻辑步骤目标，源输入/所有元数据不改；未知support/depth保持。来源bAbI中文派生与CC BY3.0归档沿用，无新增下载。固定649词/4K/生成64，具体长度及真实源连通组分布在manifest。预声明docs/reasoning-trace-coverage-control.md，构造状态与实际训练状态分开记录。
