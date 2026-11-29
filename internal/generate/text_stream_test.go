package generate

import (
	"errors"
	"strings"
	"testing"
	"unicode/utf8"

	"tinygpt/internal/tokenizer"
)

func TestStreamTextByteBoundariesAndStops(t *testing.T) {
	tok, _ := tokenizer.ProtocolTokenizer(tokenizer.NewTokenizer("abc"))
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
	tok, _ := tokenizer.ProtocolTokenizer(tokenizer.NewTokenizer("ab"))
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
	if err := s.finish(tokenizer.BOS); err != nil || out.String() != "ab" {
		t.Fatalf("%q %v", out.String(), err)
	}
	s = newTextStream(tok, nil, func(string) error { return nil })
	if _, err := s.push(tok.ByteBase() + 0xe4); err != nil {
		t.Fatal(err)
	}
	if err := s.finish(tokenizer.BOS); err == nil {
		t.Fatal("incomplete bytes accepted")
	}
	failure := errors.New("disconnected")
	s = newTextStream(tok, nil, func(string) error { return failure })
	if _, err := s.push(ids[0]); !errors.Is(err, failure) {
		t.Fatalf("%v", err)
	}
}
