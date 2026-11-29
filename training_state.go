package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"io"
	"math"
	"math/rand"
	"os"
	"path/filepath"
	"slices"
	"sort"
	"strings"
)

// Bump the format version if the sampler, parameter order, or Adam update
// semantics change. A version also fixes the interpretation of the saved step.
const chatTrainingStateVersion = 4

type chatTrainingOptions struct {
	DatasetSHA        string  `json:"dataset_sha256"`
	PersonaSHA        string  `json:"persona_sha256"`
	Seed              int64   `json:"seed"`
	Batch             int     `json:"batch"`
	Workers           int     `json:"workers"`
	FinalAnswerWeight float64 `json:"final_answer_weight"`
	LR                float64 `json:"lr"`
	DecisionLossShare float64 `json:"decision_loss_share"`
	TraceLossProfile  string  `json:"trace_loss_profile"`
	SamplingMode      string  `json:"sampling_mode"`
}

type chatTrainingState struct {
	chatTrainingOptions
	CheckpointSHA string              `json:"checkpoint_sha256"`
	Step          int                 `json:"step"`
	M             chatTrainingMoments `json:"m"`
	V             chatTrainingMoments `json:"v"`
}

type chatTrainingMoments []float64

func (m *chatTrainingMoments) UnmarshalJSON(data []byte) error {
	// The standard decoder otherwise accepts null as a zero-valued float.
	if bytes.Contains(data, []byte("null")) {
		return fmt.Errorf("moment array contains null")
	}
	return json.Unmarshal(data, (*[]float64)(m))
}

type chatTrainingEnvelope struct {
	Version    int             `json:"version"`
	PayloadSHA string          `json:"payload_sha256"`
	Payload    json.RawMessage `json:"payload"`
}

func trainingDigest(data []byte) string { return fmt.Sprintf("%x", sha256.Sum256(data)) }

// Strict field matching avoids encoding/json's case-insensitive field aliases
// and distinguishes omitted values from legitimate zero-valued fields.
func decodeTrainingObject(data []byte, fields map[string]any) error {
	decoder := json.NewDecoder(bytes.NewReader(data))
	if delimiter, err := decoder.Token(); err != nil || delimiter != json.Delim('{') {
		return fmt.Errorf("expected a JSON object")
	}
	for decoder.More() {
		token, err := decoder.Token()
		if err != nil {
			return err
		}
		name, ok := token.(string)
		if !ok {
			return fmt.Errorf("expected a JSON field name")
		}
		dest, ok := fields[name]
		if !ok {
			return fmt.Errorf("unknown field or duplicate field %q", name)
		}
		var raw json.RawMessage
		if err = decoder.Decode(&raw); err != nil {
			return fmt.Errorf("%s: %w", name, err)
		}
		if bytes.Equal(raw, []byte("null")) {
			return fmt.Errorf("%s: null value", name)
		}
		if err = json.Unmarshal(raw, dest); err != nil {
			return fmt.Errorf("%s: %w", name, err)
		}
		delete(fields, name)
	}
	if _, err := decoder.Token(); err != nil {
		return err
	}
	if _, err := decoder.Token(); err != io.EOF {
		return fmt.Errorf("expected exactly one JSON object")
	}
	if len(fields) != 0 {
		return fmt.Errorf("missing field in training state")
	}
	return nil
}

func readChatTrainingState(path string) (*chatTrainingState, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	s, err := decodeChatTrainingState(data)
	if err != nil {
		return nil, fmt.Errorf("training state %s: %w", path, err)
	}
	return s, nil
}

