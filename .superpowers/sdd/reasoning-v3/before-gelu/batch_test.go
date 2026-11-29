package main

import (
	"math"
	"testing"
)

func TestParallelBatchMatchesJointGraphGradients(t *testing.T) {
	m := smallModel(t)
	m.Config.Fused = true
	first := supervisedExample{ids: []int{BOS, 2, 3, EOS}, mask: []bool{false, false, true, true}, weights: []float64{1, 1, 1, 8}}
	second := supervisedExample{ids: []int{BOS, 3, 2, EOS}, mask: []bool{false, false, true, true}, weights: []float64{1, 1, 1, 8}}
	tape := &Tape{}
	a, err := m.Forward(tape, first.ids[:3])
	if err != nil {
		t.Fatal(err)
	}
	c, err := m.Forward(tape, second.ids[:3])
	if err != nil {
		t.Fatal(err)
	}
	la := tape.Add(tape.CrossEntropy(a[1], 3), tape.Scale(tape.CrossEntropy(a[2], EOS), 8))
	lb := tape.Add(tape.CrossEntropy(c[1], 2), tape.Scale(tape.CrossEntropy(c[2], EOS), 8))
	loss := tape.Scale(tape.Add(la, lb), 1.0/18)
	tape.Backward(loss)
	want := make([]float64, len(m.Parameters))
	data := make([]float64, len(m.Parameters))
	for i, p := range m.Parameters {
		want[i] = p.Grad
		data[i] = p.Data
	}
	for _, count := range []int{1, 2} {
		b, err := newBatchTrainer(m, count)
		if err != nil {
			t.Fatal(err)
		}
		got, err := b.gradients([]supervisedExample{first, second})
		if err != nil {
			t.Fatal(err)
		}
		if math.Abs(got-loss.Data) > 1e-12 {
			t.Fatal("batch loss mismatch")
		}
		for i, p := range m.Parameters {
			if math.Abs(p.Grad-want[i]) > 1e-8 {
				t.Fatalf("worker=%d gradient=%d", count, i)
			}
			if p.Data != data[i] {
				t.Fatal("worker changed coordinator weights")
			}
		}
	}
}
