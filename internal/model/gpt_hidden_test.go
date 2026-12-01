package model

import (
	"testing"

	"tinygpt/internal/autograd"
	"tinygpt/internal/tokenizer"
)

func TestHiddenMatchesForwardLogits(t *testing.T) {
	tok := tokenizer.NewTokenizer("甲乙丙")
	m, err := NewGPT(Config{VocabSize: tok.Size(), Context: 8, Dim: 4, Heads: 2, Layers: 1, Fused: true}, 42)
	if err != nil {
		t.Fatal(err)
	}
	ids := []int{tokenizer.BOS, 2, 3, 4}
	hidden, err := m.Hidden(ids)
	if err != nil {
		t.Fatal(err)
	}
	logits, err := m.Forward(&autograd.Tape{}, ids)
	if err != nil {
		t.Fatal(err)
	}
	if len(hidden) != len(ids) {
		t.Fatalf("hidden rows %d != %d", len(hidden), len(ids))
	}
	for pos := range hidden {
		got := autograd.Linear(&autograd.Tape{}, hidden[pos], m.Head)
		if len(got) != len(logits[pos]) {
			t.Fatalf("pos %d logits width %d != %d", pos, len(got), len(logits[pos]))
		}
		for i := range got {
			if got[i].Data != logits[pos][i].Data {
				t.Fatalf("pos %d logit %d: hidden projection %g != forward %g", pos, i, got[i].Data, logits[pos][i].Data)
			}
		}
	}
}
