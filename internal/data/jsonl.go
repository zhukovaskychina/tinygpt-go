package data

import (
	"bufio"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"strings"
	"unicode/utf8"
)

func ReadJSONL[T any](path string) ([]T, error) {
	return ReadJSONLWithDigest[T](path, nil)
}

func ReadJSONLWithDigest[T any](path string, digest io.Writer) ([]T, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	var source io.Reader = f
	if digest != nil {
		source = io.TeeReader(f, digest)
	}
	s := bufio.NewScanner(source)
	s.Buffer(make([]byte, 4096), 1<<20)
	var result []T
	line := 0
	for s.Scan() {
		line++
		text := strings.TrimSpace(strings.TrimPrefix(s.Text(), "\ufeff"))
		if text == "" {
			continue
		}
		if !utf8.ValidString(text) {
			return nil, fmt.Errorf("%s:%d invalid UTF-8", path, line)
		}
		var value T
		if err = json.Unmarshal([]byte(text), &value); err != nil {
			return nil, fmt.Errorf("%s:%d: %w", path, line, err)
		}
		result = append(result, value)
	}
	if err = s.Err(); err != nil {
		return nil, err
	}
	if len(result) == 0 {
		return nil, fmt.Errorf("empty JSONL file %s", path)
	}
	return result, nil
}
