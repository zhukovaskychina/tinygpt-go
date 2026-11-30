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
	"tinygpt/internal/weights"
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

func TestLoadCheckpointAcceptsTGPT(t *testing.T) {
	tok := tokenizer.NewTokenizer("我爱学习")
	m, err := model.NewGPT(model.Config{
		VocabSize: tok.Size(), Context: 8, Dim: 4, Heads: 2, Layers: 1, Fused: true,
	}, 11)
	if err != nil {
		t.Fatal(err)
	}
	for i, p := range m.Parameters {
		p.Data = float64(i%11) - 5
	}
	data, err := weights.Encode(m, tok, 1, "f64", "training loader test")
	if err != nil {
		t.Fatal(err)
	}

	loaded, loadedTok, err := LoadCheckpointBytes(data)
	if err != nil {
		t.Fatalf("LoadCheckpointBytes(.tgpt): %v", err)
	}
	if loaded.Config != m.Config {
		t.Fatalf("config changed: %+v != %+v", loaded.Config, m.Config)
	}
	if string(loadedTok.Chars) != string(tok.Chars) {
		t.Fatal("vocabulary changed")
	}
	if len(loaded.Parameters) != len(m.Parameters) {
		t.Fatalf("parameter count %d != %d", len(loaded.Parameters), len(m.Parameters))
	}
	for i := range m.Parameters {
		if loaded.Parameters[i].Data != m.Parameters[i].Data {
			t.Fatalf("weight %d changed", i)
		}
	}

	file := filepath.Join(t.TempDir(), "model.tgpt")
	if err := os.WriteFile(file, data, 0600); err != nil {
		t.Fatal(err)
	}
	fromPath, _, err := LoadCheckpoint(file)
	if err != nil {
		t.Fatalf("LoadCheckpoint(.tgpt): %v", err)
	}
	for i := range m.Parameters {
		if fromPath.Parameters[i].Data != m.Parameters[i].Data {
			t.Fatalf("path weight %d changed", i)
		}
	}

	broken := append([]byte(nil), data...)
	broken[len(broken)/2] ^= 0xff
	if _, _, err := LoadCheckpointBytes(broken); err == nil {
		t.Fatal("accepted corrupted .tgpt")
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
