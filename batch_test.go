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

func TestCounterfactualPairBatchMatchesJointGraphGradients(t *testing.T) {
	m := smallModel(t)
	m.Config.Fused = true
	left := supervisedExample{
		ids: []int{BOS, 4, 2, EOS}, mask: []bool{false, false, true, true},
		decisionPos: 1, decisionID: 2,
	}
	right := supervisedExample{
		ids: []int{BOS, 3, 3, EOS}, mask: []bool{false, false, true, true},
		decisionPos: 1, decisionID: 3,
	}
	tape := &Tape{}
	leftLogits, err := m.ForwardMasked(tape, left.ids[:3], left.mask[1:])
	if err != nil {
		t.Fatal(err)
	}
	rightLogits, err := m.ForwardMasked(tape, right.ids[:3], right.mask[1:])
	if err != nil {
		t.Fatal(err)
	}
	leftLM, err := maskedLoss(tape, leftLogits, left.ids[1:], left.mask[1:])
	if err != nil {
		t.Fatal(err)
	}
	rightLM, err := maskedLoss(tape, rightLogits, right.ids[1:], right.mask[1:])
	if err != nil {
		t.Fatal(err)
	}
	ranking, err := counterfactualRankingLoss(tape, leftLogits[1], rightLogits[1], left.decisionID, right.decisionID, counterfactualRankingMargin)
	if err != nil {
		t.Fatal(err)
	}
	const rankingWeight = 0.1
	combined := tape.Add(tape.Add(leftLM, rightLM), tape.Scale(ranking, 2*rankingWeight))
	want := tape.Scale(combined, 0.5)
	tape.Backward(want)
	wantGrad := make([]float64, len(m.Parameters))
	data := make([]float64, len(m.Parameters))
	for i, p := range m.Parameters {
		wantGrad[i], data[i] = p.Grad, p.Data
	}
	for _, workerCount := range []int{1, 2} {
		batch, err := newBatchTrainer(m, workerCount)
		if err != nil {
			t.Fatal(err)
		}
		selected := []supervisedExample{left, right}
		if workerCount == 2 {
			selected = append(selected, left, right)
		}
		gotLoss, err := batch.counterfactualPairGradients(selected, rankingWeight)
		if err != nil {
			t.Fatal(err)
		}
		if math.Abs(gotLoss-want.Data) > 1e-12 {
			t.Fatalf("workers=%d batch loss=%g want=%g", workerCount, gotLoss, want.Data)
		}
		for i, p := range m.Parameters {
			if math.Abs(p.Grad-wantGrad[i]) > 1e-8 {
				t.Fatalf("workers=%d parameter %d gradient=%g want=%g", workerCount, i, p.Grad, wantGrad[i])
			}
			if p.Data != data[i] {
				t.Fatalf("workers=%d coordinator parameter %d changed", workerCount, i)
			}
		}
	}
}
