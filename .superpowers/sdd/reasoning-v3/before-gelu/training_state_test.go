package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"math/rand"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"
)

type continuationFixture struct {
	dir, train, persona, base string
}

func newContinuationFixture(t *testing.T) continuationFixture {
	t.Helper()
	f := continuationFixture{dir: t.TempDir()}
	f.train, f.persona, f.base = f.path("train.jsonl"), f.path("persona.json"), f.path("base.json")
	p := Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "家长"}
	payload, err := json.Marshal(p)
	if err != nil {
		t.Fatal(err)
	}
	writeContinuationFile(t, f.persona, payload)
	var rows bytes.Buffer
	encoder := json.NewEncoder(&rows)
	for i, category := range []string{"z", "a", "a", "z", "a"} {
		err = encoder.Encode(DialogExample{ID: fmt.Sprint(i), Category: category, Messages: []Message{
			{"user", "第" + fmt.Sprint(i) + "题🧩"},
			{"assistant", "；答案：" + fmt.Sprint(i) + "好"},
		}})
		if err != nil {
			t.Fatal(err)
		}
	}
	writeContinuationFile(t, f.train, rows.Bytes())
	legacy := NewTokenizer(p.Prefix() + "问：答：；答案：第题好\n�")
	tok, err := protocolTokenizer(legacy)
	if err != nil {
		t.Fatal(err)
	}
	m, err := NewGPT(Config{VocabSize: tok.Size(), Context: 4096, Dim: 4, Heads: 4, Layers: 1, Fused: true}, 5)
	if err != nil {
		t.Fatal(err)
	}
	if err = SaveCheckpoint(f.base, m, tok); err != nil {
		t.Fatal(err)
	}
	return f
}

func (f continuationFixture) path(name string) string { return filepath.Join(f.dir, name) }

func (f continuationFixture) args(out string, steps int, extra ...string) []string {
	return append([]string{
		"-data", f.train, "-persona", f.persona, "-init", f.base, "-tokenizer-from-init",
		"-dim", "4", "-layers", "1", "-batch", "3", "-workers", "2", "-seed", "0",
		"-lr", "0.002", "-final-answer-weight", "3", "-loss-samples", "1",
		"-save-every", "0", "-out", out, "-steps", fmt.Sprint(steps),
	}, extra...)
}

func readContinuationFile(t *testing.T, path string) []byte {
	t.Helper()
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	return data
}

func writeContinuationFile(t *testing.T, path string, data []byte) {
	t.Helper()
	if err := os.WriteFile(path, data, 0600); err != nil {
		t.Fatal(err)
	}
}

func runContinuation(t *testing.T, args []string) {
	t.Helper()
	if err := trainChatCommand(args); err != nil {
		t.Fatal(err)
	}
}

