package eval

import (
	"tinygpt/internal/data"
)

import "testing"

func TestParseDirectReasonAnswerStrict(t *testing.T) {
	for _, text := range []string{"答案：是。", "答案：否。", "答案：无法确定。", "答案：厨房。"} {
		if got, err := data.ParseDirectReasonAnswer(text); err != nil || got == "" {
			t.Errorf("%q: %q %v", text, got, err)
		}
	}
	for _, text := range []string{"是。", "我想答案：是。", "答案：是。其他", "答案：是。答案：否。", "答案：是；否", "答案：是\n", "答案：是 否", "答案：。", "推导：无；答案：是。"} {
		if got, err := data.ParseDirectReasonAnswer(text); err == nil {
			t.Errorf("accepted %q as %q", text, got)
		}
	}
}
