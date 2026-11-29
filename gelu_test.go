package main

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
)

func TestGELULegacyGolden(t *testing.T) {
	// Bitwise reference generated from the pre-GELU source with this toolchain.
	if runtime.GOOS != "windows" || runtime.GOARCH != "amd64" || runtime.Version() != "go1.27.2" {
		t.Skip("bitwise pre-GELU reference uses Windows amd64 Go 1.27.2")
	}
	f := newContinuationFixture(t)
	for _, mode := range []struct {
		fallback, alibi bool
		hash            string
	}{
		{false, false, "50c025082d798338c7ca8349cc1854c237b116e7f36e536627de5c73474cbde6"},
		{true, false, "27321b8bbb7101d882e1f0dbced14ce9850046b16b929eb4731109654ab6d81a"},
		{false, true, "d915217e296d5f3d203f98c660c24b0fa7b78ce550674db84a27bb6b7c5bec44"},
		{true, true, "f7580451d1d3c3fa1538a488cc00b59ee083cb4511af666b9c5fc5e0a53cd8cb"},
	} {
		tok := NewTokenizer("甲乙")
		tok.ByteFallback = mode.fallback
		c := Config{VocabSize: tok.Size(), Context: 4, Dim: 4, Heads: 2, Layers: 1, Fused: true, ALiBi: mode.alibi}
		m, err := NewGPT(c, 89)
		if err != nil {
			t.Fatal(err)
		}
		data, err := checkpointBytes(m, tok)
		if err != nil {
			t.Fatal(err)
		}
		if got := trainingDigest(data); got != mode.hash {
			t.Fatalf("legacy checkpoint changed at fallback=%v ALiBi=%v: %s", mode.fallback, mode.alibi, got)
		}
	}
	out := f.path("old-relu.json")
	runContinuation(t, f.args(out, 4, "-save-state"))
	if got := trainingDigest(readContinuationFile(t, out)); got != "1b449e388d556145e51e7ef9cb7f43fd4f2d565faa6dd2c3d85d4dc9e33dfc5a" {
		t.Fatalf("legacy ReLU trajectory changed: %s", got)
	}
	if got := trainingDigest(readContinuationFile(t, out+".adam.json")); got != "44ff61c555a29f4cb4d8d0477460fe5d66325f0ea7e92022412926403a54eaeb" {
		t.Fatalf("legacy Adam state changed: %s", got)
	}
}

func TestGELUExactValueAndDerivative(t *testing.T) {
	for _, tc := range []struct{ x, y, derivative float64 }{
		{-math.MaxFloat64, 0, 0},
		{-1, -0.15865525393145707, -0.0833154705876863},
		{0, 0, 0.5},
		{1, 0.8413447460685429, 1.0833154705876864},
		{math.MaxFloat64, math.MaxFloat64, 1},
	} {
		x, tape := &Value{Data: tc.x}, &Tape{}
		y := tape.GELU(x)
		tape.Backward(y)
		if !finite(y.Data) || !finite(x.Grad) ||
			math.Abs(y.Data-tc.y) > 1e-15 || math.Abs(x.Grad-tc.derivative) > 1e-15 {
			t.Fatalf("GELU(%g)=%g derivative=%g, want %g derivative=%g", tc.x, y.Data, x.Grad, tc.y, tc.derivative)
		}
	}
	const eps = 1e-5
	for _, value := range []float64{-4, -2, -0.25, 0, 0.25, 2, 4} {
		x, tape := &Value{Data: value}, &Tape{}
		tape.Backward(tape.GELU(x))
		high := (&Tape{}).GELU(&Value{Data: value + eps}).Data
		low := (&Tape{}).GELU(&Value{Data: value - eps}).Data
		if diff := (high - low) / (2 * eps); math.Abs(x.Grad-diff) > 1e-9 {
			t.Fatalf("x=%g analytic=%g finite difference=%g", value, x.Grad, diff)
		}
	}
}

