package training

import (
	"context"
	"errors"
	"strings"
	"testing"
	"tinygpt/internal/data"
	"tinygpt/internal/generate"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

func TestGenerateStreamMatchesDecodeAndCancels(t *testing.T) {
	tok := tokenizer.NewTokenizer("abc\n")
	m, err := model.NewGPT(model.Config{VocabSize: tok.Size(), Context: 32, Dim: 8, Heads: 2, Layers: 1, Fused: true}, 42)
	if err != nil {
		t.Fatal(err)
	}
	prefix := []int{tokenizer.BOS, 2}
	var previous generate.DecodeStatus
	ids, err := generate.DecodeWithTokenizer(m, append([]int{}, prefix...), 8, 1, 9, -1, true, &previous, tok)
	if err != nil {
		t.Fatal(err)
	}
	want, _ := tok.DecodeStrict(ids[len(prefix):])
	var got strings.Builder
	result, err := generate.GenerateStream(context.Background(), m, tok, prefix, generate.GenerationOptions{MaxTokens: 8, Temperature: 0, Seed: 9, StopTokenID: -1}, func(d string) error { got.WriteString(d); return nil })
	if err != nil || got.String() != want || result.CompletionTokens != previous.Sampled {
		t.Fatalf("got=%q want=%q result=%+v err=%v", got.String(), want, result, err)
	}
	// Force a normal character so cancellation occurs while generation has more steps.
	for _, row := range m.Head {
		for _, v := range row {
			v.Data = 0
		}
	}
	for i := range m.FinalGamma {
		m.FinalGamma[i].Data = 0
		m.FinalBeta[i].Data = 0
	}
	m.FinalBeta[0].Data = 1
	m.Head[0][2].Data = 10
	ctx, cancel := context.WithCancel(context.Background())
	calls := 0
	_, err = generate.GenerateStream(ctx, m, tok, prefix, generate.GenerationOptions{MaxTokens: 8, Temperature: 0, StopTokenID: -1}, func(string) error { calls++; cancel(); return nil })
	if !errors.Is(err, context.Canceled) || calls != 1 {
		t.Fatalf("calls=%d err=%v", calls, err)
	}
	// Cancellation before prefix must also be observed without any callback.
	cancel()
	_, err = generate.GenerateStream(ctx, m, tok, prefix, generate.GenerationOptions{MaxTokens: 8, Temperature: 0, StopTokenID: -1}, func(string) error { t.Fatal("callback after cancellation"); return nil })
	if !errors.Is(err, context.Canceled) {
		t.Fatalf("%v", err)
	}
}

func TestGenerateStreamProfileBoundaryStop(t *testing.T) {
	tok, err := tokenizer.ProtocolTokenizer(tokenizer.NewTokenizer(".\n"))
	if err != nil {
		t.Fatal(err)
	}
	dot, _ := tok.SingleRuneID('.')
	line, _ := tok.SingleRuneID('\n')
	fallbackLine := tok.ByteBase() + int('\n')
	for _, temperature := range []float64{0, 1} {
		name := "greedy"
		if temperature != 0 {
			name = "sampling"
		}
		t.Run(name, func(t *testing.T) {
			for _, test := range []struct {
				name, stop, want string
				boundary         int
			}{
				{"rune newline", ".\n", "", line},
				{"byte newline", ".\n", "", fallbackLine},
				{"unmatched prefix", ".x", ".", line},
				{"prefix longer than boundary", ".\nmore", ".", fallbackLine},
				{"tokenizer.EOS is not newline", ".\n", ".", tokenizer.EOS},
			} {
				t.Run(test.name, func(t *testing.T) {
					m := twoTokenGenerationModel(t, tok, dot, test.boundary)
					options := generate.GenerationOptions{MaxTokens: 3, Temperature: temperature, StopTokenID: line, Stop: []string{test.stop}}
					var out strings.Builder
					result, err := generate.GenerateStream(t.Context(), m, tok, []int{tokenizer.BOS}, options, func(delta string) error {
						out.WriteString(delta)
						return nil
					})
					if err != nil || out.String() != test.want || result != (generate.GenerationResult{FinishReason: "stop", PromptTokens: 1, CompletionTokens: 2}) {
						t.Errorf("text=%q want=%q result=%+v err=%v", out.String(), test.want, result, err)
					}
					var cliStatus generate.DecodeStatus
					ids, err := generate.DecodeWithTokenizer(m, []int{tokenizer.BOS}, 3, 1, 0, line, temperature == 0, &cliStatus, tok)
					if err != nil || len(ids) != 2 || ids[1] != dot || cliStatus.Generated != 1 || cliStatus.Sampled != 2 || cliStatus.Reason != "stop" {
						t.Errorf("CLI ids=%v status=%+v err=%v", ids, cliStatus, err)
					}
				})
			}
		})
	}
}

func TestGenerateStreamFinalizePropagatesCallbackExit(t *testing.T) {
	tok := tokenizer.NewTokenizer(".\n")
	dot, _ := tok.SingleRuneID('.')
	line, _ := tok.SingleRuneID('\n')
	failure := errors.New("callback closed")
	for _, test := range []struct {
		name     string
		boundary int
		wantErr  error
	}{
		{"profile boundary emit error", line, failure},
		{"profile boundary cancellation", line, context.Canceled},
		{"tokenizer.EOS cancellation", tokenizer.EOS, context.Canceled},
	} {
		t.Run(test.name, func(t *testing.T) {
			m := twoTokenGenerationModel(t, tok, dot, test.boundary)
			ctx, cancel := context.WithCancel(t.Context())
			defer cancel()
			var out strings.Builder
			options := generate.GenerationOptions{MaxTokens: 3, StopTokenID: line, Stop: []string{".x"}}
			result, err := generate.GenerateStream(ctx, m, tok, []int{tokenizer.BOS}, options, func(delta string) error {
				out.WriteString(delta)
				if test.wantErr == failure {
					return failure
				}
				cancel()
				return nil
			})
			if !errors.Is(err, test.wantErr) || out.String() != "." || result.CompletionTokens != 2 || result.FinishReason != "" {
				t.Fatalf("text=%q result=%+v err=%v wantErr=%v", out.String(), result, err, test.wantErr)
			}
		})
	}
}

func twoTokenGenerationModel(t *testing.T, tok *tokenizer.Tokenizer, first, second int) *model.GPT {
	t.Helper()
	m, err := model.NewGPT(model.Config{VocabSize: tok.Size(), Context: 4, Dim: 4, Heads: 1, Layers: 1, Fused: true}, 42)
	if err != nil {
		t.Fatal(err)
	}
	// Isolate the output head so absolute positions force two actual samples.
	for _, p := range m.Parameters {
		p.Data = 0
	}
	for _, gamma := range m.FinalGamma {
		gamma.Data = 1
	}
	m.Position[0][0].Data = 1
	m.Position[1][1].Data = 1
	m.Head[0][first].Data = 100
	m.Head[1][second].Data = 100
	return m
}

func TestBuildChatPrefixDoesNotDropHistory(t *testing.T) {
	p := data.Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "dad"}
	tok, _ := tokenizer.ProtocolTokenizer(tokenizer.NewTokenizer(p.Prefix() + "问：答："))
	messages := []data.Message{{Role: "user", Content: "first"}, {Role: "assistant", Content: "answer"}, {Role: "user", Content: "last🙂"}}
	ids, err := data.BuildChatPrefix(tok, p, messages)
	if err != nil {
		t.Fatal(err)
	}
	text, err := tok.DecodeStrict(ids)
	if err != nil || text != p.Prefix()+"问：first\n答：answer\n问：last🙂\n答：" {
		t.Fatalf("%q %v", text, err)
	}
}

