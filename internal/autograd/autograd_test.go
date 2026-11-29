package autograd

import (
	"math"
	"testing"
)

// 错误地覆盖共享分支梯度，或漏掉某条链式法则路径，都会使本测试失败。
func TestBackwardAccumulatesSharedPaths(t *testing.T) {
	tape := &Tape{}
	x, y := &Value{Data: 2}, &Value{Data: -3}
	xy := tape.Mul(x, y)
	loss := tape.Add(tape.Mul(xy, xy), x) // L=(xy)^2+x; dL/dx=37, dL/dy=-24
	tape.Backward(loss)
	if loss.Data != 38 || x.Grad != 37 || y.Grad != -24 {
		t.Fatalf("loss=%g dx=%g dy=%g; want 38,37,-24", loss.Data, x.Grad, y.Grad)
	}
}

// 用独立数值差分检查 Exp/Log/Pow/ReLU 的组合反传。
func TestElementaryGradients(t *testing.T) {
	x := &Value{Data: 0.7}
	compute := func() (*Tape, *Value) {
		tape := &Tape{}
		y := tape.Log(tape.AddScalar(tape.Exp(x), 1))
		y = tape.Add(y, tape.Pow(tape.AddScalar(tape.Mul(x, x), 1), -0.5))
		return tape, tape.Add(y, tape.ReLU(x))
	}
	tape, loss := compute()
	tape.Backward(loss)
	want := finiteDifference(x, func() float64 { _, v := compute(); return v.Data })
	if math.Abs(x.Grad-want) > 1e-7 {
		t.Fatalf("gradient=%g numerical=%g", x.Grad, want)
	}
}

func TestCrossEntropyIsStableAndHasCorrectGradient(t *testing.T) {
	tape := &Tape{}
	a, b := &Value{Data: 1000}, &Value{Data: 1001}
	loss := tape.CrossEntropy([]*Value{a, b}, 1)
	tape.Backward(loss)
	if math.Abs(loss.Data-0.31326168751822286) > 1e-10 || math.Abs(a.Grad-0.2689414213699951) > 1e-10 || math.Abs(b.Grad+0.2689414213699951) > 1e-10 {
		t.Fatalf("loss=%g da=%g db=%g", loss.Data, a.Grad, b.Grad)
	}
}

func finiteDifference(p *Value, f func() float64) float64 {
	original := p.Data
	const eps = 1e-5
	p.Data = original + eps
	plus := f()
	p.Data = original - eps
	minus := f()
	p.Data = original
	return (plus - minus) / (2 * eps)
}
