package autograd

import "math"

// Value 是一个标量和它的梯度：Grad = dLoss/dData。
// 标量运算最多有两个输入，因此记录两个父节点和两个局部导数。
type Value struct {
	Data, Grad float64
	parents    [2]*Value
	local      [2]float64
	backward   func() // 融合运算一次反传整个向量；标量路径仍只用 parents/local。
}

// Tape 按前向执行顺序记录运算。参数是叶节点，可以被多条路径共享。
type Tape struct {
	Nodes []*Value
	Fused bool
}

func (t *Tape) node(data float64, a, b *Value, da, db float64) *Value {
	out := &Value{Data: data, parents: [2]*Value{a, b}, local: [2]float64{da, db}}
	t.Nodes = append(t.Nodes, out)
	return out
}

func (t *Tape) Add(a, b *Value) *Value               { return t.node(a.Data+b.Data, a, b, 1, 1) }
func (t *Tape) Mul(a, b *Value) *Value               { return t.node(a.Data*b.Data, a, b, b.Data, a.Data) }
func (t *Tape) Scale(a *Value, c float64) *Value     { return t.node(a.Data*c, a, nil, c, 0) }
func (t *Tape) AddScalar(a *Value, c float64) *Value { return t.node(a.Data+c, a, nil, 1, 0) }
func (t *Tape) Exp(a *Value) *Value {
	out := math.Exp(a.Data)
	return t.node(out, a, nil, out, 0)
}
func (t *Tape) Log(a *Value) *Value { return t.node(math.Log(a.Data), a, nil, 1/a.Data, 0) }
func (t *Tape) Pow(a *Value, p float64) *Value {
	return t.node(math.Pow(a.Data, p), a, nil, p*math.Pow(a.Data, p-1), 0)
}
func (t *Tape) ReLU(a *Value) *Value {
	if a.Data > 0 {
		return t.node(a.Data, a, nil, 1, 0)
	}
	return t.node(0, a, nil, 0, 0)
}

// geluCDF is the normal CDF used by the exact x*Phi(x) activation in both paths.
func GeluCDF(x float64) float64 {
	return 0.5 * (1 + math.Erf(x/math.Sqrt2))
}

func (t *Tape) GELU(a *Value) *Value {
	x := a.Data
	cdf := GeluCDF(x)
	pdf := math.Exp(-0.5*x*x) / math.Sqrt(2*math.Pi)
	return t.node(x*cdf, a, nil, cdf+x*pdf, 0)
}

// Backward 逆序使用链式法则：dL/da += dL/dout * dout/da。
// 必须 +=：同一 token 的 Embedding、残差分支和 x*x 都可能共享父节点。
// 中间节点在这里清零；参数梯度由 GPT.ZeroGrad 在每个训练步之前清零。
func (t *Tape) Backward(loss *Value) {
	for _, v := range t.Nodes {
		v.Grad = 0
	}
	loss.Grad = 1
	for i := len(t.Nodes) - 1; i >= 0; i-- {
		v := t.Nodes[i]
		if v.backward != nil {
			v.backward()
			continue
		}
		for j, parent := range v.parents {
			if parent != nil {
				parent.Grad += v.Grad * v.local[j]
			}
		}
	}
}

func (t *Tape) Dot(a, b []*Value) *Value {
	sum := &Value{}
	for i := range a {
		sum = t.Add(sum, t.Mul(a[i], b[i]))
	}
	return sum
}

func (t *Tape) SumExpShifted(logits []*Value) ([]*Value, *Value, float64) {
	maxValue := logits[0].Data
	for _, v := range logits {
		maxValue = math.Max(maxValue, v.Data)
	}
	exps, sum := make([]*Value, len(logits)), &Value{}
	for i, v := range logits {
		exps[i] = t.Exp(t.AddScalar(v, -maxValue))
		sum = t.Add(sum, exps[i])
	}
	return exps, sum, maxValue
}

func (t *Tape) Softmax(logits []*Value) []*Value {
	exps, sum, _ := t.SumExpShifted(logits)
	inv := t.Pow(sum, -1)
	for i := range exps {
		exps[i] = t.Mul(exps[i], inv)
	}
	return exps
}

// CrossEntropy = log(sum(exp(logits))) - logits[target]。
// 减去最大 logit 避免 exp 溢出；不先计算概率再取 log，避免概率下溢。
func (t *Tape) CrossEntropy(logits []*Value, target int) *Value {
	if t.Fused {
		return FusedCrossEntropy(t, logits, target)
	}
	_, sum, shift := t.SumExpShifted(logits)
	return t.Add(t.AddScalar(t.Log(sum), shift), t.Scale(logits[target], -1))
}

type Matrix [][]*Value

// linear: [C] × [C,O] → [O]。循环中的乘、加都会进入同一张计算图。
func Linear(t *Tape, x []*Value, w Matrix) []*Value {
	if t.Fused {
		return FusedLinear(t, x, w)
	}
	out := make([]*Value, len(w[0]))
	for j := range out {
		sum := &Value{}
		for i := range x {
			sum = t.Add(sum, t.Mul(x[i], w[i][j]))
		}
		out[j] = sum
	}
	return out
}

func AddVectors(t *Tape, a, b []*Value) []*Value {
	out := make([]*Value, len(a))
	for i := range out {
		out[i] = t.Add(a[i], b[i])
	}
	return out
}

// layerNorm 对一个 token 的 C 个特征归一化；gamma、beta 也是可训练参数。
func LayerNorm(t *Tape, x, gamma, beta []*Value) []*Value {
	if t.Fused {
		return FusedLayerNorm(t, x, gamma, beta)
	}
	mean := &Value{}
	for _, v := range x {
		mean = t.Add(mean, v)
	}
	mean = t.Scale(mean, 1/float64(len(x)))
	centered, variance := make([]*Value, len(x)), &Value{}
	for i, v := range x {
		centered[i] = t.Add(v, t.Scale(mean, -1))
		variance = t.Add(variance, t.Mul(centered[i], centered[i]))
	}
	variance = t.AddScalar(t.Scale(variance, 1/float64(len(x))), 1e-5)
	invStd := t.Pow(variance, -0.5)
	out := make([]*Value, len(x))
	for i := range out {
		out[i] = t.Add(t.Mul(t.Mul(centered[i], invStd), gamma[i]), beta[i])
	}
	return out
}

// Finite reports whether x is a real, non-overflowed float.
func Finite(x float64) bool { return !math.IsNaN(x) && !math.IsInf(x, 0) }