func decodeChatTrainingState(data []byte) (*chatTrainingState, error) {
	var envelope chatTrainingEnvelope
	if err := decodeTrainingObject(data, map[string]any{
		"version": &envelope.Version, "payload_sha256": &envelope.PayloadSHA, "payload": &envelope.Payload,
	}); err != nil {
		return nil, err
	}
	if envelope.Version != 1 && envelope.Version != 2 && envelope.Version != 3 && envelope.Version != chatTrainingStateVersion {
		return nil, fmt.Errorf("unsupported training-state version %d", envelope.Version)
	}
	if trainingDigest(envelope.Payload) != envelope.PayloadSHA {
		return nil, fmt.Errorf("training-state payload SHA256 mismatch")
	}
	var s chatTrainingState
	fields := map[string]any{
		"dataset_sha256": &s.DatasetSHA, "persona_sha256": &s.PersonaSHA, "seed": &s.Seed,
		"batch": &s.Batch, "workers": &s.Workers, "final_answer_weight": &s.FinalAnswerWeight, "lr": &s.LR,
		"checkpoint_sha256": &s.CheckpointSHA, "step": &s.Step, "m": &s.M, "v": &s.V,
	}
	if envelope.Version >= 2 {
		fields["decision_loss_share"] = &s.DecisionLossShare
	}
	if envelope.Version >= 3 {
		fields["trace_loss_profile"] = &s.TraceLossProfile
	}
	if envelope.Version >= 4 {
		fields["sampling_mode"] = &s.SamplingMode
	}
	if err := decodeTrainingObject(envelope.Payload, fields); err != nil {
		return nil, err
	}
	if !finite(s.DecisionLossShare) || s.DecisionLossShare < 0 || s.DecisionLossShare >= 1 {
		return nil, fmt.Errorf("invalid training-state decision loss share")
	}
	if envelope.Version >= 3 && s.TraceLossProfile != "" && (s.TraceLossProfile != balancedTraceProfile || s.DecisionLossShare != 0 || s.FinalAnswerWeight != 1) {
		return nil, fmt.Errorf("invalid training-state trace loss profile")
	}
	if s.SamplingMode != "" && s.SamplingMode != counterfactualGroupSamplingMode && s.SamplingMode != counterfactualPairSamplingMode {
		return nil, fmt.Errorf("invalid training-state sampling mode %q", s.SamplingMode)
	}
	return &s, nil
}

func (s *chatTrainingState) restoreAdam(a *Adam, options chatTrainingOptions, steps int) error {
	if s.Step < 1 || s.Step > math.MaxInt-steps || s.Step+steps > math.MaxInt/options.Batch {
		return fmt.Errorf("invalid training step %d for %d additional updates at batch %d", s.Step, steps, options.Batch)
	}
	if !finite(s.LR) || s.LR <= 0 {
		return fmt.Errorf("training-state learning rate must be finite and positive")
	}
	for _, check := range []struct {
		same bool
		key  string
	}{
		{s.DatasetSHA == options.DatasetSHA, "dataset_sha256"},
		{s.PersonaSHA == options.PersonaSHA, "persona_sha256"},
		{s.Seed == options.Seed, "seed"},
		{s.Batch == options.Batch, "batch"},
		{s.Workers == options.Workers, "workers"},
		{s.FinalAnswerWeight == options.FinalAnswerWeight, "final_answer_weight"},
		{s.LR == options.LR, "lr"},
		{s.DecisionLossShare == options.DecisionLossShare, "decision_loss_share"},
		{s.TraceLossProfile == options.TraceLossProfile, "trace_loss_profile"},
		{s.SamplingMode == options.SamplingMode, "sampling_mode"},
	} {
		if !check.same {
			return fmt.Errorf("training-state %s does not match this run", check.key)
		}
	}
	if err := s.validateMoments(len(a.params)); err != nil {
		return err
	}
	a.m, a.v, a.step, a.lr = s.M, s.V, s.Step, s.LR
	return nil
}

func (s *chatTrainingState) validateMoments(count int) error {
	if len(s.M) != count || len(s.V) != count {
		return fmt.Errorf("training-state moment count m=%d v=%d, expected %d each", len(s.M), len(s.V), count)
	}
	for i, v := range s.V {
		if !finite(s.M[i]) || !finite(v) {
			return fmt.Errorf("non-finite training-state moment at index %d", i)
		}
		if v < 0 {
			return fmt.Errorf("negative second moment at index %d", i)
		}
	}
	return nil
}

func sampleChatTrainingIndex(rng *rand.Rand, groups map[string][]int, names []string) int {
	group := groups[names[rng.Intn(len(names))]]
	return group[rng.Intn(len(group))]
}

const counterfactualGroupSamplingMode = "counterfactual-group-balanced-v1"
const counterfactualPairSamplingMode = "counterfactual-pair-balanced-v1"
const counterfactualTripletSamplingMode = "counterfactual-triplet-balanced-v1"
const sameSceneTripletSamplingMode = "same-scene-three-label-v1"
const difficultyStageSamplingMode = "difficulty-stage-v1"

