package eval

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
	"tinygpt/internal/data"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
	"tinygpt/internal/training"
)

// Use a real saved and reloaded model.GPT. With all other weights zero, the active
// absolute-position dimension chooses each output token, including whitespace.
func TestDirectEvalGeneratedWhitespaceAndPartialScenes(t *testing.T) {
	p, err := data.LoadPersona("data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	raw := "\t答案：是。 "
	tok := tokenizer.NewTokenizer(p.Prefix() + "问：答：甲乙\n" + raw)
	m, err := model.NewGPT(model.Config{VocabSize: tok.Size(), Context: 128, Dim: 16, Heads: 1, Layers: 1, Fused: true}, 42)
	if err != nil {
		t.Fatal(err)
	}
	for _, v := range m.Parameters {
		v.Data = 0
	}
	for _, v := range m.FinalGamma {
		v.Data = 1
	}
	prefix, err := data.ChatPrompt(tok, p, nil, "甲", 100)
	if err != nil {
		t.Fatal(err)
	}
	sequence, err := tok.Encode(raw + "\n")
	if err != nil {
		t.Fatal(err)
	}
	for i, id := range sequence {
		m.Position[len(prefix)-1+i][i].Data = 1
		m.Head[i][id].Data = 100
	}
	dir := t.TempDir()
	model := filepath.Join(dir, "model.json")
	if err := training.SaveCheckpoint(model, m, tok); err != nil {
		t.Fatal(err)
	}
	cases := filepath.Join(dir, "cases.jsonl")
	var data []byte
	for _, q := range []string{"甲", "乙"} {
		line, _ := json.Marshal(ReasonCase{ID: q, Question: q, Task: "size", Difficulty: "basic", Answer: "是", Group: "one"})
		data = append(append(data, line...), '\n')
	}
	if err := os.WriteFile(cases, data, 0600); err != nil {
		t.Fatal(err)
	}
	for _, filter := range []string{"-limit", "-per-group"} {
		t.Run(filter, func(t *testing.T) {
			out := filepath.Join(dir, "out.json")
			if err := ReasoningCommand([]string{"-model", model, "-cases", cases, "-training", cases, "-out", out, "-answer-format", "direct", "-tokens", "16", filter, "1"}); err != nil {
				t.Fatal(err)
			}
			var report struct {
				Results []ReasonResult
				Groups  map[string]map[string]int `json:"scene_consistency"`
			}
			data, err := os.ReadFile(out)
			if err != nil {
				t.Fatal(err)
			}
			if err := json.Unmarshal(data, &report); err != nil {
				t.Fatal(err)
			}
			if len(report.Results) != 1 {
				t.Fatalf("results=%d", len(report.Results))
			}
			r := report.Results[0]
			if r.Generated != raw || r.Error == "" || r.Correct || r.StopReason != "stop" {
				t.Errorf("generated=%q correct=%t error=%q stop=%s", r.Generated, r.Correct, r.Error, r.StopReason)
			}
			s := report.Groups["size"]
			if s["total_groups"] != 0 || s["partial_groups"] != 1 || s["correct_groups"] != 0 {
				t.Errorf("group counts %v", s)
			}
		})
	}
}

func TestCompleteAndPartialSceneConsistency(t *testing.T) {
	var cases []ReasonCase
	var results []ReasonResult
	for _, group := range []string{"perfect", "failed", "partial", "untouched"} {
		for i := 0; i < 3; i++ {
			c := ReasonCase{Group: group, Task: "size"}
			cases = append(cases, c)
			if group == "untouched" || group == "partial" && i > 0 {
				continue
			}
			results = append(results, ReasonResult{Case: c, Correct: group != "failed" || i != 2})
		}
	}
	scores, partial := sceneConsistency(cases, results)
	if scores["size"] != (groupScore{Correct: 1, Total: 2, Partial: 1}) || len(partial) != 1 || partial["size/partial"] != (sceneProgress{Expected: 3, Evaluated: 1}) {
		t.Fatalf("%+v %+v", scores, partial)
	}
}
