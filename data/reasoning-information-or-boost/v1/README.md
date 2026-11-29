# OR-outside 采样权重诊断

本包不生成新问答。它从`reasoning-information-or-focus/v1`原始1792题训练集构建2944行采样视图：原有两个OR候选外类别各自复制为3个仅供采样器使用的category，其余6类不变。C7均匀选category时，OR-outside总抽样概率由2/8=25%提高为6/12=50%；肯定与否定问法仍各占3个类别。题面、答案、事实和场景均不变，`id`副本带有原始ID血缘。重复行不是新增独立样本。

开发640题按源文件原字节复制，不含复制行；封存留出未读取。category和复制标识只作训练元数据，不进入模型消息。训练与评分合同见manifest及`out/reasoning-expansion/information-or-boost-v1/`。