type counterfactualTripletGroups map[string]map[string]map[string][]int

var counterfactualTripletLabels = []string{"是", "否", "无法确定"}

func buildChatCounterfactualTriplets(rows []DialogExample) (counterfactualTripletGroups, []string, map[string][]string, error) {
	groups := counterfactualTripletGroups{}
	categorySet := map[string]bool{}
	for index, row := range rows {
		if row.Category == "" || !slices.Contains(counterfactualTripletLabels, row.Answer) {
			return nil, nil, nil, fmt.Errorf("example %s requires category and a canonical three-class answer for triplet sampling", row.ID)
		}
		query := counterfactualQueryKey(row)
		if query == "" {
			return nil, nil, nil, fmt.Errorf("example %s has no final query for triplet sampling", row.ID)
		}
		categorySet[row.Category] = true
		if groups[row.Category] == nil {
			groups[row.Category] = map[string]map[string][]int{}
		}
		if groups[row.Category][query] == nil {
			groups[row.Category][query] = map[string][]int{}
		}
		groups[row.Category][query][row.Answer] = append(groups[row.Category][query][row.Answer], index)
	}
	categories := make([]string, 0, len(categorySet))
	questionNames := map[string][]string{}
	for category := range categorySet {
		for query, labels := range groups[category] {
			complete := true
			for _, label := range counterfactualTripletLabels {
				if len(labels[label]) == 0 {
					complete = false
					break
				}
			}
			if !complete {
				delete(groups[category], query)
				continue
			}
			questionNames[category] = append(questionNames[category], query)
		}
		if len(questionNames[category]) == 0 {
			return nil, nil, nil, fmt.Errorf("category %s has no complete three-label counterfactual query", category)
		}
		categories = append(categories, category)
		sort.Strings(questionNames[category])
	}
	sort.Strings(categories)
	if len(categories) != 2 {
		return nil, nil, nil, fmt.Errorf("counterfactual triplet sampler requires exactly two balanced task categories, got %d", len(categories))
	}
	return groups, categories, questionNames, nil
}

func sampleChatCounterfactualTripletForCategory(rng *rand.Rand, groups counterfactualTripletGroups, category string, questionNames []string) [3]int {
	query := questionNames[rng.Intn(len(questionNames))]
	labels := groups[category][query]
	return [3]int{
		labels[counterfactualTripletLabels[0]][rng.Intn(len(labels[counterfactualTripletLabels[0]]))],
		labels[counterfactualTripletLabels[1]][rng.Intn(len(labels[counterfactualTripletLabels[1]]))],
		labels[counterfactualTripletLabels[2]][rng.Intn(len(labels[counterfactualTripletLabels[2]]))],
	}
}

type sameSceneTripletGroups map[string]map[string][]int

func buildChatSceneTriplets(rows []DialogExample) (sameSceneTripletGroups, []string, error) {
	groups := sameSceneTripletGroups{}
	groupByFactScene := map[string]string{}
	for index, row := range rows {
		if row.Group == "" || row.FactScene == "" || row.Category == "" || !slices.Contains(counterfactualTripletLabels, row.Answer) {
			return nil, nil, fmt.Errorf("example %s requires group, fact_scene, category and a canonical three-class answer for same-scene triplet sampling", row.ID)
		}
		if previousGroup, ok := groupByFactScene[row.FactScene]; ok && previousGroup != row.Group {
			return nil, nil, fmt.Errorf("fact scene %s appears under multiple groups", row.FactScene)
		}
		groupByFactScene[row.FactScene] = row.Group
		if groups[row.FactScene] == nil {
			groups[row.FactScene] = map[string][]int{}
		}
		groups[row.FactScene][row.Answer] = append(groups[row.FactScene][row.Answer], index)
	}
	names := make([]string, 0, len(groups))
	for factScene, labels := range groups {
		for _, label := range counterfactualTripletLabels {
			if len(labels[label]) == 0 {
				return nil, nil, fmt.Errorf("fact scene %s has no %s example", factScene, label)
			}
		}
		names = append(names, factScene)
	}
	if len(names) < 2 {
		return nil, nil, fmt.Errorf("same-scene triplet sampler requires at least two complete fact scenes, got %d", len(names))
	}
	sort.Strings(names)
	return groups, names, nil
}