func TestTrainChatStateExactContinuation(t *testing.T) {
	f := newContinuationFixture(t)
	full, first, resumed := f.path("full.json"), f.path("first.json"), f.path("resumed.json")
	runContinuation(t, f.args(full, 4, "-save-state", "-save-every", "3"))
	runContinuation(t, f.args(first, 2, "-save-state", "-save-every", "1"))
	runContinuation(t, f.args(resumed, 2, "-init", first, "-resume-state", first+".adam.json",
		"-save-state", "-save-every", "3", "-loss-samples", "2", "-log-every", "1"))
	for _, comparison := range [][2]string{
		{full, resumed}, {full + ".adam.json", resumed + ".adam.json"},
		{f.path("full-step000003.json"), f.path("resumed-step000003.json")},
		{f.path("full-step000003.json.adam.json"), f.path("resumed-step000003.json.adam.json")},
	} {
		if !bytes.Equal(readContinuationFile(t, comparison[0]), readContinuationFile(t, comparison[1])) {
			t.Errorf("different weights or training state for %s and %s", comparison[0], comparison[1])
		}
	}
	readContinuationFile(t, f.path("first-step000001.json.adam.json"))
	_, tok, err := LoadCheckpoint(resumed)
	if err != nil || !tok.ByteFallback {
		t.Fatalf("expected v2 tokenizer from resumed model, got %v", err)
	}
	restored, err := readChatTrainingState(resumed + ".adam.json")
	if err != nil {
		t.Fatal(err)
	}
	if restored.Step != 4 {
		t.Fatalf("expected global step 4, got %d", restored.Step)
	}
	groups := map[string][]int{"a": {1, 2, 4}, "z": {0, 3}}
	names := []string{"a", "z"}
	original := rand.New(rand.NewSource(0))
	legacyNext := func() int {
		group := groups[names[original.Intn(len(names))]]
		return group[original.Intn(len(group))]
	}
	for range 4 * 3 {
		legacyNext()
	}
	next := rand.New(rand.NewSource(restored.Seed))
	replayChatTrainingSamples(next, groups, names, restored.Step, restored.Batch)
	for range 3 {
		if got, want := sampleChatTrainingIndex(next, groups, names), legacyNext(); got != want {
			t.Fatalf("next sampled row changed: wanted %d, got %d", want, got)
		}
	}

	// A second resume exercises the sample selected immediately after the matching step 4.
	// Each row has a distinct input and supervised answer, and the batch changes between steps.
	fullNext, resumedNext := f.path("full-next.json"), f.path("resume-next.json")
	runContinuation(t, f.args(fullNext, 5, "-save-state"))
	runContinuation(t, f.args(resumedNext, 1, "-init", resumed, "-resume-state", resumed+".adam.json", "-save-state"))
	if !bytes.Equal(readContinuationFile(t, fullNext), readContinuationFile(t, resumedNext)) ||
		!bytes.Equal(readContinuationFile(t, fullNext+".adam.json"), readContinuationFile(t, resumedNext+".adam.json")) {
		t.Fatal("the next selected batch diverged")
	}

	plain := f.path("plain.json")
	runContinuation(t, f.args(plain, 4))
	if !bytes.Equal(readContinuationFile(t, full), readContinuationFile(t, plain)) {
		t.Fatal("opting into state changed training weights")
	}
	if _, err := os.Stat(plain + ".adam.json"); !os.IsNotExist(err) {
		t.Fatalf("default training should not write state, stat result %v", err)
	}
	resumeOnly := f.path("resume-only.json")
	runContinuation(t, f.args(resumeOnly, 2, "-init", first, "-resume-state", first+".adam.json"))
	if _, err := os.Stat(resumeOnly + ".adam.json"); !os.IsNotExist(err) {
		t.Fatalf("resume should not imply saving state, stat result %v", err)
	}
	if !bytes.Equal(readContinuationFile(t, full), readContinuationFile(t, resumeOnly)) {
		t.Fatal("resume-only weights diverged")
	}
	warmStart := f.path("warm-start.json")
	runContinuation(t, f.args(warmStart, 2, "-init", first))
	if bytes.Equal(readContinuationFile(t, full), readContinuationFile(t, warmStart)) {
		t.Fatal("plain -init unexpectedly restored Adam and sampler")
	}
}

