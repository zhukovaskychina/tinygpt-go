package training

import (
	"math"
	"os"
	"testing"
	"tinygpt/internal/autograd"
	"tinygpt/internal/generate"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

func TestKVCacheMatchesFullForwardAtEveryPosition(t *testing.T) {
	for _, layers := range []int{1, 2, 3} {
		m, err := model.NewGPT(model.Config{VocabSize: 9, Context: 12, Dim: 8, Heads: 2, Layers: layers, Fused: true}, 42)
		if err != nil {
			t.Fatal(err)
		}
		ids := []int{tokenizer.BOS, 2, 5, 3, 2, 8, 7, 6, 4, 3, tokenizer.EOS, 2}
		cache := model.NewDecoder(m)
		for pos, id := range ids {
			got, err := cache.Next(id)
			if err != nil {
				t.Fatal(err)
			}
			logits, err := m.Forward(&autograd.Tape{}, ids[:pos+1])
			if err != nil {
				t.Fatal(err)
			}
			for i, w := range logits[pos] {
				if math.Abs(got[i]-w.Data) > 1e-10 {
					t.Fatalf("layers=%d position=%d token=%d got=%g want=%g", layers, pos, i, got[i], w.Data)
				}
			}
		}
		if _, err := cache.Next(2); err == nil {
			t.Fatal("cache exceeded context")
		}
	}
}

func TestKVCache4096MatchesFullForward(t *testing.T) {
	if os.Getenv("TINYGPT_TEST_4K") == "" {
		t.Skip("set TINYGPT_TEST_4K=1")
	}
	m, err := model.NewGPT(model.Config{VocabSize: 5, Context: 4096, Dim: 4, Heads: 1, Layers: 1, Fused: true}, 42)
	if err != nil {
		t.Fatal(err)
	}
	cache := model.NewDecoder(m)
	ids := make([]int, 4096)
	var last []float64
	for i := range ids {
		ids[i] = 2 + i%3
		last, err = cache.Next(ids[i])
		if err != nil {
			t.Fatal(err)
		}
	}
	mask := make([]bool, len(ids))
	mask[len(mask)-1] = true
	full, err := m.ForwardMasked(&autograd.Tape{}, ids, mask)
	if err != nil {
		t.Fatal(err)
	}
	for i, w := range full[len(ids)-1] {
		if math.Abs(last[i]-w.Data) > 1e-9 {
			t.Fatalf("4096 logit %d differs", i)
		}
	}
	if _, err := cache.Next(2); err == nil {
		t.Fatal("4097th position accepted")
	}
	t.Log("4096-position KV/full-forward parity passed; 4097th position rejected")
}
func TestRollingCacheMatchesUncachedGreedy(t *testing.T) {
	m, err := model.NewGPT(model.Config{VocabSize: 7, Context: 4, Dim: 8, Heads: 2, Layers: 2, Fused: true}, 13)
	if err != nil {
		t.Fatal(err)
	}
	initial := []int{tokenizer.BOS, 2, 3}
	want := append([]int{}, initial...)
	for step := 0; step < 12; step++ {
		window := want
		if len(window) > 4 {
			window = window[len(window)-4:]
		}
		logits, err := m.Forward(&autograd.Tape{}, window)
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
		if next == tokenizer.EOS {
			break
		}
		want = append(want, next)
	}
	got, err := generate.DecodeIDs(m, initial, 12, 1, 42, -1, true)
	if err != nil {
		t.Fatal(err)
	}
	if len(got) != len(want) {
		t.Fatalf("%v != %v", got, want)
	}
	for i := range got {
		if got[i] != want[i] {
			t.Fatalf("%v != %v", got, want)
		}
	}
}
