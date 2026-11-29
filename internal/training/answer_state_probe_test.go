package training

import (
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"math"
	"math/rand"
	"os"
	"path/filepath"
	"slices"
	"sort"
	"testing"
	"tinygpt/internal/data"
)

const answerStateProbeOutput = "out/reasoning-expansion/original-33-answer-state-probe-v2/report.json"

type answerStateProbeSource struct {
	ID       string         `json:"id"`
	Task     string         `json:"task"`
	Question string         `json:"question"`
	Answer   string         `json:"answer"`
	Group    string         `json:"group"`
	Split    string         `json:"split"`
	Messages []data.Message `json:"messages"`
}

type answerStateProbeCase struct {
	slotProbeCase
	group string
}

type answerStateProbeRow struct {
	ID               string     `json:"id"`
	Group            string     `json:"group"`
	Gold             string     `json:"gold"`
	ProbePrediction  string     `json:"frozen_state_linear_probe"`
	NativePrediction string     `json:"native_first_answer_token_argmax"`
	NativeLogits     [3]float64 `json:"native_class_token_logits"`
	ProbeCorrect     bool       `json:"probe_correct"`
	NativeCorrect    bool       `json:"native_correct"`
}

type answerStateProbeSplit struct {
	Rows               int                           `json:"rows"`
	ProbeAccuracy      slotProbeAccuracy             `json:"probe_accuracy"`
	NativeAccuracy     slotProbeAccuracy             `json:"native_first_token_accuracy"`
	MajorityAccuracy   slotProbeAccuracy             `json:"train_majority_baseline"`
	CompleteGroups     slotProbeAccuracy             `json:"complete_counterfactual_groups_probe"`
	ShuffledGroups     slotProbeAccuracy             `json:"complete_counterfactual_groups_shuffled_null"`
	ShuffledNull       slotProbeAccuracy             `json:"shuffled_training_labels_null"`
	PermutationNull    answerStatePermutationSummary `json:"within_group_permutation_null_100"`
	Confusion          map[string]map[string]int     `json:"probe_confusion"`
	PerRow             []answerStateProbeRow         `json:"per_row"`
	MaxLogitRebuildErr float64                       `json:"max_logit_reconstruction_error"`
}

type answerStateProbeTaskResult struct {
	Task                  string                `json:"task"`
	Train                 answerStateProbeSplit `json:"train"`
	Dev                   answerStateProbeSplit `json:"dev"`
	PublicTest            answerStateProbeSplit `json:"public_test"`
	NativeClassIDs        [3]int                `json:"native_class_token_ids"`
	FeatureStd            slotProbeStdSummary   `json:"train_feature_std_raw"`
	TrainGroupCount       int                   `json:"train_group_count"`
	DevGroupCount         int                   `json:"dev_group_count"`
	TestGroupCount        int                   `json:"test_group_count"`
	TrainLeaveOneGroupOut answerStateProbeCV    `json:"train_leave_one_counterfactual_group_out"`
}

type answerStatePermutationSummary struct {
	Permutations    int     `json:"permutations"`
	Seed            int64   `json:"seed"`
	Mean            float64 `json:"accuracy_mean"`
	StdDev          float64 `json:"accuracy_stddev"`
	Min             float64 `json:"accuracy_min"`
	Max             float64 `json:"accuracy_max"`
	Observed        float64 `json:"observed_accuracy"`
	AtLeastObserved int     `json:"null_at_least_observed"`
	AddOneP         float64 `json:"add_one_p_value"`
}

type answerStateProbeCV struct {
	Groups         int               `json:"groups"`
	Rows           slotProbeAccuracy `json:"rows"`
	CompleteGroups slotProbeAccuracy `json:"complete_groups"`
}

func answerStateProbeGroupCV(features slotProbeFeatures, cases []answerStateProbeCase) (answerStateProbeCV, error) {
	groupRows := map[string][]int{}
	for i, c := range cases {
		groupRows[c.group] = append(groupRows[c.group], i)
	}
	result := answerStateProbeCV{Groups: len(groupRows), Rows: slotProbeAccuracy{Total: len(cases)}, CompleteGroups: slotProbeAccuracy{Total: len(groupRows)}}
	for held, indices := range groupRows {
		train := make([]slotProbeExample, 0, len(cases)-len(indices))
		for i, c := range cases {
			if c.group != held {
				train = append(train, features.examples[i])
			}
		}
		readout, err := slotProbeFit(train)
		if err != nil {
			return result, err
		}
		allCorrect := true
		for _, i := range indices {
			prediction, err := readout.predict(features.examples[i].hidden)
			if err != nil {
				return result, err
			}
			correct := prediction[0] == cases[i].labels[0]
			if correct {
				result.Rows.Correct++
			} else {
				allCorrect = false
			}
		}
		if allCorrect {
			result.CompleteGroups.Correct++
		}
	}
	return result, nil
}

