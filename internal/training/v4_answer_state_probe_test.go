package training

import (
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"slices"
	"testing"
	"tinygpt/internal/data"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

// This offline probe asks whether a frozen model's next-answer state makes the
// gold class linearly accessible. It never participates in chat inference.
const v4AnswerStateProbeOut = "out/reasoning-expansion/v4-answer-state-probe-step2000/report-v2.json"

type v4ProbeSource struct {
	ID         string         `json:"id"`
	Task       string         `json:"task"`
	Question   string         `json:"question"`
	Answer     string         `json:"answer"`
	Group      string         `json:"group"`
	Split      string         `json:"split"`
	Difficulty string         `json:"difficulty"`
	ProofDepth *int           `json:"proof_depth"`
	Messages   []data.Message `json:"messages"`
}

type v4ProbeCase struct {
	id, task, question, answer, group, split, difficulty string
	depth                                                int
}

type v4ProbeRow struct {
	ID             string `json:"id"`
	Group          string `json:"group"`
	Difficulty     string `json:"difficulty"`
	ProofDepth     int    `json:"proof_depth"`
	Gold           string `json:"gold"`
	NativeTopToken string `json:"native_full_vocab_top_token"`
	NativeAnswer   string `json:"native_answer_from_first_token"`
	NativeClass    string `json:"native_class_token_argmax"`
	ProbeClass     string `json:"linear_probe_class"`
	NativeCorrect  bool   `json:"native_correct"`
	NativeClassOK  bool   `json:"native_class_correct"`
	ProbeCorrect   bool   `json:"probe_correct"`
}

type v4ProbeCounts struct {
	Correct int `json:"correct"`
	Total   int `json:"total"`
}

type v4ProbeSplit struct {
	Rows            int                       `json:"rows"`
	Native          v4ProbeCounts             `json:"native_next_token_class"`
	NativeClass     v4ProbeCounts             `json:"native_conditional_class_argmax"`
	Probe           v4ProbeCounts             `json:"frozen_state_linear_readout"`
	TrainMajority   v4ProbeCounts             `json:"train_majority_baseline"`
	CompleteGroups  v4ProbeCounts             `json:"complete_groups_probe"`
	NativeConfusion map[string]map[string]int `json:"native_confusion"`
	ProbeConfusion  map[string]map[string]int `json:"probe_confusion"`
	ByGold          map[string]v4ProbeCounts  `json:"probe_by_gold"`
	ByDepth         map[string]v4ProbeCounts  `json:"probe_by_proof_depth"`
	PerRow          []v4ProbeRow              `json:"per_row"`
}

type v4ProbeTask struct {
	Train v4ProbeSplit `json:"train_in_sample_diagnostic"`
	Dev   v4ProbeSplit `json:"dev"`
	Test  v4ProbeSplit `json:"previously_opened_diagnostic_test"`
}

func v4ProbeSHA(data []byte) string { return fmt.Sprintf("%x", sha256.Sum256(data)) }

func v4ProbeRead(path, split, task string, seenIDs map[string]bool, groupSplits map[string]string) ([]v4ProbeCase, []byte, error) {
	raw, err := os.ReadFile(path)
	if err != nil {
		return nil, nil, err
	}
	lines := bytes.Split(bytes.TrimSpace(raw), []byte("\n"))
	rows := make([]v4ProbeCase, 0, len(lines))
	for i, line := range lines {
		var src v4ProbeSource
		if err := json.Unmarshal(line, &src); err != nil {
			return nil, nil, fmt.Errorf("%s:%d: %w", path, i+1, err)
		}
		if src.ID == "" || src.Question == "" || src.Group == "" || src.Task != task || src.Split != split || seenIDs[src.ID] ||
			len(src.Messages) != 2 || src.Messages[0] != (data.Message{Role: "user", Content: src.Question}) ||
			src.Messages[1] != (data.Message{Role: "assistant", Content: "推导：根据已知信息判断；答案：" + src.Answer + "。"}) {
			return nil, nil, fmt.Errorf("%s:%d: inconsistent or duplicate source row", path, i+1)
		}
		if prior := groupSplits[src.Group]; prior != "" && prior != split {
			return nil, nil, fmt.Errorf("counterfactual group %q leaks from %s to %s", src.Group, prior, split)
		}
		groupSplits[src.Group] = split
		seenIDs[src.ID] = true
		depth := 0
		if src.ProofDepth != nil {
			depth = *src.ProofDepth
		}
		rows = append(rows, v4ProbeCase{src.ID, task, src.Question, src.Answer, src.Group, split, src.Difficulty, depth})
	}
	return rows, raw, nil
}

func v4ProbePrompt(m *model.GPT, tok *tokenizer.Tokenizer, p data.Persona, c v4ProbeCase) ([]int, error) {
	ids, err := data.ChatPrompt(tok, p, nil, c.question, m.Config.Context-32)
	if err != nil {
		return nil, err
	}
	marker := "推导：根据已知信息判断；答案："
	markerIDs, err := tok.Encode(marker)
	if err != nil {
		return nil, err
	}
	ids = append(ids, markerIDs...)
	decoded, err := tok.DecodeStrict(ids[1:])
	want := p.Prefix() + "问：" + c.question + "\n答：" + marker
	if err != nil || decoded != want || len(ids) > m.Config.Context {
		return nil, fmt.Errorf("%s: prompt is lossy or exceeds context", c.id)
	}
	return ids, nil
}

func v4ProbeExtract(m *model.GPT, tok *tokenizer.Tokenizer, p data.Persona, head *slotProbeHead, cases []v4ProbeCase) ([]slotProbeExample, []v4ProbeRow, float64, error) {
	examples := make([]slotProbeExample, 0, len(cases))
	rows := make([]v4ProbeRow, 0, len(cases))
	maxError := 0.0
	for i, c := range cases {
		prefix, err := v4ProbePrompt(m, tok, p, c)
		if err != nil {
			return nil, nil, maxError, err
		}
		decoder := model.NewDecoder(m)
		var logits []float64
		for _, id := range prefix {
			logits, err = decoder.Next(id)
			if err != nil {
				return nil, nil, maxError, fmt.Errorf("%s: %w", c.id, err)
			}
		}
		hidden, rebuildError, err := head.recover(logits)
		if err != nil {
			return nil, nil, maxError, fmt.Errorf("%s: %w", c.id, err)
		}
		maxError = math.Max(maxError, rebuildError)
		class := slices.Index(slotProbeNativeGold[:], c.answer)
		if class < 0 {
			return nil, nil, maxError, fmt.Errorf("%s: unsupported answer class %q", c.id, c.answer)
		}
		var label [slotProbeSlots]int
		label[0] = class
		examples = append(examples, slotProbeExample{hidden: hidden, labels: label})
		gold := c.answer
		top := 0
		for j := 1; j < len(logits); j++ {
			if logits[j] > logits[top] {
				top = j
			}
		}
		nativeTop := tok.Decode([]int{top})
		nativeAnswer := "其他"
		switch nativeTop {
		case "是", "否":
			nativeAnswer = nativeTop
		case "无": // The model emits the first character of the multi-character class.
			nativeAnswer = "无法确定"
		}
		classToken := "其他"
		bestClass, bestScore := -1, math.Inf(-1)
		for k, token := range []string{"是", "否", "无"} {
			ids, encErr := tok.Encode(token)
			if encErr != nil || len(ids) != 1 {
				return nil, nil, maxError, fmt.Errorf("class token %q is not one token", token)
			}
			if logits[ids[0]] > bestScore {
				bestClass, bestScore = k, logits[ids[0]]
			}
		}
		if bestClass >= 0 {
			classToken = slotProbeNativeGold[bestClass]
		}
		rows = append(rows, v4ProbeRow{ID: c.id, Group: c.group, Difficulty: c.difficulty, ProofDepth: c.depth, Gold: gold, NativeTopToken: nativeTop, NativeAnswer: nativeAnswer, NativeClass: classToken})
		if (i+1)%256 == 0 {
			fmt.Printf("v4 answer-state extraction %s: %d/%d\n", c.split, i+1, len(cases))
		}
	}
	return examples, rows, maxError, nil
}

func v4ProbeScore(readout *slotProbeReadout, examples []slotProbeExample, rows []v4ProbeRow, majority string) (v4ProbeSplit, error) {
	result := v4ProbeSplit{Rows: len(rows), Probe: v4ProbeCounts{Total: len(rows)}, Native: v4ProbeCounts{Total: len(rows)}, NativeClass: v4ProbeCounts{Total: len(rows)}, TrainMajority: v4ProbeCounts{Total: len(rows)},
		NativeConfusion: map[string]map[string]int{}, ProbeConfusion: map[string]map[string]int{}, ByGold: map[string]v4ProbeCounts{}, ByDepth: map[string]v4ProbeCounts{}, PerRow: rows}
	groupOK := map[string]bool{}
	groupSeen := map[string]bool{}
	for i := range rows {
		pred, err := readout.predict(examples[i].hidden)
		if err != nil {
			return result, err
		}
		probe := slotProbeNativeGold[pred[0]]
		rows[i].ProbeClass = probe
		rows[i].ProbeCorrect = probe == rows[i].Gold
		rows[i].NativeCorrect = rows[i].NativeAnswer == rows[i].Gold
		rows[i].NativeClassOK = rows[i].NativeClass == rows[i].Gold
		if rows[i].ProbeCorrect {
			result.Probe.Correct++
		}
		if rows[i].NativeCorrect {
			result.Native.Correct++
		}
		if rows[i].NativeClassOK {
			result.NativeClass.Correct++
		}
		if majority == rows[i].Gold {
			result.TrainMajority.Correct++
		}
		if result.ProbeConfusion[rows[i].Gold] == nil {
			result.ProbeConfusion[rows[i].Gold] = map[string]int{}
			result.NativeConfusion[rows[i].Gold] = map[string]int{}
		}
		result.ProbeConfusion[rows[i].Gold][probe]++
		result.NativeConfusion[rows[i].Gold][rows[i].NativeAnswer]++
		goldCounts := result.ByGold[rows[i].Gold]
		goldCounts.Total++
		if rows[i].ProbeCorrect {
			goldCounts.Correct++
		}
		result.ByGold[rows[i].Gold] = goldCounts
		depthKey := fmt.Sprint(rows[i].ProofDepth)
		depthCounts := result.ByDepth[depthKey]
		depthCounts.Total++
		if rows[i].ProbeCorrect {
			depthCounts.Correct++
		}
		result.ByDepth[depthKey] = depthCounts
		groupSeen[rows[i].Group] = true
		if _, ok := groupOK[rows[i].Group]; !ok {
			groupOK[rows[i].Group] = true
		}
		if !rows[i].ProbeCorrect {
			groupOK[rows[i].Group] = false
		}
	}
	result.CompleteGroups.Total = len(groupSeen)
	for group := range groupSeen {
		if groupOK[group] {
			result.CompleteGroups.Correct++
		}
	}
	return result, nil
}

func v4ProbeRunTask(t *testing.T, checkpoint string, m *model.GPT, tok *tokenizer.Tokenizer, p data.Persona, task string) (v4ProbeTask, map[string]string, map[string]string, map[string]string, error) {
	t.Helper()
	paths := map[string]string{
		"train": "data/reasoning-expansion/v4-all-kinds-v2/" + task + "-train-small.proof.jsonl",
		"dev":   "data/reasoning-expansion/v4-all-kinds-v2/" + task + "-dev.proof.jsonl",
		"test":  "data/reasoning-expansion/v4-all-kinds-v2/" + task + "-test.proof.jsonl",
	}
	seenIDs, groupSplits := map[string]bool{}, map[string]string{}
	caseBySplit := map[string][]v4ProbeCase{}
	fileHashes, groupCounts, rowCounts := map[string]string{}, map[string]string{}, map[string]string{}
	for _, split := range []string{"train", "dev", "test"} {
		rows, data, err := v4ProbeRead(paths[split], split, task, seenIDs, groupSplits)
		if err != nil {
			return v4ProbeTask{}, nil, nil, nil, err
		}
		caseBySplit[split] = rows
		fileHashes[split] = v4ProbeSHA(data)
		rowCounts[split] = fmt.Sprint(len(rows))
		groups := map[string]bool{}
		for _, c := range rows {
			groups[c.group] = true
		}
		groupCounts[split] = fmt.Sprint(len(groups))
	}
	weights := make([][]float64, len(m.Head))
	for i, row := range m.Head {
		weights[i] = make([]float64, len(row))
		for j, value := range row {
			weights[i][j] = value.Data
		}
	}
	head, err := slotProbeFactorHead(weights)
	if err != nil {
		return v4ProbeTask{}, nil, nil, nil, err
	}
	features := map[string][]slotProbeExample{}
	perRows := map[string][]v4ProbeRow{}
	maxErrors := map[string]float64{}
	for _, split := range []string{"train", "dev", "test"} {
		features[split], perRows[split], maxErrors[split], err = v4ProbeExtract(m, tok, p, head, caseBySplit[split])
		if err != nil {
			return v4ProbeTask{}, nil, nil, nil, err
		}
	}
	readout, err := slotProbeFit(features["train"])
	if err != nil {
		return v4ProbeTask{}, nil, nil, nil, err
	}
	majorityCounts := map[string]int{}
	for _, c := range caseBySplit["train"] {
		majorityCounts[c.answer]++
	}
	majority := ""
	for _, label := range slotProbeNativeGold {
		if majority == "" || majorityCounts[label] > majorityCounts[majority] {
			majority = label
		}
	}
	result := v4ProbeTask{}
	result.Train, err = v4ProbeScore(readout, features["train"], perRows["train"], majority)
	if err != nil {
		return v4ProbeTask{}, nil, nil, nil, err
	}
	result.Dev, err = v4ProbeScore(readout, features["dev"], perRows["dev"], majority)
	if err != nil {
		return v4ProbeTask{}, nil, nil, nil, err
	}
	result.Test, err = v4ProbeScore(readout, features["test"], perRows["test"], majority)
	if err != nil {
		return v4ProbeTask{}, nil, nil, nil, err
	}
	fileHashes["max_logit_reconstruction_error"] = fmt.Sprintf("train=%g dev=%g test=%g", maxErrors["train"], maxErrors["dev"], maxErrors["test"])
	return result, fileHashes, groupCounts, rowCounts, nil
}

func TestV4AnswerStateProbeStep2000(t *testing.T) {
	requireHistoricalProbeOptIn(t)
	logHistoricalProbeStart(t)
	output := historicalProbeOutputPath(t, "out/historical-probe-runs", v4AnswerStateProbeOut)
	checkpointPath := "out/reasoning-expansion/v4-all-kinds-2000-step-v1/step002000.json"
	checkpointData, err := os.ReadFile(checkpointPath)
	if err != nil {
		t.Fatal(err)
	}
	m, tok, err := LoadCheckpointBytes(checkpointData)
	if err != nil {
		t.Fatal(err)
	}
	personaPath := "data/persona/rabbit.json"
	p, err := data.LoadPersona(personaPath)
	if err != nil {
		t.Fatal(err)
	}
	personaData, err := os.ReadFile(personaPath)
	if err != nil {
		t.Fatal(err)
	}
	result := map[string]any{"checkpoint": map[string]any{"path": checkpointPath, "sha256": v4ProbeSHA(checkpointData), "config": m.Config},
		"persona_sha256": v4ProbeSHA(personaData), "method": "recover final normalized hidden state from full-vocabulary logits using the frozen full-row-rank output head; fit the existing fixed-lambda ridge readout on the pre-existing 96-row training probe split only; report native full-vocabulary next-token argmax and probe on disjoint scene groups",
		"tasks": map[string]v4ProbeTask{}, "dataset": map[string]any{},
		"limitations": []string{"A strong probe means label information is accessible to a separate supervised linear readout; it does not establish that the model.GPT uses it to generate answers.", "A weak probe does not prove information is absent; this is one linear readout at the final answer position.", "The diagnostic test split was previously opened and is not blind.", "The probe never affects runtime output, training targets, or checkpoint weights."}}
	datasets, allGroups, allRows := map[string]map[string]string{}, map[string]map[string]string{}, map[string]map[string]string{}
	for _, task := range []string{"size", "information"} {
		probe, hashes, groups, rows, err := v4ProbeRunTask(t, checkpointPath, m, tok, p, task)
		if err != nil {
			t.Fatal(err)
		}
		result["tasks"].(map[string]v4ProbeTask)[task] = probe
		datasets[task], allGroups[task], allRows[task] = hashes, groups, rows
	}
	result["dataset"] = map[string]any{"files_sha256": datasets, "groups_by_split": allGroups, "rows_by_split": allRows, "split_group_overlap_checked": true}
	raw, err := json.MarshalIndent(result, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	if err := os.MkdirAll(filepath.Dir(output), 0755); err != nil {
		t.Fatal(err)
	}
	f, err := os.OpenFile(output, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = f.Write(append(raw, '\n')); err != nil {
		f.Close()
		t.Fatal(err)
	}
	if err = f.Close(); err != nil {
		t.Fatal(err)
	}
}
