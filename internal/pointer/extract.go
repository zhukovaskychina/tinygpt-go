package pointer

import (
	"fmt"

	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
)

// Extractor owns the frozen joint model, tokenizer, persona prefix and BIO
// head used for single-entity source spans.
type Extractor struct {
	Model     *model.GPT
	Tokenizer *tokenizer.Tokenizer
	Prefix    string
	Head      *Head
}

func NewExtractor(m *model.GPT, tok *tokenizer.Tokenizer, prefix string, head *Head) *Extractor {
	return &Extractor{Model: m, Tokenizer: tok, Prefix: prefix, Head: head}
}

// Extract copies the first predicted source span. The source is the text the
// model reads; question is the instruction shown after it.
func (e *Extractor) Extract(source, question string) (string, Span, error) {
	if e == nil || e.Model == nil || e.Tokenizer == nil || e.Head == nil {
		return "", Span{}, fmt.Errorf("pointer extractor is not configured")
	}
	prompt := e.Prefix + "问：原文：" + source + "\n问题：" + question + "\n答："
	ids, err := e.Tokenizer.EncodeUnknown(prompt)
	if err != nil {
		return "", Span{}, err
	}
	ids = append([]int{tokenizer.BOS}, ids...)
	hidden, err := e.Model.Hidden(ids)
	if err != nil {
		return "", Span{}, err
	}
	sourceStart := 1 + len([]rune(e.Prefix)) + len([]rune("问：")) + len([]rune("原文：")) // +1 for BOS
	sourceEnd := sourceStart + len([]rune(source))
	_, spans, err := e.Head.Predict(hidden, len(ids)-1, sourceStart, sourceEnd)
	if err != nil {
		return "", Span{}, err
	}
	if len(spans) == 0 {
		return "", Span{}, nil
	}
	runes := []rune(source)
	start, end := spans[0][0], spans[0][1]
	if start < 0 || end < start || end >= len(runes) {
		return "", Span{}, fmt.Errorf("pointer span outside source")
	}
	return string(runes[start : end+1]), spans[0], nil
}