func sampleChatSceneTripletBatch(rng *rand.Rand, groups sameSceneTripletGroups, names []string) [8]int {
	first := rng.Intn(len(names))
	second := rng.Intn(len(names) - 1)
	if second >= first {
		second++
	}
	selectedGroups := [2]string{names[first], names[second]}
	var batch [8]int
	for groupIndex, group := range selectedGroups {
		labels := groups[group]
		base := groupIndex * 4
		for labelIndex, label := range counterfactualTripletLabels {
			indices := labels[label]
			batch[base+labelIndex] = indices[rng.Intn(len(indices))]
		}
		extraLabel := counterfactualTripletLabels[rng.Intn(len(counterfactualTripletLabels))]
		extra := labels[extraLabel]
		batch[base+3] = extra[rng.Intn(len(extra))]
	}
	return batch
}

var v4DifficultyStages = []string{"basic", "two", "three", "variation"}

func buildChatDifficultyGroups(rows []DialogExample, difficultyNames []string) (map[string]map[string][]int, []string, error) {
	allowed := make(map[string]bool, len(difficultyNames))
	for _, name := range difficultyNames {
		if name == "" || allowed[name] {
			return nil, nil, fmt.Errorf("difficulty names must be unique and non-empty")
		}
		allowed[name] = true
	}
	groups := map[string]map[string][]int{}
	categorySet := map[string]bool{}
	for index, row := range rows {
		if row.Category == "" || !allowed[row.Difficulty] {
			return nil, nil, fmt.Errorf("example %s has missing or unsupported category/difficulty", row.ID)
		}
		categorySet[row.Category] = true
		if groups[row.Category] == nil {
			groups[row.Category] = map[string][]int{}
		}
		groups[row.Category][row.Difficulty] = append(groups[row.Category][row.Difficulty], index)
	}
	categories := make([]string, 0, len(categorySet))
	for category := range categorySet {
		categories = append(categories, category)
		for _, difficulty := range difficultyNames {
			if len(groups[category][difficulty]) == 0 {
				return nil, nil, fmt.Errorf("category %s has no examples at difficulty %s", category, difficulty)
			}
		}
	}
	if len(categories) == 0 || len(difficultyNames) == 0 {
		return nil, nil, fmt.Errorf("difficulty sampler requires categories and stages")
	}
	sort.Strings(categories)
	return groups, categories, nil
}

func sampleChatTrainingIndexByDifficultyStage(rng *rand.Rand, groups map[string]map[string][]int, categories, difficulties []string, step, totalSteps int) int {
	stage := step * len(difficulties) / totalSteps
	category := categories[rng.Intn(len(categories))]
	rows := groups[category][difficulties[stage]]
	return rows[rng.Intn(len(rows))]
}

type counterfactualPairGroups map[string]map[string]map[string][]int

// counterfactualQueryKey returns the question after the last sentence-ending
// punctuation. In these training records, preceding sentences are facts and
// the final sentence is the query shared across counterfactual worlds.
func counterfactualQueryKey(row DialogExample) string {
	question := row.Question
	if question == "" {
		for _, message := range row.Messages {
			if message.Role == "user" {
				question = message.Content
				break
			}
		}
	}
	if index := strings.LastIndex(question, "。"); index >= 0 {
		question = question[index+len("。"):]
	}
	return strings.TrimSpace(question)
}

