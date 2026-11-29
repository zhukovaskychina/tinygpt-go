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
)

// Bump the format version if the sampler, parameter order, or Adam update
// semantics change. A version also fixes the interpretation of the saved step.
const chatTrainingStateVersion = 2

type chatTrainingOptions struct {
	DatasetSHA        string  `json:"dataset_sha256"`
	PersonaSHA        string  `json:"persona_sha256"`
	Seed              int64   `json:"seed"`
	Batch             int     `json:"batch"`
	Workers           int     `json:"workers"`
	FinalAnswerWeight float64 `json:"final_answer_weight"`
	LR                float64 `json:"lr"`
	DecisionLossShare float64 `json:"decision_loss_share"`
	TraceLossProfile  string  `json:"trace_loss_profile,omitempty"`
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
	if envelope.Version != 1 && envelope.Version != chatTrainingStateVersion && envelope.Version != 3 {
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
	if envelope.Version == 3 {
		fields["trace_loss_profile"] = &s.TraceLossProfile
	}
	if err := decodeTrainingObject(envelope.Payload, fields); err != nil {
		return nil, err
	}
	if !finite(s.DecisionLossShare) || s.DecisionLossShare < 0 || s.DecisionLossShare >= 1 {
		return nil, fmt.Errorf("invalid training-state decision loss share")
	}
	if envelope.Version == 3 && (s.TraceLossProfile != balancedTraceProfile || s.DecisionLossShare != 0 || s.FinalAnswerWeight != 1) {
		return nil, fmt.Errorf("invalid training-state trace loss profile")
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

func replayChatTrainingSamples(rng *rand.Rand, groups map[string][]int, names []string, step, batch int) {
	// Replay Intn with the original bounds rather than skipping a fixed number
	// of underlying draws, since rejection sampling can consume extra draws.
	for update := 0; update < step; update++ {
		for i := 0; i < batch; i++ {
			sampleChatTrainingIndex(rng, groups, names)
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
	if options.TraceLossProfile != "" {
		envelope.Version = 3
	}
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
