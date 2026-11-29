# 可选精确 GELU 独立代码审核

结论：**规格 PASS，代码质量 PASS；无 Critical / Important / Minor 实质发现。** 只读审查计划、变更源文件及相关既有融合/解码/优化状态路径，验证限合成 fixture；未加载真实检查点做前向，未执行外部 C7 或新二进制训练，未改源码、数据或模型。

## 范围与实现核验

`before-gelu/manifest.json` SHA 为 `695eafb0a176209a28f73e7ef1a3e5836ded2795a2a6b0de4b9fd2c83a690aa8`。64个快照文件逐个 SHA 校验通过；相对该快照，既有文件仅7个声明的 owning files 改动。

- `autograd.go:46` 的 `0.5*(1+erf(x/sqrt(2)))` 与 `x*CDF` 为计划中的精确 GELU 公式，局部导数为 `CDF+x*PDF`。节点仅记录输入引用及局部导数，继续按 Tape 的 `+=` 共享梯度规则反传。
- `gpt.go:175` 的标量/融合路径共用激活选择，激活结果写入新切片，未覆盖 fusedLinear 闭包仍引用的 hidden 输出。参数分配、顺序、形状、初始化 RNG 和 LayerNorm/注意力均未改变。
- `inference.go:108` K/V 路径使用同一个 CDF，数学与训练前向一致；没有改变缓存位置、因果范围或滚窗重建逻辑。合成测试覆盖两层各位置、ALiBi 开/关、4096位置边界与多次滚窗。
- `Config.GELU` 默认 false 且 JSON 省略 false。checkpoint 只在 true 时保存 v4；加载要求 v4 与 GELU true 等价，旧 v1/2/3 拒绝激活。自定义 config 解码拒绝非规范大小写别名，不能用 `GELU` 等别名遮盖规范 true/false。既有严格 JSON 检查仍拒绝重复键；v4 保留字节回退和 ALiBi 两个独立模式。
- `model-init -activation keep|relu|gelu` 只选择配置；copy-weights 按原序复制数值，不复制 Adam。默认 keep、非法值拒绝、独占创建输出和负零数值保留均覆盖。train-chat 从 init 继承 GELU，继续校验其他配置与词表。优化状态仍先校验确切检查点 SHA；改变激活不能套用旧检查点的 moments。
- 词表扩展保留 Config，并从实际序列化 checkpoint 读取迁移版本；GELU 扩展产物及报告均为 v4，未将其冒充旧版本。

## 本次验证

实际执行：`C:/Users/zx187/go/go1.27.2/bin/go.exe test -count=1 -run '^TestGELU' -v .`，**7项全部 PASS**，Go 报告耗时1.348s。fixture 均在临时目录创建，包含：

- GELU 已知值、解析导数、有限差分及最大有限浮点输入；
- 两层标量/融合全部参数梯度、选定参数有限差分、所有位置 K/V logits，含 ALiBi；
- 4096位置完整/缓存末位对照、4097拒绝、多次贪心滚窗对照；
- 各 tokenizer/ALiBi 组合的旧版本与 v4、大小写别名遮盖拒绝；
- 相同种子逐参数初始化相同、复制权重逐 bit 相同、默认 keep/relu 转换和词表扩展；
- 旧 ReLU canonical v1/v2/v3 固定字节摘要、原4步模型/Adam golden，以及 GELU 合成4步与2+2步模型/状态字节一致。

根任务负责的全套 Go/vet、真实 C7 默认兼容和新独立二进制构建不在本报告的已执行验证范围；本次没有重复这些检查。

## 已考虑但不列为缺陷

选择 erf 公式而非 GPT-2 tanh 近似符合计划；“精确”指该公式分支，不表示无限精度浮点。新鲜随机 GELU 可通过 model-init 再 train-chat 使用，不需要新增默认训练开关。原 ReLU 模型仍按旧分支运行，未要求迁移旧模型。合成数值测试通过只验证实现与兼容，不证明 GELU 能提高大小成绩、排除容量问题或找到原失败根因。

审查代码摘要：`autograd.go` `65a7aff4…`、`gpt.go` `c7792e6c…`、`inference.go` `f9d84fa6…`、`checkpoint.go` `4604fcab…`、`model_init.go` `3a80a737…`、`chat_cli.go` `a3c9eb6a…`、`protocol_vocab.go` `ddd09be6…`、`gelu_test.go` `e0eb76ce…`。仅创建本审核文档。
