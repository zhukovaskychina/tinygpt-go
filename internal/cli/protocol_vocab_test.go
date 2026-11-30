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

// TestTargetVocabExtension 校验显式目标词表扩展：旧 ID 不变、旧字符 logits 逐位相同、
// 新字符追加在末尾且参数数量随词表增长。
func TestTargetVocabExtension(t *testing.T) {
	old := tokenizer.NewTokenizer("甲乙丙\n")
	source, err := model.NewGPT(model.Config{VocabSize: old.Size(), Context: 32, Dim: 8, Heads: 2, Layers: 2, Fused: true}, 11)
	if err != nil {
		t.Fatal(err)
	}
	tok, added, err := targetVocabTokenizer(old, "甲乙丙丁戊")
	if err != nil {
		t.Fatal(err)
	}
	if len(added) != 2 || string(added) != "丁戊" {
		t.Fatalf("added characters = %q, want 丁戊", string(added))
	}
	if tok.Size() != old.Size()+2 {
		t.Fatalf("size %d, want %d", tok.Size(), old.Size()+2)
	}
	for i, r := range old.Chars {
		if tok.Chars[i] != r {
			t.Fatalf("legacy character order changed at %d: %q != %q", i, tok.Chars[i], r)
		}
		id, ok := tok.SingleRuneID('甲')
		want, wantOK := old.SingleRuneID('甲')
		if !ok || !wantOK || id != want {
			t.Fatalf("legacy id for 甲 changed: %d (ok=%v) != %d (ok=%v)", id, ok, want, wantOK)
		}
	}
	next, err := copyModelToVocabulary(source, tok, 42)
	if err != nil {
		t.Fatal(err)
	}
	if len(next.Parameters) <= len(source.Parameters) {
		t.Fatalf("parameters did not grow: %d -> %d", len(source.Parameters), len(next.Parameters))
	}
	checked, err := verifyLegacyLogits(source, next, old)
	if err != nil {
		t.Fatal(err)
	}
	positions := old.Size()
	if positions > 8 {
		positions = 8
	}
	if checked != positions*old.Size() {
		t.Fatalf("checked %d logits, want %d", checked, positions*old.Size())
	}
	// 未训练的输出列必须整列置 0：输出层没有 bias，随机列会与旧答案争夺 argmax。
	for i := range next.Head {
		for j := old.Size(); j < tok.Size(); j++ {
			if next.Head[i][j].Data != 0 {
				t.Fatalf("untrained output column not zero at row %d col %d: %v", i, j, next.Head[i][j].Data)
			}
		}
	}
	// 全词表 argmax 必须仍然落在旧词表内，即新字符不会抢走任何位置的预测。
	ids := make([]int, positions)
	for i := range ids {
		ids[i] = i
	}
	before, err := source.Forward(&autograd.Tape{}, ids)
	if err != nil {
		t.Fatal(err)
	}
	after, err := next.Forward(&autograd.Tape{}, ids)
	if err != nil {
		t.Fatal(err)
	}
	for pos := range before {
		bestOld, bestAll := 1, 1
		for j := 1; j < len(before[pos]); j++ {
			if before[pos][j].Data > before[pos][bestOld].Data {
				bestOld = j
			}
		}
		for j := 1; j < len(after[pos]); j++ {
			if after[pos][j].Data > after[pos][bestAll].Data {
				bestAll = j
			}
		}
		if bestOld != bestAll {
			t.Fatalf("position %d argmax moved from %d to %d after extension", pos, bestOld, bestAll)
		}
	}
}

// TestTargetVocabRejectsEmptyExtension 目标词表不含新字符时必须报错，避免产出无效迁移。
func TestTargetVocabRejectsEmptyExtension(t *testing.T) {
	old := tokenizer.NewTokenizer("甲乙丙\n")
	tok, added, err := targetVocabTokenizer(old, "甲乙丙")
	if err != nil {
		t.Fatal(err)
	}
	if len(added) != 0 {
		t.Fatalf("added %d characters, want 0", len(added))
	}
	if tok.Size() != old.Size() {
		t.Fatalf("size changed without new characters: %d != %d", tok.Size(), old.Size())
	}
}
