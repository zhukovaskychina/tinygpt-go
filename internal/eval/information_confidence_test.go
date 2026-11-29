package eval

import (
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"sort"
	"testing"
	"tinygpt/internal/autograd"
	"tinygpt/internal/data"
	"tinygpt/internal/model"
	"tinygpt/internal/training"
)

// Opt-in numerical diagnosis only. Supplies the shared answer marker, never a
// class label; it does not measure free generation or change any checkpoint.
func TestInformationDecisionConfidence(t *testing.T) {
	if os.Getenv("TINYGPT_INFORMATION_CONFIDENCE") == "" {
		t.Skip("set TINYGPT_INFORMATION_CONFIDENCE=1")
	}
	type inputRow struct {
		ID       string         `json:"id"`
		Question string         `json:"question"`
		Answer   string         `json:"answer"`
		Messages []data.Message `json:"messages"`
	}
	type point struct {
		ID     string             `json:"id"`
		Gold   string             `json:"gold"`
		Tokens int                `json:"prefix_tokens"`
		Prob   map[string]float64 `json:"first_decision_token_probability"`
		Margin float64            `json:"yes_minus_no_logit"`
	}
	type diagnostic struct {
		Model     string  `json:"model"`
		ModelSHA  string  `json:"model_sha256"`
		Cases     string  `json:"cases"`
		CasesSHA  string  `json:"cases_sha256"`
		Points    []point `json:"points"`
		KnownAUC  float64 `json:"oracle_known_subset_margin_auc"`
		SignRight int     `json:"oracle_known_subset_zero_margin_correct"`
		KnownN    int     `json:"oracle_known_subset_total"`
	}
	p, err := data.LoadPersona("data/babi-zh-stage12/v5-counterfactual/persona.json")
	if err != nil {
		t.Fatal(err)
	}
	var reports []diagnostic
	for _, spec := range []struct{ model, encoding string }{
		{"out/reasoning-expansion/babi-v5-symbolic-step1/information-direct-s42/step002000.json", "symbolic"},
		{"out/reasoning-expansion/babi-v5-atomic-step1/information-direct-s42/step001500.json", "atomic"},
	} {
		m, tok, err := training.LoadCheckpoint(spec.model)
		if err != nil {
			t.Fatal(err)
		}
		modelRaw, err := os.ReadFile(spec.model)
		if err != nil {
			t.Fatal(err)
		}
		ids := map[string]int{}
		for _, label := range []string{"是", "否", "无"} {
			id, ok := tok.SingleRuneID([]rune(label)[0])
			if !ok {
				t.Fatal("class initial missing")
			}
			ids[label] = id
		}
		for _, split := range []string{"train", "dev"} {
			path := fmt.Sprintf("data/babi-zh-stage12/v5-counterfactual/%s/curriculum/information-step1.%s.direct.jsonl", spec.encoding, split)
			rows, err := data.ReadJSONL[inputRow](path)
			if err != nil {
				t.Fatal(err)
			}
			raw, err := os.ReadFile(path)
			if err != nil {
				t.Fatal(err)
			}
			sort.Slice(rows, func(i, j int) bool {
				a, b := sha256.Sum256([]byte(rows[i].ID)), sha256.Sum256([]byte(rows[j].ID))
				return string(a[:]) < string(b[:])
			})
			r := diagnostic{Model: spec.model, ModelSHA: fmt.Sprintf("%x", sha256.Sum256(modelRaw)), Cases: path, CasesSHA: fmt.Sprintf("%x", sha256.Sum256(raw))}
			counts := map[string]int{}
			for _, row := range rows {
				limit := 32
				if row.Answer == "无法确定" {
					limit = 16
				}
				if counts[row.Answer] >= limit {
					continue
				}
				if row.Answer != "是" && row.Answer != "否" && row.Answer != "无法确定" {
					t.Fatal("unexpected gold")
				}
				if len(row.Messages) != 2 || row.Messages[0].Content != row.Question || row.Messages[1].Content != "答案："+row.Answer+"。" {
					t.Fatal("source protocol mismatch")
				}
				counts[row.Answer]++
				prefix, err := data.ChatPrompt(tok, p, nil, row.Question, m.Config.Context)
				if err != nil {
					t.Fatal(err)
				}
				marker, err := tok.Encode("答案：")
				if err != nil {
					t.Fatal(err)
				}
				prefix = append(prefix, marker...)
				cache := model.NewDecoder(m)
				var logits []float64
				for _, id := range prefix {
					logits, err = cache.Next(id)
					if err != nil {
						t.Fatal(err)
					}
				}
				maximum := math.Inf(-1)
				for _, value := range logits {
					if !autograd.Finite(value) {
						t.Fatal("non-finite logit")
					}
					maximum = math.Max(maximum, value)
				}
				total := 0.0
				for _, value := range logits {
					total += math.Exp(value - maximum)
				}
				probabilities := map[string]float64{}
				for label, id := range ids {
					probabilities[label] = math.Exp(logits[id]-maximum) / total
				}
				r.Points = append(r.Points, point{ID: row.ID, Gold: row.Answer, Tokens: len(prefix), Prob: probabilities, Margin: logits[ids["是"]] - logits[ids["否"]]})
			}
			if counts["是"] != 32 || counts["否"] != 32 || counts["无法确定"] != 16 {
				t.Fatal("stratum count mismatch")
			}
			wins, pairs := 0.0, 0
			for _, a := range r.Points {
				if a.Gold == "无法确定" {
					continue
				}
				r.KnownN++
				if (a.Margin > 0 && a.Gold == "是") || (a.Margin <= 0 && a.Gold == "否") {
					r.SignRight++
				}
				if a.Gold != "是" {
					continue
				}
				for _, b := range r.Points {
					if b.Gold == "否" {
						pairs++
						if a.Margin > b.Margin {
							wins++
						} else if a.Margin == b.Margin {
							wins += .5
						}
					}
				}
			}
			r.KnownAUC = wins / float64(pairs)
			t.Logf("%s %s sampled=%d oracle-known AUC=%.4f zero-margin=%d/%d", spec.encoding, split, len(r.Points), r.KnownAUC, r.SignRight, r.KnownN)
			reports = append(reports, r)
		}
	}
	out := "out/information-confidence-v1.json"
	if _, err := os.Stat(out); !os.IsNotExist(err) {
		t.Fatal("preserving existing diagnostic output")
	}
	raw, err := json.MarshalIndent(struct {
		Description string       `json:"description"`
		Reports     []diagnostic `json:"reports"`
	}{"Teacher-forced shared answer marker only; raw softmax over entire vocabulary. Gold used only for fixed hash-stratified sampling and oracle-known analysis; not free-generation accuracy or a calibrated model.", reports}, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(out, append(raw, '\n'), 0600); err != nil {
		t.Fatal(err)
	}
}
