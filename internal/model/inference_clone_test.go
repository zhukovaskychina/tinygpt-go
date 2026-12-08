package model

import (
	"slices"
	"testing"
)

func TestDecoderCloneContinuesIdentically(t *testing.T) {
	m, err := NewGPT(Config{VocabSize: 9, Context: 16, Dim: 8, Heads: 2, Layers: 2, Fused: true}, 42)
	if err != nil {
		t.Fatal(err)
	}
	base := NewDecoder(m)
	for _, id := range []int{1, 2, 3} {
		if _, err := base.Next(id); err != nil {
			t.Fatal(err)
		}
	}
	clone := base.Clone()
	gotBase, err := base.Next(4)
	if err != nil {
		t.Fatal(err)
	}
	gotClone, err := clone.Next(4)
	if err != nil {
		t.Fatal(err)
	}
	if !slices.Equal(gotBase, gotClone) {
		t.Fatal("clone diverged from the decoder it copied")
	}
	if want := []int{1, 2, 3, 4}; !slices.Equal(clone.Tokens(), want) {
		t.Fatalf("clone tokens = %v, want %v", clone.Tokens(), want)
	}
}
