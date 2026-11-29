package main

import (
	"bufio"
	"crypto/sha256"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"math/rand"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"
	"unicode/utf8"
)

func readJSONL[T any](path string) ([]T, error) {
	return readJSONLWithDigest[T](path, nil)
}

func readJSONLWithDigest[T any](path string, digest io.Writer) ([]T, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	var source io.Reader = f
	if digest != nil {
		source = io.TeeReader(f, digest)
	}
	s := bufio.NewScanner(source)
	s.Buffer(make([]byte, 4096), 1<<20)
	var result []T
	line := 0
	for s.Scan() {
		line++
		text := strings.TrimSpace(strings.TrimPrefix(s.Text(), "\ufeff"))
		if text == "" {
			continue
		}
		if !utf8.ValidString(text) {
			return nil, fmt.Errorf("%s:%d invalid UTF-8", path, line)
		}
		var value T
		if err = json.Unmarshal([]byte(text), &value); err != nil {
			return nil, fmt.Errorf("%s:%d: %w", path, line, err)
		}
		result = append(result, value)
	}
	if err = s.Err(); err != nil {
		return nil, err
	}
	if len(result) == 0 {
		return nil, fmt.Errorf("empty JSONL file %s", path)
	}
	return result, nil
}

type supervisedExample struct {
	ids            []int
	mask           []bool
	weights        []float64
	lossNormalizer float64
	decisionPos    int
	decisionID     int
}