func geluTestModel(t *testing.T, c Config, seed int64) *GPT {
	t.Helper()
	m, err := NewGPT(c, seed)
	if err != nil {
		t.Fatal(err)
	}
	return m
}

func geluTestForward(t *testing.T, m *GPT, tape *Tape, ids []int) matrix {
	t.Helper()
	logits, err := m.Forward(tape, ids)
	if err != nil {
		t.Fatal(err)
	}
	return logits
}

func TestGELUFullFusedAndKVGradientParity(t *testing.T) {
	for _, alibi := range []bool{false, true} {
		t.Run(fmt.Sprintf("alibi=%t", alibi), func(t *testing.T) {
			c := Config{VocabSize: 7, Context: 8, Dim: 6, Heads: 3, Layers: 2, ALiBi: alibi, GELU: true}
			scalar := geluTestModel(t, c, 17)
			c.Fused = true
			fused := geluTestModel(t, c, 17)
			reluConfig := c
			reluConfig.GELU = false
			relu := geluTestModel(t, reluConfig, 17)
			if len(scalar.Parameters) != len(fused.Parameters) || len(fused.Parameters) != len(relu.Parameters) {
				t.Fatal("activation changed parameter count")
			}
			for i, p := range fused.Parameters {
				if math.Float64bits(p.Data) != math.Float64bits(relu.Parameters[i].Data) {
					t.Fatalf("activation changed initialization at parameter %d", i)
				}
			}
			ids, targets := []int{BOS, 2, 3, 2, 4}, []int{2, 3, 2, 4, EOS}
			ta, tb := &Tape{}, &Tape{}
			x, y := geluTestForward(t, scalar, ta, ids), geluTestForward(t, fused, tb, ids)
			z := geluTestForward(t, relu, &Tape{}, ids)
			cache, different := newDecoder(fused), false
			for i, id := range ids {
				got, err := cache.next(id)
				if err != nil {
					t.Fatal(err)
				}
				for j, kv := range got {
					want := y[i][j].Data
					if !finite(kv) || !finite(want) || !finite(x[i][j].Data) ||
						math.Abs(x[i][j].Data-want) > 1e-10 || math.Abs(kv-want) > 1e-10 {
						t.Fatalf("position %d, token %d: scalar=%g fused=%g KV=%g", i, j, x[i][j].Data, want, kv)
					}
					different = different || math.Abs(z[i][j].Data-want) > 1e-6
				}
			}
			if !different {
				t.Fatal("GELU and ReLU logits did not differ with the same weights")
			}
			ta.Backward(sequenceLoss(ta, x, targets))
			tb.Backward(sequenceLoss(tb, y, targets))
			for i, p := range fused.Parameters {
				if got := scalar.Parameters[i].Grad; !finite(got) || !finite(p.Grad) || math.Abs(got-p.Grad) > 1e-9 {
					t.Fatalf("parameter %d: scalar grad=%g fused grad=%g", i, got, p.Grad)
				}
			}
			probes := map[string]*Value{
				"repeated embedding": fused.token[2][0], "attention": fused.blocks[0].q[1][2],
				"FFN up": fused.blocks[0].fc[0][0], "FFN down": fused.blocks[1].proj[0][0],
				"normalization": fused.finalGamma[0], "output": fused.head[0][2],
			}
			const eps = 1e-5
			loss := func() float64 {
				tape := &Tape{}
				return sequenceLoss(tape, geluTestForward(t, fused, tape, ids), targets).Data
			}
			for name, p := range probes {
				original := p.Data
				p.Data = original + eps
				high := loss()
				p.Data = original - eps
				low := loss()
				p.Data = original
				if diff := (high - low) / (2 * eps); !finite(diff) || math.Abs(p.Grad-diff) > 1e-7 {
					t.Fatalf("%s: analytic=%g finite difference=%g", name, p.Grad, diff)
				}
			}
		})
	}
}

