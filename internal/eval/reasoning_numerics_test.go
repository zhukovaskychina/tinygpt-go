package eval

import (
	"math"
	"os"
	"strings"
	"testing"
	"tinygpt/internal/autograd"
	"tinygpt/internal/data"
	"tinygpt/internal/model"
	"tinygpt/internal/training"
)

// Opt-in diagnostic on preserved real trained weights, not a small random model.
func TestReasoningRealCheckpointNumericalParity(t *testing.T) {
	if os.Getenv("TINYGPT_REASONING_NUMERICS") == "" {
		t.Skip("set TINYGPT_REASONING_NUMERICS=1")
	}
	p, err := data.LoadPersona("data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	for _, spec := range []struct{ model, cases string }{
		{"out/reasoning-expansion/v2/size-direct-s43/step003000.json", "data/reasoning-expansion/v2/size-train.direct.jsonl"},
		{"out/reasoning-expansion/v2/information-proof-s42/step001000.json", "data/reasoning-expansion/v2/information-train.proof.jsonl"},
	} {
		t.Run(spec.cases, func(t *testing.T) {
			m, tok, err := training.LoadCheckpoint(spec.model)
			if err != nil {
				t.Fatal(err)
			}
			rows, err := data.ReadJSONL[data.DialogExample](spec.cases)
			if err != nil {
				t.Fatal(err)
			}
			ex := rows[0]
			prefix, err := data.ChatPrompt(tok, p, nil, ex.Messages[0].Content, 4096)
			if err != nil {
				t.Fatal(err)
			}
			answer := ex.Messages[1].Content
			at := strings.Index(answer, "答案：") + len("答案：")
			if at < len("答案：") {
				t.Fatal("missing answer marker")
			}
			marker, err := tok.Encode(answer[:at])
			if err != nil {
				t.Fatal(err)
			}
			prefix = append(prefix, marker...)
			gold, err := tok.Encode(string([]rune(answer[at:])[0]))
			if err != nil {
				t.Fatal(err)
			}
			mask, targets := make([]bool, len(prefix)), make([]int, len(prefix))
			mask[len(mask)-1], targets[len(targets)-1] = true, gold[0]
			cache := model.NewDecoder(m)
			var cached []float64
			for _, id := range prefix {
				cached, err = cache.Next(id)
				if err != nil {
					t.Fatal(err)
				}
			}
			full, err := m.ForwardMasked(&autograd.Tape{}, prefix, mask)
			if err != nil {
				t.Fatal(err)
			}
			maxLogit := 0.0
			for i, v := range full[len(prefix)-1] {
				maxLogit = math.Max(maxLogit, math.Abs(v.Data-cached[i]))
			}
			if maxLogit > 1e-8 {
				t.Fatalf("KV/full logits differ: %g", maxLogit)
			}
			m.Config.Fused = true
			fusedLoss, err := m.BackwardWeighted(prefix, targets, mask, nil, true)
			if err != nil {
				t.Fatal(err)
			}
			grads := make([]float64, len(m.Parameters))
			for i, v := range m.Parameters {
				grads[i] = v.Grad
			}
			m.Config.Fused = false
			scalarLoss, err := m.BackwardWeighted(prefix, targets, mask, nil, true)
			if err != nil {
				t.Fatal(err)
			}
			maxGrad := 0.0
			for i, v := range m.Parameters {
				diff := math.Abs(v.Grad - grads[i])
				maxGrad = math.Max(maxGrad, diff)
				if diff > 1e-7+1e-7*math.Abs(grads[i]) {
					t.Fatalf("gradient %d differs: %g", i, diff)
				}
			}
			if math.Abs(fusedLoss-scalarLoss) > 1e-9 {
				t.Fatalf("loss differs: %g/%g", fusedLoss, scalarLoss)
			}
			t.Logf("prefix=%d parameters=%d max_logit_error=%g max_gradient_error=%g decision_loss=%g", len(prefix), len(m.Parameters), maxLogit, maxGrad, fusedLoss)
		})
	}
}
