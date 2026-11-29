package training

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"testing"
	"tinygpt/internal/data"
	"tinygpt/internal/generate"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

const v4FewshotProbeOut = "out/reasoning-expansion/v4-fewshot-prompt-probe-v1"

type fewshotRow struct {
	ID              string `json:"id"`
	Task            string `json:"task"`
	Group           string `json:"group"`
	Difficulty      string `json:"difficulty"`
	Question        string `json:"question"`
	Answer          string `json:"answer"`
	Baseline        string `json:"baseline_generated"`
	BaselinePred    string `json:"baseline_predicted"`
	BaselineValid   bool   `json:"baseline_format_valid"`
	BaselineCorrect bool   `json:"baseline_correct"`
	Fewshot         string `json:"fewshot_generated"`
	FewshotPred     string `json:"fewshot_predicted"`
	FewshotValid    bool   `json:"fewshot_format_valid"`
	FewshotCorrect  bool   `json:"fewshot_correct"`
	StopBaseline    string `json:"baseline_stop_reason"`
	StopFewshot     string `json:"fewshot_stop_reason"`
}

type fewshotCounts struct {
	Correct     int            `json:"correct"`
	Total       int            `json:"total"`
	FormatValid int            `json:"format_valid"`
	NormalStop  int            `json:"normal_stop"`
	PerGold     map[string]int `json:"correct_by_gold"`
	Predicted   map[string]int `json:"predicted_answers"`
	Difficulty  map[string]struct {
		Correct int `json:"correct"`
		Total   int `json:"total"`
	} `json:"by_difficulty"`
	Groups struct {
		Correct int `json:"correct"`
		Total   int `json:"total"`
	} `json:"complete_counterfactual_groups"`
}

type fewshotProbeReport struct {
	Schema      string                              `json:"schema"`
	Checkpoint  map[string]string                   `json:"checkpoint"`
	Sources     map[string]string                   `json:"source_sha256"`
	Prompt      map[string][]data.Message           `json:"fewshot_examples"`
	Method      string                              `json:"method"`
	Scores      map[string]map[string]fewshotCounts `json:"scores"`
	Paired      map[string]map[string]int           `json:"paired_by_task"`
	Rows        []fewshotRow                        `json:"rows"`
	Limitations []string                            `json:"limitations"`
}

func fewshotSHA(data []byte) string {
	sum := sha256.Sum256(data)
	return hex.EncodeToString(sum[:])
}

func fewshotHistory(task string) []data.Message {
	if task == "size" {
		return []data.Message{
			{Role: "user", Content: "请根据已知信息回答。甲球比乙球大。乙球比丙球大。甲球比丙球大吗？"},
			{Role: "assistant", Content: "推导：甲球比乙球大，乙球比丙球大，所以甲球比丙球大。；答案：是。"},
			{Role: "user", Content: "请根据已知信息回答。丁球比戊球大。戊球比丁球大吗？"},
			{Role: "assistant", Content: "推导：丁球比戊球大，所以戊球比丁球大不成立。；答案：否。"},
			{Role: "user", Content: "请根据已知信息回答。庚球比辛球大。甲球比乙球大。庚球比甲球大吗？"},
			{Role: "assistant", Content: "推导：现有信息没有说明庚球和甲球的大小关系，也没有说明甲球和庚球的关系。；答案：无法确定。"},
		}
	}
	return []data.Message{
		{Role: "user", Content: "请根据已知信息回答。甲兔在厨房。甲兔在厨房吗？"},
		{Role: "assistant", Content: "推导：甲兔在厨房，所以甲兔在厨房。；答案：是。"},
		{Role: "user", Content: "请根据已知信息回答。乙兔不在书房。乙兔在书房吗？"},
		{Role: "assistant", Content: "推导：乙兔不在书房，所以乙兔在书房不成立。；答案：否。"},
		{Role: "user", Content: "请根据已知信息回答。丙兔只能在客厅或卧室。每个人只能在一个地方。丙兔在客厅吗？"},
		{Role: "assistant", Content: "推导：丙兔只能在客厅或卧室，现有信息没有说明具体在哪一个地方。；答案：无法确定。"},
	}
}

func fewshotEvaluate(m *model.GPT, tok *tokenizer.Tokenizer, persona data.Persona, history []data.Message, c data.ReasonCase) (string, string, string, bool, bool) {
	var status generate.DecodeStatus
	generated, err := data.ReplyStatus(m, tok, persona, history, c.Question, 96, 1, 42, true, &status)
	if err != nil {
		return "", "<error>", "error", false, false
	}
	predicted, parseErr := data.ParseDecodedReason(generated, status)
	return generated, predicted, status.Reason, parseErr == nil, parseErr == nil && predicted == c.Answer
}

