package model

import (
	"math"
	"testing"
	"tinygpt/internal/autograd"
)

func TestDecoderTraceMatchesForward(t *testing.T) {
	for _, variant := range []struct{ gelu, alibi bool }{{}, {true, false}, {false, true}} {
		m, err := NewGPT(Config{VocabSize: 9, Context: 8, Dim: 8, Heads: 2, Layers: 2, Fused: true, GELU: variant.gelu, ALiBi: variant.alibi}, 42)
		if err != nil {
			t.Fatal(err)
		}
		ids := []int{0, 3, 5, 2}
		want, err := m.Forward(&autograd.Tape{}, ids)
		if err != nil {
			t.Fatal(err)
		}
		plain, traced := NewDecoder(m), NewDecoder(m)
		for pos, id := range ids {
			before := m.Parameters[0].Data
			got, trace, err := traced.TraceNext(id)
			if err != nil {
				t.Fatal(err)
			}
			other, err := plain.Next(id)
			if err != nil {
				t.Fatal(err)
			}
			for j, value := range got {
				if value != other[j] || math.Abs(value-want[pos][j].Data) > 1e-12 {
					t.Fatalf("logit mismatch pos=%d id=%d", pos, j)
				}
			}
			if trace.Position != pos || len(trace.Blocks) != 2 || len(trace.Embedding) != 8 || len(trace.FinalNorm) != 8 {
				t.Fatal("invalid trace dimensions")
			}
			for _, block := range trace.Blocks {
				if len(block.Input) != 8 || len(block.Q) != 8 || len(block.FFNActivated) != 32 || len(block.Output) != 8 || len(block.Attention) != 2 {
					t.Fatal("invalid block shapes")
				}
				for _, head := range block.Attention {
					if len(head) != pos+1 {
						t.Fatal("attention includes future or missing positions")
					}
					sum := 0.0
					for _, p := range head {
						if p < 0 || p > 1 {
							t.Fatal("invalid probability")
						}
						sum += p
					}
					if math.Abs(sum-1) > 1e-12 {
						t.Fatal("attention is not normalized")
					}
				}
				for j := range block.Input {
					if math.Abs(block.AfterAttention[j]-block.Input[j]-block.AttentionProjected[j]) > 1e-12 {
						t.Fatal("attention residual mismatch")
					}
					if math.Abs(block.Output[j]-block.AfterAttention[j]-block.FFNProjected[j]) > 1e-12 {
						t.Fatal("FFN residual mismatch")
					}
				}
			}
			trace.Blocks[0].K[0] = 1e10 // snapshots must not alias the KV cache
			if m.Parameters[0].Data != before {
				t.Fatal("trace changed model weights")
			}
		}
	}
}

func TestDecoderTraceRejectsInvalidInput(t *testing.T) {
	m, _ := NewGPT(Config{VocabSize: 3, Context: 1, Dim: 2, Heads: 1, Layers: 1}, 1)
	d := NewDecoder(m)
	if _, _, err := d.TraceNext(-1); err == nil {
		t.Fatal("invalid token accepted")
	}
	if _, _, err := d.TraceNext(0); err != nil {
		t.Fatal(err)
	}
	if _, _, err := d.TraceNext(1); err == nil {
		t.Fatal("context overflow accepted")
	}
}
