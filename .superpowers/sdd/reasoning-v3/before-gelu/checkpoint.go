package main

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
)

// Checkpoint 保存推理所需内容，不包含 Adam 动量或训练随机数状态。
type checkpoint struct {
	Version      int       `json:"version"`
	Config       Config    `json:"config"`
	Vocabulary   string    `json:"vocabulary"`
	Weights      []float64 `json:"weights"`
	ByteFallback bool      `json:"byte_fallback,omitempty"`
}

func SaveCheckpoint(path string, m *GPT, tok *Tokenizer) error {
	data, err := checkpointBytes(m, tok)
	if err != nil {
		return err
	}
	if err := os.MkdirAll(filepath.Dir(path), 0755); err != nil {
		return err
	}
	return os.WriteFile(path, data, 0644)
}

func checkpointBytes(m *GPT, tok *Tokenizer) ([]byte, error) {
	if tok.Size() != m.Config.VocabSize {
		return nil, fmt.Errorf("tokenizer and model vocabulary sizes differ")
	}
	cp := checkpoint{Version: 1, Config: m.Config, Vocabulary: string(tok.Chars), Weights: make([]float64, len(m.Parameters))}
	if tok.ByteFallback {
		cp.Version = 2
		cp.ByteFallback = true
	}
	if m.Config.ALiBi {
		cp.Version = 3
	}
	for i, p := range m.Parameters {
		if !finite(p.Data) {
			return nil, fmt.Errorf("non-finite weight at index %d", i)
		}
		cp.Weights[i] = p.Data
	}
	return json.MarshalIndent(cp, "", "  ")
}

func LoadCheckpoint(path string) (*GPT, *Tokenizer, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, nil, err
	}
	return loadCheckpointBytes(data)
}

func loadCheckpointBytes(data []byte) (*GPT, *Tokenizer, error) {
	var cp checkpoint
	if err := validateJSON(data); err != nil {
		return nil, nil, fmt.Errorf("invalid checkpoint JSON: %w", err)
	}
	if err := json.Unmarshal(data, &cp); err != nil {
		return nil, nil, err
	}
	if cp.Version != 1 && cp.Version != 2 && cp.Version != 3 {
		return nil, nil, fmt.Errorf("unsupported checkpoint version %d", cp.Version)
	}
	if cp.Version == 1 && cp.ByteFallback || cp.Version == 2 && !cp.ByteFallback {
		return nil, nil, fmt.Errorf("checkpoint version/tokenizer mode mismatch")
	}
	if (cp.Version == 3) != cp.Config.ALiBi {
		return nil, nil, fmt.Errorf("checkpoint version/position mode mismatch")
	}
	tok, err := tokenizerFromVocabulary(cp.Vocabulary)
	if err != nil {
		return nil, nil, err
	}
	tok.ByteFallback = cp.ByteFallback
	if tok.Size() != cp.Config.VocabSize {
		return nil, nil, fmt.Errorf("checkpoint vocabulary size mismatch")
	}
	// 在分配模型之前核对权重数量，避免把损坏的配置当作有效模型。
	c := cp.Config
	expected, err := c.parameterCount()
	if err != nil {
		return nil, nil, err
	}
	if expected != len(cp.Weights) {
		return nil, nil, fmt.Errorf("checkpoint has %d weights, expected %d", len(cp.Weights), expected)
	}
	for i, w := range cp.Weights {
		if !finite(w) {
			return nil, nil, fmt.Errorf("non-finite checkpoint weight %d", i)
		}
	}
	m, err := NewGPT(c, 0)
	if err != nil {
		return nil, nil, err
	}
	for i, w := range cp.Weights {
		m.Parameters[i].Data = w
	}
	return m, tok, nil
}
