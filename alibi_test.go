package main

import (
	"bytes"
	"context"
	"encoding/json"
	"math"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestALiBiSlopesAndHandComputedAttention(t *testing.T) {
	want := []float64{.25, .0625, .015625, .00390625}
	for i, s := range alibiSlopes(4) {
		if s != want[i] {
			t.Fatalf("slope %d=%g", i, s)
		}
	}
	// The author's non-power-of-two ordering, independently specified.
	want3 := []float64{.0625, .00390625, .25}
	for i, s := range alibiSlopes(3) {
		if s != want3[i] {
			t.Fatalf("slope3 %d=%g", i, s)
		}
	}
	q := matrix{{&Value{}, &Value{}}, {&Value{}, &Value{}}}
	k := matrix{{&Value{}, &Value{}}, {&Value{}, &Value{}}}
	v := matrix{{&Value{Data: 1}, &Value{}}, {&Value{}, &Value{Data: 1}}}
	tape := &Tape{}
	got := fusedCausalAttention(tape, q, k, v, 1, []float64{.5})
	// q=k=0: old position score=-.5, current score=0; odds=current/old=e^.5.
	if math.Abs(got[1][1].Data/got[1][0].Data-math.Exp(.5)) > 1e-14 {
		t.Fatal("distance direction or scale wrong")
	}
	if got[0][0].Data != 1 || got[0][1].Data != 0 {
		t.Fatal("future leaked")
	}
}

func TestALiBiForwardBackwardCacheAndFiniteDifference(t *testing.T) {
	c := Config{VocabSize: 7, Context: 8, Dim: 6, Heads: 3, Layers: 2, ALiBi: true}
	a, _ := NewGPT(c, 17)
	c.Fused = true
	b, _ := NewGPT(c, 17)
	ids, targets := []int{BOS, 2, 3, 2, 4}, []int{2, 3, 2, 4, EOS}
	ta, tb := &Tape{}, &Tape{}
	x, _ := a.Forward(ta, ids)
	y, _ := b.Forward(tb, ids)
	cache := newDecoder(b)
	for i, id := range ids {
		got, err := cache.next(id)
		if err != nil {
			t.Fatal(err)
		}
		for j := range got {
			if math.Abs(x[i][j].Data-y[i][j].Data) > 1e-11 || math.Abs(got[j]-y[i][j].Data) > 1e-11 {
				t.Fatalf("logits %d/%d differ", i, j)
			}
		}
	}
	ta.Backward(sequenceLoss(ta, x, targets))
	tb.Backward(sequenceLoss(tb, y, targets))
	for i, p := range a.Parameters {
		if math.Abs(p.Grad-b.Parameters[i].Grad) > 1e-9 {
			t.Fatalf("grad %d", i)
		}
	}
	for _, row := range b.position {
		for _, p := range row {
			if p.Grad != 0 {
				t.Fatal("unused absolute position gradient")
			}
			p.Data += 100
		}
	}
	changed, _ := b.Forward(&Tape{}, ids)
	for i := range y {
		for j := range y[i] {
			if y[i][j].Data != changed[i][j].Data {
				t.Fatal("absolute table used")
			}
		}
	}
	// Probe repeated-token embedding, attention, and output parameters by numerical differentiation.
	for _, idx := range []int{2 * c.Dim, c.VocabSize*c.Dim + c.Context*c.Dim + 3, len(b.Parameters) - 5} {
		p := b.Parameters[idx]
		old := p.Data
		eps := 1e-5
		loss := func() float64 { tt := &Tape{}; z, _ := b.Forward(tt, ids); return sequenceLoss(tt, z, targets).Data }
		p.Data = old + eps
		hi := loss()
		p.Data = old - eps
		lo := loss()
		p.Data = old
		if math.Abs((hi-lo)/(2*eps)-p.Grad) > 1e-7 {
			t.Fatalf("finite diff %d got=%g want=%g", idx, (hi-lo)/(2*eps), p.Grad)
		}
	}
}

func TestALiBiCheckpointVersionsAndInitialization(t *testing.T) {
	for _, fallback := range []bool{false, true} {
		tok := NewTokenizer("甲乙")
		tok.ByteFallback = fallback
		c := Config{VocabSize: tok.Size(), Context: 8, Dim: 4, Heads: 2, Layers: 1, Fused: true, ALiBi: true}
		m, _ := NewGPT(c, 42)
		path := filepath.Join(t.TempDir(), "source.json")
		if err := SaveCheckpoint(path, m, tok); err != nil {
			t.Fatal(err)
		}
		raw, _ := os.ReadFile(path)
		var cp checkpoint
		json.Unmarshal(raw, &cp)
		if cp.Version != 3 {
			t.Fatalf("ALiBi requires v3: %d", cp.Version)
		}
		got, gt, err := LoadCheckpoint(path)
		if err != nil || got.Config != c || !sameTokenizer(gt, tok) {
			t.Fatalf("roundtrip %v", err)
		}
		for _, version := range []int{1, 2, 3} {
			for _, mode := range []bool{false, true} {
				cp.Version = version
				cp.Config.ALiBi = mode
				bad, _ := json.Marshal(cp)
				_, _, err := loadCheckpointBytes(bad)
				valid := (version == 3 && mode) || (version == 1 && !mode && !fallback) || (version == 2 && !mode && fallback)
				if (err == nil) != valid {
					t.Fatalf("v%d mode=%v fallback=%v err=%v", version, mode, fallback, err)
				}
			}
		}
		out := filepath.Join(t.TempDir(), "init.json")
		args := []string{"-template", path, "-out", out, "-seed", "19", "-position", "learned"}
		if err := modelInitCommand(args); err != nil {
			t.Fatal(err)
		}
		fresh, _, _ := LoadCheckpoint(out)
		c.ALiBi = false
		expected, _ := NewGPT(c, 19)
		for i, p := range fresh.Parameters {
			if p.Data != expected.Parameters[i].Data {
				t.Fatalf("fresh param %d", i)
			}
		}
		before, _ := os.ReadFile(out)
		if err := modelInitCommand(args); err == nil {
			t.Fatal("overwrote existing output")
		}
		after, _ := os.ReadFile(out)
		if !bytes.Equal(before, after) {
			t.Fatal("existing output changed")
		}
		copyPath := filepath.Join(t.TempDir(), "copy.json")
		if err := modelInitCommand([]string{"-template", path, "-out", copyPath, "-copy-weights", "-position", "learned"}); err != nil {
			t.Fatal(err)
		}
		copied, _, _ := LoadCheckpoint(copyPath)
		for i, p := range copied.Parameters {
			if p.Data != m.Parameters[i].Data {
				t.Fatal("copied weights differ")
			}
		}
		if err := modelInitCommand([]string{"-template", path, "-out", path}); err == nil {
			t.Fatal("source overwritten")
		}
	}
}

func TestALiBiExactContinuation(t *testing.T) {
	f := newContinuationFixture(t)
	m, tok, err := LoadCheckpoint(f.base)
	if err != nil {
		t.Fatal(err)
	}
	m.Config.ALiBi = true
	if err = SaveCheckpoint(f.base, m, tok); err != nil {
		t.Fatal(err)
	}
	full, first, resumed := f.path("full.json"), f.path("first.json"), f.path("resumed.json")
	runContinuation(t, f.args(full, 4, "-alibi", "-save-state"))
	runContinuation(t, f.args(first, 2, "-alibi", "-save-state"))
	runContinuation(t, f.args(resumed, 2, "-alibi", "-init", first, "-resume-state", first+".adam.json", "-save-state"))
	for _, suffix := range []string{"", ".adam.json"} {
		if !bytes.Equal(readContinuationFile(t, full+suffix), readContinuationFile(t, resumed+suffix)) {
			t.Fatal("ALiBi continuation differs")
		}
	}
	if err := trainChatCommand(f.args(f.path("wrong.json"), 1)); err == nil {
		t.Fatal("accepted missing position flag")
	}
}

func TestALiBiRollingCache(t *testing.T) {
	m, _ := NewGPT(Config{VocabSize: 7, Context: 4, Dim: 8, Heads: 2, Layers: 2, Fused: true, ALiBi: true}, 42)
	// Opposite output columns guarantee a non-EOS winner whenever channel 0 is
	// nonzero. This fixture exercises repeated window resets, not stopping.
	for i, row := range m.head {
		for _, p := range row {
			p.Data = 0
		}
		if i == 0 {
			row[2].Data = 1
			row[3].Data = -1
		}
	}
	initial := []int{BOS, 2, 3}
	want := append([]int{}, initial...)
	for step := 0; step < 12; step++ {
		window := want
		if len(window) > 4 {
			window = window[len(window)-4:]
		}
		logits, err := m.Forward(&Tape{}, window)
		if err != nil {
			t.Fatal(err)
		}
		last := logits[len(logits)-1]
		next := 1
		for i := 2; i < len(last); i++ {
			if last[i].Data > last[next].Data {
				next = i
			}
		}
		if next == EOS {
			break
		}
		want = append(want, next)
	}
	if len(want) != len(initial)+12 {
		t.Fatal("fixture did not cross cache window")
	}
	got, err := decodeIDs(m, initial, 12, 1, 42, -1, true)
	if err != nil {
		t.Fatal(err)
	}
	if len(got) != len(want) {
		t.Fatal("rolling length differs")
	}
	for i := range got {
		if got[i] != want[i] {
			t.Fatal("rolling tokens differ")
		}
	}
}

func TestALiBiVocabMigrationManifest(t *testing.T) {
	tok := NewTokenizer("甲乙")
	m, _ := NewGPT(Config{VocabSize: tok.Size(), Context: 4, Dim: 4, Heads: 2, Layers: 1, ALiBi: true}, 42)
	dir := t.TempDir()
	source, out := filepath.Join(dir, "source.json"), filepath.Join(dir, "next.json")
	if err := SaveCheckpoint(source, m, tok); err != nil {
		t.Fatal(err)
	}
	if err := extendVocabCommand([]string{"-model", source, "-out", out}); err != nil {
		t.Fatal(err)
	}
	next, nt, err := LoadCheckpoint(out)
	if err != nil || !next.Config.ALiBi || !nt.ByteFallback {
		t.Fatalf("migration %v", err)
	}
	data, err := os.ReadFile(filepath.Join(dir, "next-migration.json"))
	if err != nil {
		t.Fatal(err)
	}
	var report struct {
		Version int `json:"checkpoint_version"`
	}
	if err = json.Unmarshal(data, &report); err != nil {
		t.Fatal(err)
	}
	if report.Version != 3 {
		t.Fatalf("wrong migration version %d", report.Version)
	}
}

func TestALiBiOldBinaryRejectsV3(t *testing.T) {
	if os.Getenv("TINYGPT_COMPARE_LEGACY_BINARY") == "" {
		t.Skip("set TINYGPT_COMPARE_LEGACY_BINARY=1")
	}
	binary, err := filepath.Abs("out/tinygpt-v3-loss.exe")
	if err != nil {
		t.Fatal(err)
	}
	for _, fallback := range []bool{false, true} {
		tok := NewTokenizer("甲乙")
		tok.ByteFallback = fallback
		m, _ := NewGPT(Config{VocabSize: tok.Size(), Context: 4, Dim: 4, Heads: 2, Layers: 1, ALiBi: true}, 42)
		path := filepath.Join(t.TempDir(), "v3.json")
		if err = SaveCheckpoint(path, m, tok); err != nil {
			t.Fatal(err)
		}
		ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
		output, runErr := exec.CommandContext(ctx, binary, "generate", "-model", path, "-prompt", "甲", "-tokens", "1").CombinedOutput()
		cancel()
		if runErr == nil || !strings.Contains(string(output), "unsupported checkpoint version 3") {
			t.Fatalf("legacy accepted v3 fallback=%v: %v %s", fallback, runErr, output)
		}
	}
}

func TestALiBi4096Cache(t *testing.T) {
	if os.Getenv("TINYGPT_TEST_4K") == "" {
		t.Skip("set TINYGPT_TEST_4K=1")
	}
	m, _ := NewGPT(Config{VocabSize: 5, Context: 4096, Dim: 4, Heads: 1, Layers: 1, Fused: true, ALiBi: true}, 42)
	cache := newDecoder(m)
	ids := make([]int, 4096)
	var last []float64
	for i := range ids {
		ids[i] = 2 + i%3
		var err error
		last, err = cache.next(ids[i])
		if err != nil {
			t.Fatal(err)
		}
	}
	mask := make([]bool, len(ids))
	mask[len(mask)-1] = true
	full, err := m.ForwardMasked(&Tape{}, ids, mask)
	if err != nil {
		t.Fatal(err)
	}
	for i, w := range full[len(ids)-1] {
		if math.Abs(last[i]-w.Data) > 1e-9 {
			t.Fatal("4K cache differs")
		}
	}
	if _, err := cache.next(2); err == nil {
		t.Fatal("4097th accepted")
	}
}
