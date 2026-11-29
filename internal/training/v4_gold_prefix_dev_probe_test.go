package training

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"testing"
	"tinygpt/internal/data"
)

const v4GoldPrefixDevProbeOutput = "out/reasoning-expansion/v4-gold-prefix-dev-probe-v1/report.json"

type goldPrefixDevMetric struct {
	Correct       int                       `json:"correct"`
	Total         int                       `json:"total"`
	Accuracy      float64                   `json:"accuracy"`
	MeanClassCE   float64                   `json:"mean_three_class_ce"`
	ByGoldCorrect map[string][2]int         `json:"by_gold_correct_total"`
	Predicted     map[string]int            `json:"predicted_counts"`
	Confusion     map[string]map[string]int `json:"confusion_gold_by_pred"`
	GroupsCorrect int                       `json:"complete_query_groups_correct"`
	GroupsTotal   int                       `json:"complete_query_groups_total"`
	FreeAgreement int                       `json:"conditional_free_agreement"`
}

type goldPrefixDevReport struct {
	Schema         string                                    `json:"schema"`
	Protocol       string                                    `json:"protocol"`
	SelectedRows   int                                       `json:"selected_rows"`
	SelectedGroups int                                       `json:"selected_query_groups"`
	SampleSHA256   string                                    `json:"selected_id_sha256"`
	DataSHA256     map[string]string                         `json:"data_sha256"`
	CheckpointSHA  map[string]string                         `json:"checkpoint_sha256"`
	FreeRawSHA256  map[string]string                         `json:"free_generation_raw_sha256"`
	Metrics        map[string]map[string]goldPrefixDevMetric `json:"metrics"`
	Limitations    []string                                  `json:"limitations"`
}

func goldPrefixDevSelectedCases(rows []data.DialogExample) ([]goldPrefixCase, error) {
	labels := []string{"是", "否", "无法确定"}
	type cell struct{ task, difficulty, query string }
	groups := map[cell]map[string][]data.DialogExample{}
	for _, row := range rows {
		key := cell{row.Category, row.Difficulty, CounterfactualQueryKey(row)}
		if groups[key] == nil {
			groups[key] = map[string][]data.DialogExample{}
		}
		groups[key][row.Answer] = append(groups[key][row.Answer], row)
	}
	selected := []goldPrefixCase{}
	for _, task := range []string{"size", "information"} {
		for _, difficulty := range []string{"basic", "three", "variation"} {
			keys := []cell{}
			for key, variants := range groups {
				if key.task != task || key.difficulty != difficulty {
					continue
				}
				complete := true
				for _, label := range labels {
					complete = complete && len(variants[label]) > 0
				}
				if complete {
					keys = append(keys, key)
				}
			}
			sort.Slice(keys, func(i, j int) bool { return keys[i].query < keys[j].query })
			if len(keys) < 2 {
				return nil, fmt.Errorf("%s/%s has only %d complete query groups; need 2", task, difficulty, len(keys))
			}
			for _, key := range keys[:2] {
				for _, label := range labels {
					variants := groups[key][label]
					sort.Slice(variants, func(i, j int) bool { return variants[i].ID < variants[j].ID })
					selected = append(selected, goldPrefixCase{row: variants[0], key: key.task + "\x00" + key.difficulty + "\x00" + key.query})
				}
			}
		}
	}
	return selected, nil
}

