package training

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"slices"
	"sort"
	"strings"
	"testing"
	"tinygpt/internal/autograd"
	"tinygpt/internal/data"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

const v4GoldPrefixAnswerProbeOutput = "out/reasoning-expansion/v4-gold-prefix-answer-probe-v2/report.json"

type goldPrefixCase struct {
	row data.DialogExample
	key string
}

type goldPrefixAnswerMetric struct {
	Correct int     `json:"correct"`
	Total   int     `json:"total"`
	MeanCE  float64 `json:"mean_three_class_ce"`
}

type goldPrefixAnswerTaskMetric struct {
	Rows                 goldPrefixAnswerMetric            `json:"teacher_forced_rows"`
	ByGold               map[string]goldPrefixAnswerMetric `json:"teacher_forced_by_gold"`
	CompleteQueryGroups  goldPrefixAnswerMetric            `json:"teacher_forced_complete_query_groups"`
	TeacherForcedFree    goldPrefixAnswerMetric            `json:"teacher_forced_vs_free_prediction_agreement"`
	FreeGeneration       goldPrefixAnswerMetric            `json:"free_generation_same_rows"`
	FreeGenerationGroups goldPrefixAnswerMetric            `json:"free_generation_complete_query_groups"`
}

type goldPrefixAnswerReport struct {
	Schema       string                                           `json:"schema"`
	Protocol     string                                           `json:"protocol"`
	DataPath     string                                           `json:"data_path"`
	DataSHA256   string                                           `json:"data_sha256"`
	SampleSHA256 string                                           `json:"selected_id_sha256"`
	Rows         int                                              `json:"selected_rows"`
	QueryGroups  int                                              `json:"selected_query_groups"`
	Checkpoints  map[string]map[string]any                        `json:"checkpoints"`
	Tasks        map[string]map[string]goldPrefixAnswerTaskMetric `json:"tasks"`
	Limitations  []string                                         `json:"limitations"`
}

func goldPrefixSourceSHA(path string) (string, []byte, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return "", nil, err
	}
	sum := sha256.Sum256(data)
	return hex.EncodeToString(sum[:]), data, nil
}

func goldPrefixSelectedCases(rows []data.DialogExample, perTaskDifficulty int) ([]goldPrefixCase, error) {
	labels := []string{"是", "否", "无法确定"}
	groups := map[string]map[string][]data.DialogExample{}
	for _, row := range rows {
		key := row.Category + "\x00" + row.Difficulty + "\x00" + CounterfactualQueryKey(row)
		if groups[key] == nil {
			groups[key] = map[string][]data.DialogExample{}
		}
		groups[key][row.Answer] = append(groups[key][row.Answer], row)
	}
	for _, variants := range groups {
		for _, label := range labels {
			sort.Slice(variants[label], func(i, j int) bool { return variants[label][i].ID < variants[label][j].ID })
		}
	}
	keys := make([]string, 0, len(groups))
	for key, variants := range groups {
		complete := true
		for _, label := range labels {
			if len(variants[label]) == 0 {
				complete = false
				break
			}
		}
		if complete {
			keys = append(keys, key)
		}
	}
	sort.Strings(keys)
	selected := []goldPrefixCase{}
	selectedGroups := map[string]int{}
	for _, key := range keys {
		parts := strings.SplitN(key, "\x00", 3)
		if len(parts) != 3 {
			return nil, fmt.Errorf("bad group key encoding")
		}
		cell := parts[0] + "\x00" + parts[1]
		if selectedGroups[cell] >= perTaskDifficulty {
			continue
		}
		for _, label := range labels {
			selected = append(selected, goldPrefixCase{row: groups[key][label][0], key: key})
		}
		selectedGroups[cell]++
	}
	for _, task := range []string{"size", "information"} {
		for _, difficulty := range V4DifficultyStages {
			cell := task + "\x00" + difficulty
			if selectedGroups[cell] != perTaskDifficulty {
				return nil, fmt.Errorf("%s/%s selected %d complete query groups, expected %d", task, difficulty, selectedGroups[cell], perTaskDifficulty)
			}
		}
	}
	return selected, nil
}