func TestTrainChatStateRejectsMismatchedInputs(t *testing.T) {
	f := newContinuationFixture(t)
	first := f.path("first.json")
	runContinuation(t, f.args(first, 1, "-save-state"))
	statePath := first + ".adam.json"
	otherData, otherPersona, changedModel, changedTok := f.path("other.jsonl"), f.path("other-persona.json"), f.path("changed.json"), f.path("changed-tok.json")
	writeContinuationFile(t, otherData, append(readContinuationFile(t, f.train), '\n'))
	writeContinuationFile(t, otherPersona, append(readContinuationFile(t, f.persona), '\n'))
	writeContinuationFile(t, changedModel, append(readContinuationFile(t, first), '\n'))
	model, tok, err := LoadCheckpoint(first)
	if err != nil {
		t.Fatal(err)
	}
	chars := slices.Clone(tok.Chars)
	chars[0], chars[1] = chars[1], chars[0]
	moved, err := tokenizerFromVocabulary(string(chars))
	if err != nil {
		t.Fatal(err)
	}
	moved.ByteFallback = tok.ByteFallback
	if err = SaveCheckpoint(changedTok, model, moved); err != nil {
		t.Fatal(err)
	}
	for _, tc := range []struct {
		name, want string
		extra      []string
	}{
		{"dataset", "dataset_sha256", []string{"-data", otherData}},
		{"persona", "persona_sha256", []string{"-persona", otherPersona}},
		{"seed", "seed", []string{"-seed", "1"}},
		{"batch", "batch", []string{"-batch", "4"}},
		{"workers", "workers", []string{"-workers", "1"}},
		{"learning-rate", "lr", []string{"-lr", "0.003"}},
		{"final-answer-weight", "final_answer_weight", []string{"-final-answer-weight", "2"}},
		{"model-bytes", "checkpoint SHA256", []string{"-init", changedModel}},
		{"token-order", "checkpoint SHA256", []string{"-init", changedTok}},
		{"config", "config/vocabulary", []string{"-dim", "8"}},
		{"grow-layer", "-grow-layer", []string{"-grow-layer"}},
		{"missing-init", "requires -init", []string{"-init", ""}},
		{"missing-tokenizer", "requires -init and -tokenizer-from-init", []string{"-tokenizer-from-init=false"}},
		{"empty-resume", "requires a path", []string{"-resume-state", ""}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			out := f.path("reject-" + tc.name + ".json")
			args := f.args(out, 1, "-init", first, "-resume-state", statePath)
			err := trainChatCommand(append(args, tc.extra...))
			if err == nil || !strings.Contains(err.Error(), tc.want) {
				t.Fatalf("wanted %q error, got %v", tc.want, err)
			}
			if _, err := os.Stat(out); !os.IsNotExist(err) {
				t.Fatalf("failed resume wrote output, stat result %v", err)
			}
		})
	}
}

func TestTrainChatStateRejectsCorruptFormat(t *testing.T) {
	f := newContinuationFixture(t)
	first := f.path("first.json")
	runContinuation(t, f.args(first, 1, "-save-state"))
	raw := readContinuationFile(t, first+".adam.json")
	for _, tc := range []struct {
		name, field, value, want string
		envelope, repairDigest   bool
	}{
		{name: "version", field: "version", value: "999", want: "unsupported training-state version", envelope: true},
		{name: "checksum", field: "m", value: "[1]", want: "payload SHA256", repairDigest: false},
		{name: "mismatch-count", field: "m", value: "[1]", want: "moment count", repairDigest: true},
		{name: "nonfinite", field: "m", value: "[1e999]", want: "m:", repairDigest: true},
		{name: "null", field: "m", value: "[null]", want: "null", repairDigest: true},
		{name: "negative-variance", field: "v", value: "$NEGATIVE_VARIANCE", want: "negative second moment", repairDigest: true},
		{name: "invalid-step", field: "step", value: "0", want: "invalid training step", repairDigest: true},
		{name: "overflow", field: "step", value: "9223372036854775807", want: "step", repairDigest: true},
		{name: "invalid-lr", field: "lr", value: "0", want: "learning rate", repairDigest: true},
		{name: "missing-seed", field: "seed", want: "missing field", repairDigest: true},
		{name: "unknown-field", field: "Step", value: "1", want: "unknown field", repairDigest: true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			var envelope map[string]json.RawMessage
			if err := json.Unmarshal(raw, &envelope); err != nil {
				t.Fatal(err)
			}
			if tc.envelope {
				envelope[tc.field] = json.RawMessage(tc.value)
			} else {
				var payload map[string]json.RawMessage
				if err := json.Unmarshal(envelope["payload"], &payload); err != nil {
					t.Fatal(err)
				}
				switch tc.value {
				case "":
					delete(payload, tc.field)
				case "$NEGATIVE_VARIANCE":
					var variances []float64
					if err := json.Unmarshal(payload["v"], &variances); err != nil {
						t.Fatal(err)
					}
					variances[0] = -1
					updated, err := json.Marshal(variances)
					if err != nil {
						t.Fatal(err)
					}
					payload[tc.field] = updated
				default:
					payload[tc.field] = json.RawMessage(tc.value)
				}
				updated, err := json.Marshal(payload)
				if err != nil {
					t.Fatal(err)
				}
				envelope["payload"] = updated
				if tc.repairDigest {
					envelope["payload_sha256"] = json.RawMessage(fmt.Sprintf("\"%x\"", sha256.Sum256(updated)))
				}
			}
			updated, err := json.Marshal(envelope)
			if err != nil {
				t.Fatal(err)
			}
			corrupt := f.path("corrupt.adam.json")
			writeContinuationFile(t, corrupt, updated)
			err = trainChatCommand(f.args(f.path("out.json"), 1, "-init", first, "-resume-state", corrupt))
			if err == nil || !strings.Contains(err.Error(), tc.want) {
				t.Fatalf("wanted %q error, got %v", tc.want, err)
			}
		})
	}
}