func TestV4GoldPrefixAnswerProbeOnDevelopment(t *testing.T) {
	requireHistoricalProbeOptIn(t)
	logHistoricalProbeStart(t)
	output := historicalProbeOutputPath(t, "out/historical-probe-runs", v4GoldPrefixDevProbeOutput)
	if _, err := os.Stat(output); err == nil {
		t.Fatalf("preserve existing probe output: %s", output)
	} else if !os.IsNotExist(err) {
		t.Fatal(err)
	}
	paths := map[string]string{
		"size":        "data/reasoning-expansion/v4-all-kinds-v2/size-dev.proof.jsonl",
		"information": "data/reasoning-expansion/v4-all-kinds-v2/information-dev.proof.jsonl",
	}
	var rows []data.DialogExample
	dataHashes := map[string]string{}
	for _, path := range paths {
		hash, _, err := goldPrefixSourceSHA(path)
		if err != nil {
			t.Fatal(err)
		}
		dataHashes[path] = hash
		loaded, err := data.ReadJSONL[data.DialogExample](path)
		if err != nil {
			t.Fatal(err)
		}
		rows = append(rows, loaded...)
	}
	selected, err := goldPrefixDevSelectedCases(rows)
	if err != nil {
		t.Fatal(err)
	}
	persona, err := data.LoadPersona("data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	checkpoints := map[string]string{
		"uniform-step1000": "out/reasoning-expansion/v4-lr003-1000step-v1/step001000.json",
		"triplet-step1000": "out/reasoning-expansion/v4-counterfactual-triplets-v1/step001000.json",
	}
	freePaths := map[string]string{
		"uniform-step1000": "out/reasoning-expansion/v4-counterfactual-triplets-v1/uniform-control-step1000-",
		"triplet-step1000": "out/reasoning-expansion/v4-counterfactual-triplets-v1/triplet-step1000-",
	}
	type resultRow struct {
		Predicted string `json:"predicted"`
		Case      struct {
			ID string `json:"id"`
		} `json:"case"`
	}
	freeByModel := map[string]map[string]string{}
	freeHashes := map[string]string{}
	for model, prefix := range freePaths {
		freeByModel[model] = map[string]string{}
		for _, task := range []string{"size", "information"} {
			path := prefix + task + "-dev.raw.json"
			sha, payload, err := goldPrefixSourceSHA(path)
			if err != nil {
				t.Fatal(err)
			}
			var report struct {
				Results []resultRow `json:"results"`
			}
			if err := json.Unmarshal(payload, &report); err != nil {
				t.Fatal(err)
			}
			for _, row := range report.Results {
				freeByModel[model][row.Case.ID] = row.Predicted
			}
			freeHashes[path] = sha
		}
	}
	selectedIDs := make([]string, 0, len(selected))
	selectedByKey := map[string][]goldPrefixCase{}
	for _, item := range selected {
		selectedIDs = append(selectedIDs, item.row.ID)
		selectedByKey[item.key] = append(selectedByKey[item.key], item)
	}
	sort.Strings(selectedIDs)
	idBytes, _ := json.Marshal(selectedIDs)
	idHash := sha256.Sum256(idBytes)
	personaHash, _, err := goldPrefixSourceSHA("data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	dataHashes["data/persona/rabbit.json"] = personaHash
	report := goldPrefixDevReport{
		Schema:       "v4-gold-prefix-dev-probe-v1",
		Protocol:     "Select two complete same-final-query three-label groups per task from basic, three-step and variation dev buckets. The size/two-step bucket has zero complete same-query three-label groups, so it is explicitly excluded. For each fixed model, provide the generic gold rationale prefix and read only 是/否/无 next-token logits; compare against free-generation prediction for the same IDs.",
		SelectedRows: len(selected), SelectedGroups: len(selected) / 3, SampleSHA256: hex.EncodeToString(idHash[:]),
		DataSHA256: dataHashes, CheckpointSHA: map[string]string{}, FreeRawSHA256: freeHashes,
		Metrics: map[string]map[string]goldPrefixDevMetric{},
		Limitations: []string{
			"Development split only; no training updates, no test split read, and no model selection or deployment.",
			"The assistant prefix is teacher-forced and contains no answer label, but the conditional probe is not normal free generation or proof of reasoning.",
			"Two query groups per task from each of three available difficulty buckets is a small diagnostic. The size/two-step bucket has no complete same-query three-label group and is excluded rather than relaxed or fabricated.",
		},
	}
	for modelName, checkpoint := range checkpoints {
		model, tok, err := LoadCheckpoint(checkpoint)
		if err != nil {
			t.Fatal(err)
		}
		checkpointHash, _, err := goldPrefixSourceSHA(checkpoint)
		if err != nil {
			t.Fatal(err)
		}
		report.CheckpointSHA[modelName] = checkpointHash
		metrics := map[string]*goldPrefixDevMetric{
			"size":        {ByGoldCorrect: map[string][2]int{}, Predicted: map[string]int{}, Confusion: map[string]map[string]int{}},
			"information": {ByGoldCorrect: map[string][2]int{}, Predicted: map[string]int{}, Confusion: map[string]map[string]int{}},
		}
		for _, task := range []string{"size", "information"} {
			for _, gold := range []string{"是", "否", "无法确定"} {
				metrics[task].ByGoldCorrect[gold] = [2]int{}
				metrics[task].Confusion[gold] = map[string]int{}
			}
		}
		rowCorrect := map[string]bool{}
		for _, item := range selected {
			logits, err := goldPrefixNextClassLogits(model, tok, persona, item.row)
			if err != nil {
				t.Fatalf("%s %s: %v", modelName, item.row.ID, err)
			}
			goldIndex := []string{"是", "否", "无法确定"}
			gold := item.row.Answer
			idx := -1
			for i, label := range goldIndex {
				if label == gold {
					idx = i
					break
				}
			}
			if idx < 0 {
				t.Fatalf("unsupported answer %q", gold)
			}
			pred := goldIndex[goldPrefixArgmax(logits)]
			metric := metrics[item.row.Category]
			metric.Total++
			metric.MeanClassCE += goldPrefixCE(logits, idx)
			metric.Predicted[pred]++
			metric.Confusion[gold][pred]++
			pair := metric.ByGoldCorrect[gold]
			pair[1]++
			if pred == gold {
				metric.Correct++
				pair[0]++
			}
			metric.ByGoldCorrect[gold] = pair
			metric.FreeAgreement++
			free := freeByModel[modelName][item.row.ID]
			if pred != free {
				metric.FreeAgreement--
			}
			rowCorrect[item.row.ID] = pred == gold
		}
		for _, group := range selectedByKey {
			task := "size"
			if group[0].row.Category == "information" {
				task = "information"
			}
			allCorrect := true
			for _, item := range group {
				allCorrect = allCorrect && rowCorrect[item.row.ID]
			}
			metrics[task].GroupsTotal++
			if allCorrect {
				metrics[task].GroupsCorrect++
			}
		}
		for task, metric := range metrics {
			metric.Accuracy = float64(metric.Correct) / float64(metric.Total)
			metric.MeanClassCE /= float64(metric.Total)
			if metric.FreeAgreement != metric.Total {
				fmt.Printf("%s %s teacher-forced/free agreement %d/%d\n", modelName, task, metric.FreeAgreement, metric.Total)
			}
		}
		value := map[string]goldPrefixDevMetric{}
		for task, metric := range metrics {
			value[task] = *metric
		}
		report.Metrics[modelName] = value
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
	if err := encoder.Encode(report); err != nil {
		file.Close()
		t.Fatal(err)
	}
	if err := file.Close(); err != nil {
		t.Fatal(err)
	}
	for model, tasks := range report.Metrics {
		for task, metric := range tasks {
			fmt.Printf("gold-prefix dev %s/%s: %d/%d (%.3f), CE %.4f, complete groups %d/%d, free agreement %d/%d\n", model, task, metric.Correct, metric.Total, metric.Accuracy, metric.MeanClassCE, metric.GroupsCorrect, metric.GroupsTotal, metric.FreeAgreement, metric.Total)
		}
	}
	fmt.Printf("gold-prefix dev report=%s sample_sha256=%s rows=%d\n", output, report.SampleSHA256, report.SelectedRows)
}
