package training

import (
	"bytes"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"tinygpt/internal/data"
)

const sizeNewtonOutput = "out/reasoning-expansion/size-head-newton-v1"

var sizeNewtonTrain = slotProbeFile{
	"data/reasoning-cohort-balance/v1/size/train.direct.jsonl",
	"bda411e3ad251f30f45f201c42de6f8a1c451b604bc251fea1f4f14fa091d4a4",
}

var sizeNewtonGroups = map[string]struct {
	count, label int
	contrast     string
}{
	"size-label-是":                 {40, 0, "same-pair"},
	"size-label-否":                 {40, 1, "same-pair"},
	"size-unknown-shared-endpoint": {640, 2, "shared-endpoint"},
	"size-unknown-disjoint":        {880, 2, "disjoint"},
}

func sizeNewtonCases(raw []byte) ([]infoHeadCase, error) {
	// The frozen probe verifies source task, split, exact prompt/message and
	// fact/query metadata, allowed objects, counts, and unique IDs/questions.
	validated, err := slotProbeLoadCases(raw, "train", 1600, 40, map[string]bool{}, map[string]bool{}, map[[2]int]string{})
	if err != nil {
		return nil, err
	}
	cases := make([]infoHeadCase, 0, len(validated))
	counts := make(map[string]int, len(sizeNewtonGroups))
	for i, line := range bytes.Split(bytes.TrimSuffix(raw, []byte("\n")), []byte("\n")) {
		var row struct {
			ID            string `json:"id"`
			Category      string `json:"category"`
			Contrast      string `json:"contrast_kind"`
			SourceVersion string `json:"source_version"`
			Group         string `json:"group"`
			SceneGroup    string `json:"scene_group"`
		}
		if err := json.Unmarshal(line, &row); err != nil {
			return nil, fmt.Errorf("training row %d: %w", i+1, err)
		}
		c := validated[i]
		group, known := sizeNewtonGroups[row.Category]
		if row.ID != c.id || !strings.HasPrefix(row.ID, "sc-size-") ||
			row.SourceVersion != "single-fact-semantic-v1" || row.Group == "" || row.Group != row.SceneGroup ||
			!known || group.label != c.nativeGold || group.contrast != row.Contrast {
			return nil, fmt.Errorf("training row %d has inconsistent ID/source/category/contrast metadata", i+1)
		}
		counts[row.Category]++
		cases = append(cases, infoHeadCase{id: c.id, question: c.question, label: c.nativeGold, weight: 1 / float64(4*group.count)})
	}
	for name, group := range sizeNewtonGroups {
		if counts[name] != group.count {
			return nil, fmt.Errorf("unexpected category count %s=%d, expected %d", name, counts[name], group.count)
		}
	}
	return cases, nil
}

