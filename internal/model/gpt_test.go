package model

import (
	"math"
	"testing"
	"tinygpt/internal/autograd"
	"tinygpt/internal/optim"
	"tinygpt/internal/tokenizer"
)

func smallModel(t *testing.T) *GPT {
	t.Helper()
	m, err := NewGPT(Config{VocabSize: 5, Context: 4, Dim: 4, Heads: 2, Layers: 1}, 7)
	if err != nil {
		t.Fatal(err)
	}
	return m
}

// 遗漏 Softmax、LayerNorm、矩阵乘法或共享参数中的反传，会破坏数值差分。
func TestGPTGradientMatchesFiniteDifferences(t *testing.T) {
	m := smallModel(t)
	input, target := []int{tokenizer.BOS, 2, 3}, []int{2, 3, tokenizer.EOS}
	compute := func() (*autograd.Tape, *autograd.Value) {
		tape := &autograd.Tape{}
		logits, err := m.Forward(tape, input)
		if err != nil {
			t.Fatal(err)
		}
		return tape, SequenceLoss(tape, logits, target)
	}
	m.ZeroGrad()
	tape, loss := compute()
	tape.Backward(loss)
	for i, p := range m.Parameters {
		numerical := finiteDifference(p, func() float64 { _, loss := compute(); return loss.Data })
		if math.Abs(p.Grad-numerical) > 1e-6+1e-4*math.Abs(numerical) {
			t.Fatalf("parameter %d: backward=%g numerical=%g", i, p.Grad, numerical)
		}
	}
}

func TestGPTCannotReadFutureTokens(t *testing.T) {
	m := smallModel(t)
	a, _ := m.Forward(&autograd.Tape{}, []int{tokenizer.BOS, 2, 3, 4})
	b, _ := m.Forward(&autograd.Tape{}, []int{tokenizer.BOS, 2, 4, 2})
	for pos := 0; pos < 2; pos++ {
		for id := range a[pos] {
			if a[pos][id].Data != b[pos][id].Data {
				t.Fatal("future tokens changed prefix logits")
			}
		}
	}
	if a[3][2].Data == b[3][2].Data {
		t.Fatal("fixture must also change a later output")
	}
}

func TestGPTCanOverfitOneChineseSequence(t *testing.T) {
	tok := tokenizer.NewTokenizer("我爱学习")
	m, err := NewGPT(Config{VocabSize: tok.Size(), Context: 8, Dim: 8, Heads: 2, Layers: 1}, 42)
	if err != nil {
		t.Fatal(err)
	}
	ids, _ := tok.Encode("我爱学习")
	input, target := append([]int{tokenizer.BOS}, ids...), append(append([]int{}, ids...), tokenizer.EOS)
	opt := optim.NewAdam(m.Parameters, .01)
	initial, err := m.TrainStep(input, target, opt)
	if err != nil {
		t.Fatal(err)
	}
	final := initial
	for i := 0; i < 100; i++ {
		final, err = m.TrainStep(input, target, opt)
		if err != nil {
			t.Fatal(err)
		}
	}
	if final > .15 || final >= initial*.2 {
		t.Fatalf("loss did not fall enough: initial=%g final=%g", initial, final)
	}
	t.Logf("loss %.6f -> %.6f", initial, final)
}

func TestGPTRejectsInvalidConfigurationAndInput(t *testing.T) {
	if _, err := NewGPT(Config{VocabSize: 5, Context: 4, Dim: 5, Heads: 2, Layers: 1}, 1); err == nil {
		t.Fatal("non-divisible head size accepted")
	}
	m := smallModel(t)
	for _, ids := range [][]int{nil, {0, 1, 2, 3, 4}, {-1}, {5}} {
		if _, err := m.Forward(&autograd.Tape{}, ids); err == nil {
			t.Fatalf("accepted %v", ids)
		}
	}
}

func finiteDifference(p *autograd.Value, f func() float64) float64 {
	original := p.Data
	const eps = 1e-5
	p.Data = original + eps
	plus := f()
	p.Data = original - eps
	minus := f()
	p.Data = original
	return (plus - minus) / (2 * eps)
}
