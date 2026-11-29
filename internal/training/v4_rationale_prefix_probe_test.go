package training

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"tinygpt/internal/data"
	"tinygpt/internal/generate"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

const v4RationalePrefixProbeOut = "out/reasoning-expansion/v4-rationale-prefix-probe-v1"

type rationalePrefixRow struct {
	ID         string `json:"id"`
	Task       string `json:"task"`
	Group      string `json:"group"`
	Answer     string `json:"answer"`
	Variant    string `json:"variant"`
	Generated  string `json:"generated_completion"`
	StopReason string `json:"stop_reason"`
	Predicted  string `json:"predicted"`
	Valid      bool   `json:"valid"`
	Correct    bool   `json:"correct"`
}

type rationalePrefixCounts struct {
	Correct int            `json:"correct"`
	Total   int            `json:"total"`
	Valid   int            `json:"valid"`
	Stop    int            `json:"normal_stop"`
	PerGold map[string]int `json:"correct_by_gold"`
	Pred    map[string]int `json:"predicted_counts"`
	Groups  struct {
		Correct int `json:"correct"`
		Total   int `json:"total"`
	} `json:"complete_counterfactual_groups"`
}

type rationalePrefixReport struct {
	Schema     string                                      `json:"schema"`
	Checkpoint map[string]string                           `json:"checkpoint"`
	Inputs     map[string]string                           `json:"input_sha256"`
	Method     string                                      `json:"method"`
	Scores     map[string]map[string]rationalePrefixCounts `json:"scores"`
	Paired     map[string]map[string]int                   `json:"paired_by_task"`
	Rows       []rationalePrefixRow                        `json:"rows"`
	Limits     []string                                    `json:"limitations"`
}

func rationaleProbeSHA(data []byte) string {
	sum := sha256.Sum256(data)
	return hex.EncodeToString(sum[:])
}

func rationalePrefixContinuation(m *model.GPT, tok *tokenizer.Tokenizer, persona data.Persona, question, continuationPrefix string) (string, string, bool, error) {
	prompt, err := data.ChatPrompt(tok, persona, nil, question, m.Config.Context-12)
	if err != nil {
		return "", "", false, err
	}
	forced, err := tok.Encode(continuationPrefix)
	if err != nil {
		return "", "", false, err
	}
	ids := append(append([]int{}, prompt...), forced...)
	stop, ok := tok.SingleRuneID('\n')
	if !ok {
		return "", "", false, fmt.Errorf("missing newline token")
	}
	status := generate.DecodeStatus{}
	decoded, err := generate.DecodeWithTokenizer(m, ids, 12, 1, 42, stop, true, &status, tok)
	if err != nil {
		return "", "", false, err
	}
	if len(decoded) < len(ids) {
		return "", "", false, fmt.Errorf("decoder returned shorter sequence")
	}
	text, err := tok.DecodeStrict(decoded[len(ids):])
	return text, status.Reason, status.Reason == "stop", err
}

func rationalePrefixScore(rows []data.ReasonCase, generated []rationalePrefixRow) rationalePrefixCounts {
	result := rationalePrefixCounts{Total: len(rows), PerGold: map[string]int{}, Pred: map[string]int{}}
	groupExpected, groupCorrect := map[string]int{}, map[string]int{}
	for _, c := range rows {
		groupExpected[c.Group]++
	}
	for _, r := range generated {
		if r.StopReason == "stop" {
			result.Stop++
		}
		if r.Valid {
			result.Valid++
		}
		if r.Correct {
			result.Correct++
			result.PerGold[r.Answer]++
		}
		result.Pred[r.Predicted]++
		if r.Correct {
			groupCorrect[r.Group]++
		}
	}
	result.Groups.Total = len(groupExpected)
	for group, expected := range groupExpected {
		if groupCorrect[group] == expected {
			result.Groups.Correct++
		}
	}
	return result
}

