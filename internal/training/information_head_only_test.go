package training

import (
	"bytes"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"runtime"
	"slices"
	"strings"
	"testing"
	"tinygpt/internal/autograd"
	"tinygpt/internal/data"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

const (
	infoHeadPenalty     = 0.01
	infoHeadStartStep   = 0.05
	infoHeadArmijo      = 1e-4
	infoHeadMaxHalvings = 20
	infoHeadMaxUpdates  = 1000
	infoHeadGradStop    = 1e-10
	infoHeadSourceRoot  = "data/reasoning-information-or-focus/v1/"
	infoHeadOutput      = "out/reasoning-expansion/information-head-only-v1"
)

type infoHeadExample struct {
	hidden []float64
	label  int
	weight float64
}

type infoHeadObjective struct {
	rows   []infoHeadExample
	anchor [][3]float64
}

func infoHeadNewObjective(rows []infoHeadExample, anchor [][3]float64) (*infoHeadObjective, error) {
	if len(rows) == 0 || len(anchor) == 0 {
		return nil, fmt.Errorf("empty rows or anchor projection")
	}
	for i, row := range anchor {
		for _, v := range row {
			if !autograd.Finite(v) {
				return nil, fmt.Errorf("non-finite anchor weight in feature %d", i)
			}
		}
	}
	totalWeight := 0.0
	for i, row := range rows {
		if len(row.hidden) != len(anchor) || row.label < 0 || row.label >= 3 || !autograd.Finite(row.weight) || row.weight <= 0 {
			return nil, fmt.Errorf("invalid feature, label, or sample weight for row %d", i)
		}
		for _, v := range row.hidden {
			if !autograd.Finite(v) {
				return nil, fmt.Errorf("non-finite feature in row %d", i)
			}
		}
		totalWeight += row.weight
	}
	if !autograd.Finite(totalWeight) || math.Abs(totalWeight-1) > 1e-12 {
		return nil, fmt.Errorf("sample weights must sum to 1, got %.17g", totalWeight)
	}
	return &infoHeadObjective{rows: rows, anchor: slices.Clone(anchor)}, nil
}

type infoHeadClassMetrics struct {
	Rows                int     `json:"rows"`
	WeightMass          float64 `json:"weight_mass"`
	Correct             int     `json:"conditional_correct"`
	WeightedCorrectMass float64 `json:"conditional_correct_weight_mass"`
	WeightedMeanCE      float64 `json:"weighted_mean_ce_within_class"`
}

type infoHeadMetrics struct {
	Rows                int                     `json:"rows"`
	WeightMass          float64                 `json:"weight_mass"`
	Correct             int                     `json:"conditional_correct"`
	WeightedCorrectMass float64                 `json:"conditional_correct_weight_mass"`
	WeightedMeanCE      float64                 `json:"weighted_mean_ce"`
	UnweightedMeanCE    float64                 `json:"unweighted_mean_ce"`
	AnchorPenalty       float64                 `json:"anchor_penalty"`
	Objective           float64                 `json:"objective"`
	ByGoldClass         [3]infoHeadClassMetrics `json:"by_gold_class_in_class_order"`
}

type infoHeadEvaluation struct {
	loss     float64
	gradient [][3]float64
	metrics  infoHeadMetrics
}

func (obj *infoHeadObjective) evaluate(weights [][3]float64, gradient bool) (infoHeadEvaluation, error) {
	result := infoHeadEvaluation{}
	if len(weights) != len(obj.anchor) {
		return result, fmt.Errorf("projection width differs from anchor")
	}
	if gradient {
		result.gradient = make([][3]float64, len(weights))
	}
	m := &result.metrics
	m.Rows = len(obj.rows)
	for i, row := range weights {
		for j, v := range row {
			if !autograd.Finite(v) {
				return result, fmt.Errorf("non-finite working weight at %d/%d", i, j)
			}
			delta := v - obj.anchor[i][j]
			m.AnchorPenalty += infoHeadPenalty / 2 * delta * delta
			if gradient {
				result.gradient[i][j] = infoHeadPenalty * delta
			}
		}
	}
	for i, row := range obj.rows {
		var scores [3]float64
		for j, x := range row.hidden {
			for c, w := range weights[j] {
				scores[c] += x * w
			}
		}
		var best int
		for c, v := range scores {
			if !autograd.Finite(v) {
				return result, fmt.Errorf("non-finite conditional logit for row %d", i)
			}
			if v > scores[best] {
				best = c
			}
		}
		var exp [3]float64
		var sum float64
		for c, v := range scores {
			exp[c] = math.Exp(v - scores[best])
			sum += exp[c]
		}
		loss := math.Log(sum) - (scores[row.label] - scores[best])
		if !autograd.Finite(loss) {
			return result, fmt.Errorf("non-finite conditional loss for row %d", i)
		}
		weightedLoss := row.weight * loss
		m.WeightMass += row.weight
		m.WeightedMeanCE += weightedLoss
		m.UnweightedMeanCE += loss
		class := &m.ByGoldClass[row.label]
		class.Rows++
		class.WeightMass += row.weight
		class.WeightedMeanCE += weightedLoss
		if best == row.label {
			m.Correct++
			m.WeightedCorrectMass += row.weight
			class.Correct++
			class.WeightedCorrectMass += row.weight
		}
		if gradient {
			var delta [3]float64
			for c, e := range exp {
				delta[c] = row.weight * (e / sum)
			}
			delta[row.label] -= row.weight
			for j, h := range row.hidden {
				for c, d := range delta {
					result.gradient[j][c] += d * h
				}
			}
		}
	}
	for i := range m.ByGoldClass {
		if class := &m.ByGoldClass[i]; class.WeightMass > 0 {
			class.WeightedMeanCE /= class.WeightMass
		}
	}
	m.UnweightedMeanCE /= float64(m.Rows)
	m.Objective = m.WeightedMeanCE + m.AnchorPenalty
	result.loss = m.Objective
	if !autograd.Finite(result.loss) || !autograd.Finite(m.UnweightedMeanCE) {
		return result, fmt.Errorf("non-finite objective or mean loss")
	}
	for _, row := range result.gradient {
		for _, v := range row {
			if !autograd.Finite(v) {
				return result, fmt.Errorf("non-finite objective gradient")
			}
		}
	}
	return result, nil
}

type infoHeadStep struct {
	update   int
	loss     float64
	stepSize float64
	gradNorm float64
}

type infoHeadRun struct {
	weights   [][3]float64
	reason    string
	steps     []infoHeadStep
	peakDrift float64
}

func infoHeadNorm(g [][3]float64) float64 {
	norm := 0.0
	for _, row := range g {
		for _, v := range row {
			norm = math.Hypot(norm, v)
		}
	}
	return norm
}

func infoHeadMeanDrift(start, weights [][3]float64) float64 {
	drift := 0.0
	for i, row := range weights {
		old := start[i]
		meanChange := ((row[0] - old[0]) + (row[1] - old[1]) + (row[2] - old[2])) / 3
		drift = math.Max(drift, math.Abs(meanChange))
	}
	return drift
}

func infoHeadOptimize(obj *infoHeadObjective) (infoHeadRun, error) {
	run := infoHeadRun{weights: slices.Clone(obj.anchor)}
	candidate := make([][3]float64, len(run.weights))
	current, err := obj.evaluate(run.weights, true)
	if err != nil {
		return run, err
	}
	norm := infoHeadNorm(current.gradient)
	run.steps = append(run.steps, infoHeadStep{loss: current.loss, gradNorm: norm})
	for update := 1; update <= infoHeadMaxUpdates; update++ {
		if norm <= infoHeadGradStop {
			run.reason = "gradient_norm"
			return run, nil
		}
		if !autograd.Finite(norm * norm) {
			return run, fmt.Errorf("non-finite squared norm at update %d", update)
		}
		step := infoHeadStartStep
		var accepted bool
		var trial infoHeadEvaluation
		for halving := 0; halving <= infoHeadMaxHalvings; halving++ {
			for i, row := range run.weights {
				for j, v := range row {
					candidate[i][j] = v - step*current.gradient[i][j]
				}
			}
			trial, err = obj.evaluate(candidate, false)
			if err != nil {
				return run, fmt.Errorf("update %d, halving %d: %w", update, halving, err)
			}
			if trial.loss < current.loss && trial.loss <= current.loss-infoHeadArmijo*step*norm*norm {
				accepted = true
				break
			}
			if halving < infoHeadMaxHalvings {
				step *= 0.5
			}
		}
		if !accepted {
			scale := math.Max(1, math.Abs(current.loss))
			tolerance := 64 * (math.Nextafter(scale, math.Inf(1)) - scale)
			if autograd.Finite(tolerance) && step*norm*norm <= tolerance && math.Abs(trial.loss-current.loss) <= tolerance {
				run.reason = "numerically_no_decrease"
				return run, nil
			}
			return run, fmt.Errorf("Armijo search exhausted at update %d with loss=%g candidate=%g grad_norm=%g", update, current.loss, trial.loss, norm)
		}
		run.weights, candidate = candidate, run.weights
		current, err = obj.evaluate(run.weights, true)
		if err != nil {
			return run, err
		}
		norm = infoHeadNorm(current.gradient)
		if !autograd.Finite(norm) {
			return run, fmt.Errorf("non-finite accepted gradient norm at update %d", update)
		}
		run.peakDrift = math.Max(run.peakDrift, infoHeadMeanDrift(obj.anchor, run.weights))
		run.steps = append(run.steps, infoHeadStep{update: update, loss: current.loss, stepSize: step, gradNorm: norm})
	}
	run.reason = "accepted_update_limit"
	return run, nil
}

func infoHeadCheckTarget(m *model.GPT, ids [3]int) error {
	if len(m.Head) != m.Config.Dim || len(m.Head) == 0 {
		return fmt.Errorf("invalid projection height")
	}
	for i, id := range ids {
		if id < 2 || id >= m.Config.VocabSize || slices.Contains(ids[:i], id) {
			return fmt.Errorf("invalid or duplicate target token ID %d", id)
		}
	}
	for _, row := range m.Head {
		if len(row) != m.Config.VocabSize {
			return fmt.Errorf("invalid projection width")
		}
	}
	return nil
}

func infoHeadCopyProjection(m *model.GPT, ids [3]int) ([][]float64, [][3]float64, error) {
	if err := infoHeadCheckTarget(m, ids); err != nil {
		return nil, nil, err
	}
	full, selected := make([][]float64, len(m.Head)), make([][3]float64, len(m.Head))
	for i, row := range m.Head {
		full[i] = make([]float64, len(row))
		for j, val := range row {
			full[i][j] = val.Data
		}
		for c, id := range ids {
			selected[i][c] = full[i][id]
		}
	}
	return full, selected, nil
}

func infoHeadParameterBits(m *model.GPT) []uint64 {
	bits := make([]uint64, len(m.Parameters))
	for i, p := range m.Parameters {
		bits[i] = math.Float64bits(p.Data)
	}
	return bits
}

type infoHeadFreezeAudit struct {
	TargetParameters         int  `json:"target_parameters"`
	ChangedTargetParameters  int  `json:"changed_target_parameters"`
	UnchangedOtherParameters int  `json:"unchanged_other_parameters"`
	AllOtherBitwiseIdentical bool `json:"all_other_parameters_bitwise_identical"`
}

func infoHeadApply(m *model.GPT, ids [3]int, weights [][3]float64, before []uint64) (infoHeadFreezeAudit, error) {
	audit := infoHeadFreezeAudit{}
	if err := infoHeadCheckTarget(m, ids); err != nil {
		return audit, err
	}
	if len(weights) != len(m.Head) || len(before) != len(m.Parameters) {
		return audit, fmt.Errorf("incompatible target or parameter snapshot dimension")
	}
	target := make(map[*autograd.Value]float64, len(weights)*len(ids))
	for i, row := range weights {
		for c, id := range ids {
			p := m.Head[i][id]
			if _, duplicate := target[p]; p == nil || duplicate || !autograd.Finite(row[c]) {
				return audit, fmt.Errorf("invalid, aliased, or non-finite target weight at %d/%d", i, id)
			}
			target[p] = row[c]
		}
	}
	audit.TargetParameters = len(target)
	seen := make(map[*autograd.Value]bool, len(target))
	for i, p := range m.Parameters {
		if math.Float64bits(p.Data) != before[i] {
			return audit, fmt.Errorf("frozen model changed before applying trained head, parameter %d", i)
		}
		if _, ok := target[p]; ok {
			if seen[p] {
				return audit, fmt.Errorf("duplicated target parameter %d in checkpoint order", i)
			}
			seen[p] = true
		}
	}
	if len(seen) != audit.TargetParameters {
		return audit, fmt.Errorf("target parameters are absent from checkpoint order")
	}
	for p, w := range target {
		p.Data = w
	}
	for i, p := range m.Parameters {
		if _, ok := target[p]; ok {
			if math.Float64bits(p.Data) != before[i] {
				audit.ChangedTargetParameters++
			}
		} else {
			if math.Float64bits(p.Data) != before[i] {
				return audit, fmt.Errorf("non-target parameter %d changed", i)
			}
			audit.UnchangedOtherParameters++
		}
	}
	audit.AllOtherBitwiseIdentical = true
	return audit, nil
}

func infoHeadCheckpoint(m *model.GPT, tok *tokenizer.Tokenizer) ([]byte, error) {
	if m.Config.GELU || m.Config.ALiBi || tok.ByteFallback {
		return nil, fmt.Errorf("head-only checkpoint requires v1 configuration")
	}
	raw, err := CheckpointBytes(m, tok)
	if err != nil {
		return nil, err
	}
	var saved Checkpoint
	if err := json.Unmarshal(raw, &saved); err != nil {
		return nil, err
	}
	if saved.Version != 1 || saved.Config != m.Config || saved.Vocabulary != string(tok.Chars) ||
		len(saved.Weights) != len(m.Parameters) || saved.ByteFallback {
		return nil, fmt.Errorf("serialized checkpoint does not preserve format, config, tokenizer, or shape")
	}
	for i, w := range saved.Weights {
		if math.Float64bits(w) != math.Float64bits(m.Parameters[i].Data) {
			return nil, fmt.Errorf("serialized checkpoint altered bits at parameter %d", i)
		}
	}
	return raw, nil
}

func infoHeadPublish(dir string, model, report []byte) error {
	if err := os.Mkdir(dir, 0755); err != nil {
		return fmt.Errorf("create exclusive output directory: %w", err)
	}
	for _, output := range []struct {
		name string
		data []byte
	}{{"model.json", model}, {"json", report}} {
		path := filepath.Join(dir, output.name)
		f, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0644)
		if err != nil {
			return err
		}
		_, writeErr := f.Write(output.data)
		closeErr := f.Close()
		if writeErr != nil {
			return writeErr
		}
		if closeErr != nil {
			return closeErr
		}
	}
	return nil
}

