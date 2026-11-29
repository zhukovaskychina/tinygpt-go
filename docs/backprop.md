# 从一个数字，到 GPT 的前向和反向传播

## 1. 一个 Value 保存什么

```go
type Value struct {
    Data, Grad float64
    parents    [2]*Value
    local      [2]float64
}
```

- `Data`：前向算出的数值。
- `Grad`：最终损失对这个数值的导数，即 `dL/dData`。
- `parents`：这次运算读取的输入。
- `local`：输出对各输入的局部导数。

例如 `z = x*y`，前向得到 `z.Data = x.Data*y.Data`，同时记住：`dz/dx = y.Data`，`dz/dy = x.Data`。这两个局部导数使用前向时的参数值，所以参数只能在反向完成后更新。

## 2. 为什么反向时乘一下、加一下

假设后续计算已经告诉我们 `dL/dz`，那么链式法则给出：

```text
dL/dx += dL/dz * dz/dx
dL/dy += dL/dz * dz/dy
```

`Tape.Backward` 就是这两行的通用实现：把最终 loss 的梯度设为 1，沿前向运算的相反顺序，把梯度乘上局部导数，再累加到父节点。

这里必须累加。例如 `L=(x*y)^2+x`，取 `x=2,y=-3`：

```text
u=x*y=-6
L=u*u+x=38
dL/du=2*u=-12
dL/dx=(-12)*(-3)+1=37
dL/dy=(-12)*2=-24
```

同一个 `u` 同时是乘法的两个输入；`x` 又从直接相加和乘法两条路径影响损失。覆盖梯度会丢掉其中一条路径。`TestBackwardAccumulatesSharedPaths` 检查这个例子。

## 3. GPT 的前向计算

设序列有 T 个 token，隐藏维度 C=16。

1. `token[id] + position[pos]`：每个 token 得到 16 个数字，整个序列为 `[T,16]`。
2. 对每个位置做 LayerNorm，乘上 Q、K、V 的权重。
3. 分成 4 个头，每个头有 4 个数字。
4. 位置 pos 的 Query 只和 `0..pos` 的 Key 做点积，除以 `sqrt(4)`，再 Softmax。
5. 用注意力权重汇总相应 Value。拼接四个头，投影后加回原输入。
6. 再做 LayerNorm，经过 `16→64→16` 的 FFN（ReLU），再加一次残差。
7. 最终 LayerNorm，再乘词表投影矩阵，得到 `[T,V]` 的 logits。

代码中的每一步都调用同一个 Tape 的基本运算，因此自然连成一张大计算图。LayerNorm 的均值、方差和逆平方根也在图里，会反传；Embedding 查表返回真实参数节点，因此同一字符在多个位置出现时会累加到同一行参数。

## 4. 损失怎样回到 Embedding

在每个位置，标签是下一个 token。损失是：

```text
L_pos = log(sum(exp(logits))) - logits[target]
L = 所有位置 L_pos 的平均
```

计算时先减去最大 logit，避免指数溢出。对一个位置来说，交叉熵对 logit 的导数为 `p[i] - 1(i==target)`；程序无需写死这个结果，它由 Exp、Log、加法等节点的局部导数组合得到。

反传按相反顺序经过词表投影、FFN、残差、注意力、LayerNorm，最终得到每个被使用参数的 `Grad`。本 Demo 的参数包括 token/位置 Embedding、所有线性矩阵，以及 LayerNorm 的 gamma/beta。

这时梯度只是“建议往哪里调整”。`Adam.Step()` 根据梯度与历史动量更新参数的 `Data`，不会直接把梯度当作新的参数值。这里还把全局梯度范数裁剪到 1，降低过大梯度对小模型训练的影响。

## 5. 如何知道反传写对了

反传给出一个参数的梯度 g。独立修改该参数，再执行前向：

```text
g_numeric = (Loss(theta+epsilon)-Loss(theta-epsilon))/(2*epsilon)
```

`TestGPTGradientMatchesFiniteDifferences` 对小模型的全部参数检查这个近似值。它能发现漏掉某条路径、把矩阵下标写反、忘记 Softmax/归一化反传等错误。ReLU 在零点不可导，因此测试采用固定种子和很小的扰动，避开该边界。

## 6. GoLand 建议断点

1. `GPT.Forward` 的 `x[pos]`：看一个 token 的 16 个输入数字。
2. `scores` 与 `attention`：看当前位置可以读取哪些历史位置。
3. `Tape.CrossEntropy`：看正确 token 的分数怎样形成损失。
4. `Tape.Backward` 的 `parent.Grad += ...`：逐项观察链式法则。
5. `Adam.Step` 的 `p.Data -= ...`：看权重真正发生变化。

先用 `train -steps 1` 单步调试，再跑 800 步观察效果。生成时走同一套前向计算，但不调用 Backward 或 Adam；最终输出是从模型 logits 采样得到的，不是查表返回训练句子。

## 7. 4K 为什么需要融合反传

`Value` 还可记录一个 `backward func()`，`Tape` 在逆序时先执行这个回调。标量教学路径仍使用前面讲的两个父节点与局部导数；`-fused` 路径只为输出保留 Value，再由回调一次性传播整组梯度。

例如融合线性层前向直接算 `Y=XW`，反向循环执行 `dX += dY W^T` 和 `dW += X^T dY`。融合注意力把 Q/K/V 的数值和下三角 Softmax 概率缓存下来，反向按公式回到原来的 Q/K/V 节点。所有参数仍由同一个 Adam 更新。

这样减少的是图节点和调度开销，并没有缩小注意力窗口或改变目标函数。`TestFusedGPTMatchesScalarForwardAndBackward` 对两条路径逐参数比较；完整 4096 检查见 `docs/context4k.md`。
