package model

import (
	"math"
	"testing"
	"tinygpt/internal/autograd"
	"tinygpt/internal/tokenizer"
)

// 标量路径已经通过独立有限差分；融合路径必须产生相同的前向和反向结果。
func TestFusedGPTMatchesScalarForwardAndBackward(t *testing.T) {
	for _, layers := range []int{1, 2} {
		config := Config{VocabSize: 7, Context: 5, Dim: 8, Heads: 2, Layers: layers}
		scalar, err := NewGPT(config, 17)
		if err != nil {
			t.Fatal(err)
		}
		config.Fused = true
		fused, err := NewGPT(config, 17)
		if err != nil {
			t.Fatal(err)
		}
		input, target := []int{tokenizer.BOS, 2, 3, 2, 4}, []int{2, 3, 2, 4, tokenizer.EOS}
		a, b := &autograd.Tape{}, &autograd.Tape{}
		x, _ := scalar.Forward(a, input)
		y, _ := fused.Forward(b, input)
		for i := range x {
			for j := range x[i] {
				if math.Abs(x[i][j].Data-y[i][j].Data) > 1e-10 {
					t.Fatal("forward mismatch")
				}
			}
		}
		la, lb := SequenceLoss(a, x, target), SequenceLoss(b, y, target)
		a.Backward(la)
		b.Backward(lb)
		for i, p := range scalar.Parameters {
			g := fused.Parameters[i].Grad
			if math.Abs(p.Grad-g) > 1e-8 {
				t.Fatalf("layers=%d parameter=%d scalar=%g fused=%g", layers, i, p.Grad, g)
			}
		}
		if len(b.Nodes) >= len(a.Nodes)/2 {
			t.Fatalf("fusion did not reduce graph: %d vs %d", len(b.Nodes), len(a.Nodes))
		}
	}
}

func TestFusedGPTCannotReadFuture(t *testing.T) {
	m := smallModel(t)
	m.Config.Fused = true
	a, _ := m.Forward(&autograd.Tape{}, []int{tokenizer.BOS, 2, 3, 4})
	b, _ := m.Forward(&autograd.Tape{}, []int{tokenizer.BOS, 2, 4, 2})
	for i := 0; i < 2; i++ {
		for j := range a[i] {
			if a[i][j].Data != b[i][j].Data {
				t.Fatal("future token leaked")
			}
		}
	}
}
