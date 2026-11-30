package training

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"tinygpt/internal/autograd"
	"tinygpt/internal/jsonstrict"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
	"tinygpt/internal/weights"
)

// Checkpoint 保存推理所需内容，不包含 Adam 动量或训练随机数状态。
type Checkpoint struct {
	Version      int          `json:"version"`
	Config       model.Config `json:"config"`
	Vocabulary   string       `json:"vocabulary"`
	Weights      []float64    `json:"weights"`
	ByteFallback bool         `json:"byte_fallback,omitempty"`
}

type CheckpointLoadConfig struct {
	model.Config
	sawGELU bool
}

func (c *CheckpointLoadConfig) UnmarshalJSON(data []byte) error {
	var fields map[string]json.RawMessage
	if err := json.Unmarshal(data, &fields); err != nil {
		return err
	}
	// encoding/json matches struct keys case-insensitively. Do not allow
	// an alias to select or mask an activation across Checkpoint versions.
	for key := range fields {
		if strings.EqualFold(key, "gelu") {
			if key != "gelu" || c.sawGELU {
				return fmt.Errorf("checkpoint activation flag must appear once as gelu")
			}
			c.sawGELU = true
		}
	}
	return json.Unmarshal(data, &c.Config)
}

func SaveCheckpoint(path string, m *model.GPT, tok *tokenizer.Tokenizer) error {
	data, err := CheckpointBytes(m, tok)
	if err != nil {
		return err
	}
	if err := os.MkdirAll(filepath.Dir(path), 0755); err != nil {
		return err
	}
	return os.WriteFile(path, data, 0644)
}

func CheckpointBytes(m *model.GPT, tok *tokenizer.Tokenizer) ([]byte, error) {
	if tok.Size() != m.Config.VocabSize {
		return nil, fmt.Errorf("tokenizer and model vocabulary sizes differ")
	}
	cp := Checkpoint{Version: 1, Config: m.Config, Vocabulary: string(tok.Chars), Weights: make([]float64, len(m.Parameters))}
	if tok.ByteFallback {
		cp.Version = 2
		cp.ByteFallback = true
	}
	if m.Config.ALiBi {
		cp.Version = 3
	}
	if m.Config.GELU {
		cp.Version = 4
	}
	for i, p := range m.Parameters {
		if !autograd.Finite(p.Data) {
			return nil, fmt.Errorf("non-finite weight at index %d", i)
		}
		cp.Weights[i] = p.Data
	}
	return json.MarshalIndent(cp, "", "  ")
}

func LoadCheckpoint(path string) (*model.GPT, *tokenizer.Tokenizer, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, nil, err
	}
	return LoadCheckpointBytes(data)
}

func LoadCheckpointBytes(data []byte) (*model.GPT, *tokenizer.Tokenizer, error) {
	// .tgpt 是二进制容器；JSON 检查点不会以这个 magic 开头。
	if len(data) >= 4 && string(data[:4]) == weights.Magic {
		m, tok, _, err := weights.Decode(data)
		return m, tok, err
	}
	var cp Checkpoint
	if err := jsonstrict.Validate(data); err != nil {
		return nil, nil, fmt.Errorf("invalid checkpoint JSON: %w", err)
	}
	stored := struct {
		*Checkpoint
		Config CheckpointLoadConfig `json:"config"`
	}{Checkpoint: &cp}
	if err := json.Unmarshal(data, &stored); err != nil {
		return nil, nil, err
	}
	cp.Config = stored.Config.Config
	if cp.Version < 1 || cp.Version > 4 {
		return nil, nil, fmt.Errorf("unsupported checkpoint version %d", cp.Version)
	}
	if (cp.Version == 4) != cp.Config.GELU {
		return nil, nil, fmt.Errorf("checkpoint version/activation mismatch: gelu=true requires version 4")
	}
	if cp.Version == 1 && cp.ByteFallback || cp.Version == 2 && !cp.ByteFallback {
		return nil, nil, fmt.Errorf("checkpoint version/tokenizer mode mismatch")
	}
	if cp.Version != 4 && (cp.Version == 3) != cp.Config.ALiBi {
		return nil, nil, fmt.Errorf("checkpoint version/position mode mismatch")
	}
	tok, err := tokenizer.FromVocabulary(cp.Vocabulary)
	if err != nil {
		return nil, nil, err
	}
	tok.ByteFallback = cp.ByteFallback
	if tok.Size() != cp.Config.VocabSize {
		return nil, nil, fmt.Errorf("checkpoint vocabulary size mismatch")
	}
	// 在分配模型之前核对权重数量，避免把损坏的配置当作有效模型。
	c := cp.Config
	expected, err := c.ParameterCount()
	if err != nil {
		return nil, nil, err
	}
	if expected != len(cp.Weights) {
		return nil, nil, fmt.Errorf("checkpoint has %d weights, expected %d", len(cp.Weights), expected)
	}
	for i, w := range cp.Weights {
		if !autograd.Finite(w) {
			return nil, nil, fmt.Errorf("non-finite Checkpoint weight %d", i)
		}
	}
	m, err := model.NewGPT(c, 0)
	if err != nil {
		return nil, nil, err
	}
	for i, w := range cp.Weights {
		m.Parameters[i].Data = w
	}
	return m, tok, nil
}
