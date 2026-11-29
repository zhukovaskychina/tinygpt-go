package cli

import (
	"bytes"
	"math"
	"os"
	"path/filepath"
	"testing"
	"tinygpt/internal/autograd"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
	"tinygpt/internal/training"
)

func TestProtocolMigrationPreservesIDsAndOldLogits(t *testing.T) {
	old := tokenizer.NewTokenizer("你好�\n")
	source, err := model.NewGPT(model.Config{VocabSize: old.Size(), Context: 64, Dim: 8, Heads: 2, Layers: 2, Fused: true}, 7)
	if err != nil {
		t.Fatal(err)
	}
	model, tok, err := extendProtocolModel(source, old, 42)
	if err != nil {
		t.Fatal(err)
	}
	for _, ch := range old.Chars {
		if tok.ID(ch) != old.ID(ch) {
			t.Fatal("legacy token IDs changed")
		}
	}
	ids, _ := old.Encode("你好")
	ids = append([]int{tokenizer.BOS}, ids...)
	want, _ := source.Forward(&autograd.Tape{}, ids)
	got, _ := model.Forward(&autograd.Tape{}, ids)
	for i := range want {
		for j := range want[i] {
			if math.Abs(want[i][j].Data-got[i][j].Data) > 1e-12 {
				t.Fatalf("old logit changed: %d %d", i, j)
			}
		}
	}
	path := filepath.Join(t.TempDir(), "v2.json")
	if err = training.SaveCheckpoint(path, model, tok); err != nil {
		t.Fatal(err)
	}
	loaded, restored, err := training.LoadCheckpoint(path)
	if err != nil {
		t.Fatal(err)
	}
	if !tokenizer.SameTokenizer(tok, restored) || loaded.Config != model.Config {
		t.Fatal("v2 roundtrip mismatch")
	}
	text := "ABC_xyz {\"路径\":\"C:\\\\temp\\n\"}\r\n𠮷🙂"
	encoded, err := restored.Encode(text)
	if err != nil {
		t.Fatal(err)
	}
	decoded, err := restored.DecodeStrict(encoded)
	if err != nil || decoded != text {
		t.Fatalf("lossy encoding: %q %v", decoded, err)
	}
	if _, _, err := extendProtocolModel(model, tok, 42); err == nil {
		t.Fatal("silently re-mapped an already migrated tokenizer")
	}
}

func TestMigrationCannotOverwriteSourceViaManifest(t *testing.T) {
	dir := t.TempDir()
	source := filepath.Join(dir, "model-migration.json")
	out := filepath.Join(dir, "model.json")
	tok := tokenizer.NewTokenizer("你")
	m, err := model.NewGPT(model.Config{VocabSize: tok.Size(), Context: 16, Dim: 4, Heads: 1, Layers: 1, Fused: true}, 42)
	if err != nil {
		t.Fatal(err)
	}
	if err = training.SaveCheckpoint(source, m, tok); err != nil {
		t.Fatal(err)
	}
	before, err := os.ReadFile(source)
	if err != nil {
		t.Fatal(err)
	}
	if err = extendVocabCommand([]string{"-model", source, "-out", out}); err == nil {
		t.Fatal("manifest overwrote source")
	}
	after, err := os.ReadFile(source)
	if err != nil || !bytes.Equal(before, after) {
		t.Fatal("source changed", err)
	}
	if _, err = os.Stat(out); !os.IsNotExist(err) {
		t.Fatal("wrote destination before rejecting collision")
	}
}