var infoHeadCategoryCounts = map[string]int{
	"semantic-in-inside":           64,
	"semantic-in-outside":          448,
	"semantic-or-inside-first":     96,
	"semantic-or-inside-second":    96,
	"semantic-or-outside-negative": 288,
	"semantic-or-outside-positive": 288,
	"semantic-not-inside":          64,
	"semantic-not-outside":         448,
}

type infoHeadSourceRow struct {
	data.DialogExample
	Question   string   `json:"question"`
	Answer     string   `json:"answer"`
	Task       string   `json:"task"`
	Split      string   `json:"split"`
	Format     string   `json:"answer_format"`
	Constraint int      `json:"constraint_count"`
	Facts      []string `json:"facts"`
	Rules      []string `json:"rules"`
	Subject    string   `json:"query_subject"`
	Object     string   `json:"query_object"`
	Negated    bool     `json:"question_negated"`
}

type infoHeadCase struct {
	id, question string
	label        int
	weight       float64
}

func infoHeadLoadCases(raw []byte) ([]infoHeadCase, error) {
	cases := make([]infoHeadCase, 0, 1792)
	seenID, seenQuestion := map[string]bool{}, map[string]bool{}
	counts := map[string]int{}
	var classes [3]int
	for i, line := range bytes.Split(bytes.TrimSuffix(raw, []byte("\n")), []byte("\n")) {
		var row infoHeadSourceRow
		if err := json.Unmarshal(line, &row); err != nil {
			return nil, fmt.Errorf("train row %d: %w", i+1, err)
		}
		categoryCount, known := infoHeadCategoryCounts[row.Category]
		label := slices.Index(slotProbeNativeGold[:], row.Answer)
		if row.ID == "" || seenID[row.ID] || seenQuestion[row.Question] ||
			row.Task != "information" || row.Split != "train" || row.Format != "direct" || row.Constraint != 1 ||
			!known || label < 0 || row.Subject == "" || row.Object == "" ||
			len(row.Facts) != 1 || len(row.Rules) != 1 || row.Rules[0] != "每个人只能在一个地方。" {
			return nil, fmt.Errorf("unexpected or duplicate information training row %d (%s)", i+1, row.ID)
		}
		relation := "在"
		if row.Negated {
			relation = "不在"
		}
		expected := "请根据已知信息回答。" + row.Rules[0] + row.Facts[0] + row.Subject + relation + row.Object + "吗？"
		if strings.ContainsAny(row.Question, "\r\n") || row.Question != expected || len(row.Messages) != 2 ||
			row.Messages[0] != (data.Message{Role: "user", Content: row.Question}) ||
			row.Messages[1] != (data.Message{Role: "assistant", Content: slotProbeMarker + row.Answer + "。"}) {
			return nil, fmt.Errorf("question, message or gold mismatch at train row %s", row.ID)
		}
		seenID[row.ID], seenQuestion[row.Question] = true, true
		counts[row.Category]++
		classes[label]++
		cases = append(cases, infoHeadCase{id: row.ID, question: row.Question, label: label, weight: 1 / float64(8*categoryCount)})
	}
	if len(cases) != 1792 || classes != [3]int{576, 576, 640} {
		return nil, fmt.Errorf("unexpected training counts: rows=%d classes=%v", len(cases), classes)
	}
	for category, count := range infoHeadCategoryCounts {
		if counts[category] != count {
			return nil, fmt.Errorf("category %s has %d rows, expected %d", category, counts[category], count)
		}
	}
	return cases, nil
}