func answerStateProbeGroupPermutation(examples []slotProbeExample, cases []answerStateProbeCase, seed int64) []slotProbeExample {
	shuffled := slices.Clone(examples)
	groups := map[string][]int{}
	for i, c := range cases {
		groups[c.group] = append(groups[c.group], i)
	}
	rng := rand.New(rand.NewSource(seed))
	for _, indices := range groups {
		labels := make([][slotProbeSlots]int, len(indices))
		for j, i := range indices {
			labels[j] = examples[i].labels
		}
		perm := rng.Perm(len(indices))
		for j, i := range indices {
			shuffled[i].labels = labels[perm[j]]
		}
	}
	return shuffled
}

func answerStateProbePermutationNull(trainFeatures slotProbeFeatures, trainCases []answerStateProbeCase, evalFeatures slotProbeFeatures, evalCases []answerStateProbeCase, observed int, seed int64, count int) (answerStatePermutationSummary, error) {
	values := make([]float64, count)
	for p := 0; p < count; p++ {
		readout, err := slotProbeFit(answerStateProbeGroupPermutation(trainFeatures.examples, trainCases, seed+int64(p)))
		if err != nil {
			return answerStatePermutationSummary{}, err
		}
		correct := 0
		for i, c := range evalCases {
			pred, err := readout.predict(evalFeatures.examples[i].hidden)
			if err != nil {
				return answerStatePermutationSummary{}, err
			}
			if pred[0] == c.labels[0] {
				correct++
			}
		}
		values[p] = float64(correct) / float64(len(evalCases))
	}
	sort.Float64s(values)
	mean := 0.0
	for _, v := range values {
		mean += v
	}
	mean /= float64(len(values))
	variance := 0.0
	for _, v := range values {
		d := v - mean
		variance += d * d
	}
	variance /= float64(len(values))
	ge := 0
	observedRate := float64(observed) / float64(len(evalCases))
	for _, v := range values {
		if v >= observedRate {
			ge++
		}
	}
	return answerStatePermutationSummary{Permutations: count, Seed: seed, Mean: mean, StdDev: math.Sqrt(variance), Min: values[0], Max: values[len(values)-1], Observed: observedRate, AtLeastObserved: ge, AddOneP: float64(ge+1) / float64(count+1)}, nil
}

func answerStateProbeLoad(path, expectedSHA, split, task string, expectedRows int, seenIDs, seenQuestions map[string]bool, groupSplits map[string]string) ([]answerStateProbeCase, error) {
	file := slotProbeFile{Path: path, SHA256: expectedSHA}
	raw, err := slotProbePinnedBytes(file)
	if err != nil {
		return nil, err
	}
	rows := make([]answerStateProbeCase, 0, expectedRows)
	classCounts := [3]int{}
	for lineNo, line := range bytes.Split(bytes.TrimSpace(raw), []byte("\n")) {
		var row answerStateProbeSource
		if err := json.Unmarshal(line, &row); err != nil {
			return nil, fmt.Errorf("%s:%d: %w", path, lineNo+1, err)
		}
		if row.ID == "" || row.Question == "" || row.Group == "" || row.Task != task || row.Split != split || seenIDs[row.ID] || seenQuestions[row.Question] {
			return nil, fmt.Errorf("%s:%d: unexpected or duplicate row", path, lineNo+1)
		}
		gold := slices.Index(slotProbeNativeGold[:], row.Answer)
		if gold < 0 || len(row.Messages) != 2 || row.Messages[0] != (data.Message{Role: "user", Content: row.Question}) ||
			row.Messages[1] != (data.Message{Role: "assistant", Content: "答案：" + row.Answer + "。"}) {
			return nil, fmt.Errorf("%s:%s: inconsistent gold or direct dialog", path, row.ID)
		}
		if other := groupSplits[row.Group]; other != "" && other != split {
			return nil, fmt.Errorf("counterfactual group %q leaks across %s/%s", row.Group, other, split)
		}
		groupSplits[row.Group] = split
		seenIDs[row.ID], seenQuestions[row.Question] = true, true
		classCounts[gold]++
		c := answerStateProbeCase{group: row.Group}
		c.id, c.question, c.idHash = row.ID, row.Question, sha256.Sum256([]byte(row.ID))
		c.labels[0], c.nativeGold = gold, gold
		rows = append(rows, c)
	}
	if len(rows) != expectedRows {
		return nil, fmt.Errorf("%s: got %d rows, expected %d", path, len(rows), expectedRows)
	}
	if classCounts[0] == 0 || classCounts[1] == 0 || classCounts[2] == 0 {
		return nil, fmt.Errorf("%s: missing class in %v", path, classCounts)
	}
	return rows, nil
}

