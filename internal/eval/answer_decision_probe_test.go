package eval

import (
	"encoding/json"
	"math"
	"os"
	"path/filepath"
	"slices"
	"testing"
	"tinygpt/internal/autograd"
	"tinygpt/internal/data"
	"tinygpt/internal/model"
	"tinygpt/internal/training"
)

type answerDecisionProbeResult struct {
	Model               string             `json:"model"`
	ModelSHA256         string             `json:"model_sha256"`
	CaseID              string             `json:"case_id"`
	Question            string             `json:"question"`
	Gold                string             `json:"gold"`
	PromptTokenIDs      []int              `json:"full_prompt_token_ids_including_answer_prefix"`
	DecodedPrompt       string             `json:"decoded_full_prompt"`
	ContextLength       int                `json:"context_token_count_before_answer_value"`
	FactSpan            []int              `json:"fact_token_span_start_end"`
	QuestionSpan        []int              `json:"question_token_span_start_end"`
	AnswerPrefixSpan    []int              `json:"forced_answer_prefix_token_span_start_end"`
	AnswerValuePosition int                `json:"next_answer_value_logit_position"`
	ClassLogits         map[string]float64 `json:"gold_prefix_class_initial_logits"`
	TopClassInitial     string             `json:"top_class_initial"`
	GoldMargin          float64            `json:"gold_minus_best_other_logit"`
	KVFullMaxAbsDiff    float64            `json:"kv_vs_full_final_logit_max_abs_diff"`
}

func findTokenSubsequence(haystack, needle []int) int {
	if len(needle) == 0 {
		return -1
	}
	for i := 0; i+len(needle) <= len(haystack); i++ {
		if slices.Equal(haystack[i:i+len(needle)], needle) {
			return i
		}
	}
	return -1
}

