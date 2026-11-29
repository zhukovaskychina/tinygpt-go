package main

import (
	"context"
	"errors"
	"strings"
	"testing"
	"unicode/utf8"
)

func TestStreamTextByteBoundariesAndStops(t *testing.T) {
	tok, _ := protocolTokenizer(NewTokenizer("abc"))
	var out strings.Builder
	s := newTextStream(tok, []string{"中文!"}, func(delta string) error {
		if !utf8.ValidString(delta) {
			t.Fatalf("invalid UTF-8 delta %q", delta)
		}
		out.WriteString(delta)
		return nil
	})
	ids, _ := tok.Encode("a中文!tail")
	stopped := false
	for _, id := range ids {
		var err error
		stopped, err = s.push(id)
		if err != nil {
			t.Fatal(err)
		}
		if stopped {
			break
		}
	}
	if !stopped || out.String() != "a" {
		t.Fatalf("stopped=%v text=%q", stopped, out.String())
	}
}

func TestStreamTextFlushAndFailure(t *testing.T) {
	tok, _ := protocolTokenizer(NewTokenizer("ab"))
	var out strings.Builder
	s := newTextStream(tok, []string{"abc"}, func(d string) error { out.WriteString(d); return nil })
	ids, _ := tok.Encode("ab")
	for _, id := range ids {
		if _, err := s.push(id); err != nil {
			t.Fatal(err)
		}
	}
	if out.Len() != 0 {
		t.Fatal("stop prefix leaked")
	}
	if err := s.finish(BOS); err != nil || out.String() != "ab" {
		t.Fatalf("%q %v", out.String(), err)
	}
	s = newTextStream(tok, nil, func(string) error { return nil })
	if _, err := s.push(tok.byteBase() + 0xe4); err != nil {
		t.Fatal(err)
	}
	if err := s.finish(BOS); err == nil {
		t.Fatal("incomplete bytes accepted")
	}
	failure := errors.New("disconnected")
	s = newTextStream(tok, nil, func(string) error { return failure })
	if _, err := s.push(ids[0]); !errors.Is(err, failure) {
		t.Fatalf("%v", err)
	}
}

func TestGenerateStreamMatchesDecodeAndCancels(t *testing.T) {
	tok := NewTokenizer("abc\n")
	m, err := NewGPT(Config{VocabSize: tok.Size(), Context: 32, Dim: 8, Heads: 2, Layers: 1, Fused: true}, 42)
	if err != nil {
		t.Fatal(err)
	}
	prefix := []int{BOS, 2}
	var previous decodeStatus
	ids, err := decodeWithTokenizer(m, append([]int{}, prefix...), 8, 1, 9, -1, true, &previous, tok)
	if err != nil {
		t.Fatal(err)
	}
	want, _ := tok.DecodeStrict(ids[len(prefix):])
	var got strings.Builder
	result, err := GenerateStream(context.Background(), m, tok, prefix, GenerationOptions{MaxTokens: 8, Temperature: 0, Seed: 9, StopTokenID: -1}, func(d string) error { got.WriteString(d); return nil })
	if err != nil || got.String() != want || result.CompletionTokens != previous.Sampled {
		t.Fatalf("got=%q want=%q result=%+v err=%v", got.String(), want, result, err)
	}
	// Force a normal character so cancellation occurs while generation has more steps.
	for _, row := range m.head {
		for _, v := range row {
			v.Data = 0
		}
	}
	for i := range m.finalGamma {
		m.finalGamma[i].Data = 0
		m.finalBeta[i].Data = 0
	}
	m.finalBeta[0].Data = 1
	m.head[0][2].Data = 10
	ctx, cancel := context.WithCancel(context.Background())
	calls := 0
	_, err = GenerateStream(ctx, m, tok, prefix, GenerationOptions{MaxTokens: 8, Temperature: 0, StopTokenID: -1}, func(string) error { calls++; cancel(); return nil })
	if !errors.Is(err, context.Canceled) || calls != 1 {
		t.Fatalf("calls=%d err=%v", calls, err)
	}
	// Cancellation before prefix must also be observed without any callback.
	cancel()
	_, err = GenerateStream(ctx, m, tok, prefix, GenerationOptions{MaxTokens: 8, Temperature: 0, StopTokenID: -1}, func(string) error { t.Fatal("callback after cancellation"); return nil })
	if !errors.Is(err, context.Canceled) {
		t.Fatalf("%v", err)
	}
}

