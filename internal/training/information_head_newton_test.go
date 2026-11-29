package training

import (
	"encoding/json"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"runtime"
	"slices"
	"testing"
	"tinygpt/internal/autograd"
	"tinygpt/internal/data"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

const (
	headNewtonGap           = 1e-10
	headNewtonMaxUpdates    = 100
	headNewtonResidualLimit = 1e-7
	headNewtonOutput        = "out/reasoning-expansion/information-head-newton-v1"
)

type headNewtonObjective struct {
	base   *infoHeadObjective
	lambda float64
}

func headNewtonNewObjective(rows []infoHeadExample, anchor [][3]float64, lambda float64) (*headNewtonObjective, error) {
	if !autograd.Finite(lambda) || lambda <= 0 {
		return nil, fmt.Errorf("lambda must be finite and positive")
	}
	base, err := infoHeadNewObjective(rows, anchor)
	if err != nil {
		return nil, err
	}
	return &headNewtonObjective{base: base, lambda: lambda}, nil
}

func (obj *headNewtonObjective) evaluate(w [][3]float64, gradient bool) (infoHeadEvaluation, error) {
	eval, err := obj.base.evaluate(w, gradient)
	if err != nil || obj.lambda == infoHeadPenalty {
		return eval, err
	}
	// Reuse the pinned weighted-CE calculations. Assemble the new objective
	// from its two terms, without subtracting the old penalty from the loss.
	var penalty float64
	for i, row := range w {
		for c, v := range row {
			delta := v - obj.base.anchor[i][c]
			penalty += obj.lambda / 2 * delta * delta
			if gradient {
				eval.gradient[i][c] += (obj.lambda - infoHeadPenalty) * delta
				if !autograd.Finite(eval.gradient[i][c]) {
					return eval, fmt.Errorf("non-finite corrected gradient")
				}
			}
		}
	}
	eval.metrics.AnchorPenalty = penalty
	eval.loss = eval.metrics.WeightedMeanCE + penalty
	eval.metrics.Objective = eval.loss
	if !autograd.Finite(eval.loss) {
		return eval, fmt.Errorf("non-finite Newton objective")
	}
	return eval, nil
}

func headNewtonProbabilities(hidden []float64, weights [][3]float64) ([3]float64, error) {
	var p [3]float64
	for i, v := range hidden {
		for c, w := range weights[i] {
			p[c] += v * w
		}
	}
	if !autograd.Finite(p[0]) || !autograd.Finite(p[1]) || !autograd.Finite(p[2]) {
		return p, fmt.Errorf("non-finite conditional logit for Hessian")
	}
	offset := max(p[0], p[1], p[2])
	var sum float64
	for c, v := range p {
		p[c] = math.Exp(v - offset)
		sum += p[c]
	}
	for c := range p {
		p[c] /= sum
	}
	return p, nil
}

func (obj *headNewtonObjective) hessian(w [][3]float64) ([][]float64, error) {
	if len(w) != len(obj.base.anchor) {
		return nil, fmt.Errorf("Hessian and projection dimensions differ")
	}
	h := slotProbeSquare(3 * len(w))
	for _, row := range obj.base.rows {
		p, err := headNewtonProbabilities(row.hidden, w)
		if err != nil {
			return nil, err
		}
		var covariance [3][3]float64
		for c := range p {
			for d := c + 1; d < len(p); d++ {
				v := p[c] * p[d]
				covariance[c][d], covariance[d][c] = -v, -v
				covariance[c][c] += v
				covariance[d][d] += v
			}
		}
		for i, hi := range row.hidden {
			for j := 0; j <= i; j++ {
				factor := row.weight * hi * row.hidden[j]
				for c := range p {
					end := 3
					if i == j {
						end = c + 1
					}
					for d := 0; d < end; d++ {
						h[3*i+c][3*j+d] += factor * covariance[c][d]
					}
				}
			}
		}
	}
	for i := range h {
		h[i][i] += obj.lambda
		for j := 0; j < i; j++ {
			h[j][i] = h[i][j]
		}
	}
	return h, nil
}

type headNewtonSearch struct {
	DirectionDotGradient float64 `json:"direction_dot_start_gradient"`
	ResidualNorm         float64 `json:"linear_solve_residual_norm"`
	RelativeResidual     float64 `json:"linear_solve_relative_residual"`
	StepSize             float64 `json:"step_size"`
	Halvings             int     `json:"halvings"`
	TrialObjective       float64 `json:"trial_objective"`
}

type headNewtonStep struct {
	Update       int     `json:"accepted_updates"`
	Objective    float64 `json:"objective"`
	GradientNorm float64 `json:"gradient_norm_at_recorded_weights"`
	GapBound     float64 `json:"estimated_strong_convex_objective_gap_bound"`
	MeanDrift    float64 `json:"max_absolute_three_column_mean_drift"`
	headNewtonSearch
}

type headNewtonRun struct {
	weights        [][3]float64
	trace          []headNewtonStep
	reason         string
	terminalSearch *headNewtonSearch
}

func headNewtonDirection(h [][]float64, gradient [][3]float64, gradientNorm float64) ([]float64, headNewtonSearch, error) {
	diagnostics := headNewtonSearch{}
	rhs := make([]float64, 3*len(gradient))
	for i, row := range gradient {
		for c, v := range row {
			rhs[3*i+c] = -v
		}
	}
	factor, err := slotProbeCholesky(h)
	if err != nil {
		return nil, diagnostics, err
	}
	d, err := slotProbeSolve(factor, rhs)
	if err != nil {
		return nil, diagnostics, err
	}
	for i, row := range h {
		r := -rhs[i]
		for j, v := range row {
			r += v * d[j]
		}
		diagnostics.ResidualNorm = math.Hypot(diagnostics.ResidualNorm, r)
		diagnostics.DirectionDotGradient -= rhs[i] * d[i]
	}
	diagnostics.RelativeResidual = diagnostics.ResidualNorm / gradientNorm
	if !autograd.Finite(diagnostics.RelativeResidual) || diagnostics.RelativeResidual > headNewtonResidualLimit {
		return nil, diagnostics, fmt.Errorf("Newton linear solve relative residual %g exceeds %g", diagnostics.RelativeResidual, headNewtonResidualLimit)
	}
	if !autograd.Finite(diagnostics.DirectionDotGradient) || diagnostics.DirectionDotGradient >= 0 {
		return nil, diagnostics, fmt.Errorf("Newton direction is not descending: g·d=%g", diagnostics.DirectionDotGradient)
	}
	return d, diagnostics, nil
}

func headNewtonOptimize(obj *headNewtonObjective) (headNewtonRun, error) {
	run := headNewtonRun{weights: slices.Clone(obj.base.anchor)}
	trial := make([][3]float64, len(run.weights))
	var search headNewtonSearch
	for update := 0; update <= headNewtonMaxUpdates; update++ {
		current, err := obj.evaluate(run.weights, true)
		if err != nil {
			return run, err
		}
		norm := infoHeadNorm(current.gradient)
		bound := norm * norm / (2 * obj.lambda)
		if !autograd.Finite(bound) {
			return run, fmt.Errorf("non-finite strong-convex objective-gap estimate")
		}
		run.trace = append(run.trace, headNewtonStep{
			Update: update, Objective: current.loss, GradientNorm: norm, GapBound: bound,
			MeanDrift: infoHeadMeanDrift(obj.base.anchor, run.weights), headNewtonSearch: search,
		})
		if bound <= headNewtonGap {
			run.reason = "strong_convex_gap_bound"
			return run, nil
		}
		if update == headNewtonMaxUpdates {
			run.reason = "accepted_update_limit"
			return run, nil
		}
		h, err := obj.hessian(run.weights)
		if err != nil {
			return run, err
		}
		var d []float64
		d, search, err = headNewtonDirection(h, current.gradient, norm)
		if err != nil {
			return run, fmt.Errorf("Newton update %d: %w", update+1, err)
		}
		var lastLoss float64
		accepted := false
		for halving := 0; halving <= infoHeadMaxHalvings; halving++ {
			alpha := math.Ldexp(1, -halving)
			search.StepSize, search.Halvings = alpha, halving
			for i, row := range run.weights {
				for c, v := range row {
					trial[i][c] = v + alpha*d[3*i+c]
				}
			}
			result, err := obj.evaluate(trial, false)
			if err != nil {
				return run, fmt.Errorf("Newton update %d, halving %d: %w", update+1, halving, err)
			}
			lastLoss = result.loss
			search.TrialObjective = lastLoss
			if lastLoss < current.loss && lastLoss <= current.loss+infoHeadArmijo*alpha*search.DirectionDotGradient {
				accepted = true
				break
			}
		}
		if !accepted {
			scale := math.Max(1, math.Abs(current.loss))
			tolerance := 64 * (math.Nextafter(scale, math.Inf(1)) - scale)
			if autograd.Finite(tolerance) && math.Abs(search.StepSize*search.DirectionDotGradient) <= tolerance && math.Abs(lastLoss-current.loss) <= tolerance {
				run.reason = "numerically_no_decrease"
				run.terminalSearch = &search
				return run, nil
			}
			return run, fmt.Errorf("Newton Armijo search exhausted at update %d, current=%g, last trial=%g, g·d=%g",
				update+1, current.loss, lastLoss, search.DirectionDotGradient)
		}
		run.weights, trial = trial, run.weights
	}
	return run, fmt.Errorf("invalid Newton iteration state")
}

func headNewtonMarshalArm(m *model.GPT, tok *tokenizer.Tokenizer, ids [3]int, anchor, weights [][3]float64, bits []uint64) ([]byte, infoHeadFreezeAudit, error) {
	audit, err := infoHeadApply(m, ids, weights, bits)
	if err != nil {
		return nil, audit, err
	}
	data, err := infoHeadCheckpoint(m, tok)
	for i, row := range anchor {
		for c, id := range ids {
			m.Head[i][id].Data = row[c]
		}
	}
	if !slices.Equal(bits, infoHeadParameterBits(m)) {
		return nil, audit, fmt.Errorf("model failed bitwise restoration to the original anchor")
	}
	return data, audit, err
}

type headNewtonPayload struct {
	name          string
	model, report []byte
}

func headNewtonPublish(dir string, arms []headNewtonPayload) error {
	if len(arms) != 2 || arms[0].name != "ridge001" || arms[1].name != "ridge0001" ||
		len(arms[0].model) == 0 || len(arms[1].model) == 0 || len(arms[0].report) == 0 || len(arms[1].report) == 0 {
		return fmt.Errorf("both complete arm payloads required")
	}
	if err := os.Mkdir(dir, 0755); err != nil {
		return err
	}
	for _, arm := range arms {
		if err := infoHeadPublish(filepath.Join(dir, arm.name), arm.model, arm.report); err != nil {
			return fmt.Errorf("%s failed to publish; both arm models and reports must exist before evaluation: %w", arm.name, err)
		}
	}
	return nil
}

type headNewtonArmReport struct {
	Version                int                 `json:"version"`
	Arm                    string              `json:"arm"`
	Inputs                 []slotProbeFile     `json:"inputs"`
	Output                 slotProbeFile       `json:"output_checkpoint"`
	Config                 model.Config        `json:"config"`
	CheckpointVersion      int                 `json:"checkpoint_version"`
	OrderedVocabularySHA   string              `json:"ordered_vocabulary_sha256"`
	TokenizerByteFallback  bool                `json:"tokenizer_byte_fallback"`
	ClassIDs               [3]int              `json:"class_token_ids"`
	ClassTokenOrder        [3]string           `json:"class_token_order"`
	ClassAnswerOrder       [3]string           `json:"class_answer_order"`
	Marker                 string              `json:"common_response_marker"`
	CachedRows             int                 `json:"cached_training_rows"`
	CategoryCounts         map[string]int      `json:"category_counts"`
	WeightMassPerCategory  float64             `json:"weight_mass_per_category"`
	MaxReconstructionError float64             `json:"max_absolute_full_logit_reconstruction_error"`
	ReconstructionLimit    float64             `json:"full_logit_reconstruction_error_limit"`
	Lambda                 float64             `json:"anchor_l2_coefficient"`
	MaxUpdates             int                 `json:"accepted_update_limit"`
	GapThreshold           float64             `json:"estimated_strong_convex_objective_gap_stop_threshold"`
	InitialStep            float64             `json:"initial_step_size_each_update"`
	Armijo                 float64             `json:"armijo_coefficient"`
	MaxHalvings            int                 `json:"max_step_halvings"`
	RelativeResidualLimit  float64             `json:"linear_solve_relative_residual_limit"`
	AcceptedUpdates        int                 `json:"accepted_updates"`
	StopReason             string              `json:"stop_reason"`
	TerminalSearch         *headNewtonSearch   `json:"terminal_unaccepted_line_search,omitempty"`
	Trace                  []headNewtonStep    `json:"progress"`
	Before                 infoHeadMetrics     `json:"conditional_train_before"`
	After                  infoHeadMetrics     `json:"conditional_train_after"`
	FreezeAudit            infoHeadFreezeAudit `json:"freeze_audit"`
	Toolchain              string              `json:"toolchain"`
	Limitations            []string            `json:"limits"`
}

func TestInformationHeadNewtonControl(t *testing.T) {
	if os.Getenv("TINYGPT_INFORMATION_HEAD_NEWTON") != "1" {
		t.Skip("set TINYGPT_INFORMATION_HEAD_NEWTON=1 to run the frozen information output-layer Newton controls")
	}
	if _, err := os.Lstat(headNewtonOutput); !os.IsNotExist(err) {
		t.Fatalf("expected new output directory %s, stat result %v", headNewtonOutput, err)
	}
	start := slotProbeFile{
		"out/reasoning-expansion/information-or-focus-v1/information/information-direct-s42/step001500.json",
		"07c397f54ff7d666ea80f62693119c0a5dd86f925feef38b0e2f50bd3fc35d6c",
	}
	manifest := slotProbeFile{infoHeadSourceRoot + "manifest.json", "d09648022ad83f28f11331bb7e86fb6668bfbc555bd14e39e868a9229b19f61b"}
	train := slotProbeFile{infoHeadSourceRoot + "information/train.direct.jsonl", "056afc1a6895e46481b69801cbbc999fc6463c091878b7267f15fd2a34ff3ecc"}
	persona := slotProbeFile{infoHeadSourceRoot + "persona.json", "8dae5731fdfb71e57ea32a5ef701246f368c3659c3a8d72059a247d678f20888"}
	pinnedHelpers := []slotProbeFile{
		{"information_head_only_test.go", "08492751b4508717ffe4a888d513bf5b30eff11beaeb2bfb32ff621997b10016"},
		{"slot_probe_test.go", "2ea617da07b2783d52941b6dbd701f2e7b05e2357b6105f3a0ba45e22aa84ec2"},
	}
	inputs := []slotProbeFile{start, manifest, train, persona}
	for _, source := range append([]slotProbeFile{manifest}, pinnedHelpers...) {
		if _, err := slotProbePinnedBytes(source); err != nil {
			t.Fatal(err)
		}
	}
	inputs = append(inputs, pinnedHelpers...)
	for _, path := range []string{
		"information_head_newton_test.go", "gpt.go", "inference.go", "autograd.go",
		"dialog.go", "tokenizer.go", "checkpoint.go", "strict_json.go", "go.mod",
	} {
		raw, err := os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		inputs = append(inputs, slotProbeFile{path, TrainingDigest(raw)})
	}
	contract := headNewtonOutput + ".contract.json"
	if raw, err := os.ReadFile(contract); err == nil {
		inputs = append(inputs, slotProbeFile{contract, TrainingDigest(raw)})
	} else if !os.IsNotExist(err) {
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
	loaded, err := slotProbeLoadModel(start)
	if err != nil {
		t.Fatal(err)
	}
	m, tok := loaded.model, loaded.tok
	if len(m.Parameters) != 493568 {
		t.Fatalf("unexpected total parameter count: %d", len(m.Parameters))
	}
	config, vocabDigest := m.Config, TrainingDigest([]byte(string(tok.Chars)))
	frozen := infoHeadParameterBits(m)
	var ids [3]int
	for i, token := range slotProbeNativeNames {
		encoded, err := tok.Encode(token)
		if err != nil || len(encoded) != 1 {
			t.Fatalf("expected exactly one native token for %q: %v", token, err)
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
		if audit.TargetParameters != 192 || audit.UnchangedOtherParameters != 493376 ||
			!audit.AllOtherBitwiseIdentical || m.Config != config || tok.ByteFallback ||
			TrainingDigest([]byte(string(tok.Chars))) != vocabDigest {
			t.Fatalf("%s violated the frozen parameter, config or ordered vocabulary contract: %+v", arm.name, audit)
		}
		last := run.trace[len(run.trace)-1]
		t.Logf("%s accepted=%d objective=%.12g grad=%.8g gap_bound=%.8g stop=%s",
			arm.name, last.Update, last.Objective, last.GradientNorm, last.GapBound, run.reason)
		report := headNewtonArmReport{
			Version: 1, Arm: arm.name, Inputs: inputs,
			Output: slotProbeFile{headNewtonOutput + "/" + arm.name + "/model.json", TrainingDigest(cp)},
			Config: config, CheckpointVersion: 1, OrderedVocabularySHA: vocabDigest, TokenizerByteFallback: tok.ByteFallback,
			ClassIDs: ids, ClassTokenOrder: slotProbeNativeNames, ClassAnswerOrder: slotProbeNativeGold, Marker: slotProbeMarker,
			CachedRows: len(examples), CategoryCounts: infoHeadCategoryCounts, WeightMassPerCategory: 1.0 / 8,
			MaxReconstructionError: maxReconstructionError, ReconstructionLimit: slotProbeMaxError,
			Lambda: arm.lambda, MaxUpdates: headNewtonMaxUpdates, GapThreshold: headNewtonGap,
			InitialStep: 1, Armijo: infoHeadArmijo, MaxHalvings: infoHeadMaxHalvings, RelativeResidualLimit: headNewtonResidualLimit,
			AcceptedUpdates: last.Update, StopReason: run.reason, TerminalSearch: run.terminalSearch, Trace: run.trace,
			Before: before.metrics, After: after.metrics, FreezeAudit: audit,
			Toolchain: runtime.Version() + " " + runtime.GOOS + "/" + runtime.GOARCH,
			Limitations: []string{
				"Both arms share one frozen training feature cache and independently start from the original 07c397f5 model projection. No developer or held-out examples or optim.Adam state are loaded.",
				"Loss is weighted three-way cross-entropy plus lambda/2 times squared distance from the original three output columns. The Hessian has only that ridge and no extra bias adjustment or jitter.",
				"The strong-convex objective-gap bound is estimated from a finite-precision gradient and a reconstructed hidden cache. Reconstruction residual for all logits is not a bound on each hidden coordinate.",
				"The numerical no-decrease stop is distinct from the objective-gap stop. It requires both the final trial loss change and step times direction-dot-gradient within 64 ulps of max(1, objective).",
				"Conditional first-token accuracy at the common marker is separate from complete free generation. The normal saved checkpoint has no runtime logit filtering or output correction.",
				"Both arms require independent full-vocabulary train and dev evaluation from their normal checkpoints. A partial pair of model and training files is not an experiment result.",
			},
		}
		raw, err := json.MarshalIndent(report, "", "  ")
		if err != nil {
			t.Fatal(err)
		}
		payloads = append(payloads, headNewtonPayload{arm.name, cp, append(raw, '\n')})
	}
	if err := headNewtonPublish(headNewtonOutput, payloads); err != nil {
		t.Fatal(err)
	}
	t.Logf("saved both normal checkpoints and both training reports in %s", headNewtonOutput)
}

func TestInformationHeadNewtonSyntheticHessian(t *testing.T) {
	rows := []infoHeadExample{
		{[]float64{1.3, 0.1}, 0, 0.2},
		{[]float64{-1.2, 0.4}, 1, 0.3},
		{[]float64{0.7, 1.3}, 2, 0.5},
	}
	anchor := [][3]float64{{0.2, -0.12, 0.1}, {0.03, 0.25, -0.3}}
	weights := [][3]float64{{0.24, 0.05, 0.32}, {0.25, 0.33, 0.14}}
	direction := [][3]float64{{0.1, 0.4, -0.125}, {0.52, -0.23, 0.32}}
	for _, lambda := range []float64{0.01, 0.0001} {
		objective, err := headNewtonNewObjective(rows, anchor, lambda)
		if err != nil {
			t.Fatal(err)
		}
		h, err := objective.hessian(weights)
		if err != nil {
			t.Fatal(err)
		}
		const eps = 1e-5
		upper, lower := slices.Clone(weights), slices.Clone(weights)
		for i, row := range direction {
			for c, v := range row {
				upper[i][c] += eps * v
				lower[i][c] -= eps * v
			}
		}
		hi, err := objective.evaluate(upper, true)
		if err != nil {
			t.Fatal(err)
		}
		lo, err := objective.evaluate(lower, true)
		if err != nil {
			t.Fatal(err)
		}
		commonShift := [2]float64{0.4, -0.2}
		for i, row := range h {
			var hv, shift float64
			for j, v := range row {
				if !autograd.Finite(v) || v != h[j][i] {
					t.Fatalf("non-finite or asymmetric Hessian entry %d/%d", i, j)
				}
				hv += v * direction[j/3][j%3]
				shift += v * commonShift[j/3]
			}
			if want := (hi.gradient[i/3][i%3] - lo.gradient[i/3][i%3]) / (2 * eps); math.Abs(hv-want) > 1e-9 {
				t.Fatalf("Hessian-vector component %d: %g != %g", i, hv, want)
			}
			if math.Abs(shift-lambda*commonShift[i/3]) > 1e-13 {
				t.Fatalf("Hessian did not give ridge-only curvature in common-shift direction: component %d, %g", i, shift)
			}
		}
	}
}

func TestInformationHeadNewtonSyntheticOptimumAndBounds(t *testing.T) {
	rows := []infoHeadExample{{[]float64{1}, 0, 0.5}, {[]float64{1}, 1, 0.25}, {[]float64{1}, 2, 0.25}}
	anchor := [][3]float64{{0, 0, 0}}
	for _, lambda := range []float64{0.01, 0.0001} {
		objective, err := headNewtonNewObjective(rows, anchor, lambda)
		if err != nil {
			t.Fatal(err)
		}
		run, err := headNewtonOptimize(objective)
		if err != nil {
			t.Fatal(err)
		}
		// Symmetry and the zero common shift give W=(x,-x/2,-x/2).
		// Find the unique optimum independently by its one-dimensional root.
		lo, hi := 0.0, 2.0
		for range 60 {
			x := (lo + hi) / 2
			p0 := 1 / (1 + 2*math.Exp(-1.5*x))
			if p0-0.5+lambda*x > 0 {
				hi = x
			} else {
				lo = x
			}
		}
		x := (lo + hi) / 2
		optimalLoss := math.Log(math.Exp(x)+2*math.Exp(-x/2)) - x/4 + 0.75*lambda*x*x
		last := run.trace[len(run.trace)-1]
		if run.reason != "strong_convex_gap_bound" || last.GapBound > headNewtonGap ||
			math.Abs(run.weights[0][0]-x) > 1e-6 || math.Abs(run.weights[0][1]+x/2) > 1e-6 ||
			math.Abs(run.weights[0][2]+x/2) > 1e-6 {
			t.Fatalf("did not reach known optimum: reason=%s weights=%v optimum=%g last=%+v", run.reason, run.weights, x, last)
		}
		for i, step := range run.trace {
			if step.Objective-optimalLoss > step.GapBound+1e-13 || step.MeanDrift > 1e-12 {
				t.Fatalf("invalid objective bound or common-shift drift at iteration %d: %+v", i, step)
			}
			if i > 0 && (step.Objective >= run.trace[i-1].Objective || step.DirectionDotGradient >= 0 || step.RelativeResidual > 1e-8) {
				t.Fatalf("bad accepted descent step %d: %+v", i, step)
			}
		}
	}
}

func TestInformationHeadNewtonSyntheticBacktrackingAndInvalidInputs(t *testing.T) {
	rows := []infoHeadExample{{[]float64{1}, 0, 0.1}, {[]float64{1}, 1, 0.8}, {[]float64{1}, 2, 0.1}}
	anchor := [][3]float64{{7, -3.5, -3.5}}
	if _, err := headNewtonNewObjective(rows, anchor, math.NaN()); err == nil {
		t.Fatal("accepted non-finite lambda")
	}
	if _, err := headNewtonNewObjective(rows, anchor, 0); err == nil {
		t.Fatal("accepted non-positive lambda")
	}
	objective, err := headNewtonNewObjective(rows, anchor, 0.0001)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = objective.hessian([][3]float64{{math.Inf(1), 0, 0}}); err == nil {
		t.Fatal("accepted a non-finite Hessian input")
	}
	run, err := headNewtonOptimize(objective)
	if err != nil {
		t.Fatal(err)
	}
	if len(run.trace) < 2 || run.trace[1].Halvings == 0 || run.trace[1].StepSize >= 1 || run.trace[1].Objective >= run.trace[0].Objective {
		t.Fatalf("expected an actual Armijo reduction, got %+v", run.trace)
	}
}

func TestInformationHeadNewtonSyntheticTwoArmFreezeAndFormat(t *testing.T) {
	tok := tokenizer.NewTokenizer("甲乙丙丁戊己")
	cfg := model.Config{VocabSize: tok.Size(), Context: 4, Dim: 64, Heads: 4, Layers: 1, Fused: true}
	m, err := model.NewGPT(cfg, 42)
	if err != nil {
		t.Fatal(err)
	}
	m.Parameters[0].Data = math.Copysign(0, -1)
	frozen := infoHeadParameterBits(m)
	ids := [3]int{2, 4, 6}
	_, anchor, err := infoHeadCopyProjection(m, ids)
	if err != nil {
		t.Fatal(err)
	}
	var payloads []headNewtonPayload
	for arm, name := range []string{"ridge001", "ridge0001"} {
		w := slices.Clone(anchor)
		for i := range w {
			for c := range w[i] {
				w[i][c] += float64(c+1+arm) * 0.01
			}
		}
		cp, audit, err := headNewtonMarshalArm(m, tok, ids, anchor, w, frozen)
		if err != nil || !audit.AllOtherBitwiseIdentical || audit.TargetParameters != 192 ||
			audit.ChangedTargetParameters != 192 || audit.UnchangedOtherParameters != len(frozen)-192 ||
			!slices.Equal(frozen, infoHeadParameterBits(m)) {
			t.Fatalf("%s altered frozen state, report=%+v err=%v", name, audit, err)
		}
		payloads = append(payloads, headNewtonPayload{name: name, model: cp, report: []byte("{\"ok\":true}\n")})
	}
	out := filepath.Join(t.TempDir(), "arms")
	if err := headNewtonPublish(out, payloads); err != nil {
		t.Fatal(err)
	}
	for _, payload := range payloads {
		arm := filepath.Join(out, payload.name)
		saved, restored, err := LoadCheckpoint(filepath.Join(arm, "model.json"))
		if err != nil || saved.Config != cfg || !tokenizer.SameTokenizer(restored, tok) || !math.Signbit(saved.Parameters[0].Data) {
			t.Fatalf("%s is not an ordinary bit-preserving checkpoint: %v", payload.name, err)
		}
		if _, err := os.Stat(filepath.Join(arm, "json")); err != nil {
			t.Fatal(err)
		}
	}
	if err := headNewtonPublish(out, payloads); err == nil {
		t.Fatal("overwrote existing models and reports")
	}
}