func infoHeadRecover(m *model.GPT, tok *tokenizer.Tokenizer, p data.Persona, head *slotProbeHead, question string) ([]float64, float64, error) {
	prefix, err := slotProbePrefix(tok, p, question, m.Config.Context)
	if err != nil {
		return nil, 0, err
	}
	decoder := model.NewDecoder(m)
	var logits []float64
	for _, id := range prefix {
		logits, err = decoder.Next(id)
		if err != nil {
			return nil, 0, err
		}
	}
	return head.recover(logits)
}

type infoHeadProgress struct {
	AcceptedUpdates int     `json:"accepted_updates"`
	Objective       float64 `json:"objective"`
	StepSize        float64 `json:"accepted_step_size"`
	GradientNorm    float64 `json:"gradient_norm_at_recorded_weights"`
}

func infoHeadSampleProgress(steps []infoHeadStep) []infoHeadProgress {
	var trace []infoHeadProgress
	for i, step := range steps {
		if step.update%100 == 0 || i == len(steps)-1 {
			trace = append(trace, infoHeadProgress{step.update, step.loss, step.stepSize, step.gradNorm})
		}
	}
	return trace
}

func TestInformationHeadOnly(t *testing.T) {
	if os.Getenv("TINYGPT_INFORMATION_HEAD_ONLY") != "1" {
		t.Skip("set TINYGPT_INFORMATION_HEAD_ONLY=1 to run the frozen information output-layer experiment")
	}
	if _, err := os.Lstat(infoHeadOutput); !os.IsNotExist(err) {
		t.Fatalf("expected a new output directory %s, stat result %v", infoHeadOutput, err)
	}
	start := slotProbeFile{
		"out/reasoning-expansion/information-or-focus-v1/information/information-direct-s42/step001500.json",
		"07c397f54ff7d666ea80f62693119c0a5dd86f925feef38b0e2f50bd3fc35d6c",
	}
	manifest := slotProbeFile{infoHeadSourceRoot + "manifest.json", "d09648022ad83f28f11331bb7e86fb6668bfbc555bd14e39e868a9229b19f61b"}
	train := slotProbeFile{infoHeadSourceRoot + "information/train.direct.jsonl", "056afc1a6895e46481b69801cbbc999fc6463c091878b7267f15fd2a34ff3ecc"}
	persona := slotProbeFile{infoHeadSourceRoot + "persona.json", "8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888"}
	if _, err := slotProbePinnedBytes(manifest); err != nil {
		t.Fatal(err)
	}
	raw, err := slotProbePinnedBytes(train)
	if err != nil {
		t.Fatal(err)
	}
	cases, err := infoHeadLoadCases(raw)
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
	inputFiles := []slotProbeFile{start, manifest, train, persona}
	for _, path := range []string{
		"information_head_only_test.go", "slot_probe_test.go", "gpt.go", "inference.go",
		"checkpoint.go", "strict_json.go", "dialog.go", "tokenizer.go", "go.mod",
	} {
		data, err := os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		inputFiles = append(inputFiles, slotProbeFile{path, TrainingDigest(data)})
	}
	// This checks exact checkpoint bytes, 649/64/3L/4H/4K and fused ReLU
	// learned positions, with no fallback and the pinned ordered vocabulary.
	loaded, err := slotProbeLoadModel(start)
	if err != nil {
		t.Fatal(err)
	}
	m, tok := loaded.model, loaded.tok
	if len(m.Parameters) != 493568 {
		t.Fatalf("unexpected total parameters: %d", len(m.Parameters))
	}
	config, vocabDigest := m.Config, TrainingDigest([]byte(string(tok.Chars)))
	frozen := infoHeadParameterBits(m)
	var ids [3]int
	for i, name := range slotProbeNativeNames {
		piece, err := tok.Encode(name)
		if err != nil || len(piece) != 1 {
			t.Fatalf("expected exactly one native token for %q: %v", name, err)
		}
		ids[i] = piece[0]
	}
	fullHead, anchor, err := infoHeadCopyProjection(m, ids)
	if err != nil {
		t.Fatal(err)
	}
	head, err := slotProbeFactorHead(fullHead)
	if err != nil {
		t.Fatal(err)
	}
	examples := make([]infoHeadExample, 0, len(cases))
	maxReconstructionError := 0.0
	for i, row := range cases {
		hidden, maxError, err := infoHeadRecover(m, tok, p, head, row.question)
		if err != nil {
			t.Fatalf("recover training case %s: %v", row.id, err)
		}
		maxReconstructionError = math.Max(maxReconstructionError, maxError)
		examples = append(examples, infoHeadExample{hidden: hidden, label: row.label, weight: row.weight})
		if (i+1)%256 == 0 {
			t.Logf("cached frozen hidden vectors %d/%d", i+1, len(cases))
		}
	}
	problem, err := infoHeadNewObjective(examples, anchor)
	if err != nil {
		t.Fatal(err)
	}
	before, err := problem.evaluate(anchor, false)
	if err != nil {
		t.Fatal(err)
	}
	run, err := infoHeadOptimize(problem)
	if err != nil {
		t.Fatal(err)
	}
	after, err := problem.evaluate(run.weights, false)
	if err != nil {
		t.Fatal(err)
	}
	for _, step := range infoHeadSampleProgress(run.steps) {
		t.Logf("accepted=%d objective=%.9f step=%.8g grad_norm=%.8g", step.AcceptedUpdates, step.Objective, step.StepSize, step.GradientNorm)
	}
	audit, err := infoHeadApply(m, ids, run.weights, frozen)
	if err != nil {
		t.Fatal(err)
	}
	if audit.TargetParameters != 192 || audit.UnchangedOtherParameters != 493376 ||
		!audit.AllOtherBitwiseIdentical || m.Config != config ||
		TrainingDigest([]byte(string(tok.Chars))) != vocabDigest || tok.ByteFallback {
		t.Fatalf("model shape, frozen weights, config or ordered vocabulary changed: %+v", audit)
	}
	modelBytes, err := infoHeadCheckpoint(m, tok)
	if err != nil {
		t.Fatal(err)
	}
	report := struct {
		Version                int                 `json:"version"`
		Description            string              `json:"description"`
		Limits                 []string            `json:"limits"`
		Inputs                 []slotProbeFile     `json:"inputs"`
		Output                 slotProbeFile       `json:"output_checkpoint"`
		Config                 model.Config        `json:"config"`
		CheckpointVersion      int                 `json:"checkpoint_version"`
		TokenizerByteFallback  bool                `json:"tokenizer_byte_fallback"`
		VocabDigest            string              `json:"ordered_vocabulary_sha256"`
		Toolchain              string              `json:"toolchain"`
		ClassTokens            [3]string           `json:"class_token_order"`
		ClassLabels            [3]string           `json:"class_answer_order"`
		ClassIDs               [3]int              `json:"class_token_ids"`
		CachedRows             int                 `json:"cached_training_rows"`
		CategoryCounts         map[string]int      `json:"category_counts"`
		CategoryMass           float64             `json:"weight_mass_per_category"`
		MaxReconstructionError float64             `json:"max_absolute_full_logit_reconstruction_error"`
		ReconstructionLimit    float64             `json:"full_logit_reconstruction_error_limit"`
		Prefill                string              `json:"common_response_marker"`
		AnchorL2               float64             `json:"anchor_l2_coefficient"`
		InitialStep            float64             `json:"initial_step_size_each_update"`
		Armijo                 float64             `json:"armijo_coefficient"`
		MaxHalvings            int                 `json:"max_step_halvings"`
		GradientStop           float64             `json:"gradient_norm_stop_threshold"`
		UpdateLimit            int                 `json:"accepted_update_limit"`
		AcceptedUpdates        int                 `json:"accepted_updates"`
		StopReason             string              `json:"stop_reason"`
		Progress               []infoHeadProgress  `json:"progress"`
		Before                 infoHeadMetrics     `json:"conditional_train_before"`
		After                  infoHeadMetrics     `json:"conditional_train_after"`
		FinalMeanDrift         float64             `json:"final_max_absolute_three_column_mean_drift"`
		PeakMeanDrift          float64             `json:"peak_max_absolute_three_column_mean_drift"`
		FreezeAudit            infoHeadFreezeAudit `json:"freeze_audit"`
	}{
		Version:     1,
		Description: "Full-batch gradient descent on weighted three-class cross-entropy and L2 distance from the starting three columns, with Armijo backtracking. Each row is weighted 1/(8*category_rows). No optimizer state is loaded or produced.",
		Limits: []string{
			"Conditional training scores use only the first answer token after the common teacher-forced marker. They do not measure free generation.",
			"The saved normal checkpoint uses ordinary full-vocabulary generation with no constrained decoding, rules, external classifier or answer post-processing.",
			"No dev or held-out data is read, and stopping depends only on the training objective, gradient norm, and fixed budget.",
			"After exhausting backtracking, the numerical stop requires both step times squared gradient norm and the absolute loss change to be within 64 ulps of max(1, current objective).",
			"Full-logit reconstruction is checked for every frozen training case. Its residual is not a bound on individual hidden-coordinate errors.",
			"The recorded column means are natural floating-point drift. The optimization makes no projection or bias adjustment.",
		},
		Inputs: inputFiles, Output: slotProbeFile{infoHeadOutput + "/model.json", TrainingDigest(modelBytes)},
		Config: config, CheckpointVersion: 1, TokenizerByteFallback: tok.ByteFallback,
		VocabDigest: vocabDigest, Toolchain: runtime.Version() + " " + runtime.GOOS + "/" + runtime.GOARCH,
		ClassTokens: slotProbeNativeNames, ClassLabels: slotProbeNativeGold, ClassIDs: ids,
		CachedRows: len(examples), CategoryCounts: infoHeadCategoryCounts, CategoryMass: 1.0 / 8,
		MaxReconstructionError: maxReconstructionError, ReconstructionLimit: slotProbeMaxError, Prefill: slotProbeMarker,
		AnchorL2: infoHeadPenalty, InitialStep: infoHeadStartStep, Armijo: infoHeadArmijo, MaxHalvings: infoHeadMaxHalvings,
		GradientStop: infoHeadGradStop, UpdateLimit: infoHeadMaxUpdates, AcceptedUpdates: len(run.steps) - 1, StopReason: run.reason,
		Progress: infoHeadSampleProgress(run.steps), Before: before.metrics, After: after.metrics,
		FinalMeanDrift: infoHeadMeanDrift(anchor, run.weights), PeakMeanDrift: run.peakDrift, FreezeAudit: audit,
	}
	payload, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	if err = infoHeadPublish(infoHeadOutput, modelBytes, append(payload, '\n')); err != nil {
		t.Fatal(err)
	}
	t.Logf("saved ordinary checkpoint and training report in %s", infoHeadOutput)
}

