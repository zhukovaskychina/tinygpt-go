# 4K 上下文：当前实现与验证边界

用户选择的上限固定为 **4096 token**，本项目不把目标继续扩大。字符级 tokenizer 下，一个中文字符通常就是一个 token；BOS/EOS 也占位置。4096 是输入长度上限，与隐藏向量维度 32 是两个概念。

## 两条计算路径

- `-fused=false`：逐个标量记录计算图，最直观地学习链式法则。默认的小句实验用它；CLI 对超过 256 的上下文要求显式使用融合路径。
- `-fused`：使用相同模型和相同数学，矩阵乘法、LayerNorm、交叉熵和因果注意力改用融合运算反传。核心实现见 `fused.go`，仍是纯 Go、float64、标准库。

融合注意力遍历所有 `j <= i`，不是把 4096 缩成小窗口。只保存下三角注意力概率。4 个头、4096 token 的概率数组占用约 256 MiB；图中不再为每个注意力乘加生成单独节点。

矩阵反传使用 `dX=dY W^T`、`dW=X^T dY`。注意力反传依次计算 `dV`、Softmax 的 `dScore`，再计算 `dQ/dK`。两条路径已经对单层和双层模型比较全部 logits 和全部参数梯度。

## 真正执行过的 4096 检查

```powershell
$env:TINYGPT_TEST_4K='1'
& "$env:USERPROFILE\go\go1.27.2\bin\go.exe" test -run '^TestContext4096ForwardBackward$' -count=1 -v .
Remove-Item Env:TINYGPT_TEST_4K
```

`context4k_test.go` 使用完整 4096 输入，配置 D=16、4 头、1 层。只对最后一个位置求损失，检查最早位置和最后位置都获得梯度；再执行一次 Adam 更新。

本机一次实测：前向约 0.73 秒、反向约 1.94 秒、前向结束时 Go heap 约 403.7 MiB。后者是某一时刻的 Go heap 读数，不是完整进程峰值；更大维度、更多层、更多词表或不同机器会改变这些数字。原始输出保存在 `out/context4k-test.log`。

另已加载实际作文模型（D32、2 层、443 词表）测试完整 4096 输入：前向约 1.98 秒、反向约 7.24 秒，前向结束时 heap 约 1212.2 MiB；最早位置梯度范数约 0.0411。记录见 `out/essays-context4k-test.log`。复查时可另外设置 `$env:TINYGPT_TEST_CHECKPOINT='out/essays-demo-4k.json'`，运行后移除该环境变量。

## 训练和生成时怎么用

```powershell
.\run.ps1 train -data data/elementary/starter.txt -context 4096 -fused -dim 32 -heads 4 -layers 1 -steps 6000 -lr 0.003 -out out/elementary-4k.json
.\run.ps1 train -data data/essays/original.txt -context 4096 -fused -dim 32 -heads 4 -layers 2 -steps 1500 -lr 0.003 -out out/essays-demo-4k.json
```

checkpoint 记录 `context=4096` 和 `fused=true`；加载后自动使用相同配置。生成超过 4096 输入时只保留最近的 4096 个 token 作为计算窗口，原始输出前缀仍会保留。没有 KV Cache，每生成一个 token 都重算当前窗口。

## 哪些能力尚未由这个实验证明

入门问答和短作文样本远短于 4096；把最大上下文设成 4096，不会自动训练到所有位置的语义使用方法。这里使用可学习的绝对位置 Embedding，短样本未覆盖的后部位置仍缺乏训练。

因此目前验证的是 **4096 长度的实际前向、反向和全窗口梯度传播**，不能据此声称模型已经学会 4K 历史记忆、多轮对话或从长材料中可靠找答案。后续要用真实长样本/拼接多轮样本覆盖这些位置，并单独测远距离检索、干扰文本和多轮引用的正确率。

小学问答正确、小学风格短文可读、4K 长历史理解，是三个分别需要证据的指标。本次先交付前两项的教学模型和第三项的可运行计算实现。
