package cli

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
	dataset "tinygpt/internal/data"
	"tinygpt/internal/model"
	"tinygpt/internal/tokenizer"
	"unicode/utf8"
)

func TestProtocolFixturesLosslessAndCaseSensitive(t *testing.T) {
	old := tokenizer.NewTokenizer("你好�\n")
	tok, err := tokenizer.ProtocolTokenizer(old)
	if err != nil {
		t.Fatal(err)
	}
	paths, err := filepath.Glob("data/protocol/*")
	if err != nil {
		t.Fatal(err)
	}
	count := 0
	for _, path := range paths {
		if filepath.Ext(path) != ".json" && filepath.Ext(path) != ".txt" {
			continue
		}
		raw, err := os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		ids, err := tok.Encode(string(raw))
		if err != nil {
			t.Fatal(err)
		}
		got, err := tok.DecodeStrict(ids)
		if err != nil || got != string(raw) {
			t.Fatalf("%s changed: %v", path, err)
		}
		if filepath.Ext(path) == ".json" && !json.Valid(raw) {
			t.Fatalf("bad JSON fixture %s", path)
		}
		again, _ := tok.Encode(got)
		if len(again) != len(ids) {
			t.Fatal("non-canonical re-encoding")
		}
		for i := range ids {
			if ids[i] != again[i] {
				t.Fatal("token re-encoding changed")
			}
		}
		count++
	}
	if count != 10 {
		t.Fatalf("expected 10 fixtures, got %d", count)
	}
	for r := rune(32); r <= 126; r++ {
		ids, err := tok.Encode(string(r))
		if err != nil || len(ids) != 1 {
			t.Fatalf("ASCII %U not single-token", r)
		}
	}
	idUpper, _ := tok.SingleRuneID('A')
	idLower, _ := tok.SingleRuneID('a')
	if idUpper == idLower {
		t.Fatal("case was folded")
	}
	for _, text := range []string{"𠮷🙂 café e\u0301 Русский", "\x00\b\f\t\r\n", "原文中的�必须保留"} {
		ids, err := tok.EncodeUnknown(text)
		if err != nil {
			t.Fatal(err)
		}
		got, err := tok.DecodeStrict(ids)
		if err != nil || got != text {
			t.Fatalf("UTF-8 changed: %q %v", got, err)
		}
	}
	bad := string([]byte{0xff, 0x80})
	if _, err := tok.Encode(bad); err == nil {
		t.Fatal("invalid UTF-8 replaced silently")
	}
	if _, err := old.EncodeUnknown(bad); err == nil {
		t.Fatal("legacy invalid UTF-8 replaced silently")
	}
	for _, ids := range [][]int{{-1}, {tok.Size()}, {2, tokenizer.BOS}, {tok.ByteBase() + 0xe4}, {tok.ByteBase() + 0xed, tok.ByteBase() + 0xa0, tok.ByteBase() + 0x80}} {
		if _, err := tok.DecodeStrict(ids); err == nil {
			t.Fatalf("invalid IDs/UTF8 accepted %v", ids)
		}
	}
}

func zeroProtocolModel(t *testing.T) (*model.GPT, *tokenizer.Tokenizer) {
	t.Helper()
	tok, err := tokenizer.ProtocolTokenizer(tokenizer.NewTokenizer("你好\n"))
	if err != nil {
		t.Fatal(err)
	}
	m, err := model.NewGPT(model.Config{VocabSize: tok.Size(), Context: 1024, Dim: 4, Heads: 1, Layers: 1, Fused: true}, 42)
	if err != nil {
		t.Fatal(err)
	}
	for _, p := range m.Parameters {
		p.Data = 0
	}
	for _, p := range m.FinalBeta {
		p.Data = 1
	}
	return m, tok
}

func TestProtocolPreservesWhitespaceAndDoesNotStopAtNewline(t *testing.T) {
	m, tok := zeroProtocolModel(t)
	line, _ := tok.SingleRuneID('\n')
	for i := range m.Head {
		m.Head[i][line].Data = 100
	}
	prompt := "{\r\n\t\"Method\": \"tools/list\"\r\n}\r\n"
	got, err := GenerateProtocol(m, tok, prompt, 2, 1, 42, true)
	if err != nil || got.Text != prompt+"\n\n" || got.GeneratedTokens != 2 {
		t.Fatalf("newline/whitespace changed: %+v %v", got, err)
	}
	p := dataset.Persona{Name: "兔", City: "上海", Grade: "三年级", Father: "zhukovasky"}
	answer, err := dataset.ReplyRaw(m, tok, p, nil, "你好", 2, 1, 42, true)
	if err != nil || answer != "" {
		t.Fatal("chat must still stop at newline", answer, err)
	}
	// Duplicate byte representation of LF is also a chat boundary.
	for i := range m.Head {
		m.Head[i][line].Data = 0
		m.Head[i][tok.ByteBase()+10].Data = 100
	}
	answer, err = dataset.ReplyRaw(m, tok, p, nil, "你好", 2, 1, 42, true)
	if err != nil || answer != "" {
		t.Fatal("byte-LF did not terminate chat")
	}
	roundtrip, err := GenerateProtocol(m, tok, prompt, 0, 1, 42, true)
	if err != nil || roundtrip.Text != prompt || roundtrip.StopReason != "no_generation" {
		t.Fatal("codec-only roundtrip changed prompt")
	}
	if _, err := GenerateProtocol(m, tok, strings.Repeat("A", 1024), 0, 1, 42, true); err == nil {
		t.Fatal("oversized input silently cropped")
	}
	if _, err := GenerateProtocol(m, tok, strings.Repeat("A", 1020), 4, 1, 42, true); err == nil {
		t.Fatal("budget overflow accepted")
	}
}

func TestByteGenerationFiltersInvalidUTF8WithoutReplacement(t *testing.T) {
	m, tok := zeroProtocolModel(t)
	idA, _ := tok.SingleRuneID('A')
	for i := range m.Head {
		m.Head[i][tok.ByteBase()+0x80].Data = 100
		m.Head[i][idA].Data = 1
	}
	got, err := GenerateProtocol(m, tok, "", 2, 1, 42, true)
	if err != nil || got.Text != "AA" {
		t.Fatal("invalid byte not masked", got, err)
	}
	for _, row := range m.Head {
		for _, p := range row {
			p.Data = 0
		}
	}
	for i := range m.Head {
		m.Head[i][tok.ByteBase()+0xe4].Data = 3
		m.Head[i][tok.ByteBase()+0xb8].Data = 2
		m.Head[i][tok.ID('A')].Data = 1
	}
	m.ResetInferenceWeights()
	got, err = GenerateProtocol(m, tok, "", 3, 1, 42, true)
	if err != nil || !utf8.ValidString(got.Text) || got.Text != "丸" {
		t.Fatalf("valid byte sequence failed: %q %v", got.Text, err)
	}
	got, err = GenerateProtocol(m, tok, "", 2, 1, 42, true)
	if err != nil || got.Text != "AA" {
		t.Fatal("started an unfinished UTF-8 character at budget limit", got, err)
	}
}

func TestProtocolFileBoundReturnsErrorWithoutPartialData(t *testing.T) {
	path := filepath.Join(t.TempDir(), "large.txt")
	if err := os.WriteFile(path, []byte(strings.Repeat("A", 65)), 0600); err != nil {
		t.Fatal(err)
	}
	if raw, err := readProtocolFile(path, 16); err == nil || raw != nil {
		t.Fatal("silently returned truncated input")
	}
}