func TestRealCheckpointStopsComputingAfterFirstDelta(t *testing.T) {
	m, tok, err := LoadCheckpoint(data.DefaultChatCheckpoint)
	if err != nil {
		t.Fatal(err)
	}
	p, err := data.LoadPersona("data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	prefix, err := data.BuildChatPrefix(tok, p, []data.Message{{Role: "user", Content: "你是谁？"}})
	if err != nil {
		t.Fatal(err)
	}
	line, _ := tok.SingleRuneID('\n')
	options := generate.GenerationOptions{MaxTokens: 64, Temperature: 0, StopTokenID: line}
	var full strings.Builder
	complete, err := generate.GenerateStream(t.Context(), m, tok, prefix, options, func(d string) error { full.WriteString(d); return nil })
	if err != nil || complete.CompletionTokens < 3 {
		t.Fatalf("result=%+v text=%q err=%v", complete, full.String(), err)
	}
	ctx, cancel := context.WithCancel(t.Context())
	defer cancel()
	var partial strings.Builder
	cancelled, err := generate.GenerateStream(ctx, m, tok, prefix, options, func(d string) error { partial.WriteString(d); cancel(); return nil })
	if !errors.Is(err, context.Canceled) || cancelled.CompletionTokens >= complete.CompletionTokens || partial.Len() == 0 || !strings.HasPrefix(full.String(), partial.String()) {
		t.Fatalf("full=%q (%+v), first=%q (%+v), err=%v", full.String(), complete, partial.String(), cancelled, err)
	}
	t.Logf("real checkpoint full=%q sampled=%d; cancelled after %q sampled=%d", full.String(), complete.CompletionTokens, partial.String(), cancelled.CompletionTokens)
}
