package cli

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
	dataset "tinygpt/internal/data"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
	"tinygpt/internal/training"
)

func TestActualChatCLIUsesNaturalQuestionWithoutImplicitTaskPrefix(t *testing.T) {
	p := dataset.Persona{Name: "兔", City: "沪", Grade: "三", Father: "爸"}
	want := p.Prefix() + "问：【重点】你好\n答："
	tok := tokenizer.NewTokenizer(want + "【对话】【作文】【解题】【推理】【工具】【推导】�")
	// Exactly enough room for the natural prompt and one output token. Any
	// implicit/restored marker makes the actual CLI prompt exceed the budget.
	m, err := model.NewGPT(model.Config{VocabSize: tok.Size(), Context: len([]rune(want)) + 2, Dim: 4, Heads: 1, Layers: 1, Fused: true}, 1)
	if err != nil {
		t.Fatal(err)
	}
	dir := t.TempDir()
	checkpoint := filepath.Join(dir, "model.json")
	persona := filepath.Join(dir, "persona.json")
	if err = training.SaveCheckpoint(checkpoint, m, tok); err != nil {
		t.Fatal(err)
	}
	raw, _ := json.Marshal(p)
	if err = os.WriteFile(persona, raw, 0600); err != nil {
		t.Fatal(err)
	}
	for _, q := range []string{"【重点】你好", "【重点】【对话】你【作文】好【解题】【推理】【工具】【推导】"} {
		if err = chatCommand([]string{"-model", checkpoint, "-persona", persona, "-question", q, "-tokens", "1", "-greedy"}); err != nil {
			t.Fatal(err)
		}
	}
}

func TestRawProtocolCurrentEntryRejectsMarkersButPreservesStructuredJSON(t *testing.T) {
	text := `{"call_id":"c1","name":"add","arguments":{"a":2,"b":3},"note":"【重点】"}`
	tok := tokenizer.NewTokenizer(text + "【对话】【作文】【解题】【推理】【工具】【推导】�")
	m, err := model.NewGPT(model.Config{VocabSize: tok.Size(), Context: 512, Dim: 4, Heads: 1, Layers: 1}, 1)
	if err != nil {
		t.Fatal(err)
	}
	r, err := GenerateProtocol(m, tok, text, 0, .2, 1, true)
	if err != nil || r.Text != text {
		t.Fatalf("protocol changed: %q %v", r.Text, err)
	}
	for _, marker := range []string{"【对话】", "【作文】", "【解题】", "【推理】", "【工具】", "【推导】"} {
		if _, err = GenerateProtocol(m, tok, text+marker, 0, .2, 1, true); err == nil {
			t.Fatal("marker sent to raw protocol tokenizer")
		}
	}
}