func trainChatCommand(args []string) error {
	fs := flag.NewFlagSet("train-chat", flag.ContinueOnError)
	data := fs.String("data", "data/persona/train-v3.jsonl", "dialog JSONL")
	vocabFile := fs.String("vocab", "", "optional predefined UTF-8 character inventory; never inferred from evaluation")
	lossSamples := fs.Int("loss-samples", 0, "fixed training examples for loss monitoring; 0 means all")
	finalWeight := fs.Float64("final-answer-weight", 1, "training weight after assistant's ；答案： marker")
	balanceFinalLabelSpan := fs.Bool("balance-final-label-span", false, "training-only equal total loss mass for 是/否/无法确定 label characters; canonical proof targets only")
	decisionShare := fs.Float64("decision-loss-share", 0, "optional first-class decision fraction of loss; 0 keeps legacy token mean, otherwise (0,1)")
	traceProfile := fs.String("trace-loss-profile", "", "training-only balanced-v1 field budgets; empty keeps existing loss")
	counterfactualGroups := fs.Bool("sample-counterfactual-groups", false, "sample uniformly by category, then counterfactual group, then row; requires group metadata")
	counterfactualPairs := fs.Bool("sample-counterfactual-pairs", false, "sample same-question examples with different answers in pairs; requires category, question and answer metadata")
	counterfactualTriplets := fs.Bool("sample-counterfactual-triplets", false, "put one same-query 是/否/无法确定 triplet from each of two task categories in every batch; requires batch=8 and matching rows")
	sampleSameSceneTriplets := fs.Bool("sample-same-scene-triplets", false, "sample two fact scenes per batch, each with 是/否/无法确定; requires batch=8 and complete group/fact_scene metadata")
	difficultyCurriculum := fs.Bool("curriculum-by-difficulty", false, "experimental four-stage difficulty ordering; requires category and difficulty metadata; no state save/resume")
	counterfactualRankingWeight := fs.Float64("counterfactual-ranking-weight", 0, "training-only same-question fact-change ranking objective; requires paired sampling and disables Adam state save/resume")
	answerOnlyValues := fs.Bool("answer-only-values-loss", false, "training-only: mask direct output template loss while preserving baseline answer-token gradients and denominator")
	sampleRenameConsistencyPairs := fs.Bool("sample-rename-consistency-pairs", false, "training-only: sample isomorphic same-label examples with disjoint entity names in pairs")
	renameConsistencyWeight := fs.Float64("rename-consistency-weight", 0, "training-only symmetric full-vocabulary KL at the direct answer-value decision position; requires rename-consistency pair sampling")
	personaFile := fs.String("persona", "data/persona/rabbit.json", "persona JSON")
	out := fs.String("out", "out/rabbit-new-4k.json", "checkpoint")
	initFile := fs.String("init", "", "optional weights from an identical vocabulary/config; Adam restarts unless -resume-state is used")
	initTokenizer := fs.Bool("tokenizer-from-init", false, "use exact tokenizer embedded in -init (including byte fallback); incompatible with -vocab")
	grow := fs.Bool("grow-layer", false, "explicitly add one identity residual layer to -init; all other configuration/vocabulary must match")
	fastKernel := fs.Bool("fast-kernel", false, "training-only: flat-buffer forward/backward instead of the *Value graph; same math, no tape")
	saveState := fs.Bool("save-state", false, "save an Adam and sampler companion beside each checkpoint")
	resumeState := fs.String("resume-state", "", "exact continuation from an Adam companion; requires -init and -tokenizer-from-init")
	steps := fs.Int("steps", 6000, "additional updates")
	batchSize := fs.Int("batch", 1, "examples per Adam update")
	workers := fs.Int("workers", 1, "independent gradient workers, at most 8 and no more than batch")
	dim := fs.Int("dim", 48, "hidden dimension")
	layers := fs.Int("layers", 2, "Transformer layers")
	alibi := fs.Bool("alibi", false, "use relative ALiBi attention instead of absolute embeddings; must match init")
	lr := fs.Float64("lr", .003, "learning rate")
	seed := fs.Int64("seed", 42, "random seed")
	logEvery := fs.Int("log-every", 200, "log interval")
	saveEvery := fs.Int("save-every", 1500, "snapshot interval; 0 disables")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if fs.NArg() != 0 || *steps < 1 || *logEvery < 1 || *saveEvery < 0 || *lossSamples < 0 || *out == "" || !finite(*lr) || *lr <= 0 || !finite(*finalWeight) || *finalWeight < 1 {
		return fmt.Errorf("invalid train-chat arguments")
	}
	if (*counterfactualGroups && *counterfactualPairs) || (*counterfactualTriplets && (*counterfactualGroups || *counterfactualPairs)) || (*sampleSameSceneTriplets && (*counterfactualGroups || *counterfactualPairs || *counterfactualTriplets)) || (*sampleRenameConsistencyPairs && (*counterfactualGroups || *counterfactualPairs || *counterfactualTriplets || *sampleSameSceneTriplets)) {
		return fmt.Errorf("counterfactual group, pair, triplet, same-scene triplet and rename-consistency sampling modes are mutually exclusive")
	}
	if *difficultyCurriculum && (*counterfactualGroups || *counterfactualPairs || *counterfactualTriplets || *sampleSameSceneTriplets || *sampleRenameConsistencyPairs) {
		return fmt.Errorf("difficulty curriculum is incompatible with counterfactual and rename-consistency samplers")
	}
	if *batchSize < 1 || *batchSize > 256 || *workers < 1 || *workers > 8 || *workers > *batchSize {
		return fmt.Errorf("batch in [1,256], workers in [1,min(batch,8)] required")
	}
	if *fastKernel && (*batchSize < 2 || *sampleRenameConsistencyPairs || *counterfactualRankingWeight > 0) {
		return fmt.Errorf("fast kernel requires batch>=2 and is incompatible with rename-consistency and counterfactual ranking losses")
	}
	if *counterfactualPairs && (*batchSize < 2 || *batchSize%2 != 0) {
		return fmt.Errorf("counterfactual pair sampling requires an even batch of at least 2")
	}
	if *sampleRenameConsistencyPairs && (*batchSize < 2 || *batchSize%2 != 0 || *batchSize/2 < *workers) {
		return fmt.Errorf("rename-consistency pair sampling requires an even batch with at least one pair per worker")
	}
	if *counterfactualTriplets && *batchSize != 8 {
		return fmt.Errorf("counterfactual triplet sampling requires batch=8 (two task triplets plus one extra row per task)")
	}
	if *sampleSameSceneTriplets && *batchSize != 8 {
		return fmt.Errorf("same-scene triplet sampling requires batch=8 (two fact scenes, each with a three-label triplet and one extra row)")
	}
	if !finite(*counterfactualRankingWeight) || *counterfactualRankingWeight < 0 {
		return fmt.Errorf("counterfactual ranking weight must be finite and non-negative")
	}
	if !finite(*renameConsistencyWeight) || *renameConsistencyWeight < 0 {
		return fmt.Errorf("rename-consistency weight must be finite and non-negative")
	}
	if *renameConsistencyWeight > 0 && !*sampleRenameConsistencyPairs {
		return fmt.Errorf("rename-consistency weight requires -sample-rename-consistency-pairs")
	}
	if *sampleRenameConsistencyPairs && (*finalWeight != 1 || *decisionShare != 0 || *traceProfile != "" || *balanceFinalLabelSpan || *answerOnlyValues || *counterfactualRankingWeight != 0) {
		return fmt.Errorf("rename-consistency sampling requires the default answer cross-entropy objective and is incompatible with other loss profiles")
	}
	if *sampleSameSceneTriplets && (*finalWeight != 1 || *decisionShare != 0 || *traceProfile != "" || *balanceFinalLabelSpan || *answerOnlyValues || *counterfactualRankingWeight != 0 || *renameConsistencyWeight != 0) {
		return fmt.Errorf("same-scene triplet sampling requires the default answer cross-entropy objective; change only the sampling mode")
	}
	if *counterfactualRankingWeight > 0 {
		if !*counterfactualPairs || *batchSize/2 < *workers {
			return fmt.Errorf("counterfactual ranking requires paired sampling and at least one pair per worker")
		}
		if *finalWeight != 1 || *decisionShare != 0 || *traceProfile != "" {
			return fmt.Errorf("counterfactual ranking requires the default token loss weights")
		}
	}
	if *answerOnlyValues && (*decisionShare <= 0 || *traceProfile != "" || *balanceFinalLabelSpan || *counterfactualRankingWeight > 0 || *finalWeight != 1) {
		return fmt.Errorf("answer-only-values-loss requires decision-loss-share and the default answer weighting; it is incompatible with other loss profiles")
	}
	if !finite(*decisionShare) || *decisionShare < 0 || *decisionShare >= 1 || (*decisionShare > 0 && *finalWeight != 1) {
		return fmt.Errorf("decision loss share in [0,1), incompatible with non-default final answer weight")
	}
	if (*traceProfile != "" && *traceProfile != balancedTraceProfile) || (*traceProfile != "" && (*decisionShare != 0 || *finalWeight != 1)) {
		return fmt.Errorf("trace loss profile must be empty or balanced-v1, incompatible with other loss weights")
	}
	if *balanceFinalLabelSpan && (*finalWeight != 1 || *decisionShare != 0 || *traceProfile != "" || *counterfactualRankingWeight != 0) {
		return fmt.Errorf("balanced final-label span loss is incompatible with other loss-weight profiles")
	}
	resumeRequested := false
	fs.Visit(func(f *flag.Flag) {
		if f.Name == "resume-state" {
			resumeRequested = true
		}
	})
	if resumeRequested {
		if *resumeState == "" {
			return fmt.Errorf("-resume-state requires a path")
		}
		if *initFile == "" || !*initTokenizer {
			return fmt.Errorf("-resume-state requires -init and -tokenizer-from-init")
		}
		if *grow {
			return fmt.Errorf("-resume-state is incompatible with -grow-layer")
		}
	}
	if *answerOnlyValues && (*saveState || resumeRequested) {
		return fmt.Errorf("answer-only-values-loss uses a non-resumable objective; Adam state save/resume is disabled")
	}
	if *counterfactualRankingWeight > 0 && (*saveState || resumeRequested) {
		return fmt.Errorf("counterfactual ranking does not support Adam state save/resume")
	}
	if *sampleRenameConsistencyPairs && (*saveState || resumeRequested) {
		return fmt.Errorf("rename-consistency pair sampling does not support Adam state save/resume; each A/B arm must start with fresh Adam")
	}
	if *balanceFinalLabelSpan && (*saveState || resumeRequested) {
		return fmt.Errorf("balanced final-label span loss does not support Adam state save/resume")
	}
	if *difficultyCurriculum && (*saveState || resumeRequested) {
		return fmt.Errorf("difficulty curriculum does not support Adam state save/resume")
	}
	if *counterfactualTriplets && (*saveState || resumeRequested) {
		return fmt.Errorf("counterfactual triplet sampling does not support Adam state save/resume")
	}
	if *sampleSameSceneTriplets && (*saveState || resumeRequested) {
		return fmt.Errorf("same-scene triplet sampling does not support Adam state save/resume; each A/B arm must start with fresh Adam")
	}
	if *initTokenizer && (*initFile == "" || *vocabFile != "") {
		return fmt.Errorf("-tokenizer-from-init requires -init and no -vocab")
	}
	stateEnabled := *saveState || resumeRequested
	protected := []string{*data, *personaFile, *vocabFile, *initFile, *resumeState}
	options := chatTrainingOptions{Seed: *seed, Batch: *batchSize, Workers: *workers, FinalAnswerWeight: *finalWeight, LR: *lr, DecisionLossShare: *decisionShare, TraceLossProfile: *traceProfile}
	if *counterfactualGroups {
		options.SamplingMode = counterfactualGroupSamplingMode
	} else if *counterfactualPairs {
		options.SamplingMode = counterfactualPairSamplingMode
	} else if *sampleRenameConsistencyPairs {
		options.SamplingMode = renameConsistencySamplingMode
	} else if *counterfactualTriplets {
		options.SamplingMode = counterfactualTripletSamplingMode
	} else if *sampleSameSceneTriplets {
		options.SamplingMode = sameSceneTripletSamplingMode
	} else if *difficultyCurriculum {
		options.SamplingMode = difficultyStageSamplingMode
	}
	var p Persona
	var rows []DialogExample
	var err error
	if stateEnabled {
		if err = checkChatTrainingOutputs(*out, *saveState, protected); err != nil {
			return err
		}
		rawPersona, err := os.ReadFile(*personaFile)
		if err != nil {
			return err
		}
		p, err = parsePersona(rawPersona)
		if err != nil {
			return err
		}
		options.PersonaSHA = trainingDigest(rawPersona)
		digest := sha256.New()
		rows, err = readJSONLWithDigest[DialogExample](*data, digest)
		if err != nil {
			return err
		}
		options.DatasetSHA = fmt.Sprintf("%x", digest.Sum(nil))
	} else {
		p, err = loadPersona(*personaFile)
		if err != nil {
			return err
		}
		rows, err = readJSONL[DialogExample](*data)
		if err != nil {
			return err
		}
	}
	var vocabulary strings.Builder
	vocabulary.WriteString(p.Prefix() + "问：答：\n�")
	for _, r := range rows {
		for _, m := range r.Messages {
			vocabulary.WriteString(m.Content)
		}
	}
	if *vocabFile != "" {
		inventory, err := os.ReadFile(*vocabFile)
		if err != nil {
			return err
		}
		if !utf8.Valid(inventory) {
			return fmt.Errorf("vocabulary must be UTF-8")
		}
		vocabulary.Reset()
		vocabulary.Write(inventory)
	}
	tok := NewTokenizer(vocabulary.String())
	var initialModel *GPT
	var initialTok *Tokenizer
	var savedState *chatTrainingState
	if *initFile != "" {
		if resumeRequested {
			savedState, err = readChatTrainingState(*resumeState)
			if err != nil {
				return err
			}
			var rawCheckpoint []byte
			rawCheckpoint, err = os.ReadFile(*initFile)
			if err != nil {
				return err
			}
			if trainingDigest(rawCheckpoint) != savedState.CheckpointSHA {
				return fmt.Errorf("training-state checkpoint SHA256 does not match -init %q", *initFile)
			}
			initialModel, initialTok, err = loadCheckpointBytes(rawCheckpoint)
		} else {
			initialModel, initialTok, err = LoadCheckpoint(*initFile)
		}
		if err != nil {
			return err
		}
		if *initTokenizer {
			tok = initialTok
		}
	}
	config := Config{VocabSize: tok.Size(), Context: 4096, Dim: *dim, Heads: 4, Layers: *layers, Fused: true, ALiBi: *alibi}
	if initialModel != nil {
		config.GELU = initialModel.Config.GELU
	}
	m, err := NewGPT(config, *seed)
	if err != nil {
		return err
	}
	if *initFile != "" {
		loaded, oldTok := initialModel, initialTok
		if !sameTokenizer(oldTok, tok) {
			return fmt.Errorf("init checkpoint config/vocabulary must match this dataset and architecture")
		}
		if *grow {
			if err = growOneLayer(loaded, m); err != nil {
				return err
			}
		} else if loaded.Config == config {
			m = loaded
		} else {
			return fmt.Errorf("init checkpoint config/vocabulary must match this dataset and architecture")
		}
	}
	if *grow && *initFile == "" {
		return fmt.Errorf("-grow-layer requires -init")
	}
	opt := NewAdam(m.Parameters, *lr)
	if savedState != nil {
		if err = savedState.restoreAdam(opt, options, *steps); err != nil {
			return err
		}
	}
	startStep, lastStep := opt.step, opt.step+*steps
	saveTrainingCheckpoint := func(path string) error {
		if stateEnabled {
			inputs := protected
			if path != *out {
				inputs = append(inputs, *out)
				if *saveState {
					inputs = append(inputs, chatTrainingStatePath(*out))
				}
			}
			if err := checkChatTrainingOutputs(path, *saveState, inputs); err != nil {
				return err
			}
		}
		if *saveState {
			if err := saveChatTrainingPair(path, m, tok, opt, options); err != nil {
				return fmt.Errorf("saving checkpoint and training state %q: %w", path, err)
			}
			fmt.Printf("training_state=%s step=%d\n", chatTrainingStatePath(path), opt.step)
			return nil
		}
		return SaveCheckpoint(path, m, tok)
	}
	examples := make([]supervisedExample, len(rows))
	groups := map[string][]int{}
	difficultyGroups := map[string]map[string][]int{}
	counterfactualByCategory := map[string]map[string][]int{}
	var counterfactualPairsByCategory counterfactualPairGroups
	var counterfactualPairCategories []string
	var counterfactualQuestionNames map[string][]string
	var counterfactualTripletsByCategory counterfactualTripletGroups
	var counterfactualTripletCategories []string
	var counterfactualTripletQuestionNames map[string][]string
	var sameSceneGroups sameSceneTripletGroups
	var sameSceneNames []string
	var renameConsistencyPairs renameConsistencyPairGroups
	var renameConsistencyCategories []string
	renameConsistencyPairSHA := ""
	answerTokens := 0
	for i, row := range rows {
		ids, mask, err := encodeDialog(tok, p, row)
		if err != nil {
			return fmt.Errorf("example %s: %w", row.ID, err)
		}
		if len(ids)-1 > config.Context {
			return fmt.Errorf("example %s exceeds context", row.ID)
		}
		var weights []float64
		if *balanceFinalLabelSpan {
			weights, err = balancedFinalLabelSpanWeights(tok, ids, mask)
			if err != nil {
				return fmt.Errorf("example %s: %w", row.ID, err)
			}
		} else if *finalWeight != 1 {
			weights = answerWeights(tok, ids, mask, *finalWeight)
		}
		if *decisionShare > 0 {
			weights, err = decisionWeights(tok, ids, mask, *decisionShare)
			if err != nil {
				return fmt.Errorf("example %s: %w", row.ID, err)
			}
		}
		if *traceProfile != "" {
			weights, err = traceWeights(tok, ids, mask)
			if err != nil {
				return fmt.Errorf("example %s: %w", row.ID, err)
			}
		}
		lossNormalizer := 0.0
		if *answerOnlyValues {
			mask, lossNormalizer, err = answerOnlyValueMask(tok, ids, mask, weights)
			if err != nil {
				return fmt.Errorf("example %s: %w", row.ID, err)
			}
		}
		examples[i] = supervisedExample{ids: ids, mask: mask, weights: weights, lossNormalizer: lossNormalizer}
		if *counterfactualRankingWeight > 0 {
			decisionPos, decisionID, decisionErr := counterfactualDecisionPosition(tok, ids, row.Answer)
			if decisionErr != nil {
				return fmt.Errorf("example %s: %w", row.ID, decisionErr)
			}
			examples[i].decisionPos = decisionPos
			examples[i].decisionID = decisionID
		}
		if *sampleRenameConsistencyPairs {
			decisionPos, decisionID, decisionErr := directAnswerDecisionPosition(tok, ids, row.Answer)
			if decisionErr != nil {
				return fmt.Errorf("example %s: %w", row.ID, decisionErr)
			}
			examples[i].decisionPos = decisionPos
			examples[i].decisionID = decisionID
		}
		groups[row.Category] = append(groups[row.Category], i)
		if *difficultyCurriculum {
			if row.Difficulty == "" {
				return fmt.Errorf("example %s has no difficulty required by -curriculum-by-difficulty", row.ID)
			}
			if difficultyGroups[row.Category] == nil {
				difficultyGroups[row.Category] = map[string][]int{}
			}
			difficultyGroups[row.Category][row.Difficulty] = append(difficultyGroups[row.Category][row.Difficulty], i)
		}
		if *counterfactualGroups {
			if row.Group == "" {
				return fmt.Errorf("example %s has no group required by -sample-counterfactual-groups", row.ID)
			}
			if counterfactualByCategory[row.Category] == nil {
				counterfactualByCategory[row.Category] = map[string][]int{}
			}
			counterfactualByCategory[row.Category][row.Group] = append(counterfactualByCategory[row.Category][row.Group], i)
		}
		for _, selected := range mask {
			if selected {
				answerTokens++
			}
		}
	}
	if *counterfactualPairs {
		counterfactualPairsByCategory, counterfactualPairCategories, counterfactualQuestionNames, err = buildChatCounterfactualPairs(rows)
		if err != nil {
			return err
		}
	}
	if *counterfactualTriplets {
		counterfactualTripletsByCategory, counterfactualTripletCategories, counterfactualTripletQuestionNames, err = buildChatCounterfactualTriplets(rows)
		if err != nil {
			return err
		}
	}
	if *sampleSameSceneTriplets {
		sameSceneGroups, sameSceneNames, err = buildChatSceneTriplets(rows)
		if err != nil {
			return err
		}
	}
	if *sampleRenameConsistencyPairs {
		renameConsistencyPairs, renameConsistencyCategories, renameConsistencyPairSHA, err = buildRenameConsistencyPairs(rows)
		if err != nil {
			return err
		}
	}
	monitored := examples
	if *lossSamples > 0 && *lossSamples < len(examples) {
		monitored = make([]supervisedExample, *lossSamples)
		indices := rand.New(rand.NewSource(*seed)).Perm(len(examples))
		for i := range monitored {
			monitored[i] = examples[indices[i]]
		}
	}
	meanLoss := func() (float64, error) {
		total := 0.0
		for _, e := range monitored {
			t := &Tape{}
			logits, err := m.ForwardMasked(t, e.ids[:len(e.ids)-1], e.mask[1:])
			if err != nil {
				return 0, err
			}
			var weights []float64
			if e.weights != nil {
				weights = e.weights[1:]
			}
			loss, err := weightedMaskedLossNormalized(t, logits, e.ids[1:], e.mask[1:], weights, e.lossNormalizer)
			if err != nil {
				return 0, err
			}
			total += loss.Data
		}
		return total / float64(len(monitored)), nil
	}
	initial, err := meanLoss()
	if err != nil {
		return err
	}
	fmt.Printf("dialogs=%d vocab=%d parameters=%d context=4096 dim=%d layers=%d answer_tokens=%d\n", len(rows), tok.Size(), len(m.Parameters), *dim, *layers, answerTokens)
	if *sampleRenameConsistencyPairs {
		fmt.Printf("initial_supervised_ce_only=%.6f\n", initial)
	} else {
		fmt.Printf("initial_answer_loss=%.6f\n", initial)
	}
	fmt.Printf("loss_monitor_examples=%d\n", len(monitored))
	fmt.Printf("final_answer_weight=%g\n", *finalWeight)
	fmt.Printf("decision_loss_share=%g\n", *decisionShare)
	fmt.Printf("answer_only_values_loss=%t normalization=original-full-target-weight-mass\n", *answerOnlyValues)
	fmt.Printf("counterfactual_ranking_weight=%g margin=%g\n", *counterfactualRankingWeight, counterfactualRankingMargin)
	fmt.Printf("rename_consistency_weight=%g distribution=full-vocabulary-next-token-at-answer-value-start stop_gradient=false\n", *renameConsistencyWeight)
	if *traceProfile != "" {
		fmt.Printf("trace_loss_profile=%s\n", *traceProfile)
	}
	var batches *batchTrainer
	var fastBatches *fastBatchTrainer
	if *fastKernel {
		maxSeq := 0
		for _, e := range examples {
			if n := len(e.ids) - 1; n > maxSeq {
				maxSeq = n
			}
		}
		fastBatches, err = newFastBatchTrainer(m, *workers, maxSeq)
		if err != nil {
			return err
		}
	} else if *batchSize > 1 {
		batches, err = newBatchTrainer(m, *workers)
		if err != nil {
			return err
		}
	}
	fmt.Printf("batch=%d workers=%d\n", *batchSize, *workers)
	rng := rand.New(rand.NewSource(*seed))
	// 训练采样按类别平衡；类别不进入模型，也不在推理时使用。
	groupNames := make([]string, 0, len(groups))
	for name := range groups {
		groupNames = append(groupNames, name)
	}
	sort.Strings(groupNames)
	if *difficultyCurriculum {
		var curriculumCategories []string
		difficultyGroups, curriculumCategories, err = buildChatDifficultyGroups(rows, v4DifficultyStages)
		if err != nil {
			return err
		}
		fmt.Printf("sampling_mode=%s categories=%d stages=%v stage_steps=%d\n", difficultyStageSamplingMode, len(curriculumCategories), v4DifficultyStages, (*steps+len(v4DifficultyStages)-1)/len(v4DifficultyStages))
		groupNames = curriculumCategories
	}
	if *counterfactualTriplets {
		groupNames = counterfactualTripletCategories
		fmt.Printf("sampling_mode=%s categories=%d complete_three_label_queries=%d batch_triplets=%d\n", counterfactualTripletSamplingMode, len(groupNames), countCounterfactualTriplets(counterfactualTripletQuestionNames), len(groupNames))
	}
	if *sampleSameSceneTriplets {
		groupNames = sameSceneNames
		fmt.Printf("sampling_mode=%s fact_scenes=%d labels_per_scene=3 extra_rows_per_scene=1 batch_triplets=2\n", sameSceneTripletSamplingMode, len(sameSceneNames))
	}
	counterfactualGroupNames := map[string][]string{}
	if *counterfactualGroups {
		for category, categoryGroups := range counterfactualByCategory {
			for group := range categoryGroups {
				counterfactualGroupNames[category] = append(counterfactualGroupNames[category], group)
			}
			sort.Strings(counterfactualGroupNames[category])
		}
		fmt.Printf("sampling_mode=%s categories=%d counterfactual_groups=%d\n", counterfactualGroupSamplingMode, len(counterfactualByCategory), countCounterfactualGroups(counterfactualGroupNames))
	}
	if *counterfactualPairs {
		fmt.Printf("sampling_mode=%s categories=%d counterfactual_questions=%d paired_examples_per_update=%d\n", counterfactualPairSamplingMode, len(counterfactualPairsByCategory), countCounterfactualQuestionPairs(counterfactualQuestionNames), *batchSize)
	}
	if *sampleRenameConsistencyPairs {
		fmt.Printf("sampling_mode=%s categories=%d isomorphic_rename_pairs=%d pair_index_sha256=%s paired_examples_per_update=%d\n", renameConsistencySamplingMode, len(renameConsistencyCategories), countRenameConsistencyPairs(renameConsistencyPairs), renameConsistencyPairSHA, *batchSize)
	}
	if resumeRequested {
		if *counterfactualPairs {
			replayChatCounterfactualPairs(rng, counterfactualPairsByCategory, counterfactualPairCategories, counterfactualQuestionNames, startStep, *batchSize)
		} else if *counterfactualGroups {
			replayChatTrainingSamplesByCounterfactualGroup(rng, counterfactualByCategory, groupNames, counterfactualGroupNames, startStep, *batchSize)
		} else {
			replayChatTrainingSamples(rng, groups, groupNames, startStep, *batchSize)
		}
		fmt.Printf("resumed_step=%d additional_steps=%d target_step=%d\n", startStep, *steps, lastStep)
	}
	start := time.Now()
	samplingTrace := sha256.New()
	for step := startStep; step < lastStep; {
		step++
		selected := make([]supervisedExample, *batchSize)
		if *sampleRenameConsistencyPairs {
			for i := 0; i < len(selected); i += 2 {
				pair := sampleRenameConsistencyPair(rng, renameConsistencyPairs, renameConsistencyCategories)
				selected[i], selected[i+1] = examples[pair.Left], examples[pair.Right]
				fmt.Fprintf(samplingTrace, "%s\t%s\n", rows[pair.Left].ID, rows[pair.Right].ID)
			}
		} else if *counterfactualPairs {
			for i := 0; i < len(selected); i += 2 {
				left, right := sampleChatCounterfactualPair(rng, counterfactualPairsByCategory, counterfactualPairCategories, counterfactualQuestionNames)
				selected[i], selected[i+1] = examples[left], examples[right]
			}
		} else if *counterfactualTriplets {
			for categoryIndex, category := range counterfactualTripletCategories {
				triplet := sampleChatCounterfactualTripletForCategory(rng, counterfactualTripletsByCategory, category, counterfactualTripletQuestionNames[category])
				for labelIndex, index := range triplet {
					selected[categoryIndex*3+labelIndex] = examples[index]
				}
				categoryRows := groups[category]
				selected[6+categoryIndex] = examples[categoryRows[rng.Intn(len(categoryRows))]]
			}
		} else if *sampleSameSceneTriplets {
			indices := sampleChatSceneTripletBatch(rng, sameSceneGroups, sameSceneNames)
			for i, index := range indices {
				selected[i] = examples[index]
				fmt.Fprintf(samplingTrace, "%s\n", rows[index].ID)
			}
		} else {
			for i := range selected {
				var index int
				if *difficultyCurriculum {
					index = sampleChatTrainingIndexByDifficultyStage(rng, difficultyGroups, groupNames, v4DifficultyStages, step-startStep-1, *steps)
				} else if *counterfactualGroups {
					index = sampleChatTrainingIndexByCounterfactualGroup(rng, counterfactualByCategory, groupNames, counterfactualGroupNames)
				} else {
					index = sampleChatTrainingIndex(rng, groups, groupNames)
				}
				selected[i] = examples[index]
			}
		}
		var loss float64
		if fastBatches != nil {
			loss, err = fastBatches.gradients(selected)
		} else if batches == nil {
			loss, err = exampleBackward(m, selected[0], true)
		} else if *sampleRenameConsistencyPairs {
			loss, err = batches.renameConsistencyPairGradients(selected, *renameConsistencyWeight)
		} else if *counterfactualRankingWeight > 0 {
			loss, err = batches.counterfactualPairGradients(selected, *counterfactualRankingWeight)
		} else {
			loss, err = batches.gradients(selected)
		}
		if err == nil {
			err = opt.Step()
		}
		if err != nil {
			return fmt.Errorf("step %d: %w", step, err)
		}
		if step%*logEvery == 0 || step == lastStep {
			if *sampleRenameConsistencyPairs {
				fmt.Printf("step=%d training_objective=%.6f elapsed=%s\n", step, loss, time.Since(start).Round(time.Millisecond))
			} else {
				fmt.Printf("step=%d answer_loss=%.6f elapsed=%s\n", step, loss, time.Since(start).Round(time.Millisecond))
			}
		}
		if *saveEvery > 0 && step%*saveEvery == 0 && step < lastStep {
			file := strings.TrimSuffix(*out, filepath.Ext(*out)) + fmt.Sprintf("-step%06d.json", step)
			if err = saveTrainingCheckpoint(file); err != nil {
				return err
			}
			fmt.Printf("snapshot=%s\n", file)
		}
	}
	final, err := meanLoss()
	if err != nil {
		return err
	}
	if *sampleRenameConsistencyPairs {
		fmt.Printf("final_supervised_ce_only=%.6f\n", final)
	} else {
		fmt.Printf("final_answer_loss=%.6f\n", final)
	}
	if *sampleRenameConsistencyPairs {
		fmt.Printf("sample_sequence_sha256=%x\n", samplingTrace.Sum(nil))
	}
	if *sampleSameSceneTriplets {
		fmt.Printf("sample_sequence_sha256=%x\n", samplingTrace.Sum(nil))
	}
	if err = saveTrainingCheckpoint(*out); err != nil {
		return err
	}
	fmt.Printf("saved=%s\n", *out)
	return nil
}