func answerStateProbeMetrics(readout *slotProbeReadout, features slotProbeFeatures, cases []answerStateProbeCase, nullReadout *slotProbeReadout, trainMajority int) (answerStateProbeSplit, error) {
	if len(features.examples) != len(cases) || len(features.nativeRows) != len(cases) {
		return answerStateProbeSplit{}, fmt.Errorf("feature/case count mismatch")
	}
	result := answerStateProbeSplit{
		Rows: len(cases), ProbeAccuracy: slotProbeAccuracy{Total: len(cases)}, NativeAccuracy: slotProbeAccuracy{Total: len(cases)},
		MajorityAccuracy: slotProbeAccuracy{Total: len(cases)}, CompleteGroups: slotProbeAccuracy{},
		ShuffledNull: slotProbeAccuracy{Total: len(cases)}, Confusion: map[string]map[string]int{}, PerRow: make([]answerStateProbeRow, 0, len(cases)),
		MaxLogitRebuildErr: features.maxReconstructionError,
	}
	nullGroups, groups := map[string][]bool{}, map[string][]bool{}
	for i, c := range cases {
		prediction, err := readout.predict(features.examples[i].hidden)
		if err != nil {
			return result, err
		}
		nullPrediction, err := nullReadout.predict(features.examples[i].hidden)
		if err != nil {
			return result, err
		}
		probeCorrect := prediction[0] == c.labels[0]
		native := slices.Index(slotProbeNativeNames[:], features.nativeRows[i].Predicted)
		nativeCorrect := native == c.labels[0]
		goldName, probeName := slotProbeNativeGold[c.labels[0]], "<other>"
		if prediction[0] < len(slotProbeNativeNames) {
			probeName = slotProbeNativeGold[prediction[0]]
		}
		if probeCorrect {
			result.ProbeAccuracy.Correct++
		}
		if nativeCorrect {
			result.NativeAccuracy.Correct++
		}
		if trainMajority == c.labels[0] {
			result.MajorityAccuracy.Correct++
		}
		if nullPrediction[0] == c.labels[0] {
			result.ShuffledNull.Correct++
		}
		if result.Confusion[goldName] == nil {
			result.Confusion[goldName] = map[string]int{}
		}
		result.Confusion[goldName][probeName]++
		groups[c.group] = append(groups[c.group], probeCorrect)
		nullGroups[c.group] = append(nullGroups[c.group], nullPrediction[0] == c.labels[0])
		result.PerRow = append(result.PerRow, answerStateProbeRow{
			ID: c.id, Group: c.group, Gold: goldName, ProbePrediction: probeName,
			NativePrediction: features.nativeRows[i].Predicted, NativeLogits: features.nativeRows[i].Logits,
			ProbeCorrect: probeCorrect, NativeCorrect: nativeCorrect,
		})
	}
	result.CompleteGroups.Total = len(groups)
	result.ShuffledGroups.Total = len(nullGroups)
	for _, outcomes := range groups {
		if len(outcomes) > 0 && slices.Contains(outcomes, false) == false {
			result.CompleteGroups.Correct++
		}
	}
	for _, outcomes := range nullGroups {
		if len(outcomes) > 0 && slices.Contains(outcomes, false) == false {
			result.ShuffledGroups.Correct++
		}
	}
	return result, nil
}

func answerStateProbeMajority(cases []answerStateProbeCase) int {
	counts := [3]int{}
	for _, c := range cases {
		counts[c.labels[0]]++
	}
	best := 0
	for i := 1; i < len(counts); i++ {
		if counts[i] > counts[best] {
			best = i
		}
	}
	return best
}

