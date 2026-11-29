package training

import (
	"math"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"tinygpt/internal/autograd"
	"tinygpt/internal/generate"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

func TestCheckpointPreservesLogitsAndGeneration(t *testing.T) {
	tok := tokenizer.NewTokenizer("我爱学习")
	m, err := model.NewGPT(model.Config{VocabSize: tok.Size(), Context: 4, Dim: 4, Heads: 2, Layers: 1}, 9)
	if err != nil {
		t.Fatal(err)
	}
	file := filepath.Join(t.TempDir(), "nested", "model.json")
	if err := SaveCheckpoint(file, m, tok); err != nil {
		t.Fatal(err)
	}
	loaded, loadedTok, err := LoadCheckpoint(file)
	if err != nil {
		t.Fatal(err)
	}
	a, _ := m.Forward(&autograd.Tape{}, []int{tokenizer.BOS, 2, 3})
	b, _ := loaded.Forward(&autograd.Tape{}, []int{tokenizer.BOS, 2, 3})
	for pos := range a {
		for id := range a[pos] {
			if a[pos][id].Data != b[pos][id].Data {
				t.Fatal("checkpoint changed logits")
			}
		}
	}
	// 前缀比上下文长，生成时应保留前缀并使用最近的窗口。
	prompt := strings.Repeat("我", 10)
	x, err := generate.Generate(m, tok, prompt, 5, .7, 42)
	if err != nil {
		t.Fatal(err)
	}
	y, err := generate.Generate(loaded, loadedTok, prompt, 5, .7, 42)
	if err != nil || x != y || !strings.HasPrefix(y, prompt) {
		t.Fatalf("generation: %q %q %v", x, y, err)
	}
}

func TestCheckpointRejectsBrokenData(t *testing.T) {
	file := filepath.Join(t.TempDir(), "model.json")
	for _, data := range []string{
		`{"version":1,"config":{"vocab_size":5,"context":4,"dim":4,"heads":2,"layers":1},"vocabulary":"我爱学","weights":[]}`,
		`{"version":999}`,
		`not json`,
	} {
		if err := os.WriteFile(file, []byte(data), 0600); err != nil {
			t.Fatal(err)
		}
		if _, _, err := LoadCheckpoint(file); err == nil {
			t.Fatalf("accepted %s", data)
		}
	}
	tok := tokenizer.NewTokenizer("我爱学")
	m := smallModel(t)
	m.Parameters[0].Data = math.NaN()
	if err := SaveCheckpoint(file, m, tok); err == nil {
		t.Fatal("saved NaN weight")
	}
}

func TestGenerateRejectsUnknownPromptAndInvalidTemperature(t *testing.T) {
	tok := tokenizer.NewTokenizer("我爱学")
	m := smallModel(t)
	if _, err := generate.Generate(m, tok, "不存在", 1, 1, 1); err == nil {
		t.Fatal("accepted unknown prompt")
	}
	for _, temp := range []float64{0, -1, math.NaN(), math.Inf(1)} {
		if _, err := generate.Generate(m, tok, "我", 1, temp, 1); err == nil {
			t.Fatalf("accepted temperature %g", temp)
		}
	}
}
