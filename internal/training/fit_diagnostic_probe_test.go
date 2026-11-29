package training

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"testing"
	"tinygpt/internal/data"
	"tinygpt/internal/model"
)

// Offline fit-diagnostic probe. It is inert in the regular suite; set
// TINYGPT_FIT_CASES, TINYGPT_FIT_CHECKPOINTS (comma separated name=path) and
// TINYGPT_FIT_OUT to run it explicitly.

type fitProbeScore struct {
	Correct int     `json:"correct"`
	Total   int     `json:"total"`
	MeanCE  float64 `json:"mean_three_class_ce"`
}

type fitProbeCheckpoint struct {
	Path       string                    `json:"path"`
	SHA256     string                    `json:"sha256"`
	Config     model.Config              `json:"config"`
	All        fitProbeScore             `json:"all"`
	ByTask     map[string]fitProbeScore  `json:"by_task"`
	ByGold     map[string]fitProbeScore  `json:"by_gold"`
	ByGroup    map[string]fitProbeScore  `json:"by_group_complete"`
	Prediction map[string]map[string]int `json:"prediction_of_gold"`
}

type fitProbeReport struct {
	Schema      string                        `json:"schema"`
	Protocol    string                        `json:"protocol"`
	Cases       string                        `json:"cases"`
	CasesSHA256 string                        `json:"cases_sha256"`
	Rows        int                           `json:"rows"`
	Groups      int                           `json:"groups"`
	Checkpoints map[string]fitProbeCheckpoint `json:"checkpoints"`
}

func fitProbeFileSHA(path string) (string, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return "", err
	}
	sum := sha256.Sum256(data)
	return hex.EncodeToString(sum[:]), nil
}

func TestFitDiagnosticAnswerPositionProbe(t *testing.T) {
	casesPath := os.Getenv("TINYGPT_FIT_CASES")
	checkpointsSpec := os.Getenv("TINYGPT_FIT_CHECKPOINTS")
	outPath := os.Getenv("TINYGPT_FIT_OUT")
	if casesPath == "" || checkpointsSpec == "" || outPath == "" {
		t.Skip("set TINYGPT_FIT_CASES, TINYGPT_FIT_CHECKPOINTS and TINYGPT_FIT_OUT to run the fit diagnostic probe")
	}
	if _, err := os.Stat(outPath); err == nil {
		t.Fatalf("preserve existing probe output: %s", outPath)
	} else if !os.IsNotExist(err) {
		t.Fatal(err)
	}
	casesSHA, err := fitProbeFileSHA(casesPath)
	if err != nil {
		t.Fatal(err)
	}
	rows, err := data.ReadJSONL[data.DialogExample](casesPath)
	if err != nil {
		t.Fatal(err)
	}
	persona, err := data.LoadPersona("data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	groups := map[string]bool{}
	for _, row := range rows {
		if row.Group != "" {
			groups[row.Group] = true
		}
	}
	report := fitProbeReport{
		Schema:      "fit-diagnostic-answer-position-v1",
		Protocol:    "Teacher-forced three-class cross-entropy at the first answer token, using the gold assistant prefix through the ；答案： marker. Not free generation.",
		Cases:       casesPath,
		CasesSHA256: casesSHA,
		Rows:        len(rows),
		Groups:      len(groups),
		Checkpoints: map[string]fitProbeCheckpoint{},
	}
	specs := strings.Split(checkpointsSpec, ",")
	sort.Strings(specs)
	for _, spec := range specs {
		parts := strings.SplitN(spec, "=", 2)
		if len(parts) != 2 {
			t.Fatalf("bad checkpoint spec %q; want name=path", spec)
		}
		name, path := parts[0], parts[1]
		model, tok, err := LoadCheckpoint(path)
		if err != nil {
			t.Fatalf("%s: %v", name, err)
		}
		sha, err := fitProbeFileSHA(path)
		if err != nil {
			t.Fatal(err)
		}
		result := fitProbeCheckpoint{
			Path: path, SHA256: sha, Config: model.Config,
			ByTask: map[string]fitProbeScore{}, ByGold: map[string]fitProbeScore{},
			Prediction: map[string]map[string]int{},
		}
		correctByGroup := map[string]int{}
		expectedByGroup := map[string]int{}
		for _, row := range rows {
			logits, err := goldPrefixNextClassLogits(model, tok, persona, row)
			if err != nil {
				t.Fatalf("%s %s: %v", name, row.ID, err)
			}
			gold := -1
			for i, label := range []string{"是", "否", "无法确定"} {
				if row.Answer == label {
					gold = i
				}
			}
			if gold < 0 {
				t.Fatalf("%s: unsupported answer %q", row.ID, row.Answer)
			}
			pred := goldPrefixArgmax(logits)
			ce := goldPrefixCE(logits, gold)
			ok := pred == gold
			add := func(score *fitProbeScore) {
				score.Total++
				score.MeanCE += ce
				if ok {
					score.Correct++
				}
			}
			add(&result.All)
			task := result.ByTask[row.Category]
			add(&task)
			result.ByTask[row.Category] = task
			byGold := result.ByGold[row.Answer]
			add(&byGold)
			result.ByGold[row.Answer] = byGold
			if result.Prediction[row.Answer] == nil {
				result.Prediction[row.Answer] = map[string]int{}
			}
			result.Prediction[row.Answer][[]string{"是", "否", "无法确定"}[pred]]++
			if row.Group != "" {
				expectedByGroup[row.Group]++
				if ok {
					correctByGroup[row.Group]++
				}
			}
		}
		finish := func(score *fitProbeScore) {
			if score.Total > 0 {
				score.MeanCE /= float64(score.Total)
			}
		}
		finish(&result.All)
		for k, v := range result.ByTask {
			finish(&v)
			result.ByTask[k] = v
		}
		for k, v := range result.ByGold {
			finish(&v)
			result.ByGold[k] = v
		}
		correct := 0
		for group, expected := range expectedByGroup {
			if correctByGroup[group] == expected {
				correct++
			}
		}
		result.ByGroup = map[string]fitProbeScore{"complete_groups": {Correct: correct, Total: len(expectedByGroup)}}
		report.Checkpoints[name] = result
		fmt.Printf("fit-probe %s rows=%d correct=%d ce=%.4f complete_groups=%d/%d\n",
			name, result.All.Total, result.All.Correct, result.All.MeanCE, correct, len(expectedByGroup))
		for task, score := range result.ByTask {
			fmt.Printf("  %s correct=%d/%d ce=%.4f\n", task, score.Correct, score.Total, score.MeanCE)
		}
	}
	if err := os.MkdirAll(filepath.Dir(outPath), 0755); err != nil {
		t.Fatal(err)
	}
	data, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(outPath, data, 0644); err != nil {
		t.Fatal(err)
	}
	fmt.Printf("fit-probe report=%s\n", outPath)
}