func TestGELU4096ContextAndRollingCache(t *testing.T) {
	c := Config{VocabSize: 5, Context: 4096, Dim: 2, Heads: 1, Layers: 1, Fused: true, GELU: true}
	m := geluTestModel(t, c, 42)
	cache := newDecoder(m)
	ids := make([]int, c.Context)
	var last []float64
	var err error
	for i := range ids {
		ids[i] = 2 + i%3
		last, err = cache.next(ids[i])
		if err != nil {
			t.Fatal(err)
		}
	}
	mask := make([]bool, c.Context)
	mask[len(mask)-1] = true
	full, err := m.ForwardMasked(&Tape{}, ids, mask)
	if err != nil {
		t.Fatal(err)
	}
	for i, v := range full[len(ids)-1] {
		if !finite(last[i]) || !finite(v.Data) || math.Abs(last[i]-v.Data) > 1e-9 {
			t.Fatalf("4096 logit %d differs: %g != %g", i, last[i], v.Data)
		}
	}
	if _, err := cache.next(2); err == nil {
		t.Fatal("KV accepted a 4097th position")
	}
	if _, err := m.Forward(&Tape{}, append(ids, 2)); err == nil {
		t.Fatal("full forward accepted 4097 positions")
	}
	c.Context++
	if _, err := NewGPT(c, 42); err == nil {
		t.Fatal("GELU config accepted context >4096")
	}

	c.Context, c.Dim, c.Heads, c.Layers = 4, 8, 2, 2
	m = geluTestModel(t, c, 13)
	// Avoid early EOS so the test actually exercises repeated cache rebuilds.
	m.finalBeta[0].Data = 10
	m.head[0][EOS].Data = -10
	initial := []int{BOS, 2, 3}
	want := slices.Clone(initial)
	for range 12 {
		window := want[max(0, len(want)-c.Context):]
		logits := geluTestForward(t, m, &Tape{}, window)
		row := logits[len(logits)-1]
		next := EOS
		for i := EOS + 1; i < len(row); i++ {
			if row[i].Data > row[next].Data {
				next = i
			}
		}
		if next == EOS {
			t.Fatal("rolling fixture stopped before exercising all windows")
		}
		want = append(want, next)
	}
	got, err := decodeIDs(m, initial, 12, 1, 42, -1, true)
	if err != nil || !slices.Equal(got, want) {
		t.Fatalf("rolling KV got %v, want %v, err=%v", got, want, err)
	}
}