func TestInformationHeadOnlySyntheticGradient(t *testing.T) {
	start := [][3]float64{{0.1, -0.12, 0.03}, {-0.3, 0.23, 0.7}}
	weights := [][3]float64{{0.22, -0.25, 0.05}, {-0.2, 0.41, 0.55}}
	problem, err := infoHeadNewObjective([]infoHeadExample{
		{hidden: []float64{0.9, 0.5}, label: 0, weight: 0.2},
		{hidden: []float64{-1.1, 0.2}, label: 1, weight: 0.3},
		{hidden: []float64{0.5, 1.1}, label: 2, weight: 0.5},
	}, start)
	if err != nil {
		t.Fatal(err)
	}
	base, err := problem.evaluate(weights, true)
	if err != nil {
		t.Fatal(err)
	}
	const eps = 1e-5
	for i, row := range weights {
		for j, w := range row {
			weights[i][j] = w + eps
			high, err := problem.evaluate(weights, false)
			if err != nil {
				t.Fatal(err)
			}
			weights[i][j] = w - eps
			low, err := problem.evaluate(weights, false)
			if err != nil {
				t.Fatal(err)
			}
			weights[i][j] = w
			if got := (high.loss - low.loss) / (2 * eps); math.Abs(got-base.gradient[i][j]) > 1e-9 {
				t.Fatalf("gradient [%d,%d] analytic=%g finite diff=%g", i, j, base.gradient[i][j], got)
			}
		}
	}
	atStart, err := problem.evaluate(start, true)
	if err != nil {
		t.Fatal(err)
	}
	for i, row := range atStart.gradient {
		if sum := row[0] + row[1] + row[2]; math.Abs(sum) > 1e-14 {
			t.Fatalf("CE gradient at anchor violated zero column sum at %d: %g", i, sum)
		}
	}
}