func goldPrefixNextClassLogits(model *model.GPT, tok *tokenizer.Tokenizer, persona data.Persona, row data.DialogExample) ([]float64, error) {
	ids, _, err := data.EncodeDialog(tok, persona, row)
	if err != nil {
		return nil, err
	}
	marker, err := tok.Encode("；答案：")
	if err != nil {
		return nil, err
	}
	targetPosition := -1
	for start := 0; start+len(marker) <= len(ids); start++ {
		if slices.Equal(ids[start:start+len(marker)], marker) {
			if targetPosition >= 0 {
				return nil, fmt.Errorf("example %s has multiple answer markers", row.ID)
			}
			targetPosition = start + len(marker)
		}
	}
	if targetPosition <= 0 || targetPosition >= len(ids)-1 {
		return nil, fmt.Errorf("example %s answer marker has invalid target position %d", row.ID, targetPosition)
	}
	classes := []rune{'是', '否', '无'}
	classIDs := make([]int, len(classes))
	for i, class := range classes {
		var ok bool
		classIDs[i], ok = tok.SingleRuneID(class)
		if !ok {
			return nil, fmt.Errorf("class initial %q is not a direct token", class)
		}
	}
	if len([]rune(row.Answer)) == 0 {
		return nil, fmt.Errorf("example %s has an empty answer", row.ID)
	}
	goldInitial := slices.Index([]rune{'是', '否', '无'}, []rune(row.Answer)[0])
	if goldInitial < 0 || ids[targetPosition] != classIDs[goldInitial] {
		return nil, fmt.Errorf("example %s teacher-forced target is not the answer initial", row.ID)
	}
	predict := make([]bool, len(ids)-1)
	predict[targetPosition-1] = true
	logits, err := model.ForwardMasked(&autograd.Tape{}, ids[:len(ids)-1], predict)
	if err != nil {
		return nil, err
	}
	rowLogits := logits[targetPosition-1]
	if len(rowLogits) != model.Config.VocabSize {
		return nil, fmt.Errorf("example %s omitted target logits", row.ID)
	}
	return []float64{rowLogits[classIDs[0]].Data, rowLogits[classIDs[1]].Data, rowLogits[classIDs[2]].Data}, nil
}

func goldPrefixArgmax(logits []float64) int {
	best := 0
	for i := 1; i < len(logits); i++ {
		if logits[i] > logits[best] {
			best = i
		}
	}
	return best
}

func goldPrefixCE(logits []float64, gold int) float64 {
	maxLogit := math.Max(logits[0], math.Max(logits[1], logits[2]))
	sum := 0.0
	for _, value := range logits {
		sum += math.Exp(value - maxLogit)
	}
	return maxLogit + math.Log(sum) - logits[gold]
}