func TestGELUCheckpointModesAndVersions(t *testing.T) {
	for _, mode := range []struct {
		fallback, alibi bool
		legacyVersion   int
	}{
		{false, false, 1}, {true, false, 2}, {false, true, 3}, {true, true, 3},
	} {
		t.Run(fmt.Sprintf("fallback=%t/alibi=%t", mode.fallback, mode.alibi), func(t *testing.T) {
			tok := NewTokenizer("甲乙")
			tok.ByteFallback = mode.fallback
			c := Config{VocabSize: tok.Size(), Context: 8, Dim: 4, Heads: 2, Layers: 1, Fused: true, ALiBi: mode.alibi}
			m := geluTestModel(t, c, 19)
			old, err := checkpointBytes(m, tok)
			if err != nil {
				t.Fatal(err)
			}
			var legacy checkpoint
			if err := json.Unmarshal(old, &legacy); err != nil || legacy.Version != mode.legacyVersion || bytes.Contains(old, []byte(`"gelu"`)) {
				t.Fatalf("unexpected legacy encoding: version=%d err=%v", legacy.Version, err)
			}
			if _, _, err := loadCheckpointBytes(old); err != nil {
				t.Fatal(err)
			}
			m.Config.GELU = true
			next, err := checkpointBytes(m, tok)
			if err != nil {
				t.Fatal(err)
			}
			var current checkpoint
			if err := json.Unmarshal(next, &current); err != nil || current.Version != 4 || !current.Config.GELU {
				t.Fatalf("GELU did not save as v4: version=%d flag=%t err=%v", current.Version, current.Config.GELU, err)
			}
			if !slices.Equal(legacy.Weights, current.Weights) {
				t.Fatal("changing activation altered serialized weights")
			}
			loaded, restored, err := loadCheckpointBytes(next)
			if err != nil || loaded.Config != m.Config || !sameTokenizer(restored, tok) {
				t.Fatalf("v4 roundtrip failed: %v", err)
			}
			if mode.fallback {
				const text = "甲 A🙂"
				ids, err := restored.Encode(text)
				if err != nil {
					t.Fatal(err)
				}
				if decoded, err := restored.DecodeStrict(ids); err != nil || decoded != text {
					t.Fatalf("v4 fallback decoded %q: %v", decoded, err)
				}
			}
			// Use otherwise-canonical legacy metadata so activation is the only mismatch.
			legacy.Config.GELU = true
			invalidLegacy, _ := json.Marshal(legacy)
			if _, _, err := loadCheckpointBytes(invalidLegacy); err == nil {
				t.Fatalf("v%d accepted an active GELU flag", legacy.Version)
			}
			maskedLegacy := bytes.Replace(invalidLegacy, []byte(`"gelu":true`), []byte(`"gelu":true,"GELU":false`), 1)
			if _, _, err := loadCheckpointBytes(maskedLegacy); err == nil {
				t.Fatalf("v%d let a case alias mask the active GELU flag", legacy.Version)
			}
			current.Config.GELU = false
			missing, _ := json.Marshal(current)
			if _, _, err := loadCheckpointBytes(missing); err == nil {
				t.Fatal("v4 accepted a missing GELU flag")
			}
			explicitFalse := bytes.Replace(next, []byte(`"gelu": true`), []byte(`"gelu": false`), 1)
			if _, _, err := loadCheckpointBytes(explicitFalse); err == nil {
				t.Fatal("v4 accepted a false GELU flag")
			}
			aliasOnly := bytes.Replace(next, []byte(`"gelu": true`), []byte(`"GELU": true`), 1)
			if _, _, err := loadCheckpointBytes(aliasOnly); err == nil {
				t.Fatal("v4 accepted an alias instead of the gelu flag")
			}
			maskedFalse := bytes.Replace(next, []byte(`"gelu": true`), []byte(`"gelu": false, "GELU": true`), 1)
			if _, _, err := loadCheckpointBytes(maskedFalse); err == nil {
				t.Fatal("v4 let a case alias mask the false GELU flag")
			}
		})
	}
}