func TestInformationHeadOnlySyntheticConvergence(t *testing.T) {
	problem, err := infoHeadNewObjective([]infoHeadExample{
		{hidden: []float64{3, 0, 0}, label: 0, weight: 1.0 / 3},
		{hidden: []float64{0, 3, 0}, label: 1, weight: 1.0 / 3},
		{hidden: []float64{0, 0, 3}, label: 2, weight: 1.0 / 3},
	}, [][3]float64{{0.3, 0.3, 0.3}, {-0.2, -0.2, -0.2}, {0.7, 0.7, 0.7}})
	if err != nil {
		t.Fatal(err)
	}
	run, err := infoHeadOptimize(problem)
	if err != nil {
		t.Fatal(err)
	}
	if len(run.steps) < 2 {
		t.Fatalf("optimizer did not accept any update: %+v", run)
	}
	if run.steps[len(run.steps)-1].loss >= 0.15 {
		t.Fatalf("did not learn separable labels: %+v", run.steps[len(run.steps)-1])
	}
	for i := 1; i < len(run.steps); i++ {
		if run.steps[i].loss >= run.steps[i-1].loss || run.steps[i].stepSize <= 0 {
			t.Fatalf("non-decreasing or invalid update at %d", i)
		}
	}
	end, err := problem.evaluate(run.weights, false)
	if err != nil || end.metrics.Correct != 3 || infoHeadMeanDrift(problem.anchor, run.weights) > 1e-13 {
		t.Fatalf("incorrect conditional predictions or column mean drift: %+v, %v", end.metrics, err)
	}
}