func TestSizeHeadNewtonControl(t *testing.T) {
	if os.Getenv("TINYGPT_SIZE_HEAD_NEWTON") != "1" {
		t.Skip("set TINYGPT_SIZE_HEAD_NEWTON=1 to run the frozen size output-layer Newton controls")
	}
	if _, err := os.Lstat(sizeNewtonOutput); !os.IsNotExist(err) {
		t.Fatalf("expected new output directory %s, stat result %v", sizeNewtonOutput, err)
	}
	start := slotProbeFile{
		"out/reasoning-expansion/gelu-control-v1/relu/size-direct-s42/step001000.json",
		"1f878456a764ce626e1fb0583d64cf610f6e0e159f314c850b505f369b9eed1c",
	}
	persona := slotProbeFile{"data/reasoning-cohort-balance/v1/persona.json", "8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888"}
	pinned := []slotProbeFile{
		{"data/reasoning-cohort-balance/v1/manifest.json", "818ef15e862ed48244de338e48fca2beb64e203a963a2ae03df8cb5ae512c414"},
		{"information_head_newton_test.go", "adb164c9eadc78bf7e0c52ae488ab4bad4cf3e9749801c437728f65edc1d8d39"},
		{"information_head_only_test.go", "08492751b4508717ffe4a888d513bf5b30eff11beaeb2bfb32ff621997b10016"},
		{"slot_probe_test.go", "2ea617da07b2783d52941b6dbd701f2e7b05e2357b6105f3a0ba45e22aa84ec2"},
	}
	inputs := append([]slotProbeFile{start, sizeNewtonTrain, persona}, pinned...)
	for _, file := range pinned {
		if _, err := slotProbePinnedBytes(file); err != nil {
			t.Fatal(err)
		}
	}
	for _, path := range []string{
		"size_head_newton_test.go", "gpt.go", "inference.go", "autograd.go",
		"dialog.go", "tokenizer.go", "checkpoint.go", "strict_json.go", "go.mod",
	} {
		raw, err := os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		inputs = append(inputs, slotProbeFile{path, TrainingDigest(raw)})
	}
	contract := sizeNewtonOutput + ".contract.json"
	if raw, err := os.ReadFile(contract); err == nil {
		inputs = append(inputs, slotProbeFile{contract, TrainingDigest(raw)})
	} else if !os.IsNotExist(err) {
		t.Fatal(err)
	}
	raw, err := slotProbePinnedBytes(sizeNewtonTrain)
	if err != nil {
		t.Fatal(err)
	}
	cases, err := sizeNewtonCases(raw)
	if err != nil {
		t.Fatal(err)
	}
	raw, err = slotProbePinnedBytes(persona)
	if err != nil {
		t.Fatal(err)
	}
	p, err := data.ParsePersona(raw)
	if err != nil {
		t.Fatal(err)
	}
	loaded, err := slotProbeLoadModel(start)
	if err != nil {
		t.Fatal(err)
	}
	m, tok := loaded.model, loaded.tok
	if len(m.Parameters) != 493568 {
		t.Fatalf("unexpected total weights: %d", len(m.Parameters))
	}
	frozen := infoHeadParameterBits(m)
	var ids [3]int
	for i, token := range slotProbeNativeNames {
		encoded, err := tok.Encode(token)
		if err != nil || len(encoded) != 1 {
			t.Fatalf("expected one native token for %q: %v", token, err)
		}
		ids[i] = encoded[0]
	}
	fullHead, anchor, err := infoHeadCopyProjection(m, ids)
	if err != nil {
		t.Fatal(err)
	}
	factor, err := slotProbeFactorHead(fullHead)
	if err != nil {
		t.Fatal(err)
	}
	examples := make([]infoHeadExample, 0, len(cases))
	var maxReconstructionError float64
	for i, row := range cases {
		hidden, residual, err := infoHeadRecover(m, tok, p, factor, row.question)
		if err != nil {
			t.Fatalf("training row %s: %v", row.id, err)
		}
		maxReconstructionError = math.Max(maxReconstructionError, residual)
		examples = append(examples, infoHeadExample{hidden: hidden, label: row.label, weight: row.weight})
		if (i+1)%256 == 0 || i+1 == len(cases) {
			t.Logf("cached shared frozen features %d/%d", i+1, len(cases))
		}
	}
	counts := make(map[string]int, len(sizeNewtonGroups))
	for name, group := range sizeNewtonGroups {
		counts[name] = group.count
	}
	common := headNewtonArmReport{
		Version: 1, Inputs: inputs,
		Config: m.Config, CheckpointVersion: 1, OrderedVocabularySHA: TrainingDigest([]byte(string(tok.Chars))),
		TokenizerByteFallback: tok.ByteFallback, ClassIDs: ids,
		ClassTokenOrder: slotProbeNativeNames, ClassAnswerOrder: slotProbeNativeGold, Marker: slotProbeMarker,
		CachedRows: len(examples), CategoryCounts: counts, WeightMassPerCategory: 0.25,
		MaxReconstructionError: maxReconstructionError, ReconstructionLimit: slotProbeMaxError,
		MaxUpdates: headNewtonMaxUpdates, GapThreshold: headNewtonGap,
		InitialStep: 1, Armijo: infoHeadArmijo, MaxHalvings: infoHeadMaxHalvings, RelativeResidualLimit: headNewtonResidualLimit,
		Toolchain: runtime.Version() + " " + runtime.GOOS + "/" + runtime.GOARCH,
		Limitations: []string{
			"Both arms use the same frozen training feature cache and independently start from the original 1f878456 ReLU projection. There is no development, auxiliary, held-out, or optim.Adam input.",
			"Four training categories each receive weight 1/4. This gives gold class mass 1/4 yes, 1/4 no, and 1/2 unknown.",
			"The objective-gap estimate uses a finite-precision gradient on reconstructed hidden vectors. The full-logit residual does not bound individual hidden-coordinate errors.",
			"Numerical line-search stopping differs from reaching the gradient-based objective-gap target. The ordinary checkpoint does not filter runtime logits or correct generated answers.",
			"Both ordinary checkpoints and training reports are required. Conditional first-token training metrics must be evaluated separately from full-vocabulary generation on train, dev and shared-endpoint auxiliary cases.",
		},
	}
	var payloads []headNewtonPayload
	for _, arm := range []struct {
		name   string
		lambda float64
	}{{"ridge001", 0.01}, {"ridge0001", 0.0001}} {
		obj, err := headNewtonNewObjective(examples, anchor, arm.lambda)
		if err != nil {
			t.Fatal(err)
		}
		before, err := obj.evaluate(anchor, false)
		if err != nil {
			t.Fatal(err)
		}
		run, err := headNewtonOptimize(obj)
		if err != nil {
			t.Fatalf("%s: %v", arm.name, err)
		}
		after, err := obj.evaluate(run.weights, false)
		if err != nil {
			t.Fatal(err)
		}
		cp, audit, err := headNewtonMarshalArm(m, tok, ids, anchor, run.weights, frozen)
		if err != nil {
			t.Fatal(err)
		}
		if audit.TargetParameters != 192 || audit.UnchangedOtherParameters != 493376 || !audit.AllOtherBitwiseIdentical ||
			m.Config != common.Config || tok.ByteFallback || TrainingDigest([]byte(string(tok.Chars))) != common.OrderedVocabularySHA {
			t.Fatalf("%s violated the frozen checkpoint contract: %+v", arm.name, audit)
		}
		last := run.trace[len(run.trace)-1]
		t.Logf("%s accepted=%d objective=%.12g grad=%.8g gap_bound=%.8g stop=%s",
			arm.name, last.Update, last.Objective, last.GradientNorm, last.GapBound, run.reason)
		report := common
		report.Arm, report.Lambda = arm.name, arm.lambda
		report.Output = slotProbeFile{sizeNewtonOutput + "/" + arm.name + "/model.json", TrainingDigest(cp)}
		report.AcceptedUpdates, report.StopReason, report.TerminalSearch, report.Trace = last.Update, run.reason, run.terminalSearch, run.trace
		report.Before, report.After, report.FreezeAudit = before.metrics, after.metrics, audit
		raw, err := json.MarshalIndent(report, "", "  ")
		if err != nil {
			t.Fatal(err)
		}
		payloads = append(payloads, headNewtonPayload{arm.name, cp, append(raw, '\n')})
	}
	if err := headNewtonPublish(sizeNewtonOutput, payloads); err != nil {
		t.Fatal(err)
	}
	t.Logf("saved both normal checkpoints and both training reports in %s", sizeNewtonOutput)
}

