package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

func TestChatTrainingFixedVocabularyAndResume(t *testing.T) {
	dir := t.TempDir()
	p := Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "zhukovasky"}
	data, _ := json.Marshal(p)
	persona := filepath.Join(dir, "persona.json")
	if err := os.WriteFile(persona, data, 0600); err != nil {
		t.Fatal(err)
	}
	ex := DialogExample{ID: "tiny", Category: "test", Messages: []Message{{"user", "你好"}, {"assistant", "好"}}}
	data, _ = json.Marshal(ex)
	train := filepath.Join(dir, "train.jsonl")
	if err := os.WriteFile(train, data, 0600); err != nil {
		t.Fatal(err)
	}
	vocab := filepath.Join(dir, "vocab.txt")
	inventory := p.Prefix() + "问：答：你好未训练字\n�"
	if err := os.WriteFile(vocab, []byte(inventory), 0600); err != nil {
		t.Fatal(err)
	}
	out := filepath.Join(dir, "model.json")
	args := []string{"-data", train, "-persona", persona, "-vocab", vocab, "-dim", "4", "-layers", "1", "-steps", "1", "-save-every", "0", "-loss-samples", "1", "-out", out}
	if err := trainChatCommand(args); err != nil {
		t.Fatal(err)
	}
	m, tok, err := LoadCheckpoint(out)
	if err != nil {
		t.Fatal(err)
	}
	if m.Config.Context != 4096 || string(tok.Chars) != string(NewTokenizer(inventory).Chars) {
		t.Fatal("fixed vocabulary or context changed")
	}
	if err := trainChatCommand(append(args, "-init", out)); err != nil {
		t.Fatal("matching initialization rejected", err)
	}
	if err := os.WriteFile(vocab, []byte(inventory+"外"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := trainChatCommand(append(args, "-init", out)); err == nil {
		t.Fatal("mismatched vocabulary accepted")
	}
}

func TestTrainingUsesExactV2TokenizerWithoutBypassingConfig(t *testing.T) {
	dir := t.TempDir()
	p := Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "zhukovasky"}
	data, _ := json.Marshal(p)
	persona := filepath.Join(dir, "persona.json")
	if err := os.WriteFile(persona, data, 0600); err != nil {
		t.Fatal(err)
	}
	old := NewTokenizer(p.Prefix() + "问：答：你好\n�")
	base, err := NewGPT(Config{VocabSize: old.Size(), Context: 4096, Dim: 4, Heads: 4, Layers: 1, Fused: true}, 42)
	if err != nil {
		t.Fatal(err)
	}
	m, tok, err := extendProtocolModel(base, old, 42)
	if err != nil {
		t.Fatal(err)
	}
	source := filepath.Join(dir, "v2.json")
	if err = SaveCheckpoint(source, m, tok); err != nil {
		t.Fatal(err)
	}
	ex := DialogExample{ID: "ASCII", Category: "test", Messages: []Message{{"user", `{"jsonrpc":"2.0","method":"tools/list","params":{}}`}, {"assistant", "ABC_xyz-123"}}}
	data, _ = json.Marshal(ex)
	train := filepath.Join(dir, "train.jsonl")
	if err = os.WriteFile(train, data, 0600); err != nil {
		t.Fatal(err)
	}
	out := filepath.Join(dir, "trained.json")
	args := []string{"-data", train, "-persona", persona, "-dim", "4", "-layers", "1", "-init", source, "-out", out, "-steps", "1", "-save-every", "0", "-loss-samples", "1"}
	if err = trainChatCommand(args); err == nil {
		t.Fatal("silently rebuilt different tokenizer for v2 init")
	}
	if err = trainChatCommand(append(args, "-tokenizer-from-init")); err != nil {
		t.Fatal(err)
	}
	_, restored, err := LoadCheckpoint(out)
	if err != nil || !sameTokenizer(tok, restored) {
		t.Fatal("v2 training changed token IDs", err)
	}
	if err = trainChatCommand(append(args, "-tokenizer-from-init", "-dim", "8")); err == nil {
		t.Fatal("v2 init ignored dimension mismatch")
	}
}
