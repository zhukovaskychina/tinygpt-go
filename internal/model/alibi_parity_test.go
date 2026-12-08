package model_test

import (
	"encoding/json"
	"os"
	"testing"

	"tinygpt/internal/autograd"
	"tinygpt/internal/tokenizer"
	"tinygpt/internal/training"
)

// TestALiBiLogitsDump is a parity harness, not a self-check: it writes the
// last-row logits produced by the Go Value path with ALiBi enabled so the
// PyTorch port can be compared against them. Skipped unless the env vars are
// set, matching the project's expensive-probe convention.
func TestALiBiLogitsDump(t *testing.T) {
	checkpoint := os.Getenv("TINYGPT_ALIBI_PARITY")
	out := os.Getenv("TINYGPT_ALIBI_PARITY_OUT")
	if checkpoint == "" || out == "" {
		t.Skip("set TINYGPT_ALIBI_PARITY and TINYGPT_ALIBI_PARITY_OUT")
	}
	m, tok, err := training.LoadCheckpoint(checkpoint)
	if err != nil {
		t.Fatal(err)
	}
	m.Config.ALiBi = true
	encoded, err := tok.Encode("问：请计算7乘8。\n答：")
	if err != nil {
		t.Fatal(err)
	}
	ids := append([]int{tokenizer.BOS}, encoded...)
	mask := make([]bool, len(ids))
	mask[len(mask)-1] = true
	logits, err := m.ForwardMasked(&autograd.Tape{}, ids, mask)
	if err != nil {
		t.Fatal(err)
	}
	last := logits[len(logits)-1]
	values := make([]float64, len(last))
	for i, v := range last {
		values[i] = v.Data
	}
	payload, err := json.Marshal(map[string]any{"ids": ids, "last": values})
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(out, payload, 0o644); err != nil {
		t.Fatal(err)
	}
}