func fewshotMetrics(rows []fewshotRow, treatment bool) fewshotCounts {
	out := fewshotCounts{PerGold: map[string]int{}, Predicted: map[string]int{}, Difficulty: map[string]struct {
		Correct int `json:"correct"`
		Total   int `json:"total"`
	}{}}
	groups := map[string][2]int{}
	for _, row := range rows {
		pred, correct, valid, stop := row.BaselinePred, row.BaselineCorrect, row.BaselineValid, row.StopBaseline
		if treatment {
			pred, correct, valid, stop = row.FewshotPred, row.FewshotCorrect, row.FewshotValid, row.StopFewshot
		}
		out.Total++
		if correct {
			out.Correct++
			out.PerGold[row.Answer]++
		}
		if valid {
			out.FormatValid++
		}
		if stop == "stop" {
			out.NormalStop++
		}
		out.Predicted[pred]++
		d := out.Difficulty[row.Difficulty]
		d.Total++
		if correct {
			d.Correct++
		}
		out.Difficulty[row.Difficulty] = d
		g := groups[row.Group]
		g[1]++
		if correct {
			g[0]++
		}
		groups[row.Group] = g
	}
	out.Groups.Total = len(groups)
	for _, group := range groups {
		if group[0] == group[1] {
			out.Groups.Correct++
		}
	}
	return out
}

// This probe holds the model, evaluation cases, and decoding settings fixed;
// the sole change is a fixed in-context demonstration history.
func TestV4FewshotPromptProbe(t *testing.T) {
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
	report := fewshotProbeReport{
		Schema:     "v4-fewshot-prompt-probe-v1",
		Checkpoint: map[string]string{"path": checkpointPath, "sha256": fewshotSHA(checkpointData)},
		Sources:    map[string]string{}, Prompt: map[string][]data.Message{}, Scores: map[string]map[string]fewshotCounts{}, Paired: map[string]map[string]int{},
		Method: "Run each fixed dev case twice with the same checkpoint, generation budget, temperature, greedy decoder and evaluator; the only difference is a task-specific three-example conversation history.",
		Limitations: []string{
			"The demonstrations are explicit context and can guide pattern completion; this is not evidence the model reasons without them.",
			"The same development questions have been opened in prior experiments; they are diagnosis only, not blind generalization evidence.",
			"No training, test split, runtime solver, retrieval, task routing, or checkpoint modification is used.",
		},
	}
	all := map[string][]fewshotRow{}
	for _, task := range []string{"size", "information"} {
		dataPath := "data/reasoning-expansion/v4-all-kinds-v2/" + task + "-dev.proof.jsonl"
		raw, err := os.ReadFile(dataPath)
		if err != nil {
			t.Fatal(err)
		}
		report.Sources[dataPath] = fewshotSHA(raw)
		cases, err := data.ReadJSONL[data.ReasonCase](dataPath)
		if err != nil {
			t.Fatal(err)
		}
		history := fewshotHistory(task)
		for _, message := range history {
			if _, err := tok.Encode(message.Content); err != nil {
				t.Fatalf("fewshot example has OOV chars: %v", err)
			}
		}
		report.Prompt[task] = history
		for _, c := range cases {
			baseline, bp, bs, bv, bc := fewshotEvaluate(m, tok, persona, nil, c)
			fewshot, fp, fs, fv, fc := fewshotEvaluate(m, tok, persona, history, c)
			all[task] = append(all[task], fewshotRow{
				ID: c.ID, Task: c.Task, Group: c.Group, Difficulty: c.Difficulty, Question: c.Question, Answer: c.Answer,
				Baseline: baseline, BaselinePred: bp, BaselineValid: bv, BaselineCorrect: bc, StopBaseline: bs,
				Fewshot: fewshot, FewshotPred: fp, FewshotValid: fv, FewshotCorrect: fc, StopFewshot: fs,
			})
		}
		rows := all[task]
		report.Scores[task] = map[string]fewshotCounts{"baseline": fewshotMetrics(rows, false), "three_shot": fewshotMetrics(rows, true)}
		paired := map[string]int{"both_correct": 0, "fewshot_only_correct": 0, "baseline_only_correct": 0, "both_wrong": 0}
		for _, row := range rows {
			switch {
			case row.BaselineCorrect && row.FewshotCorrect:
				paired["both_correct"]++
			case !row.BaselineCorrect && row.FewshotCorrect:
				paired["fewshot_only_correct"]++
			case row.BaselineCorrect && !row.FewshotCorrect:
				paired["baseline_only_correct"]++
			default:
				paired["both_wrong"]++
			}
		}
		report.Paired[task] = paired
	}
	for _, rows := range all {
		report.Rows = append(report.Rows, rows...)
	}
	if len(report.Rows) != 768 {
		t.Fatalf("expected 768 paired dev rows, got %d", len(report.Rows))
	}
	raw, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	path := historicalProbeOutputPath(t, "out/historical-probe-runs", filepath.Join(v4FewshotProbeOut, "report.json"))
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
	for task, score := range report.Scores {
		fmt.Printf("fewshot %s: baseline=%d/%d three_shot=%d/%d groups=%d/%d stop=%d/%d\n",
			task, score["baseline"].Correct, score["baseline"].Total, score["three_shot"].Correct, score["three_shot"].Total,
			score["three_shot"].Groups.Correct, score["three_shot"].Groups.Total, score["three_shot"].NormalStop, score["three_shot"].Total)
	}
	t.Logf("saved fixed-model fewshot probe %s sha256=%s", path, fewshotSHA(append(raw, '\n')))
}