func TestReasoningAnswerStateProbeOriginal33(t *testing.T) {
	if os.Getenv("TINYGPT_ANSWER_STATE_PROBE") != "1" {
		t.Skip("set TINYGPT_ANSWER_STATE_PROBE=1 for the frozen-feature diagnostic")
	}
	logHistoricalProbeStart(t)
	output := historicalProbeOutputPath(t, "out/historical-probe-runs", answerStateProbeOutput)
	modelFile := slotProbeFile{"out/reasoning-4k.json", "3f1f869504750bdf11b2601f4049ca21ae21dffbc2ac847b6367670715c157dc"}
	model, err := slotProbeLoadModel(modelFile)
	if err != nil {
		t.Fatal(err)
	}
	personaBytes, err := slotProbePinnedBytes(slotProbeFile{"data/persona/rabbit.json", "14c3598857e8112fcaa60e7fe80198addc51303e55bb036e51f4ebf921351f51"})
	if err != nil {
		t.Fatal(err)
	}
	persona, err := data.ParsePersona(personaBytes)
	if err != nil {
		t.Fatal(err)
	}
	inputSpecs := map[string]map[string]slotProbeFile{
		"size": {
			"train": {"data/reasoning-expansion/v2/size-train.direct.jsonl", "520fdcd20363f736d4ad8cc3ac0d3d9df077d1c4fa593ff00705ce836b9ce871"},
			"dev":   {"data/reasoning-expansion/v2/size-dev.direct.jsonl", "84a367b51fcdc364e7b1e7fd06ef7439aa17974ddcfe716d687f18601fe94363"},
			"test":  {"data/reasoning-expansion/v2/size-test.direct.jsonl", "39b0ddc5f27273c4fbdc1447cd3fead2246461ee32964ee1ae27b2b094f9d953"},
		},
		"information": {
			"train": {"data/reasoning-expansion/v2/information-train.direct.jsonl", "03964c02bc319da1cf6faacd08ee612cdf0be9ec2815ec5e87f50b16f6e481b7"},
			"dev":   {"data/reasoning-expansion/v2/information-dev.direct.jsonl", "ffa56684fb322ee39cac077b674666e31ea1867a2c270c26f37c74d9b6c557de"},
			"test":  {"data/reasoning-expansion/v2/information-test.direct.jsonl", "63c74b68352b51428f4009c242cfd9da7e5114fb56f241cef41416e386e961de"},
		},
	}
	// The public test is pinned from the reviewed source files; a mismatch is a
	// hard stop and does not read regenerated or alternative test data.
	allSeenIDs, allSeenQuestions := map[string]bool{}, map[string]bool{}
	allGroupSplits := map[string]string{}
	results := make(map[string]answerStateProbeTaskResult, 2)
	classIDs := [3]int{}
	for i, name := range slotProbeNativeNames {
		ids, err := model.tok.Encode(name)
		if err != nil || len(ids) != 1 {
			t.Fatalf("class token %q is not one character", name)
		}
		classIDs[i] = ids[0]
	}
	weights := make([][]float64, len(model.model.Head))
	for i, row := range model.model.Head {
		weights[i] = make([]float64, len(row))
		for j, value := range row {
			weights[i][j] = value.Data
		}
	}
	projection, err := slotProbeFactorHead(weights)
	if err != nil {
		t.Fatal(err)
	}
	for _, task := range []string{"size", "information"} {
		splits := map[string][]answerStateProbeCase{}
		for _, split := range []string{"train", "dev", "test"} {
			rows, err := answerStateProbeLoad(inputSpecs[task][split].Path, inputSpecs[task][split].SHA256, split, task,
				map[string]int{"train": 96, "dev": 96, "test": map[string]int{"size": 528, "information": 816}[task]}[split],
				allSeenIDs, allSeenQuestions, allGroupSplits)
			if err != nil {
				t.Fatalf("%s/%s: %v", task, split, err)
			}
			splits[split] = rows
		}
		features := map[string]slotProbeFeatures{}
		for _, split := range []string{"train", "dev", "test"} {
			plain := make([]slotProbeCase, len(splits[split]))
			for i := range plain {
				plain[i] = splits[split][i].slotProbeCase
			}
			features[split], err = slotProbeExtract(model.model, model.tok, persona, projection, classIDs, plain)
			if err != nil {
				t.Fatalf("%s/%s feature extraction: %v", task, split, err)
			}
		}
		readout, err := slotProbeFit(features["train"].examples)
		if err != nil {
			t.Fatalf("%s readout: %v", task, err)
		}
		null, err := slotProbeFit(slotProbeShuffleTrainLabels(features["train"].examples))
		if err != nil {
			t.Fatalf("%s shuffled-label readout: %v", task, err)
		}
		majority := answerStateProbeMajority(splits["train"])
		converted := func(split string) []answerStateProbeCase { return splits[split] }
		trainScore, err := answerStateProbeMetrics(readout, features["train"], converted("train"), null, majority)
		if err != nil {
			t.Fatal(err)
		}
		devScore, err := answerStateProbeMetrics(readout, features["dev"], converted("dev"), null, majority)
		if err != nil {
			t.Fatal(err)
		}
		testScore, err := answerStateProbeMetrics(readout, features["test"], converted("test"), null, majority)
		if err != nil {
			t.Fatal(err)
		}
		cv, err := answerStateProbeGroupCV(features["train"], splits["train"])
		if err != nil {
			t.Fatalf("%s leave-one-group-out: %v", task, err)
		}
		devNull, err := answerStateProbePermutationNull(features["train"], splits["train"], features["dev"], splits["dev"], devScore.ProbeAccuracy.Correct, 2026112801, 100)
		if err != nil {
			t.Fatalf("%s dev permutation null: %v", task, err)
		}
		testNull, err := answerStateProbePermutationNull(features["train"], splits["train"], features["test"], splits["test"], testScore.ProbeAccuracy.Correct, 2026112801, 100)
		if err != nil {
			t.Fatalf("%s test permutation null: %v", task, err)
		}
		devScore.PermutationNull, testScore.PermutationNull = devNull, testNull
		groups := func(cases []answerStateProbeCase) int {
			seen := map[string]bool{}
			for _, c := range cases {
				seen[c.group] = true
			}
			return len(seen)
		}
		results[task] = answerStateProbeTaskResult{Task: task, Train: trainScore, Dev: devScore, PublicTest: testScore,
			NativeClassIDs: classIDs, FeatureStd: readout.rawStd, TrainGroupCount: groups(splits["train"]), DevGroupCount: groups(splits["dev"]), TestGroupCount: groups(splits["test"]), TrainLeaveOneGroupOut: cv}
		t.Logf("answer state probe %s: train %d/%d dev %d/%d native-test %d/%d readout-test %d/%d groups %d/%d",
			task, trainScore.ProbeAccuracy.Correct, trainScore.ProbeAccuracy.Total, devScore.ProbeAccuracy.Correct, devScore.ProbeAccuracy.Total,
			testScore.NativeAccuracy.Correct, testScore.NativeAccuracy.Total, testScore.ProbeAccuracy.Correct, testScore.ProbeAccuracy.Total,
			testScore.CompleteGroups.Correct, testScore.CompleteGroups.Total)
	}
	manifest, err := os.ReadFile("data/reasoning-expansion/v2/manifest.json")
	if err != nil {
		t.Fatal(err)
	}
	contract := map[string]any{
		"purpose":    "Offline diagnostic: does the frozen original checkpoint expose answer labels linearly at the shared answer marker? No probe participates in inference.",
		"checkpoint": modelFile, "persona_sha256": fmt.Sprintf("%x", sha256.Sum256(personaBytes)),
		"source_manifest_sha256": fmt.Sprintf("%x", sha256.Sum256(manifest)),
		"method":                 "Recover final normalized h from all 649 output logits with the pinned full-rank unembedding; fit the existing 4x8 one-hot ridge readout on v2 train only; use slot 0 for answer class. Also run leave-one-counterfactual-group-out CV over the 8 training groups and 100 deterministic permutations of labels within each training group, preserving each group's label counts, to form dev/public-test null readouts.",
		"classes":                slotProbeNativeGold, "results": results,
		"limits": []string{"A high linear probe is evidence that answer information is accessible to a separate supervised readout, not evidence that the model.GPT itself reasons correctly.", "A low probe does not prove information is absent; the probe is linear and uses only 96 training questions per task.", "The test split was already opened for the 33% diagnosis and is not blind.", "The probe is offline only; it is never used to answer or repair model outputs."},
	}
	data, err := json.MarshalIndent(contract, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	if err = os.MkdirAll(filepath.Dir(output), 0755); err != nil {
		t.Fatal(err)
	}
	f, err := os.OpenFile(output, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0644)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = f.Write(append(data, '\n')); err != nil {
		f.Close()
		t.Fatal(err)
	}
	if err = f.Close(); err != nil {
		t.Fatal(err)
	}
	t.Logf("wrote %s", output)
}
