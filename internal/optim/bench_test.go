package optim

import (
	"math/rand"
	"testing"

	"tinygpt/internal/autograd"
)

// BenchmarkAdamStep 模拟真实情况：约一成的参数有梯度，其余为零。
func BenchmarkAdamStep(b *testing.B) {
	n := 493568
	params := make([]*autograd.Value, n)
	rng := rand.New(rand.NewSource(42))
	for i := range params {
		params[i] = &autograd.Value{Data: rng.NormFloat64() * 0.08}
		if i%10 == 0 {
			params[i].Grad = rng.NormFloat64() * 0.01
		}
	}
	a := NewAdam(params, 0.0003)
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		if err := a.Step(); err != nil {
			b.Fatal(err)
		}
	}
}