func TestInformationHeadOnlySyntheticBacktrackingAndStationaryStop(t *testing.T) {
	anchor := [][3]float64{{0, 0, 0}}
	problem, err := infoHeadNewObjective([]infoHeadExample{{hidden: []float64{1e4}, label: 0, weight: 1}}, anchor)
	if err != nil {
		t.Fatal(err)
	}
	run, err := infoHeadOptimize(problem)
	if err != nil {
		t.Fatal(err)
	}
	if len(run.steps) < 2 || run.steps[1].stepSize >= infoHeadStartStep || run.steps[1].loss >= run.steps[0].loss {
		t.Fatal("expected an update only after Armijo step halving")
	}
	problem, err = infoHeadNewObjective([]infoHeadExample{{hidden: []float64{0}, label: 0, weight: 1}}, anchor)
	if err != nil {
		t.Fatal(err)
	}
	run, err = infoHeadOptimize(problem)
	if err != nil || len(run.steps) != 1 || run.reason != "gradient_norm" {
		t.Fatalf("stationary objective must stop without an update: %+v, %v", run, err)
	}
}

func TestInformationHeadOnlySyntheticFreezeAndExclusiveCheckpoint(t *testing.T) {
	tok := tokenizer.NewTokenizer("甲乙丙丁戊己")
	cfg := model.Config{VocabSize: tok.Size(), Context: 4, Dim: 64, Heads: 4, Layers: 1, Fused: true}
	m, err := model.NewGPT(cfg, 42)
	if err != nil {
		t.Fatal(err)
	}
	m.Parameters[0].Data = math.Copysign(0, -1)
	start := infoHeadParameterBits(m)
	ids := [3]int{2, 4, 6}
	copyHead, initial, err := infoHeadCopyProjection(m, ids)
	if err != nil {
		t.Fatal(err)
	}
	for i := range initial {
		for j := range initial[i] {
			initial[i][j] += float64(j+1) * 0.1
		}
	}
	report, err := infoHeadApply(m, ids, initial, start)
	if err != nil || report.TargetParameters != 192 || report.ChangedTargetParameters != 192 ||
		report.UnchangedOtherParameters != len(m.Parameters)-192 || !report.AllOtherBitwiseIdentical {
		t.Fatalf("incorrect isolation audit: %+v, %v", report, err)
	}
	if copyHead[0][ids[0]] == m.Head[0][ids[0]].Data || math.Float64bits(m.Parameters[0].Data) != start[0] {
		t.Fatal("deep projection copy or negative zero changed")
	}
	checkpoint, err := infoHeadCheckpoint(m, tok)
	if err != nil {
		t.Fatal(err)
	}
	dir := filepath.Join(t.TempDir(), "experiment")
	training := []byte("{\"training\":true}\n")
	if err := infoHeadPublish(dir, checkpoint, training); err != nil {
		t.Fatal(err)
	}
	modelPath := filepath.Join(dir, "model.json")
	got, gotTok, err := LoadCheckpoint(modelPath)
	if err != nil || got.Config != cfg || !tokenizer.SameTokenizer(tok, gotTok) {
		t.Fatalf("ordinary checkpoint roundtrip failed: %v", err)
	}
	wantBits, gotBits := infoHeadParameterBits(m), infoHeadParameterBits(got)
	for i := range wantBits {
		if gotBits[i] != wantBits[i] {
			t.Fatalf("roundtrip changed bits for parameter %d", i)
		}
	}
	if err := infoHeadPublish(dir, []byte("overwrite"), []byte("overwrite")); err == nil {
		t.Fatal("accepted an existing output directory")
	}
	saved, err := os.ReadFile(modelPath)
	if err != nil || !bytes.Equal(saved, checkpoint) {
		t.Fatalf("existing checkpoint changed: %v", err)
	}
	savedReport, err := os.ReadFile(filepath.Join(dir, "json"))
	if err != nil || !bytes.Equal(savedReport, training) {
		t.Fatalf("existing report changed: %v", err)
	}
}