func TestGenerateStreamProfileBoundaryStop(t *testing.T) {
	tok, err := protocolTokenizer(NewTokenizer(".\n"))
	if err != nil {
		t.Fatal(err)
	}
	dot, _ := tok.singleRuneID('.')
	line, _ := tok.singleRuneID('\n')
	fallbackLine := tok.byteBase() + int('\n')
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
				{"EOS is not newline", ".\n", ".", EOS},
			} {
				t.Run(test.name, func(t *testing.T) {
					m := twoTokenGenerationModel(t, tok, dot, test.boundary)
					options := GenerationOptions{MaxTokens: 3, Temperature: temperature, StopTokenID: line, Stop: []string{test.stop}}
					var out strings.Builder
					result, err := GenerateStream(t.Context(), m, tok, []int{BOS}, options, func(delta string) error {
						out.WriteString(delta)
						return nil
					})
					if err != nil || out.String() != test.want || result != (GenerationResult{FinishReason: "stop", PromptTokens: 1, CompletionTokens: 2}) {
						t.Errorf("text=%q want=%q result=%+v err=%v", out.String(), test.want, result, err)
					}
					var cliStatus decodeStatus
					ids, err := decodeWithTokenizer(m, []int{BOS}, 3, 1, 0, line, temperature == 0, &cliStatus, tok)
					if err != nil || len(ids) != 2 || ids[1] != dot || cliStatus.Generated != 1 || cliStatus.Sampled != 2 || cliStatus.Reason != "stop" {
						t.Errorf("CLI ids=%v status=%+v err=%v", ids, cliStatus, err)
					}
				})
			}
		})
	}
}

func TestGenerateStreamFinalizePropagatesCallbackExit(t *testing.T) {
	tok := NewTokenizer(".\n")
	dot, _ := tok.singleRuneID('.')
	line, _ := tok.singleRuneID('\n')
	failure := errors.New("callback closed")
	for _, test := range []struct {
		name     string
		boundary int
		wantErr  error
	}{
		{"profile boundary emit error", line, failure},
		{"profile boundary cancellation", line, context.Canceled},
		{"EOS cancellation", EOS, context.Canceled},
	} {
		t.Run(test.name, func(t *testing.T) {
			m := twoTokenGenerationModel(t, tok, dot, test.boundary)
			ctx, cancel := context.WithCancel(t.Context())
			defer cancel()
			var out strings.Builder
			options := GenerationOptions{MaxTokens: 3, StopTokenID: line, Stop: []string{".x"}}
			result, err := GenerateStream(ctx, m, tok, []int{BOS}, options, func(delta string) error {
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

func twoTokenGenerationModel(t *testing.T, tok *Tokenizer, first, second int) *GPT {
	t.Helper()
	m, err := NewGPT(Config{VocabSize: tok.Size(), Context: 4, Dim: 4, Heads: 1, Layers: 1, Fused: true}, 42)
	if err != nil {
		t.Fatal(err)
	}
	// Isolate the output head so absolute positions force two actual samples.
	for _, p := range m.Parameters {
		p.Data = 0
	}
	for _, gamma := range m.finalGamma {
		gamma.Data = 1
	}
	m.position[0][0].Data = 1
	m.position[1][1].Data = 1
	m.head[0][first].Data = 100
	m.head[1][second].Data = 100
	return m
}

func TestBuildChatPrefixDoesNotDropHistory(t *testing.T) {
	p := Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "dad"}
	tok, _ := protocolTokenizer(NewTokenizer(p.Prefix() + "问：答："))
	messages := []Message{{"user", "first"}, {"assistant", "answer"}, {"user", "last🙂"}}
	ids, err := BuildChatPrefix(tok, p, messages)
	if err != nil {
		t.Fatal(err)
	}
	text, err := tok.DecodeStrict(ids)
	if err != nil || text != p.Prefix()+"问：first\n答：answer\n问：last🙂\n答：" {
		t.Fatalf("%q %v", text, err)
	}
}

func TestRealCheckpointStopsComputingAfterFirstDelta(t *testing.T) {
	m, tok, err := LoadCheckpoint(defaultChatCheckpoint)
	if err != nil {
		t.Fatal(err)
	}
	p, err := loadPersona("data/persona/rabbit.json")
	if err != nil {
		t.Fatal(err)
	}
	prefix, err := BuildChatPrefix(tok, p, []Message{{Role: "user", Content: "你是谁？"}})
	if err != nil {
		t.Fatal(err)
	}
	line, _ := tok.singleRuneID('\n')
	options := GenerationOptions{MaxTokens: 64, Temperature: 0, StopTokenID: line}
	var full strings.Builder
	complete, err := GenerateStream(t.Context(), m, tok, prefix, options, func(d string) error { full.WriteString(d); return nil })
	if err != nil || complete.CompletionTokens < 3 {
		t.Fatalf("result=%+v text=%q err=%v", complete, full.String(), err)
	}
	ctx, cancel := context.WithCancel(t.Context())
	defer cancel()
	var partial strings.Builder
	cancelled, err := GenerateStream(ctx, m, tok, prefix, options, func(d string) error { partial.WriteString(d); cancel(); return nil })
	if !errors.Is(err, context.Canceled) || cancelled.CompletionTokens >= complete.CompletionTokens || partial.Len() == 0 || !strings.HasPrefix(full.String(), partial.String()) {
		t.Fatalf("full=%q (%+v), first=%q (%+v), err=%v", full.String(), complete, partial.String(), cancelled, err)
	}
	t.Logf("real checkpoint full=%q sampled=%d; cancelled after %q sampled=%d", full.String(), complete.CompletionTokens, partial.String(), cancelled.CompletionTokens)
}