func TestSizeHeadNewtonOfflineTrainContract(t *testing.T) {
	raw, err := slotProbePinnedBytes(sizeNewtonTrain)
	if err != nil {
		t.Fatal(err)
	}
	cases, err := sizeNewtonCases(raw)
	if err != nil {
		t.Fatal(err)
	}
	if len(cases) != 1600 {
		t.Fatalf("got %d rows", len(cases))
	}
	var weights [3]float64
	var counts [3]int
	groupWeights := map[string]float64{}
	for i, line := range bytes.Split(bytes.TrimSuffix(raw, []byte("\n")), []byte("\n")) {
		var source struct {
			Category string `json:"category"`
		}
		if err := json.Unmarshal(line, &source); err != nil {
			t.Fatal(err)
		}
		row := cases[i]
		weights[row.label] += row.weight
		counts[row.label]++
		groupWeights[source.Category] += row.weight
	}
	if counts != [3]int{40, 40, 1520} || math.Abs(weights[0]-0.25) > 1e-12 ||
		math.Abs(weights[1]-0.25) > 1e-12 || math.Abs(weights[2]-0.5) > 1e-12 {
		t.Fatalf("unexpected class counts/mass %v / %v", counts, weights)
	}
	if len(groupWeights) != 4 {
		t.Fatalf("unexpected category masses: %v", groupWeights)
	}
	for name, weight := range groupWeights {
		if math.Abs(weight-0.25) > 1e-12 {
			t.Fatalf("category %s has mass %g", name, weight)
		}
	}
	for _, tc := range []struct{ name, from, to string }{
		{"foreign split", `"split":"train"`, `"split":"dev"`},
		{"foreign task", `"task":"size"`, `"task":"information"`},
		{"unknown category", `"category":"size-label-是"`, `"category":"unknown"`},
		{"category and gold conflict", `"category":"size-label-是"`, `"category":"size-label-否"`},
		{"contrast conflict", `"contrast_kind":"same-pair"`, `"contrast_kind":"shared-endpoint"`},
		{"fact conflict", `"facts":["丁球比己球大。"]`, `"facts":["丁球比甲球大。"]`},
		{"foreign ID", `"id":"sc-size-`, `"id":"sc-information-`},
		{"assistant and gold conflict", `"content":"答案：是。"`, `"content":"答案：否。"`},
	} {
		t.Run(tc.name, func(t *testing.T) {
			changed := bytes.Replace(raw, []byte(tc.from), []byte(tc.to), 1)
			if bytes.Equal(changed, raw) {
				t.Fatal("mutation did not change input")
			}
			if _, err := sizeNewtonCases(changed); err == nil {
				t.Fatal("accepted incompatible training data")
			}
		})
	}
	wrongFile := filepath.Join(t.TempDir(), "train.jsonl")
	if err := os.WriteFile(wrongFile, []byte("{}\n"), 0600); err != nil {
		t.Fatal(err)
	}
	if _, err := slotProbePinnedBytes(slotProbeFile{wrongFile, sizeNewtonTrain.SHA256}); err == nil {
		t.Fatal("accepted wrong file bytes as pinned size training data")
	}
}