func TestTrainChatStateProtectsInputPaths(t *testing.T) {
	f := newContinuationFixture(t)
	out := f.path("model.json")
	sidecar := out + ".adam.json"
	rows := readContinuationFile(t, f.train)
	writeContinuationFile(t, sidecar, rows)
	err := trainChatCommand(f.args(out, 1, "-save-state", "-data", sidecar))
	if err == nil || !strings.Contains(err.Error(), "overwrite") {
		t.Fatalf("state sidecar could overwrite dataset, got %v", err)
	}
	if !bytes.Equal(readContinuationFile(t, sidecar), rows) {
		t.Fatal("dataset was overwritten")
	}
	out = f.path("hardlink-model.json")
	sidecar = out + ".adam.json"
	if err = os.Link(f.persona, sidecar); err != nil {
		t.Fatal(err)
	}
	persona := readContinuationFile(t, f.persona)
	err = trainChatCommand(f.args(out, 1, "-save-state"))
	if err == nil || !strings.Contains(err.Error(), "overwrite") {
		t.Fatalf("state sidecar could alias persona, got %v", err)
	}
	if !bytes.Equal(readContinuationFile(t, f.persona), persona) {
		t.Fatal("persona was overwritten")
	}

	out = f.path("snapshot.json")
	snapshotState := f.path("snapshot-step000001.json.adam.json")
	init := readContinuationFile(t, f.base)
	writeContinuationFile(t, snapshotState, init)
	err = trainChatCommand(f.args(out, 2, "-init", snapshotState, "-save-state", "-save-every", "1"))
	if err == nil || !strings.Contains(err.Error(), "overwrite") {
		t.Fatalf("snapshot sidecar could overwrite initializer, got %v", err)
	}
	if !bytes.Equal(readContinuationFile(t, snapshotState), init) {
		t.Fatal("initializer was overwritten")
	}
	if _, err = os.Stat(f.path("snapshot-step000001.json")); !os.IsNotExist(err) {
		t.Fatalf("colliding snapshot wrote output, stat result %v", err)
	}
}

func TestTrainChatStateSaveFailurePreservesCheckpoint(t *testing.T) {
	f := newContinuationFixture(t)
	out := f.path("model.json")
	before := readContinuationFile(t, f.base)
	writeContinuationFile(t, out, before)
	sidecar := out + ".adam.json"
	if err := os.Mkdir(sidecar, 0700); err != nil {
		t.Fatal(err)
	}
	err := trainChatCommand(f.args(out, 1, "-save-state"))
	if err == nil || !strings.Contains(err.Error(), "not a regular file") {
		t.Fatalf("wanted explicit sidecar write failure, got %v", err)
	}
	if !bytes.Equal(before, readContinuationFile(t, out)) {
		t.Fatal("sidecar staging failure overwrote previous checkpoint")
	}

	other := f.path("locked.json")
	writeContinuationFile(t, other, before)
	lock := other + ".adam.json.lock"
	writeContinuationFile(t, lock, []byte("another publisher"))
	err = trainChatCommand(f.args(other, 1, "-save-state"))
	if err == nil || !strings.Contains(err.Error(), "publish lock") {
		t.Fatalf("wanted explicit publish conflict, got %v", err)
	}
	if !bytes.Equal(before, readContinuationFile(t, other)) || string(readContinuationFile(t, lock)) != "another publisher" {
		t.Fatal("publish conflict overwrote existing artifacts")
	}
}
