package generate

import (
	"context"
	"strings"
	"testing"

	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

func TestGenerateStreamPrefixCacheMatchesFullPrefill(t *testing.T) {
	tok := tokenizer.NewTokenizer("abc")
	m, err := model.NewGPT(model.Config{VocabSize: tok.Size(), Context: 16, Dim: 8, Heads: 2, Layers: 2, Fused: true}, 42)
	if err != nil {
		t.Fatal(err)
	}
	ids, err := tok.Encode("abc")
	if err != nil {
		t.Fatal(err)
	}
	prefix := append([]int{tokenizer.BOS}, ids...)
	start := model.NewDecoder(m)
	for _, id := range prefix[:2] {
		if _, err := start.Next(id); err != nil {
			t.Fatal(err)
		}
	}
	base := GenerationOptions{MaxTokens: 5, Temperature: 0, StopTokenID: -1}
	cached := base
	cached.PrefixCache = start
	cached.PrefixLen = 2

	var full, withCache strings.Builder
	fullResult, err := GenerateStream(context.Background(), m, tok, prefix, base, func(s string) error {
		full.WriteString(s)
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
	cachedResult, err := GenerateStream(context.Background(), m, tok, prefix, cached, func(s string) error {
		withCache.WriteString(s)
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
	if full.String() != withCache.String() {
		t.Fatalf("prefix cache changed output: %q vs %q", full.String(), withCache.String())
	}
	if fullResult.CompletionTokens != cachedResult.CompletionTokens {
		t.Fatalf("completion tokens differ: %d vs %d", fullResult.CompletionTokens, cachedResult.CompletionTokens)
	}
}
