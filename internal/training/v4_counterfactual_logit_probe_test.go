package training

import (
	"bytes"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"testing"
	"tinygpt/internal/data"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

const v4CounterfactualLogitProbeOut = "out/reasoning-expansion/fact-dependence-logits-v1/report.json"
const v4PairRankingLogitProbeOut = "out/reasoning-expansion/fact-dependence-logits-v1/pair-ranking-control-v-treatment.json"

var v4DecisionTokens = []string{"是", "否", "无"}
var v4DecisionLabels = []string{"是", "否", "无法确定"}

type v4DecisionLogitRow struct {
	ID          string             `json:"id"`
	QuestionKey string             `json:"question_key"`
	Group       string             `json:"group"`
	Gold        string             `json:"gold"`
	Predicted   string             `json:"conditional_class_argmax"`
	ClassLogits map[string]float64 `json:"class_initial_logits"`
	GoldMargin  float64            `json:"gold_minus_best_other_logit"`
}

type v4DecisionLogitCounts struct {
	Correct int `json:"correct"`
	Total   int `json:"total"`
}

type v4DecisionLogitSummary struct {
	SourceRows          int                              `json:"source_rows"`
	QueryGroups         int                              `json:"answer_changing_query_groups"`
	PairedRows          int                              `json:"rows_in_answer_changing_query_groups"`
	Rows                v4DecisionLogitCounts            `json:"conditional_class_argmax_rows"`
	PerGold             map[string]v4DecisionLogitCounts `json:"per_gold"`
	Confusion           map[string]map[string]int        `json:"confusion"`
	CompleteQueryGroups v4DecisionLogitCounts            `json:"complete_query_groups"`
	DifferentGoldPairs  v4DecisionLogitCounts            `json:"different_gold_row_pairs"`
	MeanGoldMargin      float64                          `json:"mean_gold_margin"`
	MeanMarginByGold    map[string]float64               `json:"mean_gold_margin_by_gold"`
	PerQuestion         map[string][]v4DecisionLogitRow  `json:"per_question_key"`
}

type v4CounterfactualLogitReport struct {
	Schema        string                                       `json:"schema"`
	ProbeContract string                                       `json:"probe_contract"`
	Checkpoints   map[string]map[string]any                    `json:"checkpoints"`
	DataFiles     map[string]map[string]string                 `json:"data_files"`
	Tasks         map[string]map[string]v4DecisionLogitSummary `json:"tasks"`
	Limitations   []string                                     `json:"limitations"`
}

func v4LogitHashFile(path string) (string, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return "", err
	}
	return v4ProbeSHA(data), nil
}

func v4LogitPrompt(m *model.GPT, tok *tokenizer.Tokenizer, p data.Persona, c v4ProbeCase) ([]int, error) {
	return v4ProbePrompt(m, tok, p, c)
}

func v4LogitsForCase(m *model.GPT, tok *tokenizer.Tokenizer, p data.Persona, c v4ProbeCase, tokenIDs []int) ([]float64, string, error) {
	prefix, err := v4LogitPrompt(m, tok, p, c)
	if err != nil {
		return nil, "", err
	}
	decoder := model.NewDecoder(m)
	var logits []float64
	for _, id := range prefix {
		logits, err = decoder.Next(id)
		if err != nil {
			return nil, "", err
		}
	}
	classLogits := make([]float64, len(tokenIDs))
	for i, id := range tokenIDs {
		classLogits[i] = logits[id]
	}
	return classLogits, c.id, nil
}