func buildChatCounterfactualPairs(rows []DialogExample) (counterfactualPairGroups, []string, map[string][]string, error) {
	pairs := counterfactualPairGroups{}
	categorySet := map[string]bool{}
	for index, row := range rows {
		if row.Category == "" || row.Answer == "" {
			return nil, nil, nil, fmt.Errorf("example %s requires category and answer metadata for paired sampling", row.ID)
		}
		if len(row.Messages) == 0 || row.Messages[0].Role != "user" {
			return nil, nil, nil, fmt.Errorf("example %s requires a user message for paired sampling", row.ID)
		}
		if row.Question != "" && row.Question != row.Messages[0].Content {
			return nil, nil, nil, fmt.Errorf("example %s question metadata does not match its user message", row.ID)
		}
		query := counterfactualQueryKey(row)
		if query == "" {
			return nil, nil, nil, fmt.Errorf("example %s has no final query for paired sampling", row.ID)
		}
		categorySet[row.Category] = true
		if pairs[row.Category] == nil {
			pairs[row.Category] = map[string]map[string][]int{}
		}
		if pairs[row.Category][query] == nil {
			pairs[row.Category][query] = map[string][]int{}
		}
		pairs[row.Category][query][row.Answer] = append(pairs[row.Category][query][row.Answer], index)
	}
	categoryNames := make([]string, 0, len(categorySet))
	questionNames := map[string][]string{}
	for category := range categorySet {
		categoryNames = append(categoryNames, category)
		for question, labels := range pairs[category] {
			if len(labels) < 2 {
				delete(pairs[category], question)
			}
		}
		if len(pairs[category]) == 0 {
			return nil, nil, nil, fmt.Errorf("category %s has no question with opposing labels", category)
		}
		for question := range pairs[category] {
			questionNames[category] = append(questionNames[category], question)
		}
		sort.Strings(questionNames[category])
	}
	sort.Strings(categoryNames)
	return pairs, categoryNames, questionNames, nil
}

func countCounterfactualQuestionPairs(names map[string][]string) int {
	count := 0
	for _, questions := range names {
		count += len(questions)
	}
	return count
}

func countCounterfactualTriplets(names map[string][]string) int {
	count := 0
	for _, questions := range names {
		count += len(questions)
	}
	return count
}

func sampleChatCounterfactualPair(rng *rand.Rand, pairs counterfactualPairGroups, categoryNames []string, questionNames map[string][]string) (int, int) {
	category := categoryNames[rng.Intn(len(categoryNames))]
	question := questionNames[category][rng.Intn(len(questionNames[category]))]
	labels := make([]string, 0, len(pairs[category][question]))
	for label := range pairs[category][question] {
		labels = append(labels, label)
	}
	sort.Strings(labels)
	first := rng.Intn(len(labels))
	second := rng.Intn(len(labels) - 1)
	if second >= first {
		second++
	}
	left := pairs[category][question][labels[first]]
	right := pairs[category][question][labels[second]]
	return left[rng.Intn(len(left))], right[rng.Intn(len(right))]
}

func replayChatCounterfactualPairs(rng *rand.Rand, pairs counterfactualPairGroups, categoryNames []string, questionNames map[string][]string, step, batch int) {
	for update := 0; update < step; update++ {
		for i := 0; i < batch; i += 2 {
			sampleChatCounterfactualPair(rng, pairs, categoryNames, questionNames)
		}
	}
}

func sampleChatTrainingIndexByCounterfactualGroup(rng *rand.Rand, categories map[string]map[string][]int, categoryNames []string, groupNames map[string][]string) int {
	category := categoryNames[rng.Intn(len(categoryNames))]
	groups := categories[category]
	group := groups[groupNames[category][rng.Intn(len(groupNames[category]))]]
	return group[rng.Intn(len(group))]
}

func countCounterfactualGroups(names map[string][]string) int {
	count := 0
	for _, groups := range names {
		count += len(groups)
	}
	return count
}

func replayChatTrainingSamples(rng *rand.Rand, groups map[string][]int, names []string, step, batch int) {
	// Replay Intn with the original bounds rather than skipping a fixed number
	// of underlying draws, since rejection sampling can consume extra draws.
	for update := 0; update < step; update++ {
		for i := 0; i < batch; i++ {
			sampleChatTrainingIndex(rng, groups, names)
		}
	}
}

func replayChatTrainingSamplesByCounterfactualGroup(rng *rand.Rand, groups map[string]map[string][]int, categoryNames []string, groupNames map[string][]string, step, batch int) {
	for update := 0; update < step; update++ {
		for i := 0; i < batch; i++ {
			sampleChatTrainingIndexByCounterfactualGroup(rng, groups, categoryNames, groupNames)
		}
	}
}

func chatTrainingStatePath(checkpointPath string) string { return checkpointPath + ".adam.json" }