func TestInformationHeadOnlySyntheticRejectsInvalidInputs(t *testing.T) {
	valid := [][3]float64{{0, 0, 0}}
	for _, bad := range []infoHeadExample{
		{hidden: []float64{1}, label: 3, weight: 1},
		{hidden: []float64{1}, label: -1, weight: 1},
		{hidden: []float64{1}, label: 1, weight: 0},
		{hidden: []float64{1}, label: 1, weight: -0.5},
		{hidden: []float64{1}, label: 1, weight: math.Inf(1)},
		{hidden: []float64{1}, label: 1, weight: 0.5},
		{hidden: []float64{math.NaN()}, label: 1, weight: 1},
		{hidden: []float64{1, 2}, label: 1, weight: 1},
	} {
		if _, err := infoHeadNewObjective([]infoHeadExample{bad}, valid); err == nil {
			t.Fatalf("accepted invalid row: %+v", bad)
		}
	}
	rows := []infoHeadExample{{hidden: []float64{1}, label: 0, weight: 1}}
	if _, err := infoHeadNewObjective(rows, [][3]float64{{math.NaN(), 0, 0}}); err == nil {
		t.Fatal("accepted non-finite anchor")
	}
	problem, err := infoHeadNewObjective(rows, valid)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := problem.evaluate([][3]float64{{0, math.NaN(), 0}}, true); err == nil {
		t.Fatal("accepted non-finite working weight")
	}
}
