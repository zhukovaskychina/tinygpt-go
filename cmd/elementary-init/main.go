// Command elementary-init builds a random-init checkpoint with an explicit
// architecture and vocabulary, for the unified elementary model.
package main

import (
	"flag"
	"fmt"
	"os"
	"strings"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
	"tinygpt/internal/training"
)

func main() {
	vocabPath := flag.String("vocab", "data/vocab/unified-v1/vocabulary.txt", "UTF-8 character inventory")
	out := flag.String("out", "", "checkpoint path")
	dim := flag.Int("dim", 256, "hidden dimension")
	layers := flag.Int("layers", 6, "transformer blocks")
	heads := flag.Int("heads", 8, "attention heads")
	context := flag.Int("context", 1024, "maximum context tokens")
	gelu := flag.Bool("gelu", true, "GELU FFN activation")
	seed := flag.Int64("seed", 42, "initialization seed")
	flag.Parse()
	if *out == "" {
		fmt.Fprintln(os.Stderr, "-out is required")
		os.Exit(2)
	}
	raw, err := os.ReadFile(*vocabPath)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	chars := strings.TrimPrefix(string(raw), "\ufeff")
	tok, err := tokenizer.FromVocabulary(chars)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	cfg := model.Config{
		VocabSize: tok.Size(), Context: *context, Dim: *dim,
		Heads: *heads, Layers: *layers, Fused: true, GELU: *gelu,
	}
	m, err := model.NewGPT(cfg, *seed)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	if err = os.MkdirAll(dirOf(*out), 0o755); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	if err = training.SaveCheckpoint(*out, m, tok); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	fmt.Printf("saved=%s vocab=%d parameters=%d context=%d dim=%d heads=%d layers=%d gelu=%v\n",
		*out, tok.Size(), len(m.Parameters), *context, *dim, *heads, *layers, *gelu)
}

func dirOf(path string) string {
	if i := strings.LastIndexAny(path, `/\`); i >= 0 {
		return path[:i]
	}
	return "."
}
