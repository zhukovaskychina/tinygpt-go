package server

import (
	"context"
	"encoding/json"
	"errors"
	"math"
	"strings"
	"testing"
	"time"
	"tinygpt/internal/generate"
	"tinygpt/internal/tokenizer"
)

func TestTokenProgressPreservesOutputAndStopsOnCallbackError(t *testing.T) {
	s := newTestChatServer(t, t.Context(), nil)
	m := s.models["test-rabbit"]
	prefix, _ := m.tokenizer.Encode("你好")
	prefix = append([]int{tokenizer.BOS}, prefix...)
	options := generate.GenerationOptions{MaxTokens: 12, Temperature: 0, StopTokenID: -1}
	var baseline, observed strings.Builder
	want, err := generate.GenerateStream(t.Context(), m.model, m.tokenizer, prefix, options, func(text string) error { baseline.WriteString(text); return nil })
	if err != nil {
		t.Fatal(err)
	}
	count := 0
	options.OnProgress = func(sampled int) error {
		if sampled != count+1 {
			t.Fatalf("progress jumped: %d -> %d", count, sampled)
		}
		count = sampled
		return nil
	}
	got, err := generate.GenerateStream(t.Context(), m.model, m.tokenizer, prefix, options, func(text string) error { observed.WriteString(text); return nil })
	if err != nil || got != want || observed.String() != baseline.String() || count == 0 {
		t.Fatalf("observer changed generation: %+v %+v %v", want, got, err)
	}
	failure := errors.New("metrics write failed")
	options.OnProgress = func(int) error { return failure }
	partial, err := generate.GenerateStream(context.Background(), m.model, m.tokenizer, prefix, options, func(string) error { t.Fatal("emitted after callback error"); return nil })
	if !errors.Is(err, failure) || partial.CompletionTokens != 1 {
		t.Fatalf("did not stop: %+v %v", partial, err)
	}
}

func TestGenerationMetricsUnits(t *testing.T) {
	m := generationMetrics(15, 600*time.Millisecond, true)
	if m.CompletionTokens != 15 || m.ElapsedMS != 600 || m.TokensPerSecond != 25 || !m.Final {
		t.Fatalf("bad metrics: %+v", m)
	}
}

func TestServerOptInMetricsMatchActualUsage(t *testing.T) {
	s := newTestChatServer(t, t.Context(), nil)
	for _, enabled := range []bool{false, true} {
		options := `"include_usage":true`
		if enabled {
			options += `,"include_metrics":true`
		}
		rec := recordChat(s, addChatFields(`"stream":true,"temperature":0,"max_completion_tokens":12,"stream_options":{`+options+`}`))
		if rec.Code != 200 {
			t.Fatalf("HTTP %d: %s", rec.Code, rec.Body.String())
		}
		var final *serverGenerationMetrics
		live := 0
		var usage serverUsage
		previous := 0
		for _, frame := range sseData(t, rec.Body.String()) {
			if frame == "[DONE]" {
				continue
			}
			var e struct {
				Metrics *serverGenerationMetrics `json:"metrics"`
				Usage   *serverUsage             `json:"usage"`
			}
			if err := json.Unmarshal([]byte(frame), &e); err != nil {
				t.Fatal(err)
			}
			if e.Usage != nil {
				usage = *e.Usage
			}
			if e.Metrics != nil {
				m := e.Metrics
				if m.CompletionTokens < previous || m.ElapsedMS <= 0 || math.Abs(m.TokensPerSecond-float64(m.CompletionTokens)*1000/m.ElapsedMS) > 1e-6 {
					t.Fatalf("bad live metrics %+v", m)
				}
				previous = m.CompletionTokens
				if m.Final {
					final = m
				} else {
					live++
				}
			}
		}
		if enabled && (final == nil || final.CompletionTokens != usage.CompletionTokens) {
			t.Fatalf("metrics=%+v usage=%+v", final, usage)
		}
		if enabled && live == 0 {
			t.Fatal("no live token metrics")
		}
		if !enabled && strings.Contains(rec.Body.String(), `"metrics"`) {
			t.Fatal("metrics leaked without opt-in")
		}
	}
}
