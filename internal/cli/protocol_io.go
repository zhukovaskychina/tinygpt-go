package cli

import (
	"crypto/sha256"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"tinygpt/internal/autograd"
	dataset "tinygpt/internal/data"
	"tinygpt/internal/generate"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
	"tinygpt/internal/training"
)

type ProtocolGeneration struct {
	Text            string `json:"-"`
	InputTokens     int    `json:"input_tokens"`
	GeneratedTokens int    `json:"generated_tokens"`
	StopReason      string `json:"stop_reason"`
}

// Raw completion: no persona insertion, whitespace trimming, newline stop,
// JSON reserialization, or rolling truncation. It is not an MCP client.
func GenerateProtocol(m *model.GPT, tok *tokenizer.Tokenizer, prompt string, count int, temp float64, seed int64, greedy bool) (ProtocolGeneration, error) {
	r := ProtocolGeneration{}
	if err := dataset.ValidateNoTaskMarkers(prompt); err != nil {
		return r, err
	}
	if tok.Size() != m.Config.VocabSize {
		return r, fmt.Errorf("model/tokenizer mismatch")
	}
	if count < 0 || !autograd.Finite(temp) || temp <= 0 {
		return r, fmt.Errorf("invalid generation arguments")
	}
	prefix, err := tok.Encode(prompt)
	if err != nil {
		return r, err
	}
	if len(prefix)+1 > m.Config.Context || count > m.Config.Context-len(prefix)-1 {
		return r, fmt.Errorf("raw protocol input and generation budget exceed %d tokens; no truncation performed", m.Config.Context)
	}
	ids := append([]int{tokenizer.BOS}, prefix...)
	var status generate.DecodeStatus
	ids, err = generate.DecodeWithTokenizer(m, ids, count, temp, seed, -1, greedy, &status, tok)
	if err != nil {
		return r, err
	}
	r.Text, err = tok.DecodeStrict(ids)
	if err != nil {
		return ProtocolGeneration{}, err
	}
	r.InputTokens = len(prefix)
	r.GeneratedTokens = status.Generated
	r.StopReason = status.Reason
	if count == 0 {
		r.StopReason = "no_generation"
	} else if status.Reason == "stop" {
		r.StopReason = "eos"
	}
	return r, nil
}

func writeProtocolFile(path, text string) error {
	if err := os.MkdirAll(filepath.Dir(path), 0755); err != nil {
		return err
	}
	return os.WriteFile(path, []byte(text), 0644)
}

func protocolForward(m *model.GPT, ids []int) error {
	if len(ids) == 0 || len(ids) > m.Config.Context {
		return fmt.Errorf("protocol input exceeds %d tokens", m.Config.Context)
	}
	var last []float64
	if m.Config.Fused {
		cache := model.NewDecoder(m)
		for _, id := range ids {
			values, err := cache.Next(id)
			if err != nil {
				return err
			}
			last = values
		}
	} else {
		mask := make([]bool, len(ids))
		mask[len(mask)-1] = true
		logits, err := m.ForwardMasked(&autograd.Tape{}, ids, mask)
		if err != nil {
			return err
		}
		for _, v := range logits[len(ids)-1] {
			last = append(last, v.Data)
		}
	}
	for _, v := range last {
		if !autograd.Finite(v) {
			return fmt.Errorf("non-finite protocol forward logit")
		}
	}
	return nil
}

func readProtocolFile(path string, context int) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	// A valid UTF-8 rune uses at most four bytes and at least one token.
	limit := context * 4
	raw, err := io.ReadAll(io.LimitReader(f, int64(limit+1)))
	if err != nil {
		return nil, err
	}
	if len(raw) > limit {
		return nil, fmt.Errorf("protocol file exceeds context byte bound; no truncation performed")
	}
	return raw, nil
}

func inspectProtocolCommand(args []string) error {
	fs := flag.NewFlagSet("inspect-protocol", flag.ContinueOnError)
	modelPath := fs.String("model", "out/rabbit-ascii-4k.json", "checkpoint")
	input := fs.String("input", "", "UTF-8 file, read byte-for-byte")
	out := fs.String("out", "out/protocol-roundtrip.txt", "exact decoded file")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if fs.NArg() != 0 || *input == "" || *out == "" || dataset.SameFilePath(*input, *out) || dataset.SameFilePath(*modelPath, *out) {
		return fmt.Errorf("distinct input, model and output files required")
	}
	m, tok, err := training.LoadCheckpoint(*modelPath)
	if err != nil {
		return err
	}
	raw, err := readProtocolFile(*input, m.Config.Context)
	if err != nil {
		return err
	}
	if err := dataset.ValidateNoTaskMarkers(string(raw)); err != nil {
		return err
	}
	ids, err := tok.Encode(string(raw))
	if err != nil {
		return err
	}
	decoded, err := tok.DecodeStrict(ids)
	if err != nil {
		return err
	}
	if decoded != string(raw) {
		return fmt.Errorf("roundtrip changed input")
	}
	if err = protocolForward(m, append([]int{tokenizer.BOS}, ids...)); err != nil {
		return err
	}
	if err = writeProtocolFile(*out, decoded); err != nil {
		return err
	}
	report := map[string]any{"model": *modelPath, "input": *input, "output": *out, "input_bytes": len(raw), "input_tokens": len(ids), "vocab": tok.Size(), "byte_fallback": tok.ByteFallback, "context": m.Config.Context, "roundtrip_exact": true, "model_forward_finite": true, "json_valid": json.Valid(raw), "input_sha256": fmt.Sprintf("%x", sha256.Sum256(raw)), "output_sha256": fmt.Sprintf("%x", sha256.Sum256([]byte(decoded))), "mcp_client_connected": false, "mcp_schema_validated": false, "model_understanding_validated": false}
	encoder := json.NewEncoder(os.Stdout)
	encoder.SetIndent("", "  ")
	return encoder.Encode(report)
}

func generateProtocolCommand(args []string) error {
	fs := flag.NewFlagSet("generate-protocol", flag.ContinueOnError)
	modelPath := fs.String("model", "out/rabbit-ascii-4k.json", "checkpoint")
	input := fs.String("input", "", "exact UTF-8 prompt file")
	out := fs.String("out", "", "exact full completion file; empty writes raw stdout")
	tokens := fs.Int("tokens", 32, "maximum new tokens; 0 verifies codec only")
	temp := fs.Float64("temperature", .2, "sampling temperature")
	seed := fs.Int64("seed", 42, "random seed")
	greedy := fs.Bool("greedy", true, "argmax decoding")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if fs.NArg() != 0 || *input == "" || *out != "" && (dataset.SameFilePath(*input, *out) || dataset.SameFilePath(*modelPath, *out)) {
		return fmt.Errorf("input required; output must differ from input/model")
	}
	m, tok, err := training.LoadCheckpoint(*modelPath)
	if err != nil {
		return err
	}
	raw, err := readProtocolFile(*input, m.Config.Context)
	if err != nil {
		return err
	}
	r, err := GenerateProtocol(m, tok, string(raw), *tokens, *temp, *seed, *greedy)
	if err != nil {
		return err
	}
	if *out != "" {
		if err = writeProtocolFile(*out, r.Text); err != nil {
			return err
		}
	} else {
		if _, err = os.Stdout.WriteString(r.Text); err != nil {
			return err
		}
	}
	// Diagnostics never enter the payload stream.
	return json.NewEncoder(os.Stderr).Encode(r)
}