// This is an offline teacher-forced diagnostic, not a runtime answering path.
func TestV4RationalePrefixProbe(t *testing.T) {
	requireHistoricalProbeOptIn(t)
	logHistoricalProbeStart(t)
	const checkpointPath = "out/reasoning-expansion/v4-compositional-trace-target-v1/step001000.json"
	checkpointData, err := os.ReadFile(checkpointPath)
	if err != nil {
		t.Fatal(err)
	}
	m, tok, err := LoadCheckpointBytes(checkpointData)
	if err != nil {
		t.Fatal(err)
	}
	persona, err := data.LoadPersona("data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	root := "data/reasoning-expansion/v4-rationale-prefix-probe-v1"
	report := rationalePrefixReport{
		Schema:     "v4-rationale-prefix-probe-report-v1",
		Checkpoint: map[string]string{"path": checkpointPath, "sha256": rationaleProbeSHA(checkpointData)},
		Inputs:     map[string]string{}, Scores: map[string]map[string]rationalePrefixCounts{},
		Paired: map[string]map[string]int{},
		Method: "For each fixed dev question, append either the original generic or independently validated gold rationale tokens to the exact prompt, then greedily generate only the answer field. No weights or runtime behavior change.",
		Limits: []string{
			"The gold-rationale condition supplies the correct derivation and measures answer selection conditioned on it; it is not end-to-end model reasoning.",
			"The two conditions use the same previously opened development questions; no test split is read.",
			"This localizes failure between producing a usable rationale and selecting its label, but does not identify a unique internal mechanism.",
		},
	}
	allRows := []rationalePrefixRow{}
	allCases := map[string]map[string][]data.ReasonCase{}
	allGenerated := map[string]map[string][]rationalePrefixRow{}
	for _, task := range []string{"size", "information"} {
		allCases[task], allGenerated[task] = map[string][]data.ReasonCase{}, map[string][]rationalePrefixRow{}
		for _, variant := range []string{"generic", "gold"} {
			path := filepath.Join(root, task+"-dev."+variant+"-prefix.jsonl")
			raw, err := os.ReadFile(path)
			if err != nil {
				t.Fatal(err)
			}
			report.Inputs[filepath.Base(path)] = rationaleProbeSHA(raw)
			cases, err := data.ReadJSONL[data.ReasonCase](path)
			if err != nil {
				t.Fatal(err)
			}
			allCases[task][variant] = cases
			for _, c := range cases {
				original, injected, ok := strings.Cut(c.Question, "\n答：")
				if !ok || injected == "" {
					t.Fatalf("bad probe question encoding for %s", c.ID)
				}
				if variant == "generic" {
					if injected != "推导：根据已知信息判断；" {
						t.Fatalf("generic prefix mismatch for %s: %q", c.ID, injected)
					}
					injected += "答案："
				} else {
					if !strings.HasPrefix(injected, "推导：") || !strings.HasSuffix(injected, "；") {
						t.Fatalf("gold prefix malformed for %s: %q", c.ID, injected)
					}
					injected += "答案："
				}
				completion, stopReason, stopped, err := rationalePrefixContinuation(m, tok, persona, original, injected)
				if err != nil {
					t.Fatalf("probe generation %s %s: %v", variant, c.ID, err)
				}
				predicted := strings.TrimSuffix(completion, "。")
				valid := stopped && (predicted == "是" || predicted == "否" || predicted == "无法确定") && completion == predicted+"。"
				r := rationalePrefixRow{ID: c.ID, Task: task, Group: c.Group, Answer: c.Answer, Variant: variant, Generated: completion, Predicted: predicted, Valid: valid, Correct: valid && predicted == c.Answer}
				r.StopReason = stopReason
				if !stopped {
					r.Predicted = "<no-stop:" + stopReason + ">"
				}
				allGenerated[task][variant] = append(allGenerated[task][variant], r)
				allRows = append(allRows, r)
			}
		}
		baselineRows := allGenerated[task]["generic"]
		goldRows := allGenerated[task]["gold"]
		if len(baselineRows) != len(goldRows) {
			t.Fatalf("variant row mismatch for %s", task)
		}
		genericCounts := rationalePrefixScore(allCases[task]["generic"], baselineRows)
		goldCounts := rationalePrefixScore(allCases[task]["gold"], goldRows)
		report.Scores[task] = map[string]rationalePrefixCounts{"generic": genericCounts, "gold": goldCounts}
		paired := map[string]int{"both_correct": 0, "gold_only_correct": 0, "generic_only_correct": 0, "both_wrong": 0}
		for i := range baselineRows {
			g, q := baselineRows[i], goldRows[i]
			if g.ID != q.ID || g.Answer != q.Answer {
				t.Fatalf("variant alignment mismatch at %s index %d", task, i)
			}
			switch {
			case g.Correct && q.Correct:
				paired["both_correct"]++
			case !g.Correct && q.Correct:
				paired["gold_only_correct"]++
			case g.Correct && !q.Correct:
				paired["generic_only_correct"]++
			default:
				paired["both_wrong"]++
			}
		}
		report.Paired[task] = paired
	}
	report.Rows = allRows
	raw, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	path := historicalProbeOutputPath(t, "out/historical-probe-runs", filepath.Join(v4RationalePrefixProbeOut, "report.json"))
	if err := os.MkdirAll(filepath.Dir(path), 0755); err != nil {
		t.Fatal(err)
	}
	f, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := f.Write(append(raw, '\n')); err != nil {
		f.Close()
		t.Fatal(err)
	}
	if err := f.Close(); err != nil {
		t.Fatal(err)
	}
	t.Logf("saved rationale prefix probe report %s sha256=%s", path, rationaleProbeSHA(append(raw, '\n')))
}

// TestV4SupportOnlyPrefixProbe removes the explicit conclusion from the
// rationale condition. It reuses the generic-prefix rows from the same model
// and fixed dev set, so only the supplied prefix changes.
func TestV4SupportOnlyPrefixProbe(t *testing.T) {
	requireHistoricalProbeOptIn(t)
	logHistoricalProbeStart(t)
	const checkpointPath = "out/reasoning-expansion/v4-compositional-trace-target-v1/step001000.json"
	checkpointData, err := os.ReadFile(checkpointPath)
	if err != nil {
		t.Fatal(err)
	}
	m, tok, err := LoadCheckpointBytes(checkpointData)
	if err != nil {
		t.Fatal(err)
	}
	persona, err := data.LoadPersona("data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	baseRaw, err := os.ReadFile("out/reasoning-expansion/v4-rationale-prefix-probe-v1/report.json")
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(string(baseRaw), rationaleProbeSHA(checkpointData)) {
		t.Fatal("generic baseline does not reference the pinned checkpoint")
	}
	var baseline struct {
		Rows []rationalePrefixRow `json:"rows"`
	}
	if err := json.Unmarshal(baseRaw, &baseline); err != nil {
		t.Fatal(err)
	}
	baseByTask := map[string][]rationalePrefixRow{}
	for _, row := range baseline.Rows {
		if row.Variant == "generic" {
			baseByTask[row.Task] = append(baseByTask[row.Task], row)
		}
	}
	root := "data/reasoning-expansion/v4-support-prefix-probe-v1"
	report := rationalePrefixReport{
		Schema:     "v4-support-prefix-probe-report-v1",
		Checkpoint: map[string]string{"path": checkpointPath, "sha256": rationaleProbeSHA(checkpointData)},
		Inputs:     map[string]string{"generic-baseline-report.json": rationaleProbeSHA(baseRaw)},
		Scores:     map[string]map[string]rationalePrefixCounts{},
		Paired:     map[string]map[string]int{},
		Method:     "Using the fixed step1000 checkpoint and same dev cases, compare the existing generic-prefix outputs with outputs after a support-facts/rules-only prefix that contains no conclusion or answer label.",
		Limits: []string{
			"Repeating the support facts is a diagnostic conditioning intervention, not end-to-end reasoning.",
			"The generic baseline is from the same checkpoint and identical dev cases; only the supplied rationale prefix differs.",
			"These opened dev questions are not blind evidence; no test split is read.",
		},
	}
	allRows := []rationalePrefixRow{}
	for _, task := range []string{"size", "information"} {
		path := filepath.Join(root, task+"-dev.support-prefix.jsonl")
		raw, err := os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		report.Inputs[filepath.Base(path)] = rationaleProbeSHA(raw)
		cases, err := data.ReadJSONL[data.ReasonCase](path)
		if err != nil {
			t.Fatal(err)
		}
		results := make([]rationalePrefixRow, 0, len(cases))
		for _, c := range cases {
			original, injected, ok := strings.Cut(c.Question, "\n答：")
			if !ok || !strings.HasPrefix(injected, "推导：") || !strings.HasSuffix(injected, "；") {
				t.Fatalf("bad support-only question prefix for %s", c.ID)
			}
			forced := strings.TrimSuffix(injected, "；") + "；答案："
			completion, stopReason, stopped, err := rationalePrefixContinuation(m, tok, persona, original, forced)
			if err != nil {
				t.Fatalf("support prefix generation %s: %v", c.ID, err)
			}
			predicted := strings.TrimSuffix(completion, "。")
			valid := stopped && (predicted == "是" || predicted == "否" || predicted == "无法确定") && completion == predicted+"。"
			if !stopped {
				predicted = "<no-stop:" + stopReason + ">"
			}
			results = append(results, rationalePrefixRow{ID: c.ID, Task: task, Group: c.Group, Answer: c.Answer, Variant: "support_only", Generated: completion, StopReason: stopReason, Predicted: predicted, Valid: valid, Correct: valid && predicted == c.Answer})
		}
		generic := baseByTask[task]
		if len(generic) != len(results) || len(cases) != len(results) {
			t.Fatalf("generic baseline alignment mismatch for %s: base=%d cases=%d treatment=%d", task, len(generic), len(cases), len(results))
		}
		baselineCases := make([]data.ReasonCase, len(cases))
		for i := range cases {
			baselineCases[i] = cases[i]
			baselineCases[i].Answer = generic[i].Answer
			if cases[i].ID != generic[i].ID || cases[i].Answer != generic[i].Answer {
				t.Fatalf("baseline data mismatch for %s row %d", task, i)
			}
		}
		baseCounts := rationalePrefixScore(baselineCases, generic)
		resultCounts := rationalePrefixScore(cases, results)
		report.Scores[task] = map[string]rationalePrefixCounts{"generic": baseCounts, "support_only": resultCounts}
		paired := map[string]int{"both_correct": 0, "support_only_correct": 0, "generic_only_correct": 0, "both_wrong": 0}
		for i := range generic {
			g, s := generic[i], results[i]
			if g.ID != s.ID || g.Answer != s.Answer {
				t.Fatalf("paired row mismatch for %s row %d", task, i)
			}
			switch {
			case g.Correct && s.Correct:
				paired["both_correct"]++
			case !g.Correct && s.Correct:
				paired["support_only_correct"]++
			case g.Correct && !s.Correct:
				paired["generic_only_correct"]++
			default:
				paired["both_wrong"]++
			}
		}
		report.Paired[task] = paired
		allRows = append(allRows, results...)
	}
	report.Rows = allRows
	raw, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	path := historicalProbeOutputPath(t, "out/historical-probe-runs", filepath.Join(v4RationalePrefixProbeOut, "support-only-report.json"))
	if err := os.MkdirAll(filepath.Dir(path), 0755); err != nil {
		t.Fatal(err)
	}
	f, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := f.Write(append(raw, '\n')); err != nil {
		f.Close()
		t.Fatal(err)
	}
	if err := f.Close(); err != nil {
		t.Fatal(err)
	}
	t.Logf("saved support-only prefix report %s sha256=%s", path, rationaleProbeSHA(append(raw, '\n')))
}