func TestGELUModelInitActivationAndExtend(t *testing.T) {
	dir := t.TempDir()
	source := filepath.Join(dir, "source.json")
	tok := NewTokenizer("甲乙")
	c := Config{VocabSize: tok.Size(), Context: 8, Dim: 4, Heads: 2, Layers: 1, Fused: true, ALiBi: true}
	m := geluTestModel(t, c, 19)
	m.Parameters[0].Data = math.Copysign(0, -1)
	if err := SaveCheckpoint(source, m, tok); err != nil {
		t.Fatal(err)
	}
	checkCopy := func(model string, wantGELU bool) {
		t.Helper()
		got, gotTok, err := LoadCheckpoint(model)
		want := c
		want.GELU = wantGELU
		if err != nil || got.Config != want || !sameTokenizer(gotTok, tok) {
			t.Fatalf("unexpected copied config/tokenizer for %s: %v", model, err)
		}
		for i, p := range m.Parameters {
			if math.Float64bits(got.Parameters[i].Data) != math.Float64bits(p.Data) {
				t.Fatalf("copy changed numeric weight %d", i)
			}
		}
		if _, err := os.Stat(chatTrainingStatePath(model)); !os.IsNotExist(err) {
			t.Fatalf("model-init wrote Adam state: %v", err)
		}
	}
	gelu := filepath.Join(dir, "gelu.json")
	args := []string{"-template", source, "-out", gelu, "-copy-weights", "-activation", "gelu"}
	if err := modelInitCommand(args); err != nil {
		t.Fatal(err)
	}
	checkCopy(gelu, true)
	raw := readContinuationFile(t, gelu)
	if err := modelInitCommand(args); err == nil || !bytes.Equal(raw, readContinuationFile(t, gelu)) {
		t.Fatal("model-init must exclusively create a new output")
	}
	for _, mode := range []string{"keep", "relu", ""} {
		out := filepath.Join(dir, "copy-"+mode+".json")
		args := []string{"-template", gelu, "-out", out, "-copy-weights"}
		if mode != "" {
			args = append(args, "-activation", mode)
		}
		if err := modelInitCommand(args); err != nil {
			t.Fatal(err)
		}
		checkCopy(out, mode != "relu")
	}
	bad := filepath.Join(dir, "invalid.json")
	if err := modelInitCommand([]string{"-template", source, "-out", bad, "-activation", "approximate"}); err == nil {
		t.Fatal("invalid activation mode was accepted")
	}
	if _, err := os.Stat(bad); !os.IsNotExist(err) {
		t.Fatalf("invalid activation created output: %v", err)
	}
	out := filepath.Join(dir, "extended.json")
	if err := extendVocabCommand([]string{"-model", gelu, "-out", out}); err != nil {
		t.Fatal(err)
	}
	var report struct {
		Version int `json:"checkpoint_version"`
	}
	if err := json.Unmarshal(readContinuationFile(t, filepath.Join(dir, "extended-migration.json")), &report); err != nil || report.Version != 4 {
		t.Fatalf("extend-vocab v4 report: version=%d err=%v", report.Version, err)
	}
	extended, extendedTok, err := LoadCheckpoint(out)
	if err != nil || !extended.Config.GELU || !extended.Config.ALiBi || !extendedTok.ByteFallback {
		t.Fatalf("extend-vocab lost v4 modes: %v", err)
	}
}

func TestGELUTrainChatInheritsActivationAndResumes(t *testing.T) {
	f := newContinuationFixture(t)
	base := f.path("gelu.json")
	if err := modelInitCommand([]string{"-template", f.base, "-out", base, "-activation", "gelu", "-copy-weights"}); err != nil {
		t.Fatal(err)
	}
	full, first, resumed := f.path("gelu-full.json"), f.path("gelu-first.json"), f.path("gelu-resumed.json")
	runContinuation(t, f.args(full, 4, "-init", base, "-save-state"))
	runContinuation(t, f.args(first, 2, "-init", base, "-save-state"))
	runContinuation(t, f.args(resumed, 2, "-init", first, "-resume-state", chatTrainingStatePath(first), "-save-state"))
	for _, suffix := range []string{"", ".adam.json"} {
		if !bytes.Equal(readContinuationFile(t, full+suffix), readContinuationFile(t, resumed+suffix)) {
			t.Fatalf("GELU continuation changed %s bytes", suffix)
		}
	}
	m, _, err := LoadCheckpoint(full)
	if err != nil || !m.Config.GELU {
		t.Fatalf("train-chat did not keep v4 activation: %v", err)
	}
	bad := f.path("dimension-mismatch.json")
	err = trainChatCommand(f.args(bad, 1, "-init", base, "-dim", "8"))
	if err == nil || !strings.Contains(err.Error(), "config/vocabulary") {
		t.Fatalf("GELU -init bypassed incompatible config checks: %v", err)
	}
	if _, err := os.Stat(bad); !os.IsNotExist(err) {
		t.Fatalf("rejected init created output: %v", err)
	}
	bad = f.path("activation-mismatch.json")
	err = trainChatCommand(f.args(bad, 1, "-init", f.base, "-resume-state", chatTrainingStatePath(first)))
	if err == nil || !strings.Contains(err.Error(), "checkpoint SHA256") {
		t.Fatalf("GELU state did not require its exact checkpoint: %v", err)
	}
}
