package tokenizer

import (
	"fmt"
	"sort"
	"unicode/utf8"
)

const (
	BOS = 0
	EOS = 1
)

// Tokenizer 按 rune 编号，中文和 emoji 都按 Unicode 码点处理。
// BOS/EOS 是特殊 ID，不是原文里的字符。没有收录的字符明确报错。
type Tokenizer struct {
	Chars        []rune
	ids          map[rune]int
	ByteFallback bool
}

func NewTokenizer(text string) *Tokenizer {
	unique := map[rune]bool{}
	for _, r := range text {
		unique[r] = true
	}
	chars := make([]rune, 0, len(unique))
	for r := range unique {
		chars = append(chars, r)
	}
	sort.Slice(chars, func(i, j int) bool { return chars[i] < chars[j] })
	tok, _ := FromVocabulary(string(chars))
	return tok
}

func FromVocabulary(vocabulary string) (*Tokenizer, error) {
	if !utf8.ValidString(vocabulary) {
		return nil, fmt.Errorf("vocabulary must be valid UTF-8")
	}
	tok := &Tokenizer{Chars: []rune(vocabulary), ids: map[rune]int{}}
	for i, r := range tok.Chars {
		if _, exists := tok.ids[r]; exists {
			return nil, fmt.Errorf("duplicate vocabulary character %q", r)
		}
		tok.ids[r] = i + 2
	}
	return tok, nil
}

func (t *Tokenizer) ByteBase() int { return len(t.Chars) + 2 }
func (t *Tokenizer) Size() int {
	if t.ByteFallback {
		return t.ByteBase() + 256
	}
	return t.ByteBase()
}

func ProtocolTokenizer(old *Tokenizer) (*Tokenizer, error) {
	if old.ByteFallback {
		return nil, fmt.Errorf("checkpoint already has byte fallback")
	}
	chars := append([]rune{}, old.Chars...)
	seen := map[rune]bool{}
	for _, r := range chars {
		seen[r] = true
	}
	add := func(r rune) {
		if !seen[r] {
			chars = append(chars, r)
			seen[r] = true
		}
	}
	for r := rune(32); r <= 126; r++ {
		add(r)
	}
	for _, r := range []rune{'\t', '\r', '\n'} {
		add(r)
	}
	tok, err := FromVocabulary(string(chars))
	if err != nil {
		return nil, err
	}
	tok.ByteFallback = true
	return tok, nil
}

func SameTokenizer(a, b *Tokenizer) bool {
	return a.ByteFallback == b.ByteFallback && string(a.Chars) == string(b.Chars)
}

func (t *Tokenizer) SingleRuneID(r rune) (int, bool) {
	if id, ok := t.ids[r]; ok {
		return id, true
	}
	if t.ByteFallback && r >= 0 && r < 128 {
		return t.ByteBase() + int(r), true
	}
	return 0, false
}

// EncodeUnknown 仅用于包含 � 训练符号的对话模型；严格 Encode 的行为不变。
// 未知字符也进入模型计算，程序不据此选择任何回复。
func (t *Tokenizer) EncodeUnknown(text string) ([]int, error) {
	if t.ByteFallback {
		return t.Encode(text)
	}
	if !utf8.ValidString(text) {
		return nil, fmt.Errorf("input must be valid UTF-8")
	}
	ids := make([]int, 0, len([]rune(text)))
	for _, r := range text {
		id, ok := t.ids[r]
		if !ok {
			id, ok = t.ids['�']
		}
		if !ok {
			return nil, fmt.Errorf("unknown character %q and no trained unknown token", r)
		}
		ids = append(ids, id)
	}
	return ids, nil
}
func (t *Tokenizer) Encode(text string) ([]int, error) {
	if !utf8.ValidString(text) {
		return nil, fmt.Errorf("input must be valid UTF-8")
	}
	ids := make([]int, 0, len([]rune(text)))
	for _, r := range text {
		id, ok := t.ids[r]
		if !ok {
			if !t.ByteFallback {
				return nil, fmt.Errorf("character %q is not in the training vocabulary", r)
			}
			for _, b := range []byte(string(r)) {
				ids = append(ids, t.ByteBase()+int(b))
			}
			continue
		}
		ids = append(ids, id)
	}
	return ids, nil
}
func (t *Tokenizer) Decode(ids []int) string {
	text, err := t.DecodeStrict(ids)
	if err != nil {
		panic(err)
	}
	return text
}

// DecodeStrict never drops invalid IDs or inserts a replacement character.
func (t *Tokenizer) DecodeStrict(ids []int) (string, error) {
	out := make([]byte, 0, len(ids)*2)
	for i, id := range ids {
		if id == BOS && i == 0 || id == EOS && i == len(ids)-1 {
			continue
		}
		if id >= 2 && id < t.ByteBase() {
			out = utf8.AppendRune(out, t.Chars[id-2])
			continue
		}
		if t.ByteFallback && id >= t.ByteBase() && id < t.Size() {
			out = append(out, byte(id-t.ByteBase()))
			continue
		}
		return "", fmt.Errorf("invalid text token ID %d at %d", id, i)
	}
	if !utf8.Valid(out) {
		return "", fmt.Errorf("token sequence contains incomplete or invalid UTF-8 bytes")
	}
	return string(out), nil
}

// HasRune reports whether r is part of the trained vocabulary.
func (t *Tokenizer) HasRune(r rune) bool { _, ok := t.ids[r]; return ok }

// ID returns the vocabulary id for r, or zero when r is not a trained rune.
func (t *Tokenizer) ID(r rune) int { return t.ids[r] }