func v4CounterfactualLogitTask(t *testing.T, checkpoint, task, path string, m *model.GPT, tok *tokenizer.Tokenizer, p data.Persona) (v4DecisionLogitSummary, []byte, error) {
	t.Helper()
	raw, err := os.ReadFile(path)
	if err != nil {
		return v4DecisionLogitSummary{}, nil, err
	}
	seenIDs, groupSplits := map[string]bool{}, map[string]string{}
	rows, _, err := v4ProbeRead(path, "test", task, seenIDs, groupSplits)
	if err != nil {
		return v4DecisionLogitSummary{}, nil, err
	}
	tokenIDs := make([]int, len(v4DecisionTokens))
	for i, token := range v4DecisionTokens {
		encoded, encodeErr := tok.Encode(token)
		if encodeErr != nil || len(encoded) != 1 {
			return v4DecisionLogitSummary{}, nil, fmt.Errorf("class initial %q must be a single token", token)
		}
		tokenIDs[i] = encoded[0]
	}
	byQuestion := map[string][]v4ProbeCase{}
	for _, row := range rows {
		key := CounterfactualQueryKey(data.DialogExample{Question: row.question})
		byQuestion[key] = append(byQuestion[key], row)
	}
	keys := make([]string, 0, len(byQuestion))
	for key, group := range byQuestion {
		labels := map[string]bool{}
		for _, row := range group {
			labels[row.answer] = true
		}
		if len(labels) > 1 {
			keys = append(keys, key)
		}
	}
	sort.Strings(keys)

	summary := v4DecisionLogitSummary{
		SourceRows: len(rows), QueryGroups: len(keys),
		PerGold:          map[string]v4DecisionLogitCounts{},
		Confusion:        map[string]map[string]int{},
		MeanMarginByGold: map[string]float64{},
		PerQuestion:      map[string][]v4DecisionLogitRow{},
	}
	groupOK := 0
	marginSums := map[string]float64{}
	for _, key := range keys {
		group := byQuestion[key]
		classRows := make([]v4DecisionLogitRow, 0, len(group))
		complete := true
		for _, c := range group {
			if len(c.answer) == 0 {
				return v4DecisionLogitSummary{}, nil, fmt.Errorf("%s: empty gold answer", c.id)
			}
			logits, _, forwardErr := v4LogitsForCase(m, tok, p, c, tokenIDs)
			if forwardErr != nil {
				return v4DecisionLogitSummary{}, nil, forwardErr
			}
			predIndex, marginIndex := 0, 0
			for i := 1; i < len(logits); i++ {
				if logits[i] > logits[predIndex] {
					predIndex = i
				}
			}
			goldIndex := -1
			for i, label := range v4DecisionLabels {
				if label == c.answer {
					goldIndex = i
					break
				}
			}
			if goldIndex < 0 {
				return v4DecisionLogitSummary{}, nil, fmt.Errorf("%s: unsupported gold %q", c.id, c.answer)
			}
			for i := range logits {
				if i != goldIndex && logits[i] > logits[marginIndex] {
					marginIndex = i
				}
			}
			margin := logits[goldIndex] - logits[marginIndex]
			predicted := v4DecisionLabels[predIndex]
			if predicted != c.answer {
				complete = false
			}
			row := v4DecisionLogitRow{
				ID: c.id, QuestionKey: key, Group: c.group, Gold: c.answer, Predicted: predicted, GoldMargin: margin,
				ClassLogits: map[string]float64{
					"是": logits[0], "否": logits[1], "无法确定": logits[2],
				},
			}
			classRows = append(classRows, row)
			summary.PairedRows++
			summary.Rows.Total++
			goldCounts := summary.PerGold[c.answer]
			goldCounts.Total++
			if predicted == c.answer {
				summary.Rows.Correct++
				goldCounts.Correct++
			} else {
				complete = false
			}
			summary.PerGold[c.answer] = goldCounts
			if summary.Confusion[c.answer] == nil {
				summary.Confusion[c.answer] = map[string]int{}
			}
			summary.Confusion[c.answer][predicted]++
			marginSums[c.answer] += margin
			summary.MeanGoldMargin += margin
		}
		if complete {
			groupOK++
		}
		summary.PerQuestion[key] = classRows
		for i := 0; i < len(classRows); i++ {
			for j := i + 1; j < len(classRows); j++ {
				if classRows[i].Gold == classRows[j].Gold {
					continue
				}
				summary.DifferentGoldPairs.Total++
				if classRows[i].Predicted == classRows[i].Gold && classRows[j].Predicted == classRows[j].Gold {
					summary.DifferentGoldPairs.Correct++
				}
			}
		}
	}
	summary.CompleteQueryGroups = v4DecisionLogitCounts{Correct: groupOK, Total: len(keys)}
	if summary.Rows.Total > 0 {
		summary.MeanGoldMargin /= float64(summary.Rows.Total)
	}
	for label, total := range summary.PerGold {
		if total.Total > 0 {
			summary.MeanMarginByGold[label] = marginSums[label] / float64(total.Total)
		}
	}
	return summary, raw, nil
}

