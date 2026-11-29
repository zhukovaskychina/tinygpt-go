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
)

const v4SingleMessageFewshotOut = "out/reasoning-expansion/v4-single-message-fewshot-probe-v1"

type singleMessageFewshotReport struct {
	Schema      string                              `json:"schema"`
	Checkpoint  map[string]string                   `json:"checkpoint"`
	Sources     map[string]string                   `json:"source_sha256"`
	Prompt      map[string]string                   `json:"prompt_text_by_task"`
	Method      string                              `json:"method"`
	Scores      map[string]map[string]fewshotCounts `json:"scores"`
	Paired      map[string]map[string]int           `json:"paired_by_task"`
	Rows        []fewshotRow                        `json:"rows"`
	Limitations []string                            `json:"limitations"`
}

func singleMessagePrompt(task, question string) string {
	history := fewshotHistory(task)
	var b strings.Builder
	for i := 0; i+1 < len(history); i += 2 {
		b.WriteString("问：")
		b.WriteString(history[i].Content)
		b.WriteString("答：")
		b.WriteString(history[i+1].Content)
	}
	b.WriteString("问：")
	b.WriteString(question)
	return b.String()
}

func singleMessageSHA(data []byte) string {
	sum := sha256.Sum256(data)
	return hex.EncodeToString(sum[:])
}

func TestV4SingleMessageFewshotPromptProbe(t *testing.T) {
	requireHistoricalProbeOptIn(t)
	logHistoricalProbeStart(t)
	const checkpointPath = "out/reasoning-expansion/v4-compositional-trace-target-v1/step001000.json"
	const previousReportPath = "out/reasoning-expansion/v4-fewshot-prompt-probe-v1/report.json"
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
	previousRaw, err := os.ReadFile(previousReportPath)
	if err != nil {
		t.Fatal(err)
	}
	var previous fewshotProbeReport
	if err := json.Unmarshal(previousRaw, &previous); err != nil {
		t.Fatal(err)
	}
	if previous.Checkpoint["sha256"] != singleMessageSHA(checkpointData) {
		t.Fatal("previous baseline uses a different checkpoint")
	}
	baseline := map[string]fewshotRow{}
	for _, row := range previous.Rows {
		baseline[row.ID] = row
	}
	report := singleMessageFewshotReport{
		Schema:     "v4-single-message-fewshot-prompt-probe-v1",
		Checkpoint: map[string]string{"path": checkpointPath, "sha256": singleMessageSHA(checkpointData)},
		Sources:    map[string]string{"multi_turn_probe_report.json": singleMessageSHA(previousRaw)},
		Prompt:     map[string]string{}, Scores: map[string]map[string]fewshotCounts{}, Paired: map[string]map[string]int{},
		Method: "Reuse the exact checkpoint, questions and generated baseline from the paired prompt probe; replace conversational history with the same three solved examples embedded in a single user message, preserving the model's single-turn input structure.",
		Limitations: []string{
			"Examples are explicit prompt conditioning and can guide pattern completion; this is not standalone reasoning.",
			"All questions are previously opened development cases; no test data is read.",
			"No training, retrieval, runtime rule solver, task routing, or checkpoint changes are used.",
		},
	}
	for _, task := range []string{"size", "information"} {
		dataPath := "data/reasoning-expansion/v4-all-kinds-v2/" + task + "-dev.proof.jsonl"
		raw, err := os.ReadFile(dataPath)
		if err != nil {
			t.Fatal(err)
		}
		report.Sources[dataPath] = singleMessageSHA(raw)
		cases, err := data.ReadJSONL[data.ReasonCase](dataPath)
		if err != nil {
			t.Fatal(err)
		}
		prefix := singleMessagePrompt(task, "")
		if _, err := tok.Encode(prefix); err != nil {
			t.Fatalf("fewshot prompt has OOV chars: %v", err)
		}
		report.Prompt[task] = prefix
		rows := make([]fewshotRow, 0, len(cases))
		for _, c := range cases {
			base, ok := baseline[c.ID]
			if !ok || base.Answer != c.Answer || base.Question != c.Question || base.Task != c.Task {
				t.Fatalf("baseline row missing/mismatched: %s", c.ID)
			}
			question := singleMessagePrompt(task, c.Question)
			var status generate.DecodeStatus
			generated, err := data.ReplyStatus(m, tok, persona, nil, question, 96, 1, 42, true, &status)
			if err != nil {
				generated = "<generation-error>"
				status.Reason = "error"
			}
			predicted, parseErr := data.ParseDecodedReason(generated, status)
			valid := parseErr == nil
			rows = append(rows, fewshotRow{
				ID: c.ID, Task: task, Group: c.Group, Difficulty: c.Difficulty, Question: c.Question, Answer: c.Answer,
				Baseline: base.Baseline, BaselinePred: base.BaselinePred, BaselineValid: base.BaselineValid, BaselineCorrect: base.BaselineCorrect, StopBaseline: base.StopBaseline,
				Fewshot: generated, FewshotPred: predicted, FewshotValid: valid, FewshotCorrect: valid && predicted == c.Answer, StopFewshot: status.Reason,
			})
		}
		report.Scores[task] = map[string]fewshotCounts{
			"baseline":                  fewshotMetrics(rows, false),
			"single_message_three_shot": fewshotMetrics(rows, true),
		}
		paired := map[string]int{"both_correct": 0, "single_message_only_correct": 0, "baseline_only_correct": 0, "both_wrong": 0}
		for _, row := range rows {
			switch {
			case row.BaselineCorrect && row.FewshotCorrect:
				paired["both_correct"]++
			case !row.BaselineCorrect && row.FewshotCorrect:
				paired["single_message_only_correct"]++
			case row.BaselineCorrect && !row.FewshotCorrect:
				paired["baseline_only_correct"]++
			default:
				paired["both_wrong"]++
			}
		}
		report.Paired[task] = paired
		report.Rows = append(report.Rows, rows...)
	}
	if len(report.Rows) != 768 {
		t.Fatalf("expected 768 cases, got %d", len(report.Rows))
	}
	raw, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	path := historicalProbeOutputPath(t, "out/historical-probe-runs", filepath.Join(v4SingleMessageFewshotOut, "report.json"))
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
	for task, scores := range report.Scores {
		fmt.Printf("single-message %s: baseline=%d/%d treatment=%d/%d groups=%d/%d format=%d/%d\n",
			task, scores["baseline"].Correct, scores["baseline"].Total, scores["single_message_three_shot"].Correct,
			scores["single_message_three_shot"].Total, scores["single_message_three_shot"].Groups.Correct,
			scores["single_message_three_shot"].Groups.Total, scores["single_message_three_shot"].FormatValid,
			scores["single_message_three_shot"].Total)
	}
	t.Logf("saved single-message fewshot probe %s sha256=%s", path, singleMessageSHA(append(raw, '\n')))
}
