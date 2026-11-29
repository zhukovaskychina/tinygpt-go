package generate

import (
	"fmt"
	"strings"
	"tinygpt/internal/tokenizer"
	"unicode/utf8"
)

// textStream buffers only unfinished UTF-8 and possible stop prefixes. It does
// no semantic processing; every visible character comes from generated tokens.
type textStream struct {
	tok   *tokenizer.Tokenizer
	stops []string
	emit  func(string) error
	bytes []byte
	tail  string
}

func newTextStream(tok *tokenizer.Tokenizer, stops []string, emit func(string) error) *textStream {
	return &textStream{tok: tok, stops: stops, emit: emit}
}

func (s *textStream) push(id int) (bool, error) {
	switch {
	case id >= 2 && id < s.tok.ByteBase():
		if len(s.bytes) != 0 {
			return false, fmt.Errorf("character token inside unfinished UTF-8")
		}
		s.bytes = utf8.AppendRune(s.bytes, s.tok.Chars[id-2])
	case s.tok.ByteFallback && id >= s.tok.ByteBase() && id < s.tok.Size():
		s.bytes = append(s.bytes, byte(id-s.tok.ByteBase()))
	default:
		return false, fmt.Errorf("invalid generated text token %d", id)
	}
	if !utf8.FullRune(s.bytes) {
		return false, nil
	}
	r, n := utf8.DecodeRune(s.bytes)
	if r == utf8.RuneError && n == 1 || n != len(s.bytes) {
		return false, fmt.Errorf("invalid generated UTF-8")
	}
	s.tail += string(s.bytes)
	s.bytes = s.bytes[:0]
	if first := s.stopIndex(s.tail); first >= 0 {
		if first > 0 {
			if err := s.emit(s.tail[:first]); err != nil {
				return false, err
			}
		}
		s.tail = ""
		return true, nil
	}
	// Keep the longest suffix which could still become a complete stop string.
	keep := 0
	for i := range s.tail {
		suffix := s.tail[i:]
		for _, stop := range s.stops {
			if strings.HasPrefix(stop, suffix) && len(suffix) > keep {
				keep = len(suffix)
			}
		}
	}
	cut := len(s.tail) - keep
	if cut > 0 {
		if err := s.emit(s.tail[:cut]); err != nil {
			return false, err
		}
		s.tail = s.tail[cut:]
	}
	return false, nil
}

func (s *textStream) stopIndex(text string) int {
	first := -1
	for _, stop := range s.stops {
		if i := strings.Index(text, stop); i >= 0 && (first < 0 || i < first) {
			first = i
		}
	}
	return first
}

func (s *textStream) finish(profileStopToken int) error {
	if len(s.bytes) != 0 {
		return fmt.Errorf("generation ended with incomplete UTF-8")
	}
	visible := s.tail
	if visible != "" && profileStopToken > tokenizer.EOS {
		// Let a sampled profile delimiter complete a stop without emitting the
		// delimiter. A lone UTF-8 lead byte cannot complete a text stop.
		boundary, err := s.tok.DecodeStrict([]int{profileStopToken})
		if err == nil {
			if first := s.stopIndex(visible + boundary); first >= 0 {
				visible = visible[:min(first, len(visible))]
			}
		}
	}
	if visible != "" {
		if err := s.emit(visible); err != nil {
			return err
		}
	}
	s.tail = ""
	return nil
}