func resolvedTrainingPath(path string) string {
	base, err := filepath.Abs(path)
	if err != nil {
		return path
	}
	// Resolve the longest existing ancestor so new outputs under aliased
	// directories also compare as the same path.
	var suffix string
	for {
		resolved, err := filepath.EvalSymlinks(base)
		if err == nil {
			return filepath.Join(resolved, suffix)
		}
		parent := filepath.Dir(base)
		if parent == base {
			return path
		}
		suffix = filepath.Join(filepath.Base(base), suffix)
		base = parent
	}
}

func sameChatTrainingPath(a, b string) bool {
	return sameFilePath(a, b) || sameFilePath(resolvedTrainingPath(a), resolvedTrainingPath(b))
}

func checkChatTrainingOutputs(path string, saveState bool, protected []string) error {
	paths := []string{path}
	if saveState {
		statePath := chatTrainingStatePath(path)
		if sameChatTrainingPath(path, statePath) {
			return fmt.Errorf("training state %q would overwrite checkpoint %q", statePath, path)
		}
		paths = append(paths, statePath)
	}
	for _, output := range paths {
		for _, input := range protected {
			if input != "" && sameChatTrainingPath(output, input) {
				return fmt.Errorf("training output %q would overwrite %q", output, input)
			}
		}
		info, err := os.Stat(output)
		if err != nil && !os.IsNotExist(err) {
			return err
		}
		if err == nil && !info.Mode().IsRegular() {
			return fmt.Errorf("training output %q is not a regular file", output)
		}
	}
	return nil
}

func saveChatTrainingPair(path string, m *GPT, tok *Tokenizer, opt *Adam, options chatTrainingOptions) error {
	state := chatTrainingState{chatTrainingOptions: options, Step: opt.step, M: opt.m, V: opt.v}
	if err := state.validateMoments(len(m.Parameters)); err != nil {
		return err
	}
	dir := filepath.Dir(path)
	if err := os.MkdirAll(dir, 0755); err != nil {
		return err
	}
	modelFile, err := os.CreateTemp(dir, ".tinygpt-model-*")
	if err != nil {
		return err
	}
	defer os.Remove(modelFile.Name())
	if err = modelFile.Close(); err != nil {
		return err
	}
	if err = SaveCheckpoint(modelFile.Name(), m, tok); err != nil {
		return err
	}
	state.CheckpointSHA, err = trainingFileDigest(modelFile.Name())
	if err != nil {
		return err
	}
	payload, err := json.Marshal(state)
	if err != nil {
		return err
	}
	envelope := chatTrainingEnvelope{Version: chatTrainingStateVersion, PayloadSHA: trainingDigest(payload), Payload: payload}
	stateFile, err := os.CreateTemp(dir, ".tinygpt-training-state-*")
	if err != nil {
		return err
	}
	defer os.Remove(stateFile.Name())
	encodeErr := json.NewEncoder(stateFile).Encode(envelope)
	closeErr := stateFile.Close()
	if encodeErr != nil {
		return encodeErr
	}
	if closeErr != nil {
		return closeErr
	}
	return publishChatTrainingPair(path, modelFile.Name(), stateFile.Name())
}

func publishChatTrainingPair(path, stagedModel, stagedState string) (err error) {
	statePath := chatTrainingStatePath(path)
	// Two concurrent publishers must not interleave the two renames.
	lock := statePath + ".lock"
	if err = os.Mkdir(lock, 0700); err != nil {
		return fmt.Errorf("acquiring training-state publish lock %q: %w", lock, err)
	}
	defer func() {
		if unlockErr := os.Remove(lock); unlockErr != nil && err == nil {
			err = fmt.Errorf("releasing training-state publish lock %q: %w", lock, unlockErr)
		}
	}()
	if err = os.Rename(stagedModel, path); err != nil {
		return err
	}
	// If publishing the companion fails after the checkpoint rename, a stale
	// companion cannot resume the new checkpoint because its SHA256 differs.
	return os.Rename(stagedState, statePath)
}

func trainingFileDigest(path string) (string, error) {
	file, err := os.Open(path)
	if err != nil {
		return "", err
	}
	defer file.Close()
	digest := sha256.New()
	if _, err = io.Copy(digest, file); err != nil {
		return "", err
	}
	return fmt.Sprintf("%x", digest.Sum(nil)), nil
}