func TestV4CounterfactualClassLogitProbe(t *testing.T) {
	requireHistoricalProbeOptIn(t)
	logHistoricalProbeStart(t)
	output := historicalProbeOutputPath(t, "out/historical-probe-runs", v4CounterfactualLogitProbeOut)
	if _, err := os.Stat(output); err == nil {
		t.Fatalf("preserve existing probe output: %s", output)
	} else if !os.IsNotExist(err) {
		t.Fatal(err)
	}
	persona, err := data.LoadPersona("data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	checkpoints := map[string]string{
		"original-33": "out/reasoning-4k.json",
		"v4-step2000": "out/reasoning-expansion/v4-all-kinds-2000-step-v1/step002000.json",
	}
	paths := map[string]map[string]string{
		"size": {
			"path": "data/reasoning-expansion/v4-all-kinds-v2/size-test.proof.jsonl",
		},
		"information": {
			"path": "data/reasoning-expansion/v4-all-kinds-v2/information-test.proof.jsonl",
		},
	}
	report := v4CounterfactualLogitReport{
		Schema:        "frozen-model-counterfactual-class-logit-probe-v1",
		ProbeContract: "For exact shared final-query strings with multiple gold labels, record raw next-token logits for 是/否/无 after the fixed proof answer prefix. No generation, training, routing, or answer correction.",
		Checkpoints:   map[string]map[string]any{}, DataFiles: map[string]map[string]string{}, Tasks: map[string]map[string]v4DecisionLogitSummary{},
		Limitations: []string{
			"This is a diagnostic of the first class character only; it does not measure completion of the multi-character 无法确定 label.",
			"Rows sharing a query key are correlated and are summarized as clusters as well as dependent pairs.",
			"The v4 test cases were previously opened; this is not blind evidence.",
			"Logit response to changed facts is necessary evidence for conditional answering, but does not by itself prove transferable reasoning.",
		},
	}
	for checkpointName, checkpointPath := range checkpoints {
		model, tok, err := LoadCheckpoint(checkpointPath)
		if err != nil {
			t.Fatal(err)
		}
		checkpointHash, err := v4LogitHashFile(checkpointPath)
		if err != nil {
			t.Fatal(err)
		}
		report.Checkpoints[checkpointName] = map[string]any{
			"path": checkpointPath, "sha256": checkpointHash, "config": model.Config,
			"parameters": len(model.Parameters),
		}
		report.Tasks[checkpointName] = map[string]v4DecisionLogitSummary{}
		for task, data := range paths {
			summary, rawData, err := v4CounterfactualLogitTask(t, checkpointPath, task, data["path"], model, tok, persona)
			if err != nil {
				t.Fatalf("%s %s: %v", checkpointName, task, err)
			}
			report.Tasks[checkpointName][task] = summary
			if report.DataFiles[task] == nil {
				report.DataFiles[task] = map[string]string{"path": data["path"], "sha256": v4ProbeSHA(rawData)}
			}
			fmt.Printf("logit probe %s %s: rows %d/%d, query groups %d/%d, different-gold pairs %d/%d, margin %.4f\n",
				checkpointName, task, summary.Rows.Correct, summary.Rows.Total,
				summary.CompleteQueryGroups.Correct, summary.CompleteQueryGroups.Total,
				summary.DifferentGoldPairs.Correct, summary.DifferentGoldPairs.Total, summary.MeanGoldMargin)
		}
	}
	if err := os.MkdirAll(filepath.Dir(output), 0755); err != nil {
		t.Fatal(err)
	}
	file, err := os.OpenFile(output, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	if err != nil {
		t.Fatal(err)
	}
	encoder := json.NewEncoder(file)
	encoder.SetIndent("", "  ")
	if err = encoder.Encode(report); err != nil {
		file.Close()
		t.Fatal(err)
	}
	if err = file.Close(); err != nil {
		t.Fatal(err)
	}
	data, err := os.ReadFile(output)
	if err != nil {
		t.Fatal(err)
	}
	if !bytes.Contains(data, []byte(`"frozen-model-counterfactual-class-logit-probe-v1"`)) || math.IsNaN(report.Tasks["original-33"]["size"].MeanGoldMargin) || strings.TrimSpace(string(data)) == "" {
		t.Fatal("invalid logit probe report")
	}
	fmt.Printf("report=%s\n", output)
}

func TestV4PairedRankingCounterfactualClassLogits(t *testing.T) {
	requireHistoricalProbeOptIn(t)
	logHistoricalProbeStart(t)
	output := historicalProbeOutputPath(t, "out/historical-probe-runs", v4PairRankingLogitProbeOut)
	if _, err := os.Stat(output); err == nil {
		t.Fatalf("preserve existing probe output: %s", output)
	} else if !os.IsNotExist(err) {
		t.Fatal(err)
	}
	persona, err := data.LoadPersona("data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	checkpoints := map[string]string{
		"paired-sampler-control":   "out/reasoning-expansion/v4-counterfactual-pair-sampling-v1/treatment-step000500.json",
		"paired-ranking-treatment": "out/reasoning-expansion/v4-pair-ranking-treatment-v1/treatment-step000500.json",
	}
	paths := map[string]string{
		"size":        "data/reasoning-expansion/v4-all-kinds-v2/size-test.proof.jsonl",
		"information": "data/reasoning-expansion/v4-all-kinds-v2/information-test.proof.jsonl",
	}
	report := v4CounterfactualLogitReport{
		Schema:        "paired-sampling-ranking-counterfactual-class-logit-probe-v1",
		ProbeContract: "Compare frozen checkpoints trained from the same initialization and rows. The only training difference is ranking loss weight 0 versus 0.1 on the same pair sampler. Record raw next-token logits for 是/否/无 at the fixed answer prefix.",
		Checkpoints:   map[string]map[string]any{}, DataFiles: map[string]map[string]string{}, Tasks: map[string]map[string]v4DecisionLogitSummary{},
		Limitations: []string{
			"The probe evaluates only the first answer character, not completion of the multi-character unknown label.",
			"Question-key clusters and their pairwise row combinations are dependent observations.",
			"The v4 test was already opened; this is diagnostic evidence, not a blind score.",
		},
	}
	for arm, path := range checkpoints {
		model, tok, err := LoadCheckpoint(path)
		if err != nil {
			t.Fatal(err)
		}
		checkpointHash, err := v4LogitHashFile(path)
		if err != nil {
			t.Fatal(err)
		}
		report.Checkpoints[arm] = map[string]any{"path": path, "sha256": checkpointHash, "config": model.Config, "parameters": len(model.Parameters)}
		report.Tasks[arm] = map[string]v4DecisionLogitSummary{}
		for task, dataPath := range paths {
			summary, rawData, err := v4CounterfactualLogitTask(t, path, task, dataPath, model, tok, persona)
			if err != nil {
				t.Fatalf("%s %s: %v", arm, task, err)
			}
			report.Tasks[arm][task] = summary
			if report.DataFiles[task] == nil {
				report.DataFiles[task] = map[string]string{"path": dataPath, "sha256": v4ProbeSHA(rawData)}
			}
			fmt.Printf("paired ranking probe %s %s: rows %d/%d, query groups %d/%d, different-gold pairs %d/%d, margin %.4f\n",
				arm, task, summary.Rows.Correct, summary.Rows.Total,
				summary.CompleteQueryGroups.Correct, summary.CompleteQueryGroups.Total,
				summary.DifferentGoldPairs.Correct, summary.DifferentGoldPairs.Total, summary.MeanGoldMargin)
		}
	}
	if err := os.MkdirAll(filepath.Dir(output), 0755); err != nil {
		t.Fatal(err)
	}
	file, err := os.OpenFile(output, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	if err != nil {
		t.Fatal(err)
	}
	encoder := json.NewEncoder(file)
	encoder.SetIndent("", "  ")
	if err = encoder.Encode(report); err != nil {
		file.Close()
		t.Fatal(err)
	}
	if err = file.Close(); err != nil {
		t.Fatal(err)
	}
	fmt.Printf("report=%s\n", output)
}
