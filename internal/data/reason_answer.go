package data

import (
	"fmt"
	"strings"
	"tinygpt/internal/generate"
)

func ParseReasonAnswer(text string) (string, error) {
	if strings.ContainsAny(text, "\r\n") || !strings.HasPrefix(text, "推导：") || strings.Count(text, "推导：") != 1 || strings.Count(text, "；答案：") != 1 || strings.Count(text, "答案：") != 1 {
		return "", fmt.Errorf("invalid output fields")
	}
	parts := strings.SplitN(text, "；答案：", 2)
	if strings.TrimSpace(strings.TrimPrefix(parts[0], "推导：")) == "" {
		return "", fmt.Errorf("empty reasoning")
	}
	a := strings.TrimSpace(parts[1])
	if strings.HasSuffix(a, "。") {
		a = strings.TrimSuffix(a, "。")
	} else if strings.HasSuffix(a, ".") {
		a = strings.TrimSuffix(a, ".")
	}
	a = strings.TrimSpace(a)
	if a == "" || strings.ContainsAny(a, "。.；;：:!?！？,， \t") {
		return "", fmt.Errorf("invalid answer field")
	}
	return a, nil
}

// Offline evaluation only. This parses the whole generated answer field;
// it never infers an answer from words elsewhere in the output.
func ParseDirectReasonAnswer(text string) (string, error) {
	if strings.ContainsAny(text, "\r\n") || !strings.HasPrefix(text, "答案：") || strings.Count(text, "答案：") != 1 {
		return "", fmt.Errorf("expected one direct answer field")
	}
	answer := strings.TrimPrefix(text, "答案：")
	answer = strings.TrimSuffix(answer, "。")
	if answer == "" || strings.ContainsAny(answer, "。.；;：:!?！？,， \t") {
		return "", fmt.Errorf("invalid direct answer field")
	}
	return answer, nil
}

// ParseDecodedReason requires a clean stop before parsing the answer field.
func ParseDecodedReason(text string, status generate.DecodeStatus) (string, error) {
	if status.Reason != "stop" {
		return "", fmt.Errorf("output limit reached without stop token")
	}
	return ParseReasonAnswer(text)
}
