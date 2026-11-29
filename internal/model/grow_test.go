package model

import (
	"math"
	"testing"
	"tinygpt/internal/autograd"
	"tinygpt/internal/tokenizer"
)

func TestExplicitLayerGrowthPreservesLogitsAndCanLearn(t *testing.T) {
	old := smallModel(t)
	old.Config.Fused = true
	config := old.Config
	config.Layers++
	grown, err := NewGPT(config, 42)
	if err != nil {
		t.Fatal(err)
	}
	if err = GrowOneLayer(old, grown); err != nil {
		t.Fatal(err)
	}
	ids := []int{tokenizer.BOS, 2, 3}
	want, err := old.Forward(&autograd.Tape{}, ids)
	if err != nil {
		t.Fatal(err)
	}
	tape := &autograd.Tape{}
	got, err := grown.Forward(tape, ids)
	if err != nil {
		t.Fatal(err)
	}
	for i := range got {
		for j := range got[i] {
			if math.Abs(got[i][j].Data-want[i][j].Data) > 1e-12 {
				t.Fatal("growth changed function")
			}
		}
	}
	tape.Backward(tape.CrossEntropy(got[2], tokenizer.EOS))
	norm := 0.0
	added := grown.Blocks[len(old.Blocks)]
	for _, w := range []autograd.Matrix{added.Out, added.Proj} {
		for _, row := range w {
			for _, p := range row {
				norm += math.Abs(p.Grad)
			}
		}
	}
	if norm == 0 {
		t.Fatal("new identity layer cannot learn")
	}
	wrong := config
	wrong.Dim *= 2
	bad, err := NewGPT(wrong, 42)
	if err != nil {
		t.Fatal(err)
	}
	if err = GrowOneLayer(old, bad); err == nil {
		t.Fatal("dimension mismatch accepted")
	}
}
