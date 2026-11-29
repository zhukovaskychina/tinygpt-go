package model

import (
	"math"
	"testing"
	"tinygpt/internal/autograd"
	"tinygpt/internal/optim"
	"tinygpt/internal/tokenizer"
)

func TestMaskedTrainingMatchesSelectedFullLossGradients(t *testing.T) {
	m := smallModel(t)
	m.Config.Fused = true
	input, target := []int{tokenizer.BOS, 2, 3}, []int{2, 3, tokenizer.EOS}
	mask := []bool{false, true, true}
	a := &autograd.Tape{}
	full, err := m.Forward(a, input)
	if err != nil {
		t.Fatal(err)
	}
	loss := a.Scale(a.Add(a.CrossEntropy(full[1], target[1]), a.CrossEntropy(full[2], target[2])), .5)
	a.Backward(loss)
	want := make([]float64, len(m.Parameters))
	for i, p := range m.Parameters {
		want[i] = p.Grad
	}
	m.ZeroGrad()
	b := &autograd.Tape{}
	selected, err := m.ForwardMasked(b, input, mask)
	if err != nil {
		t.Fatal(err)
	}
	if selected[0] != nil {
		t.Fatal("non-answer position should skip vocabulary projection")
	}
	masked, err := MaskedLoss(b, selected, target, mask)
	if err != nil {
		t.Fatal(err)
	}
	if math.Abs(masked.Data-loss.Data) > 1e-12 {
		t.Fatal("loss mismatch")
	}
	b.Backward(masked)
	for i, p := range m.Parameters {
		if math.Abs(p.Grad-want[i]) > 1e-8 {
			t.Fatalf("gradient %d: got=%g want=%g", i, p.Grad, want[i])
		}
	}
}

func TestMaskedTrainingRejectsEmptySupervision(t *testing.T) {
	m := smallModel(t)
	if _, err := m.TrainStepMasked([]int{tokenizer.BOS, 2}, []int{2, tokenizer.EOS}, []bool{false, false}, optim.NewAdam(m.Parameters, .01)); err == nil {
		t.Fatal("empty mask accepted")
	}
}

func TestWeightedSupervisionMatchesIndependentFullGradients(t *testing.T) {
	m := smallModel(t)
	m.Config.Fused = true
	input, target, mask := []int{tokenizer.BOS, 2, 3}, []int{2, 3, tokenizer.EOS}, []bool{false, true, true}
	a := &autograd.Tape{}
	logits, err := m.Forward(a, input)
	if err != nil {
		t.Fatal(err)
	}
	wantLoss := a.Scale(a.Add(a.CrossEntropy(logits[1], 3), a.Scale(a.CrossEntropy(logits[2], tokenizer.EOS), 8)), 1.0/9)
	a.Backward(wantLoss)
	want := make([]float64, len(m.Parameters))
	for i, p := range m.Parameters {
		want[i] = p.Grad
	}
	m.ZeroGrad()
	b := &autograd.Tape{}
	selected, err := m.ForwardMasked(b, input, mask)
	if err != nil {
		t.Fatal(err)
	}
	loss, err := WeightedMaskedLoss(b, selected, target, mask, []float64{1, 1, 8})
	if err != nil {
		t.Fatal(err)
	}
	if math.Abs(loss.Data-wantLoss.Data) > 1e-12 {
		t.Fatal("weighted loss mismatch")
	}
	b.Backward(loss)
	for i, p := range m.Parameters {
		if math.Abs(p.Grad-want[i]) > 1e-8 {
			t.Fatalf("weighted gradient %d", i)
		}
	}
	if _, err := WeightedMaskedLoss(b, selected, target, mask, []float64{1, 1, 0}); err == nil {
		t.Fatal("zero supervised weight accepted")
	}
}