// Run only with TINYGPT_ANSWER_DECISION_PROBE_OUT set. This reads frozen
// checkpoints/cases and writes a diagnostic; it does not train or alter them.
func TestAnswerDecisionProbeForFrozenDirections(t *testing.T) {
	out := os.Getenv("TINYGPT_ANSWER_DECISION_PROBE_OUT")
	if out == "" {
		t.Skip("set TINYGPT_ANSWER_DECISION_PROBE_OUT to run the one-time logit probe")
	}
	if _, err := os.Stat(out); err == nil {
		t.Fatalf("preserving existing probe output: %s", out)
	} else if !os.IsNotExist(err) {
		t.Fatal(err)
	}
	models := []string{
		"out/reasoning-expansion/semantic-contrast-v1/size/size-direct-s42/step000500.json",
		"out/reasoning-expansion/answer-only-values-ab-v2/answer-only-values-step500.json",
	}
	modelSHA := make([]string, len(models))
	for i, path := range models {
		data, err := os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		modelSHA[i] = training.TrainingDigest(data)
	}
	caseFiles := []string{
		"data/reasoning-diagnostics/answer-only-values-v2/exact-anchor-and-same-pair-two-by-two.direct.jsonl",
		"data/reasoning-diagnostics/answer-only-values-v2/new-name-direction-families.direct.jsonl",
	}
	var cases []ReasonCase
	for _, path := range caseFiles {
		rows, err := data.ReadJSONL[ReasonCase](path)
		if err != nil {
			t.Fatal(err)
		}
		cases = append(cases, rows...)
	}
	persona, err := data.LoadPersona("data/reasoning-single-fact-semantic/v2/persona.json")
	if err != nil {
		t.Fatal(err)
	}
	results := make([]answerDecisionProbeResult, 0, len(models)*len(cases))
	for modelIndex, modelPath := range models {
		m, tok, err := training.LoadCheckpoint(modelPath)
		if err != nil {
			t.Fatal(err)
		}
		if m.Config.Context != 4096 {
			t.Fatalf("unexpected context for %s: %d", modelPath, m.Config.Context)
		}
		classIDs := map[string]int{}
		for label, initial := range map[string]rune{"是": '是', "否": '否', "无法确定": '无'} {
			id, ok := tok.SingleRuneID(initial)
			if !ok {
				t.Fatalf("class initial %q missing", initial)
			}
			classIDs[label] = id
		}
		answerPrefix, err := tok.Encode("答案：")
		if err != nil {
			t.Fatal(err)
		}
		for _, c := range cases {
			prompt, err := data.ChatPrompt(tok, persona, nil, c.Question, m.Config.Context-len(answerPrefix)-1)
			if err != nil {
				t.Fatalf("%s prompt: %v", c.ID, err)
			}
			ids := append(append([]int(nil), prompt...), answerPrefix...)
			decoded, err := tok.DecodeStrict(ids)
			if err != nil {
				t.Fatalf("%s prompt did not round-trip: %v", c.ID, err)
			}
			factIDs, err := tok.Encode(c.Facts[0])
			if err != nil {
				t.Fatal(err)
			}
			questionIDs, err := tok.Encode(c.Question)
			if err != nil {
				t.Fatal(err)
			}
			factStart := findTokenSubsequence(ids, factIDs)
			questionStart := findTokenSubsequence(ids, questionIDs)
			if factStart < 0 || questionStart < 0 {
				t.Fatalf("%s fact/query tokens missing from actual prompt", c.ID)
			}
			full, err := m.Forward(&autograd.Tape{}, ids)
			if err != nil {
				t.Fatalf("%s full forward: %v", c.ID, err)
			}
			cache := model.NewDecoder(m)
			var cached []float64
			for _, id := range ids {
				cached, err = cache.Next(id)
				if err != nil {
					t.Fatalf("%s cached forward: %v", c.ID, err)
				}
			}
			classLogits := map[string]float64{}
			bestLabel, bestValue := "", math.Inf(-1)
			goldValue := math.Inf(-1)
			bestOther := math.Inf(-1)
			for _, label := range []string{"是", "否", "无法确定"} {
				value := full[len(full)-1][classIDs[label]].Data
				classLogits[label] = value
				if value > bestValue {
					bestLabel, bestValue = label, value
				}
				if label == c.Answer {
					goldValue = value
				} else if value > bestOther {
					bestOther = value
				}
			}
			maxDiff := 0.0
			for i, value := range cached {
				diff := math.Abs(value - full[len(full)-1][i].Data)
				if diff > maxDiff {
					maxDiff = diff
				}
			}
			if maxDiff > 1e-8 {
				t.Fatalf("%s cache/full mismatch: %g", c.ID, maxDiff)
			}
			results = append(results, answerDecisionProbeResult{
				Model: modelPath, ModelSHA256: modelSHA[modelIndex], CaseID: c.ID, Question: c.Question, Gold: c.Answer,
				PromptTokenIDs: ids, DecodedPrompt: decoded, ContextLength: len(prompt),
				FactSpan: []int{factStart, factStart + len(factIDs)}, QuestionSpan: []int{questionStart, questionStart + len(questionIDs)},
				AnswerPrefixSpan: []int{len(prompt), len(ids)}, AnswerValuePosition: len(ids) - 1,
				ClassLogits: classLogits, TopClassInitial: bestLabel, GoldMargin: goldValue - bestOther, KVFullMaxAbsDiff: maxDiff,
			})
		}
	}
	data, err := json.MarshalIndent(map[string]any{
		"schema": "answer-decision-logit-probe-v1", "purpose": "diagnostic only; teacher-forced after the canonical direct answer prefix; not a free-generation capability score",
		"answer_prefix": "答案：", "class_initials": map[string]string{"是": "是", "否": "否", "无法确定": "无"},
		"models": models, "case_files": caseFiles, "free_generation_evaluated_separately": true, "results": results,
	}, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	if err := os.MkdirAll(filepath.Dir(out), 0755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(out, data, 0644); err != nil {
		t.Fatal(err)
	}
	t.Logf("wrote %d direct answer-position probes to %s", len(results), out)
}
