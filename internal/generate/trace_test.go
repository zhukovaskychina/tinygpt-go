package generate

import (
	"context"
	"testing"

	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

func TestDecodeTraceStreamMatchesGreedyDecode(t *testing.T) {
	tok := tokenizer.NewTokenizer("abc")
	m, err := model.NewGPT(model.Config{VocabSize: tok.Size(), Context: 16, Dim: 8, Heads: 2, Layers: 1, Fused: true}, 1)
	if err != nil {
		t.Fatal(err)
	}
	prefix := []int{tokenizer.BOS}
	count := 8
	stop := tokenizer.EOS

	greedy, err := DecodeRun(context.Background(), m, append([]int{}, prefix...), count, 1, 0, stop, true, nil, tok, Penalty{}, nil)
	if err != nil {
		t.Fatal(err)
	}
	want := greedy[len(prefix):]

	var got []int
	var lastLogits []float64
	var lastTrace *model.TokenTrace
	n, reason, err := DecodeTraceStream(context.Background(), m, tok, prefix, count, stop, func(step, chosen int, logits []float64, trace *model.TokenTrace) error {
		if step != len(got) {
			t.Fatalf("step %d != %d", step, len(got))
		}
		got = append(got, chosen)
		lastLogits, lastTrace = logits, trace
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
	if len(got) != len(want) {
		t.Fatalf("generated count: stream=%d greedy=%d", len(got), len(want))
	}
	for i := range got {
		if got[i] != want[i] {
			t.Fatalf("token %d: stream=%d greedy=%d", i, got[i], want[i])
		}
	}
	if n != len(got) || (reason != "stop" && reason != "limit") {
		t.Fatalf("n=%d reason=%q", n, reason)
	}
	if len(got) > 0 {
		if lastTrace == nil {
			t.Fatal("nil trace for generated token")
		}
		if len(lastTrace.Blocks) != m.Config.Layers {
			t.Fatalf("trace blocks=%d want=%d", len(lastTrace.Blocks), m.Config.Layers)
		}
		if len(lastLogits) != tok.Size() {
			t.Fatalf("logits len=%d want=%d", len(lastLogits), tok.Size())
		}
		if len(lastTrace.Blocks[0].Attention) != m.Config.Heads {
			t.Fatalf("attention heads=%d want=%d", len(lastTrace.Blocks[0].Attention), m.Config.Heads)
		}
	}
}