func chatCommand(args []string) error {
	fs := flag.NewFlagSet("chat", flag.ContinueOnError)
	file := fs.String("model", defaultChatCheckpoint, "chat checkpoint")
	personaFile := fs.String("persona", "data/persona/rabbit.json", "persona JSON")
	question := fs.String("question", "", "one-shot question; omit for interactive chat")
	tokens := fs.Int("tokens", 96, "maximum answer characters")
	temp := fs.Float64("temperature", .2, "sampling temperature")
	seed := fs.Int64("seed", 42, "random seed")
	greedy := fs.Bool("greedy", false, "deterministic argmax decoding")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if fs.NArg() != 0 {
		return fmt.Errorf("chat accepts flags only")
	}
	p, err := loadPersona(*personaFile)
	if err != nil {
		return err
	}
	m, tok, err := LoadCheckpoint(*file)
	if err != nil {
		return err
	}
	if *question != "" {
		answer, err := reply(m, tok, p, nil, *question, *tokens, *temp, *seed, *greedy)
		if err != nil {
			return err
		}
		fmt.Println(answer)
		return nil
	}
	fmt.Println("输入问题开始对话；/reset 清空历史，/exit 退出。")
	var history []Message
	scanner := bufio.NewScanner(os.Stdin)
	scanner.Buffer(make([]byte, 4096), 1<<20)
	for {
		fmt.Print("你：")
		if !scanner.Scan() {
			return scanner.Err()
		}
		q := strings.TrimSpace(scanner.Text())
		if q == "/exit" {
			return nil
		}
		if q == "/reset" {
			history = nil
			continue
		}
		if q == "" {
			continue
		}
		answer, err := reply(m, tok, p, history, q, *tokens, *temp, *seed+int64(len(history)), *greedy)
		if err != nil {
			return err
		}
		fmt.Printf("%s：%s\n", p.Name, answer)
		history = append(history, Message{"user", q}, Message{"assistant", answer})
	}
}