func TestV4GoldPrefixAnswerProbe(t *testing.T) {
	requireHistoricalProbeOptIn(t)
	logHistoricalProbeStart(t)
	output := historicalProbeOutputPath(t, "out/historical-probe-runs", v4GoldPrefixAnswerProbeOutput)
	if _, err := os.Stat(output); err == nil {
		t.Fatalf("preserve existing probe output: %s", output)
	} else if !os.IsNotExist(err) {
		t.Fatal(err)
	}
	const dataPath = "data/reasoning-expansion/v4-all-kinds-v2/combined-train.proof.jsonl"
	dataSHA, _, err := goldPrefixSourceSHA(dataPath)
	if err != nil {
		t.Fatal(err)
	}
	rows, err := data.ReadJSONL[data.DialogExample](dataPath)
	if err != nil {
		t.Fatal(err)
	}
	selected, err := goldPrefixSelectedCases(rows, 16)
	if err != nil {
		t.Fatal(err)
	}
	persona, err := data.LoadPersona("data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	freeGenerationPaths := map[string]string{
		"step1000": "out/reasoning-expansion/v4-lr003-1000step-v1/lr003-step1000-train.raw.json",
		"step2000": "out/reasoning-expansion/v4-training-exposure-probe-v1/step2000-train.raw.json",
	}
	freeByStep := map[string]map[string]string{}
	for step, path := range freeGenerationPaths {
		var raw struct {
			Results []struct {
				Predicted string `json:"predicted"`
				Case      struct {
					ID     string `json:"id"`
					Answer string `json:"answer"`
					Task   string `json:"task"`
				} `json:"case"`
			} `json:"results"`
		}
		payload, readErr := os.ReadFile(path)
		if readErr != nil {
			t.Fatal(readErr)
		}
		if err = json.Unmarshal(payload, &raw); err != nil {
			t.Fatal(err)
		}
		freeByStep[step] = map[string]string{}
		for _, result := range raw.Results {
			freeByStep[step][result.Case.ID] = result.Predicted
		}
	}
	checkpoints := map[string]string{
		"step1000": "out/reasoning-expansion/v4-lr003-1000step-v1/step001000.json",
		"step2000": "out/reasoning-expansion/v4-lr003-2000step-v1/step002000.json",
	}
	report := goldPrefixAnswerReport{
		Schema:   "v4-gold-rationale-prefix-answer-probe-v1",
		Protocol: "Use the exact gold assistant prefix through the generic 推导 field and ；答案： marker, then read the frozen model's 是/否/无 logits for the next token. This is teacher-forced conditional answer ability, not free generation or reasoning success.",
		DataPath: dataPath, DataSHA256: dataSHA, Rows: len(selected), QueryGroups: len(selected) / 3,
		Checkpoints: map[string]map[string]any{}, Tasks: map[string]map[string]goldPrefixAnswerTaskMetric{},
		Limitations: []string{
			"Selected 16 complete three-label query groups per task and difficulty (384 total rows), deterministically by sorted query key.",
			"All questions come from the training split and were used in optimization; this probe does not measure unseen-combination generalization.",
			"Teacher forcing supplies the gold rationale prefix and may hide errors that would occur during free generation.",
			"The three-class cross-entropy is normalized only over 是/否/无 class-initial logits; it is not the full-vocabulary language-model loss.",
		},
	}
	var selectedIDs []string
	selectedByID := map[string]data.DialogExample{}
	for _, item := range selected {
		selectedIDs = append(selectedIDs, item.row.ID)
		selectedByID[item.row.ID] = item.row
	}
	sort.Strings(selectedIDs)
	idBytes, _ := json.Marshal(selectedIDs)
	idHash := sha256.Sum256(idBytes)
	report.SampleSHA256 = hex.EncodeToString(idHash[:])
	for step, checkpoint := range checkpoints {
		model, tok, loadErr := LoadCheckpoint(checkpoint)
		if loadErr != nil {
			t.Fatal(loadErr)
		}
		checkpointSHA, _, hashErr := goldPrefixSourceSHA(checkpoint)
		if hashErr != nil {
			t.Fatal(hashErr)
		}
		report.Checkpoints[step] = map[string]any{"path": checkpoint, "sha256": checkpointSHA, "config": model.Config, "parameters": len(model.Parameters)}
		type rowProbe struct {
			predicted int
			correct   bool
			ce        float64
		}
		probeRows := map[string]rowProbe{}
		groupRows := map[string][]string{}
		metricByTask := map[string]*goldPrefixAnswerTaskMetric{
			"size":        {ByGold: map[string]goldPrefixAnswerMetric{}},
			"information": {ByGold: map[string]goldPrefixAnswerMetric{}},
		}
		for _, item := range selected {
			logits, probeErr := goldPrefixNextClassLogits(model, tok, persona, item.row)
			if probeErr != nil {
				t.Fatalf("%s %s: %v", step, item.row.ID, probeErr)
			}
			gold := slices.Index([]string{"是", "否", "无法确定"}, item.row.Answer)
			if gold < 0 {
				t.Fatalf("unsupported answer %q", item.row.Answer)
			}
			pred := goldPrefixArgmax(logits)
			correct := pred == gold
			row := rowProbe{predicted: pred, correct: correct, ce: goldPrefixCE(logits, gold)}
			probeRows[item.row.ID] = row
			groupRows[item.key] = append(groupRows[item.key], item.row.ID)
			metric := metricByTask[item.row.Category]
			metric.Rows.Total++
			if correct {
				metric.Rows.Correct++
			}
			metric.Rows.MeanCE += row.ce
			byGold := metric.ByGold[item.row.Answer]
			byGold.Total++
			if correct {
				byGold.Correct++
			}
			byGold.MeanCE += row.ce
			metric.ByGold[item.row.Answer] = byGold
		}
		for _, metric := range metricByTask {
			metric.Rows.MeanCE /= float64(metric.Rows.Total)
			for label, byGold := range metric.ByGold {
				byGold.MeanCE /= float64(byGold.Total)
				metric.ByGold[label] = byGold
			}
		}
		for key, ids := range groupRows {
			task := "size"
			if strings.HasPrefix(key, "information\x00") {
				task = "information"
			}
			complete := true
			for _, id := range ids {
				if !probeRows[id].correct {
					complete = false
				}
			}
			groupMetric := &metricByTask[task].CompleteQueryGroups
			groupMetric.Total++
			if complete {
				groupMetric.Correct++
			}
			freeComplete := true
			for _, id := range ids {
				row := selectedByID[id]
				if freeByStep[step][id] != row.Answer {
					freeComplete = false
				}
			}
			freeMetric := &metricByTask[task].FreeGenerationGroups
			freeMetric.Total++
			if freeComplete {
				freeMetric.Correct++
			}
		}
		for _, item := range selected {
			metric := metricByTask[item.row.Category]
			freePrediction := freeByStep[step][item.row.ID]
			metric.FreeGeneration.Total++
			if freePrediction == item.row.Answer {
				metric.FreeGeneration.Correct++
			}
			teacherPrediction := []string{"是", "否", "无法确定"}[probeRows[item.row.ID].predicted]
			metric.TeacherForcedFree.Total++
			if teacherPrediction == freePrediction {
				metric.TeacherForcedFree.Correct++
			}
		}
		report.Tasks[step] = map[string]goldPrefixAnswerTaskMetric{}
		for task, metric := range metricByTask {
			report.Tasks[step][task] = *metric
			fmt.Printf("gold-prefix probe %s %s: conditional=%d/%d, ce=%.4f, groups=%d/%d; free=%d/%d, agreement=%d/%d, free-groups=%d/%d\n",
				step, task, metric.Rows.Correct, metric.Rows.Total, metric.Rows.MeanCE,
				metric.CompleteQueryGroups.Correct, metric.CompleteQueryGroups.Total,
				metric.FreeGeneration.Correct, metric.FreeGeneration.Total, metric.TeacherForcedFree.Correct, metric.TeacherForcedFree.Total,
				metric.FreeGenerationGroups.Correct, metric.FreeGenerationGroups.Total)
		}
	}
	if err = os.MkdirAll(filepath.Dir(output), 0755); err != nil {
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
	fmt.Printf("gold-prefix report=%s sample_sha256=%s rows=%d\n", output, report.SampleSHA256, report.Rows)
}
