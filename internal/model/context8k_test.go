package model_test

import (
	"testing"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
	"tinygpt/internal/training"
)

func TestContext8192CheckpointRoundTripAndLimit(t *testing.T) {
	tok := tokenizer.NewTokenizer("问答：甲乙\n")
	cfg := model.Config{VocabSize: tok.Size(), Context: 8192, Dim: 4, Heads: 1, Layers: 1, Fused: true, GELU: true}
	m, err := model.NewGPT(cfg, 42)
	if err != nil {
		t.Fatalf("8192 context must be supported: %v", err)
	}
	if len(m.Position) != 8192 || len(m.Parameters) != 33048 {
		t.Fatalf("unexpected position/parameter inventory: %d/%d", len(m.Position), len(m.Parameters))
	}
	b, err := training.CheckpointBytes(m, tok)
	if err != nil {
		t.Fatal(err)
	}
	loaded, restored, err := training.LoadCheckpointBytes(b)
	if err != nil {
		t.Fatal(err)
	}
	if loaded.Config.Context != 8192 || restored.Size() != tok.Size() || len(loaded.Position) != 8192 {
		t.Fatal("8K checkpoint did not round trip")
	}
	cfg.Context = 8193
	if _, err := model.NewGPT(cfg, 42); err == nil {
		t.Fatal("context above 8192 must be rejected")
	}
}
