package training

import (
	"math"
	"testing"
	"tinygpt/internal/autograd"
	"tinygpt/internal/loss"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

func TestParallelBatchMatchesJointGraphGradients(t *testing.T) {
	m := smallModel(t)
	m.Config.Fused = true
	first := Example{IDs: []int{tokenizer.BOS, 2, 3, tokenizer.EOS}, Mask: []bool{false, false, true, true}, Weights: []float64{1, 1, 1, 8}}
	second := Example{IDs: []int{tokenizer.BOS, 3, 2, tokenizer.EOS}, Mask: []bool{false, false, true, true}, Weights: []float64{1, 1, 1, 8}}
	tape := &autograd.Tape{}
	a, err := m.Forward(tape, first.IDs[:3])
	if err != nil {
		t.Fatal(err)
	}
	c, err := m.Forward(tape, second.IDs[:3])
	if err != nil {
		t.Fatal(err)
	}
	la := tape.Add(tape.CrossEntropy(a[1], 3), tape.Scale(tape.CrossEntropy(a[2], tokenizer.EOS), 8))
	lb := tape.Add(tape.CrossEntropy(c[1], 2), tape.Scale(tape.CrossEntropy(c[2], tokenizer.EOS), 8))
	loss := tape.Scale(tape.Add(la, lb), 1.0/18)
	tape.Backward(loss)
	want := make([]float64, len(m.Parameters))
	data := make([]float64, len(m.Parameters))
	for i, p := range m.Parameters {
		want[i] = p.Grad
		data[i] = p.Data
	}
	for _, count := range []int{1, 2} {
		b, err := NewBatchTrainer(m, count)
		if err != nil {
			t.Fatal(err)
		}
		got, err := b.Gradients([]Example{first, second})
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
	left := Example{
		IDs: []int{tokenizer.BOS, 4, 2, tokenizer.EOS}, Mask: []bool{false, false, true, true},
		DecisionPos: 1, DecisionID: 2,
	}
	right := Example{
		IDs: []int{tokenizer.BOS, 3, 3, tokenizer.EOS}, Mask: []bool{false, false, true, true},
		DecisionPos: 1, DecisionID: 3,
	}
	tape := &autograd.Tape{}
	leftLogits, err := m.ForwardMasked(tape, left.IDs[:3], left.Mask[1:])
	if err != nil {
		t.Fatal(err)
	}
	rightLogits, err := m.ForwardMasked(tape, right.IDs[:3], right.Mask[1:])
	if err != nil {
		t.Fatal(err)
	}
	leftLM, err := model.MaskedLoss(tape, leftLogits, left.IDs[1:], left.Mask[1:])
	if err != nil {
		t.Fatal(err)
	}
	rightLM, err := model.MaskedLoss(tape, rightLogits, right.IDs[1:], right.Mask[1:])
	if err != nil {
		t.Fatal(err)
	}
	ranking, err := loss.CounterfactualRankingLoss(tape, leftLogits[1], rightLogits[1], left.DecisionID, right.DecisionID, CounterfactualRankingMargin)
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
		batch, err := NewBatchTrainer(m, workerCount)
		if err != nil {
			t.Fatal(err)
		}
		selected := []Example{left, right}
		if workerCount == 2 {
			selected = append(selected, left, right)
		}
		gotLoss, err := batch.CounterfactualPairGradients(selected, rankingWeight)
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

func smallModel(t *testing.T) *model.GPT {
	t.Helper()
	m, err := model.NewGPT(model.Config{VocabSize: 5, Context: 4, Dim: 4, Heads: 2, Layers: 1}, 7)
	if err != nil {
		t.Fatal(err)
	}
	return m
}
